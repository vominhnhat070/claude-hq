import { describe, it, expect } from 'vitest';
import { Hub, type ServerMessage } from '../server/hub';
import type { AgentEvent } from '../shared/events';

const ev = (n: number): ServerMessage => ({ kind: 'agent', event: { type: 'thinking', ts: n, agentId: 'a1' } as AgentEvent });
const status = (running: boolean): ServerMessage => ({
  kind: 'status',
  status: { mode: 'demo', running, sessionId: null, cwd: 'C:\\p' },
});
const prompt = (id: string): ServerMessage => ({
  kind: 'permission_prompt',
  prompt: { requestId: id, agentId: 'a1', tool: 'Write', summary: 'x' },
});

describe('Hub', () => {
  it('sends the backlog first, then live messages', () => {
    const hub = new Hub();
    hub.publish(ev(1));
    const got: ServerMessage[] = [];
    hub.subscribe((m) => got.push(m));
    hub.publish(ev(2));
    expect(got.map((m) => (m.kind === 'agent' ? m.event.ts : -1))).toEqual([1, 2]);
  });

  it('stops delivering after unsubscribe', () => {
    const hub = new Hub();
    const got: ServerMessage[] = [];
    const off = hub.subscribe((m) => got.push(m));
    off();
    hub.publish(ev(1));
    expect(got).toEqual([]);
  });

  it('keeps only the latest status and the newest events up to the cap', () => {
    const hub = new Hub(2);
    hub.publish(status(false));
    hub.publish(status(true));
    [1, 2, 3].forEach((n) => hub.publish(ev(n)));
    const snap = hub.snapshot();
    expect(snap.filter((m) => m.kind === 'status')).toEqual([status(true)]);
    expect(snap.filter((m) => m.kind === 'agent').map((m) => (m as { event: AgentEvent }).event.ts)).toEqual([2, 3]);
  });

  it('keeps unanswered permission prompts in the snapshot until they are resolved', () => {
    const hub = new Hub();
    hub.publish(prompt('r1'));
    hub.publish(prompt('r2'));
    hub.publish({ kind: 'permission_resolved', requestId: 'r1', allowed: true });
    const ids = hub.snapshot().filter((m) => m.kind === 'permission_prompt').map((m) => (m as { prompt: { requestId: string } }).prompt.requestId);
    expect(ids).toEqual(['r2']);
  });

  it('clear() forgets the event log for a new session', () => {
    const hub = new Hub();
    hub.publish(ev(1));
    hub.clearEvents();
    expect(hub.snapshot().filter((m) => m.kind === 'agent')).toEqual([]);
  });

  it('keeps going if one subscriber throws', () => {
    const hub = new Hub();
    const got: ServerMessage[] = [];
    hub.subscribe(() => {
      throw new Error('broken client');
    });
    hub.subscribe((m) => got.push(m));
    hub.publish(ev(1));
    expect(got.length).toBe(1);
  });
});
