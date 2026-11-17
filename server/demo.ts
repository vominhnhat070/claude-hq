import type { AgentEvent } from '../shared/events';

export interface ScriptStep {
  /** Milliseconds from the start; also used as the event's ts. */
  at: number;
  event: AgentEvent;
}

const ORCH = 'agent-orchestrator';
const PROMPT = 'agent-prompter';
/** How long the prompt agent works alone before the orchestrator starts. */
const PROMPT_PHASE = 6500;

/** The demo asks for approval once so the dialog can be tried for free. */
export const DEMO_PERMISSION_ID = 'demo-permission';

/** `Omit` applied to each member of the union, so every event keeps its own fields. */
type WithoutTs<T> = T extends unknown ? Omit<T, 'ts'> : never;

/** A fake project: six characters, a handoff chain, one failure, one coffee break. Agents keep their role (no outfit change). */
export function buildDemoScript(refine = true): ScriptStep[] {
  const steps: ScriptStep[] = [];
  /** Everything after the prompt agent's part starts this much later. */
  let shift = 0;
  const add = (at: number, event: WithoutTs<AgentEvent>) => {
    const t = at + shift;
    steps.push({ at: t, event: { ...event, ts: t } as AgentEvent });
  };
  const join = (at: number, id: string, role: 'researcher' | 'designer' | 'coder' | 'qa' | 'security', task: string, skill: string) => {
    add(at, { type: 'agent_started', agentId: id, role, task, parentId: ORCH });
    add(at + 50, { type: 'handoff', fromAgentId: ORCH, toAgentId: id, note: task });
    add(at + 100, { type: 'skill_invoked', agentId: id, skill });
  };

  if (refine) {
    // The prompt agent goes first: it reads the request and rewrites it in detail.
    add(0, { type: 'agent_started', agentId: PROMPT, role: 'prompter', task: 'Viết lại yêu cầu cho rõ ràng' });
    // Long enough for a brand-new agent to walk in from the entrance and sit at the prompt desk.
    add(3500, { type: 'skill_invoked', agentId: PROMPT, skill: 'ecc:prompt-optimizer' });
    add(4500, { type: 'tool_call', agentId: PROMPT, tool: 'Read', summary: 'CLAUDE.md' });
    add(5600, { type: 'thinking', agentId: PROMPT });
    shift = PROMPT_PHASE;
  }
  add(0, { type: 'agent_started', agentId: ORCH, role: 'orchestrator', task: 'Build a landing page' });
  if (refine) {
    // ...then hands the detailed prompt to the orchestrator.
    add(150, { type: 'handoff', fromAgentId: PROMPT, toAgentId: ORCH, note: 'Prompt đã được viết lại' });
    add(700, { type: 'agent_done', agentId: PROMPT, result: 'Đã viết lại prompt' });
  }
  add(1500, { type: 'tool_call', agentId: ORCH, tool: 'Read', summary: 'brief.md' });
  add(2500, { type: 'skill_invoked', agentId: ORCH, skill: 'ecc:plan' });

  join(4000, 'agent-researcher', 'researcher', 'Research competitors', 'ecc:deep-research');
  add(5500, { type: 'tool_call', agentId: 'agent-researcher', tool: 'WebSearch', summary: 'landing page trends' });
  add(7500, { type: 'thinking', agentId: 'agent-researcher' });
  add(8500, { type: 'agent_done', agentId: 'agent-researcher', result: 'Found 5 good examples' });

  join(9000, 'agent-designer', 'designer', 'Design the hero section', 'ui-ux-pro-max');
  add(10500, { type: 'tool_call', agentId: 'agent-designer', tool: 'Write', summary: 'hero.css' });
  add(12000, { type: 'waiting', agentId: 'agent-designer', reason: 'queue' });
  add(14000, { type: 'thinking', agentId: 'agent-designer' });
  add(15000, { type: 'agent_done', agentId: 'agent-designer' });

  join(15500, 'agent-coder', 'coder', 'Implement the page', 'ecc:tdd-workflow');
  add(17000, { type: 'tool_call', agentId: 'agent-coder', tool: 'Write', summary: 'index.html' });
  add(17400, { type: 'permission_request', agentId: 'agent-coder', requestId: DEMO_PERMISSION_ID, tool: 'Bash', summary: 'npm test' });
  add(18000, { type: 'tool_call', agentId: 'agent-coder', tool: 'Bash', summary: 'npm test' });
  add(19000, { type: 'agent_error', agentId: 'agent-coder', message: 'npm test failed' });

  join(21000, 'agent-coder', 'coder', 'Fix the failing test', 'ecc:build-fix');
  add(22500, { type: 'tool_call', agentId: 'agent-coder', tool: 'Edit', summary: 'index.html' });
  add(24000, { type: 'agent_done', agentId: 'agent-coder' });

  join(24500, 'agent-qa', 'qa', 'Review the page', 'ecc:code-review');
  add(26000, { type: 'tool_call', agentId: 'agent-qa', tool: 'Grep', summary: 'TODO' });
  add(27500, { type: 'agent_done', agentId: 'agent-qa' });

  join(28000, 'agent-security', 'security', 'Check for security issues', 'ecc:security-review');
  add(29500, { type: 'tool_call', agentId: 'agent-security', tool: 'Grep', summary: 'password' });
  add(31000, { type: 'agent_done', agentId: 'agent-security' });

  for (const [i, id] of ['agent-researcher', 'agent-designer', 'agent-coder', 'agent-qa', 'agent-security', ORCH].entries()) {
    add(31500 + i * 10, { type: 'usage', agentId: id, inputTokens: 4000 + i * 700, outputTokens: 600 + i * 90, costUsd: 0.04 + i * 0.01 });
  }
  add(32000, { type: 'agent_done', agentId: ORCH, result: 'Landing page ready' });
  return steps.sort((a, b) => a.at - b.at);
}

