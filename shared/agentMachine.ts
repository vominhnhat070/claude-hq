import type { AgentEvent } from './events';
import type { Role } from './roles';

export type AgentStatus = 'idle' | 'thinking' | 'tool_call' | 'waiting' | 'error' | 'done' | 'changing_outfit';
export type WaitReason = 'queue' | 'permission' | 'handoff';

export interface AgentState {
  id: string;
  role: Role;
  status: AgentStatus;
  task: string | null;
  currentTool: string | null;
  currentSkill: string | null;
  waitReason: WaitReason | null;
  pendingPermission: string | null;
  pendingRole: Role | null;
  lastError: string | null;
  errorCount: number;
  tasksCompleted: number;
  toolCounts: Record<string, number>;
  inputTokens: number;
  outputTokens: number;
  costUsd: number;
  updatedAt: number;
}

/** Inputs that never come from the bridge: the UI or the world produces them. */
type Internal =
  | { type: 'outfit_applied'; ts: number; agentId: string }
  | { type: 'handoff_out'; ts: number; agentId: string; toAgentId: string }
  | { type: 'handoff_in'; ts: number; agentId: string; fromAgentId: string; note?: string }
  | { type: 'handoff_resume'; ts: number; agentId: string };

export type MachineInput = AgentEvent | Internal;

export interface TransitionResult {
  state: AgentState;
  accepted: boolean;
  reason?: string;
}

export function createAgent(id: string, role: Role): AgentState {
  return {
    id,
    role,
    status: 'idle',
    task: null,
    currentTool: null,
    currentSkill: null,
    waitReason: null,
    pendingPermission: null,
    pendingRole: null,
    lastError: null,
    errorCount: 0,
    tasksCompleted: 0,
    toolCounts: {},
    inputTokens: 0,
    outputTokens: 0,
    costUsd: 0,
    updatedAt: 0,
  };
}

const isWorking = (s: AgentState) => s.status === 'thinking' || s.status === 'tool_call' || s.status === 'waiting';

/** Fields that only make sense while the agent is busy with something. */
const QUIET = { currentTool: null, waitReason: null, pendingPermission: null } as const;

/**
 * Pure reducer for one agent. A rejected input returns the very same state
 * object, so callers can detect "nothing happened" with `===`.
 */
export function transition(state: AgentState, input: MachineInput): TransitionResult {
  const reject = (reason: string): TransitionResult => ({ state, accepted: false, reason });
  const accept = (patch: Partial<AgentState>): TransitionResult => ({
    state: { ...state, ...patch, updatedAt: input.ts },
    accepted: true,
  });

  if (input.type === 'handoff') return reject('handled_by_world');
  if (input.agentId !== state.id) return reject('wrong_agent');
  if (state.status === 'changing_outfit' && input.type !== 'usage' && input.type !== 'outfit_applied') {
    return reject('changing_outfit');
  }

  switch (input.type) {
    case 'usage':
      return accept({
        inputTokens: state.inputTokens + input.inputTokens,
        outputTokens: state.outputTokens + input.outputTokens,
        costUsd: state.costUsd + input.costUsd,
      });

    // The role in agent_started is used by the world to create the agent; an
    // existing agent changes role only through role_changed (via the wardrobe).
    case 'agent_started':
      if (isWorking(state)) return reject('already_working');
      return accept({ status: 'thinking', task: input.task, currentSkill: null, lastError: null, ...QUIET });

    // The world creates the agent; an agent that already exists cannot be registered again.
    case 'agent_registered':
      return reject('already_exists');

    case 'thinking':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'thinking', ...QUIET });

    case 'tool_call':
      if (!isWorking(state)) return reject('not_working');
      return accept({
        status: 'tool_call',
        ...QUIET,
        currentTool: input.tool,
        toolCounts: { ...state.toolCounts, [input.tool]: (state.toolCounts[input.tool] ?? 0) + 1 },
      });

    case 'skill_invoked':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'thinking', ...QUIET, currentSkill: input.skill });

    case 'waiting':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'waiting', ...QUIET, waitReason: input.reason });

    case 'permission_request':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'waiting', ...QUIET, waitReason: 'permission', pendingPermission: input.requestId });

    case 'agent_done':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'done', ...QUIET, currentSkill: null, tasksCompleted: state.tasksCompleted + 1 });

    case 'agent_error':
      if (!isWorking(state)) return reject('not_working');
      return accept({
        status: 'error',
        ...QUIET,
        currentSkill: null,
        lastError: input.message,
        errorCount: state.errorCount + 1,
      });

    case 'role_changed':
      if (input.role === state.role) return reject('same_role');
      if (isWorking(state)) return reject('busy');
      return accept({ status: 'changing_outfit', ...QUIET, currentSkill: null, pendingRole: input.role });

    case 'outfit_applied':
      if (state.status !== 'changing_outfit' || !state.pendingRole) return reject('no_pending_outfit');
      return accept({ status: 'idle', role: state.pendingRole, pendingRole: null });

    case 'handoff_out':
      if (!isWorking(state)) return reject('not_working');
      return accept({ status: 'waiting', ...QUIET, waitReason: 'handoff' });

    case 'handoff_in':
      return accept({ status: 'thinking', ...QUIET, currentSkill: null, lastError: null, task: input.note ?? state.task });

    case 'handoff_resume':
      if (state.status !== 'waiting' || state.waitReason !== 'handoff') return reject('not_waiting_for_handoff');
      return accept({ status: 'thinking', ...QUIET });
  }
}
