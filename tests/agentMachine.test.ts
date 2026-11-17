import { describe, it, expect } from 'vitest';
import { createAgent, transition, type AgentState } from '../shared/agentMachine';
import type { AgentEvent } from '../shared/events';

const started = (over: Partial<AgentEvent> = {}): AgentEvent =>
  ({ type: 'agent_started', ts: 1, agentId: 'a1', role: 'coder', task: 'Build login', ...over }) as AgentEvent;

const run = (state: AgentState, ...events: AgentEvent[]) => {
  let s = state;
  for (const e of events) {
    const r = transition(s, e);
    expect(r.accepted, `${e.type}: ${r.reason}`).toBe(true);
    s = r.state;
  }
  return s;
};

const working = () => run(createAgent('a1', 'coder'), started());

describe('createAgent', () => {
  it('starts idle with empty totals', () => {
    const a = createAgent('a1', 'coder');
    expect(a).toMatchObject({ status: 'idle', role: 'coder', task: null, errorCount: 0, tasksCompleted: 0, costUsd: 0 });
  });
});

describe('transition: normal flow', () => {
  it('idle -> thinking on agent_started and stores the task', () => {
    const s = working();
    expect(s.status).toBe('thinking');
    expect(s.task).toBe('Build login');
  });

  it('thinking -> tool_call and counts each tool', () => {
    const s = run(working(),
      { type: 'tool_call', ts: 2, agentId: 'a1', tool: 'Read' },
      { type: 'tool_call', ts: 3, agentId: 'a1', tool: 'Read' },
      { type: 'tool_call', ts: 4, agentId: 'a1', tool: 'Write' });
    expect(s.status).toBe('tool_call');
    expect(s.currentTool).toBe('Write');
    expect(s.toolCounts).toEqual({ Read: 2, Write: 1 });
  });

  it('tool_call -> thinking clears the current tool', () => {
    const s = run(working(),
      { type: 'tool_call', ts: 2, agentId: 'a1', tool: 'Read' },
      { type: 'thinking', ts: 3, agentId: 'a1' });
    expect(s.status).toBe('thinking');
    expect(s.currentTool).toBeNull();
  });

  it('skill_invoked records the skill while working', () => {
    const s = run(working(), { type: 'skill_invoked', ts: 2, agentId: 'a1', skill: 'ecc:tdd-workflow' });
    expect(s.currentSkill).toBe('ecc:tdd-workflow');
    expect(s.status).toBe('thinking');
  });

  it('permission_request -> waiting with the request id', () => {
    const s = run(working(), { type: 'permission_request', ts: 2, agentId: 'a1', requestId: 'r1', tool: 'Write', summary: 'x' });
    expect(s).toMatchObject({ status: 'waiting', waitReason: 'permission', pendingPermission: 'r1' });
  });

  it('waiting (queue) works and leaving it clears the reason', () => {
    let s = run(working(), { type: 'waiting', ts: 2, agentId: 'a1', reason: 'queue' });
    expect(s.waitReason).toBe('queue');
    s = run(s, { type: 'thinking', ts: 3, agentId: 'a1' });
    expect(s.waitReason).toBeNull();
    expect(s.pendingPermission).toBeNull();
  });

  it('agent_done -> done, counts the task and clears tool/skill', () => {
    const s = run(working(),
      { type: 'skill_invoked', ts: 2, agentId: 'a1', skill: 's' },
      { type: 'tool_call', ts: 3, agentId: 'a1', tool: 'Bash' },
      { type: 'agent_done', ts: 4, agentId: 'a1' });
    expect(s).toMatchObject({ status: 'done', tasksCompleted: 1, currentTool: null, currentSkill: null });
  });

  it('agent_error -> error, counts and stores the message', () => {
    const s = run(working(), { type: 'agent_error', ts: 2, agentId: 'a1', message: 'boom' });
    expect(s).toMatchObject({ status: 'error', errorCount: 1, lastError: 'boom' });
  });

  it('can restart after done or error and keeps the totals', () => {
    const s = run(working(),
      { type: 'agent_error', ts: 2, agentId: 'a1', message: 'boom' },
      started({ ts: 3, task: 'Retry' }));
    expect(s).toMatchObject({ status: 'thinking', task: 'Retry', errorCount: 1, lastError: null });
  });

  it('usage accumulates in every state, including idle', () => {
    const u = (n: number): AgentEvent => ({ type: 'usage', ts: n, agentId: 'a1', inputTokens: 100, outputTokens: 50, costUsd: 0.25 });
    const s = run(createAgent('a1', 'coder'), u(1), started(), u(2));
    expect(s).toMatchObject({ inputTokens: 200, outputTokens: 100, costUsd: 0.5 });
  });

  it('updates updatedAt with each accepted event', () => {
    expect(working().updatedAt).toBe(1);
  });
});

