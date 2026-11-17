import { describe, it, expect } from 'vitest';
import { createWorld, reduceWorld, replay, systemHealth } from '../shared/world';
import type { AgentEvent } from '../shared/events';

const start = (agentId: string, role: 'coder' | 'qa' | 'orchestrator', ts = 1, task = 'T'): AgentEvent =>
  ({ type: 'agent_started', ts, agentId, role, task }) as AgentEvent;

describe('reduceWorld', () => {
  it('agent_started creates an unknown agent', () => {
    const r = reduceWorld(createWorld(), start('a1', 'coder'));
    expect(r.accepted).toBe(true);
    expect(r.world.agents['a1']?.status).toBe('thinking');
  });

  it('rejects events for an agent that was never started', () => {
    const w = createWorld();
    const r = reduceWorld(w, { type: 'thinking', ts: 1, agentId: 'ghost' });
    expect(r.accepted).toBe(false);
    expect(r.world).toBe(w);
  });

  it('does not mutate the previous world', () => {
    const w1 = reduceWorld(createWorld(), start('a1', 'coder')).world;
    const snapshot = JSON.stringify(w1);
    reduceWorld(w1, { type: 'tool_call', ts: 2, agentId: 'a1', tool: 'Read' });
    expect(JSON.stringify(w1)).toBe(snapshot);
  });
});

describe('agent_registered (a new agent from the wardrobe)', () => {
  const register = (agentId: string, ts = 1): AgentEvent => ({ type: 'agent_registered', ts, agentId, role: 'designer' });

  it('creates an idle agent with the chosen role and no work done', () => {
    const r = reduceWorld(createWorld(), register('custom-1'));
    expect(r.accepted).toBe(true);
    expect(r.world.agents['custom-1']).toMatchObject({ status: 'idle', role: 'designer', tasksCompleted: 0, updatedAt: 1 });
  });

  it('is rejected when an agent with that id already exists', () => {
    const w = reduceWorld(createWorld(), register('custom-1')).world;
    const r = reduceWorld(w, register('custom-1', 2));
    expect(r.accepted).toBe(false);
    expect(r.world).toBe(w);
  });

  it('can then be given work like any other agent', () => {
    const w = reduceWorld(createWorld(), register('custom-1')).world;
    expect(reduceWorld(w, start('custom-1', 'coder', 2)).world.agents['custom-1']?.status).toBe('thinking');
  });
});

describe('handoff', () => {
  const twoAgents = () => replay([start('a1', 'orchestrator'), start('a2', 'qa', 2)]);

  it('moves the sender to waiting and wakes the receiver, with a visible link', () => {
    const r = reduceWorld(twoAgents(), { type: 'handoff', ts: 3, fromAgentId: 'a1', toAgentId: 'a2', note: 'Review it' });
    expect(r.accepted).toBe(true);
    expect(r.world.agents['a1']).toMatchObject({ status: 'waiting', waitReason: 'handoff' });
    expect(r.world.agents['a2']?.status).toBe('thinking');
    expect(r.world.handoffs).toEqual([{ from: 'a1', to: 'a2', ts: 3 }]);
  });

  it('is rejected when either agent is unknown', () => {
    const w = twoAgents();
    expect(reduceWorld(w, { type: 'handoff', ts: 3, fromAgentId: 'a1', toAgentId: 'nope' }).accepted).toBe(false);
    expect(reduceWorld(w, { type: 'handoff', ts: 3, fromAgentId: 'nope', toAgentId: 'a2' }).accepted).toBe(false);
  });

  it('is rejected when an agent hands off to itself', () => {
    expect(reduceWorld(twoAgents(), { type: 'handoff', ts: 3, fromAgentId: 'a1', toAgentId: 'a1' }).accepted).toBe(false);
  });

  it('sender resumes and the link disappears when the receiver finishes', () => {
    let w = reduceWorld(twoAgents(), { type: 'handoff', ts: 3, fromAgentId: 'a1', toAgentId: 'a2' }).world;
    w = reduceWorld(w, { type: 'agent_done', ts: 4, agentId: 'a2' }).world;
    expect(w.agents['a1']?.status).toBe('thinking');
    expect(w.agents['a2']?.status).toBe('done');
    expect(w.handoffs).toEqual([]);
  });

  it('sender resumes (with the link gone) when the receiver errors', () => {
    let w = reduceWorld(twoAgents(), { type: 'handoff', ts: 3, fromAgentId: 'a1', toAgentId: 'a2' }).world;
    w = reduceWorld(w, { type: 'agent_error', ts: 4, agentId: 'a2', message: 'x' }).world;
    expect(w.agents['a1']?.status).toBe('thinking');
    expect(w.handoffs).toEqual([]);
  });
});

describe('systemHealth', () => {
  it('is ok with no agents or no errors', () => {
    expect(systemHealth(createWorld())).toBe('ok');
    expect(systemHealth(replay([start('a1', 'coder')]))).toBe('ok');
  });

  it('is alert while any agent is in error, and ok again after a restart', () => {
    const w = replay([start('a1', 'coder'), { type: 'agent_error', ts: 2, agentId: 'a1', message: 'x' }]);
    expect(systemHealth(w)).toBe('alert');
    expect(systemHealth(reduceWorld(w, start('a1', 'coder', 3)).world)).toBe('ok');
  });
});

describe('replay', () => {
  const events: AgentEvent[] = [
    start('a1', 'orchestrator', 10),
    start('a2', 'coder', 20),
    { type: 'tool_call', ts: 30, agentId: 'a2', tool: 'Write' },
    { type: 'agent_error', ts: 40, agentId: 'a2', message: 'x' },
    { type: 'agent_done', ts: 50, agentId: 'a1' },
  ];

  it('is deterministic', () => {
    expect(replay(events)).toEqual(replay(events));
  });

  it('can stop at a point in time (for the timeline)', () => {
    const w = replay(events, 35);
    expect(w.agents['a2']?.status).toBe('tool_call');
    expect(w.agents['a1']?.status).toBe('thinking');
  });

  it('finishes a wardrobe visit at once, so events after a role change still count', () => {
    const w = replay([
      start('a1', 'coder', 1),
      { type: 'agent_done', ts: 2, agentId: 'a1' },
      { type: 'role_changed', ts: 3, agentId: 'a1', role: 'qa' },
      start('a1', 'qa', 4, 'Review'),
    ]);
    expect(w.agents['a1']).toMatchObject({ role: 'qa', status: 'thinking', task: 'Review' });
  });

  it('skips rejected events instead of throwing', () => {
    const w = replay([{ type: 'thinking', ts: 1, agentId: 'ghost' }, start('a1', 'coder', 2)]);
    expect(Object.keys(w.agents)).toEqual(['a1']);
  });
});
