import type { AgentEvent } from '../../shared/events';

export type Tone = 'info' | 'tool' | 'warn' | 'error' | 'ok';

export interface TickerLine {
  label: string;
  text: string;
  tone: Tone;
}

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

/** One short line for the event strip at the bottom of the screen. */
export function tickerLine(e: AgentEvent, labelOf: (agentId: string) => string): TickerLine {
  if (e.type === 'handoff') {
    return { label: labelOf(e.fromAgentId), text: clip(`handoff → ${labelOf(e.toAgentId)}`, 60), tone: 'info' };
  }
  const label = labelOf(e.agentId);
  const line = (text: string, tone: Tone): TickerLine => ({ label, text: clip(text, 60), tone });
  switch (e.type) {
    case 'agent_started':
      return line(`start · ${e.task}`, 'info');
    case 'agent_registered':
      return line(`joined · ${e.role}`, 'info');
    case 'skill_invoked':
      return line(`skill · ${e.skill.replace(/^ecc:/, '')}`, 'info');
    case 'tool_call':
      return line(e.summary ? `${e.tool} · ${e.summary}` : e.tool, 'tool');
    case 'thinking':
      return line('thinking…', 'info');
    case 'waiting':
      return line(e.reason === 'permission' ? 'waiting for approval' : 'waiting', 'warn');
    case 'permission_request':
      return line(`approval needed · ${e.tool}`, 'warn');
    case 'role_changed':
      return line(`new outfit · ${e.role}`, 'info');
    case 'usage':
      return line(`usage · $${e.costUsd.toFixed(2)}`, 'info');
    case 'agent_done':
      return line('done', 'ok');
    case 'agent_error':
      return line(`error · ${e.message}`, 'error');
  }
}

export interface Risk {
  level: 'read' | 'write' | 'run' | 'other';
  label: string;
  color: string;
}

const READ = new Set(['Read', 'Glob', 'Grep', 'LS', 'NotebookRead']);
const WRITE = new Set(['Write', 'Edit', 'MultiEdit', 'NotebookEdit']);
const RUN = new Set(['Bash', 'PowerShell']);

/** How alarming is this tool? Drives the colour of the approval dialog. */
export function riskOf(tool: string): Risk {
  if (READ.has(tool)) return { level: 'read', label: 'ĐỌC', color: '#4ade80' };
  if (WRITE.has(tool)) return { level: 'write', label: 'GHI FILE', color: '#fb923c' };
  if (RUN.has(tool)) return { level: 'run', label: 'CHẠY LỆNH', color: '#f87171' };
  return { level: 'other', label: 'KHÁC', color: '#e879f9' };
}

const GLYPHS = '█▓▒░<>/\\|{}[]#$%&*+=-_01';

/** Scrambled text that settles into `final` as progress goes from 0 to 1 ("decoding" effect). */
export function decodeText(final: string, progress: number, seed = 1): string {
  const p = Math.max(0, Math.min(1, progress));
  if (p >= 1) return final;
  const shown = Math.floor(p * final.length);
  const step = Math.floor(p * 24);
  let out = '';
  for (let i = 0; i < final.length; i++) {
    const ch = final[i] as string;
    if (i < shown || ch === ' ') {
      out += ch;
    } else {
      const h = Math.abs(Math.imul(i * 31 + seed * 17 + step * 13, 2654435761)) >>> 0;
      out += GLYPHS[h % GLYPHS.length];
    }
  }
  return out;
}

/** 300000 -> "5:00". */
export function formatCountdown(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}
