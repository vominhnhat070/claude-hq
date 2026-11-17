import { describe, it, expect } from 'vitest';
import { createAgent, type AgentState } from '../shared/agentMachine';
import type { AgentEvent } from '../shared/events';
import { agentLog, formatTokens, leaderboards, overview, topTools } from '../src/ui/insights';

const agent = (id: string, role: AgentState['role'], patch: Partial<AgentState> = {}): AgentState => ({ ...createAgent(id, role), ...patch });

describe('topTools', () => {
  it('sorts tools by use, then by name, and respects the limit', () => {
    const rows = topTools({ Read: 2, Bash: 5, Edit: 2, Grep: 1 }, 3);
    expect(rows.map((r) => r.tool)).toEqual(['Bash', 'Edit', 'Read']);
    expect(rows[0]).toEqual({ tool: 'Bash', count: 5 });
  });

  it('is empty when nothing was used', () => {
    expect(topTools({})).toEqual([]);
  });
});

describe('leaderboards', () => {
  const agents = [
    agent('a', 'coder', { tasksCompleted: 2, toolCounts: { Edit: 4, Bash: 1 }, inputTokens: 1000, outputTokens: 500, costUsd: 0.1, errorCount: 2 }),
    agent('b', 'qa', { tasksCompleted: 1, toolCounts: { Grep: 1 }, inputTokens: 9000, outputTokens: 1000, costUsd: 0.5, errorCount: 0 }),
    agent('c', 'writer', { tasksCompleted: 0, toolCounts: {}, errorCount: 1 }),
  ];

  it('picks the hardest worker (tasks done + tool calls), the biggest spender and the most errors', () => {
    const lb = leaderboards(agents);
    expect(lb.busiest?.id).toBe('a');
    expect(lb.busiest?.value).toBe(7);
    expect(lb.costliest?.id).toBe('b');
    expect(lb.costliest?.value).toBeCloseTo(0.5);
    expect(lb.mostErrors?.id).toBe('a');
    expect(lb.mostErrors?.value).toBe(2);
  });

  it('returns nothing for a category where every agent has zero', () => {
    const lb = leaderboards([agent('a', 'coder'), agent('b', 'qa')]);
    expect(lb.busiest).toBeNull();
    expect(lb.costliest).toBeNull();
    expect(lb.mostErrors).toBeNull();
  });

  it('breaks ties by id so the result is stable', () => {
    const lb = leaderboards([agent('z', 'coder', { errorCount: 1 }), agent('m', 'qa', { errorCount: 1 })]);
    expect(lb.mostErrors?.id).toBe('m');
  });

  it('handles an empty office', () => {
    expect(leaderboards([]).busiest).toBeNull();
  });
});

describe('overview', () => {
  it('adds everything up', () => {
    const o = overview([
      agent('a', 'coder', { tasksCompleted: 2, toolCounts: { Edit: 4 }, inputTokens: 10, outputTokens: 5, costUsd: 0.25, errorCount: 1 }),
      agent('b', 'qa', { tasksCompleted: 1, toolCounts: { Edit: 1, Grep: 2 }, inputTokens: 1, outputTokens: 1, costUsd: 0.5 }),
    ]);
    expect(o).toMatchObject({ agents: 2, tasks: 3, toolCalls: 7, tokens: 17, errors: 1 });
    expect(o.costUsd).toBeCloseTo(0.75);
    expect(o.tools[0]).toEqual({ tool: 'Edit', count: 5 });
  });
});

describe('agentLog', () => {
  const labelOf = (id: string) => id.toUpperCase();
  const events: AgentEvent[] = [
    { type: 'agent_started', ts: 1, agentId: 'a', role: 'coder', task: 'Build' },
    { type: 'thinking', ts: 2, agentId: 'a' },
    { type: 'tool_call', ts: 3, agentId: 'b', tool: 'Grep' },
    { type: 'tool_call', ts: 4, agentId: 'a', tool: 'Edit', summary: 'index.html' },
    { type: 'usage', ts: 5, agentId: 'a', inputTokens: 1, outputTokens: 1, costUsd: 0.1 },
    { type: 'handoff', ts: 6, fromAgentId: 'b', toAgentId: 'a' },
    { type: 'agent_done', ts: 7, agentId: 'a' },
  ];

  it('keeps only this agent’s events (including handoffs it is part of), newest first, without noise', () => {
    const log = agentLog(events, 'a', labelOf);
    expect(log.map((l) => l.ts)).toEqual([7, 6, 4, 1]);
    expect(log[2]?.text).toContain('Edit');
    expect(log[0]?.tone).toBe('ok');
  });

  it('limits the number of lines', () => {
    expect(agentLog(events, 'a', labelOf, 2)).toHaveLength(2);
  });

  it('is empty for an agent with no events', () => {
    expect(agentLog(events, 'zzz', labelOf)).toEqual([]);
  });
});

describe('formatTokens', () => {
  it('shortens big numbers', () => {
    expect(formatTokens(0)).toBe('0');
    expect(formatTokens(950)).toBe('950');
    expect(formatTokens(1200)).toBe('1.2k');
    expect(formatTokens(15_000)).toBe('15k');
    expect(formatTokens(2_500_000)).toBe('2.5M');
  });
});