export interface PlayOptions {
  speed?: number;
  onEnd?: () => void;
  /** Start with the prompt agent (default true). */
  refine?: boolean;
}

/** Plays the script in real time (ts shifted to now). Returns a function that cancels what is left. */
export function playDemo(emit: (e: AgentEvent) => void, { speed = 1, onEnd, refine = true }: PlayOptions = {}): () => void {
  return playScript(buildDemoScript(refine), emit, { speed, onEnd });
}

/** One round of the prompt workspace in demo mode: only the prompt agent works, then it is done. */
export function buildComposeScript(): ScriptStep[] {
  const step = (at: number, event: WithoutTs<AgentEvent>): ScriptStep => ({ at, event: { ...event, ts: at } as AgentEvent });
  return [
    step(0, { type: 'agent_started', agentId: PROMPT, role: 'prompter', task: 'Soạn prompt cùng bạn' }),
    step(1200, { type: 'skill_invoked', agentId: PROMPT, skill: 'ecc:prompt-optimizer' }),
    step(2000, { type: 'thinking', agentId: PROMPT }),
    step(3200, { type: 'agent_done', agentId: PROMPT, result: 'Đã viết xong prompt' }),
  ];
}

/** Plays any script in real time (ts shifted to now). Returns a function that cancels what is left. */
export function playScript(script: ScriptStep[], emit: (e: AgentEvent) => void, { speed = 1, onEnd }: PlayOptions = {}): () => void {
  const base = Date.now();
  const timers: ReturnType<typeof setTimeout>[] = [];

  script.forEach((s, i) => {
    timers.push(
      setTimeout(() => {
        emit({ ...s.event, ts: base + s.at } as AgentEvent);
        if (i === script.length - 1) onEnd?.();
      }, s.at / speed),
    );
  });
  return () => timers.forEach(clearTimeout);
}
