import type { AgentState } from '../../shared/agentMachine';
import type { AgentEvent } from '../../shared/events';
import { tickerLine, type TickerLine } from './format';

export interface ToolRow {
  tool: string;
  count: number;
}

/** Tools sorted by how often they were used (ties by name), at most `limit` rows. */
export function topTools(counts: Record<string, number>, limit = 6): ToolRow[] {
  return Object.entries(counts)
    .map(([tool, count]) => ({ tool, count }))
    .filter((r) => r.count > 0)
    .sort((a, b) => b.count - a.count || a.tool.localeCompare(b.tool))
    .slice(0, limit);
}

export interface Leader {
  id: string;
  role: AgentState['role'];
  value: number;
}

export interface Leaderboards {
  /** Tasks completed plus tool calls. */
  busiest: Leader | null;
  /** Highest cost in dollars. */
  costliest: Leader | null;
  mostErrors: Leader | null;
}

const toolCalls = (a: AgentState) => Object.values(a.toolCounts).reduce((s, n) => s + n, 0);

/** The best agent for `score`; null when nobody scores above zero. Ties go to the smaller id. */
function best(agents: AgentState[], score: (a: AgentState) => number): Leader | null {
  let top: Leader | null = null;
  for (const a of [...agents].sort((x, y) => x.id.localeCompare(y.id))) {
    const value = score(a);
    if (value > 0 && (top === null || value > top.value)) top = { id: a.id, role: a.role, value };
  }
  return top;
}

export function leaderboards(agents: AgentState[]): Leaderboards {
  return {
    busiest: best(agents, (a) => a.tasksCompleted + toolCalls(a)),
    costliest: best(agents, (a) => a.costUsd),
    mostErrors: best(agents, (a) => a.errorCount),
  };
}

export interface Overview {
  agents: number;
  tasks: number;
  toolCalls: number;
  tokens: number;
  costUsd: number;
  errors: number;
  tools: ToolRow[];
}

/** Totals across the whole office. */
export function overview(agents: AgentState[]): Overview {
  const merged: Record<string, number> = {};
  for (const a of agents) for (const [tool, n] of Object.entries(a.toolCounts)) merged[tool] = (merged[tool] ?? 0) + n;
  return {
    agents: agents.length,
    tasks: agents.reduce((s, a) => s + a.tasksCompleted, 0),
    toolCalls: agents.reduce((s, a) => s + toolCalls(a), 0),
    tokens: agents.reduce((s, a) => s + a.inputTokens + a.outputTokens, 0),
    costUsd: agents.reduce((s, a) => s + a.costUsd, 0),
    errors: agents.reduce((s, a) => s + a.errorCount, 0),
    tools: topTools(merged),
  };
}

export interface LogLine extends TickerLine {
  ts: number;
}

/** What happened to one agent, newest first. Thinking and usage ticks are left out as noise. */
export function agentLog(events: AgentEvent[], agentId: string, labelOf: (id: string) => string, limit = 40): LogLine[] {
  const lines: LogLine[] = [];
  for (let i = events.length - 1; i >= 0 && lines.length < limit; i--) {
    const e = events[i] as AgentEvent;
    if (e.type === 'thinking' || e.type === 'usage') continue;
    const mine = e.type === 'handoff' ? e.fromAgentId === agentId || e.toAgentId === agentId : e.agentId === agentId;
    if (mine) lines.push({ ...tickerLine(e, labelOf), ts: e.ts });
  }
  return lines;
}

/** 1200 -> "1.2k", 15000 -> "15k", 2500000 -> "2.5M". */
export function formatTokens(n: number): string {
  const short = (v: number, unit: string) => `${v >= 10 ? Math.round(v) : Math.round(v * 10) / 10}${unit}`;
  if (n >= 1_000_000) return short(n / 1_000_000, 'M');
  if (n >= 1000) return short(n / 1000, 'k');
  return String(Math.round(n));
}
