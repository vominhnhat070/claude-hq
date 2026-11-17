import { describe, it, expect } from 'vitest';
import { parseEvent } from '../shared/events';

describe('parseEvent', () => {
  it('accepts a valid agent_started event', () => {
    const r = parseEvent({ type: 'agent_started', ts: 1000, agentId: 'a1', role: 'coder', task: 'Build login' });
    expect(r.ok).toBe(true);
  });

  it('accepts the Skill shape seen in the real Claude Code stream', () => {
    const r = parseEvent({ type: 'skill_invoked', ts: 1000, agentId: 'a1', skill: 'ecc:aside', args: 'what is 1+1' });
    expect(r.ok).toBe(true);
  });

  it('accepts every event kind the bridge will emit', () => {
    const base = { ts: 1, agentId: 'a1' };
    const samples = [
      { type: 'thinking', ...base },
      { type: 'tool_call', ...base, tool: 'Write', summary: 'hello.txt' },
      { type: 'waiting', ...base, reason: 'queue' },
      { type: 'permission_request', ...base, requestId: 'r1', tool: 'Bash', summary: 'npm install' },
      { type: 'handoff', ts: 1, fromAgentId: 'a1', toAgentId: 'a2', note: 'review this' },
      { type: 'role_changed', ...base, role: 'qa' },
      { type: 'usage', ...base, inputTokens: 10, outputTokens: 5, costUsd: 0.01 },
      { type: 'agent_done', ...base, result: 'ok' },
      { type: 'agent_error', ...base, message: 'boom' },
      { type: 'agent_registered', ...base, role: 'designer' },
    ];
    for (const s of samples) expect(parseEvent(s).ok, s.type).toBe(true);
  });

  it('rejects an unknown event type', () => {
    expect(parseEvent({ type: 'dance', ts: 1, agentId: 'a1' }).ok).toBe(false);
  });

  it('rejects a missing required field', () => {
    expect(parseEvent({ type: 'agent_started', ts: 1, agentId: 'a1', role: 'coder' }).ok).toBe(false);
  });

  it('rejects an unknown role', () => {
    expect(parseEvent({ type: 'agent_started', ts: 1, agentId: 'a1', role: 'wizard', task: 't' }).ok).toBe(false);
  });

  it('rejects a negative or fractional timestamp', () => {
    expect(parseEvent({ type: 'thinking', ts: -1, agentId: 'a1' }).ok).toBe(false);
    expect(parseEvent({ type: 'thinking', ts: 1.5, agentId: 'a1' }).ok).toBe(false);
  });

  it('rejects an empty agentId and non-object input', () => {
    expect(parseEvent({ type: 'thinking', ts: 1, agentId: '' }).ok).toBe(false);
    expect(parseEvent('hello').ok).toBe(false);
    expect(parseEvent(null).ok).toBe(false);
  });

  it('returns a readable error message on failure', () => {
    const r = parseEvent({ type: 'thinking', ts: 'x', agentId: 'a1' });
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.error.length).toBeGreaterThan(0);
  });
});