describe('transition: rejections leave the state untouched', () => {
  const rejected = (s: AgentState, e: AgentEvent, reason?: string) => {
    const r = transition(s, e);
    expect(r.accepted).toBe(false);
    expect(r.state).toBe(s);
    if (reason) expect(r.reason).toBe(reason);
  };

  it('tool_call / thinking / skill / waiting / done while idle', () => {
    const idle = createAgent('a1', 'coder');
    rejected(idle, { type: 'tool_call', ts: 1, agentId: 'a1', tool: 'Read' });
    rejected(idle, { type: 'thinking', ts: 1, agentId: 'a1' });
    rejected(idle, { type: 'skill_invoked', ts: 1, agentId: 'a1', skill: 's' });
    rejected(idle, { type: 'waiting', ts: 1, agentId: 'a1', reason: 'queue' });
    rejected(idle, { type: 'agent_done', ts: 1, agentId: 'a1' });
  });

  it('agent_started while already working', () => {
    rejected(working(), started({ ts: 5 }), 'already_working');
  });

  it('events addressed to another agent', () => {
    rejected(working(), { type: 'thinking', ts: 2, agentId: 'zzz' }, 'wrong_agent');
  });

  it('handoff events are handled by the world, not a single agent', () => {
    rejected(working(), { type: 'handoff', ts: 2, fromAgentId: 'a1', toAgentId: 'a2' }, 'handled_by_world');
  });
});

describe('transition: outfit change', () => {
  it('role_changed sends the agent to the wardrobe and outfit_applied finishes it', () => {
    let s = run(createAgent('a1', 'coder'), started(), { type: 'agent_done', ts: 2, agentId: 'a1' });
    s = run(s, { type: 'role_changed', ts: 3, agentId: 'a1', role: 'qa' });
    expect(s).toMatchObject({ status: 'changing_outfit', pendingRole: 'qa', role: 'coder' });
    const r = transition(s, { type: 'outfit_applied', ts: 4, agentId: 'a1' });
    expect(r.accepted).toBe(true);
    expect(r.state).toMatchObject({ status: 'idle', role: 'qa', pendingRole: null });
  });

  it('role_changed to the same role is rejected', () => {
    const r = transition(createAgent('a1', 'coder'), { type: 'role_changed', ts: 1, agentId: 'a1', role: 'coder' });
    expect(r.accepted).toBe(false);
    expect(r.reason).toBe('same_role');
  });

  it('outfit_applied without a pending change is rejected', () => {
    const r = transition(createAgent('a1', 'coder'), { type: 'outfit_applied', ts: 1, agentId: 'a1' });
    expect(r.accepted).toBe(false);
  });

  it('nothing else is accepted while changing outfit, except usage', () => {
    const s = run(createAgent('a1', 'coder'), { type: 'role_changed', ts: 1, agentId: 'a1', role: 'qa' });
    expect(transition(s, started({ ts: 2 })).accepted).toBe(false);
    expect(transition(s, { type: 'usage', ts: 2, agentId: 'a1', inputTokens: 1, outputTokens: 1, costUsd: 0 }).accepted).toBe(true);
  });
});

describe('transition: handoff inputs', () => {
  it('handoff_out puts a working agent into waiting(handoff)', () => {
    const r = transition(working(), { type: 'handoff_out', ts: 2, agentId: 'a1', toAgentId: 'a2' });
    expect(r.state).toMatchObject({ status: 'waiting', waitReason: 'handoff' });
  });

  it('handoff_out is rejected for an idle agent', () => {
    expect(transition(createAgent('a1', 'coder'), { type: 'handoff_out', ts: 2, agentId: 'a1', toAgentId: 'a2' }).accepted).toBe(false);
  });

  it('handoff_in wakes an idle/done agent and sets the task from the note', () => {
    const r = transition(createAgent('a2', 'qa'), { type: 'handoff_in', ts: 2, agentId: 'a2', fromAgentId: 'a1', note: 'Review login' });
    expect(r.state).toMatchObject({ status: 'thinking', task: 'Review login' });
  });

  it('handoff_resume only works from waiting(handoff)', () => {
    const waiting = transition(working(), { type: 'handoff_out', ts: 2, agentId: 'a1', toAgentId: 'a2' }).state;
    expect(transition(waiting, { type: 'handoff_resume', ts: 3, agentId: 'a1' }).state.status).toBe('thinking');
    expect(transition(working(), { type: 'handoff_resume', ts: 3, agentId: 'a1' }).accepted).toBe(false);
  });
});
