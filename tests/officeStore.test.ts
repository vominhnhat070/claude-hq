import { describe, it, expect, vi } from 'vitest';
import { OfficeStore } from '../src/data/officeStore';
import type { AgentEvent } from '../shared/events';
import type { ServerMessage } from '../server/hub';

const agent = (event: AgentEvent): ServerMessage => ({ kind: 'agent', event });
const started = (id: string, ts = 1): AgentEvent => ({ type: 'agent_started', ts, agentId: id, role: 'coder', task: 't' });

describe('OfficeStore', () => {
  it('builds the world from agent messages and keeps the log', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    expect(s.world.agents['a1']?.status).toBe('thinking');
    expect(s.events).toHaveLength(1);
  });

  it('tracks total cost from usage events', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.apply(agent({ type: 'usage', ts: 2, agentId: 'a1', inputTokens: 1, outputTokens: 1, costUsd: 0.25 }));
    s.apply(agent(started('a2')));
    s.apply(agent({ type: 'usage', ts: 3, agentId: 'a2', inputTokens: 1, outputTokens: 1, costUsd: 0.5 }));
    expect(s.totalCost()).toBeCloseTo(0.75);
  });

  it('stores status, catalog and permission prompts, and removes answered prompts', () => {
    const s = new OfficeStore();
    s.apply({ kind: 'status', status: { mode: 'live', running: true, sessionId: null, cwd: 'C:\\p' } });
    s.apply({ kind: 'catalog', skills: ['ecc:plan'], agents: [] });
    s.apply({ kind: 'permission_prompt', prompt: { requestId: 'r1', agentId: 'a1', tool: 'Write', summary: 'x' } });
    expect(s.status?.mode).toBe('live');
    expect(s.catalog.skills).toEqual(['ecc:plan']);
    expect(s.prompts).toHaveLength(1);
    s.apply({ kind: 'permission_resolved', requestId: 'r1', allowed: true });
    expect(s.prompts).toHaveLength(0);
  });

  it('reset forgets the old office', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.apply({ kind: 'reset' });
    expect(Object.keys(s.world.agents)).toEqual([]);
    expect(s.events).toEqual([]);
  });

  it('notifies subscribers on every change and stops after unsubscribe', () => {
    const s = new OfficeStore();
    const fn = vi.fn();
    const off = s.subscribe(fn);
    s.apply(agent(started('a1')));
    expect(fn).toHaveBeenCalledTimes(1);
    off();
    s.apply(agent(started('a2')));
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it('applyOutfit finishes a wardrobe visit', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.apply(agent({ type: 'agent_done', ts: 2, agentId: 'a1' }));
    s.apply(agent({ type: 'role_changed', ts: 3, agentId: 'a1', role: 'qa' }));
    expect(s.world.agents['a1']?.status).toBe('changing_outfit');
    s.applyOutfit('a1', 4);
    expect(s.world.agents['a1']).toMatchObject({ status: 'idle', role: 'qa' });
  });

  it('selects an agent, toggles it off when picked again, and refuses unknown agents', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    const v = s.version;
    s.select('a1');
    expect(s.selectedId).toBe('a1');
    expect(s.version).toBeGreaterThan(v);
    s.select('a1');
    expect(s.selectedId).toBeNull();
    s.select('ghost');
    expect(s.selectedId).toBeNull();
  });

  it('forgets the selection on reset', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.select('a1');
    s.apply({ kind: 'reset' });
    expect(s.selectedId).toBeNull();
  });

  it('adds up every token, input and output, over all agents', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.apply(agent({ type: 'usage', ts: 2, agentId: 'a1', inputTokens: 1000, outputTokens: 250, costUsd: 0.1 }));
    s.apply(agent(started('a2')));
    s.apply(agent({ type: 'usage', ts: 3, agentId: 'a2', inputTokens: 4000, outputTokens: 750, costUsd: 0.2 }));
    expect(s.totalTokens()).toBe(6000);
  });

  it('gives each new agent its own automatic name, in the order they appear', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.apply(agent(started('a2')));
    expect(s.nameOf('a1')).toBe('Minh');
    expect(s.nameOf('a2')).toBe('Khoa');
    expect(s.nameOf('ghost')).toBe('');
  });

  it('lets the user name an agent, trims and limits the name, and an empty name goes back to the automatic one', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.setName('a1', '   Bé   Na  ');
    expect(s.nameOf('a1')).toBe('Bé Na');
    s.setName('a1', 'x'.repeat(60));
    expect(s.nameOf('a1')).toHaveLength(20);
    s.setName('a1', '   ');
    expect(s.nameOf('a1')).toBe('Minh');
  });

  it('keeps a custom name through a reset and gives automatic names again from the start', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    s.setName('a1', 'Sếp');
    s.apply({ kind: 'reset' });
    s.apply(agent(started('a1')));
    expect(s.nameOf('a1')).toBe('Sếp');
    s.apply(agent(started('a9')));
    expect(s.nameOf('a9')).toBe('Khoa');
  });

  it('applyOutfit ignores agents that are not changing outfit', () => {
    const s = new OfficeStore();
    s.apply(agent(started('a1')));
    const before = s.world;
    s.applyOutfit('a1', 5);
    s.applyOutfit('ghost', 5);
    expect(s.world).toBe(before);
  });

  it('gives work to an idle agent made in the wardrobe instead of creating a new one', () => {
    const s = new OfficeStore();
    s.apply(agent({ type: 'agent_registered', ts: 1, agentId: 'custom-1', role: 'coder' }));
    s.apply(agent({ type: 'agent_started', ts: 2, agentId: 'agent-coder', role: 'coder', task: 'Fix it' }));
    expect(Object.keys(s.world.agents)).toEqual(['custom-1']);
    expect(s.world.agents['custom-1']).toMatchObject({ status: 'thinking', task: 'Fix it' });
    s.apply(agent({ type: 'tool_call', ts: 3, agentId: 'agent-coder', tool: 'Edit' }));
    expect(s.world.agents['custom-1']?.status).toBe('tool_call');
    s.apply(agent({ type: 'agent_done', ts: 4, agentId: 'agent-coder' }));
    expect(s.world.agents['custom-1']?.status).toBe('done');
  });

  it('creates a new agent when no idle wardrobe agent has that role, or all of them are busy', () => {
    const s = new OfficeStore();
    s.apply(agent({ type: 'agent_registered', ts: 1, agentId: 'custom-1', role: 'qa' }));
    s.apply(agent(started('agent-coder', 2)));
    expect(Object.keys(s.world.agents).sort()).toEqual(['agent-coder', 'custom-1']);

    s.apply(agent({ type: 'agent_registered', ts: 3, agentId: 'custom-2', role: 'designer' }));
    s.apply(agent({ type: 'agent_started', ts: 4, agentId: 'sub-a', role: 'designer', task: 'x' }));
    s.apply(agent({ type: 'agent_started', ts: 5, agentId: 'sub-b', role: 'designer', task: 'y' }));
    expect(s.world.agents['custom-2']?.task).toBe('x');
    expect(s.world.agents['sub-b']?.task).toBe('y');
  });

  it('re-addresses handoffs and permission prompts to the wardrobe agent', () => {
    const s = new OfficeStore();
    s.apply(agent({ type: 'agent_registered', ts: 1, agentId: 'custom-1', role: 'coder' }));
    s.apply(agent({ type: 'agent_started', ts: 2, agentId: 'agent-orchestrator', role: 'orchestrator', task: 'plan' }));
    s.apply(agent({ type: 'agent_started', ts: 3, agentId: 'sub-1', role: 'coder', task: 't', parentId: 'agent-orchestrator' }));
    s.apply(agent({ type: 'handoff', ts: 4, fromAgentId: 'agent-orchestrator', toAgentId: 'sub-1', note: 'go' }));
    expect(s.world.handoffs.map((h) => h.to)).toEqual(['custom-1']);
    s.apply({ kind: 'permission_prompt', prompt: { requestId: 'r1', agentId: 'sub-1', tool: 'Write', summary: 'x' } });
    expect(s.prompts[0]?.agentId).toBe('custom-1');
  });

  it('removeAgent takes an idle agent out of the office, its handoffs and its name, but never a busy one', () => {
    const s = new OfficeStore();
    s.apply(agent({ type: 'agent_registered', ts: 1, agentId: 'custom-1', role: 'coder' }));
    s.apply(agent({ type: 'agent_registered', ts: 2, agentId: 'custom-2', role: 'qa' }));
    s.setName('custom-1', 'Tèo');
    s.select('custom-1');
    s.removeAgent('custom-1');
    expect(Object.keys(s.world.agents)).toEqual(['custom-2']);
    expect(s.selectedId).toBeNull();
    expect(s.nameOf('custom-1')).not.toBe('Tèo');

    s.apply(agent({ type: 'agent_started', ts: 3, agentId: 'a-qa', role: 'qa', task: 'x' }));
    expect(s.world.agents['custom-2']?.status).toBe('thinking');
    s.removeAgent('custom-2');
    expect(s.world.agents['custom-2']).toBeDefined();
    s.removeAgent('ghost');
  });
});
