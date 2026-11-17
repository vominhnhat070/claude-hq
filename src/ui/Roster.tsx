import type { AgentState } from '../../shared/agentMachine';
import { ROLE_INFO } from '../../shared/roles';
import { zoneColor } from '../scene/layout';
import { formatTokens } from './insights';

export const STATUS_COLOR: Record<AgentState['status'], string> = {
  idle: '#94a3b8',
  thinking: '#a78bfa',
  tool_call: '#fb923c',
  waiting: '#facc15',
  error: '#f87171',
  done: '#4ade80',
  changing_outfit: '#f472b6',
};

export function stateText(a: AgentState): string {
  switch (a.status) {
    case 'tool_call':
      return `⌨ ${a.currentTool ?? 'tool'}`;
    case 'thinking':
      return a.currentSkill ? `✦ ${a.currentSkill.replace(/^ecc:/, '')}` : 'đang nghĩ…';
    case 'waiting':
      return a.waitReason === 'permission' ? 'chờ bạn duyệt' : a.waitReason === 'handoff' ? 'chờ bàn giao' : 'đang chờ';
    case 'error':
      return a.lastError ?? 'lỗi';
    case 'done':
      return 'hoàn thành';
    case 'changing_outfit':
      return 'đang thay đồ';
    default:
      return 'rảnh';
  }
}

/** Short status word for the card badge. */
function badge(a: AgentState): string {
  switch (a.status) {
    case 'thinking': return 'ĐANG NGHĨ';
    case 'tool_call': return 'ĐANG LÀM';
    case 'waiting': return 'ĐANG CHỜ';
    case 'error': return 'LỖI';
    case 'done': return 'XONG';
    case 'changing_outfit': return 'THAY ĐỒ';
    default: return 'RẢNH';
  }
}

/** 0-100: finished = full, idle = empty, busy = fills with the work done so far in this session. */
function progress(a: AgentState): number {
  if (a.status === 'done') return 100;
  if (a.status === 'idle' || a.status === 'changing_outfit') return 0;
  const steps = Object.values(a.toolCounts).reduce((s, n) => s + n, 0);
  return Math.min(92, 12 + steps * 9);
}

const hex = (n: number) => `#${n.toString(16).padStart(6, '0')}`;

interface RosterProps {
  agents: AgentState[];
  selectedId: string | null;
  nameOf: (agentId: string) => string;
  onSelect: (agentId: string) => void;
}

/** One card per agent along the bottom: name, role, what it is doing, tokens used and a progress bar. Each card opens the agent's details. */
export function Roster({ agents, selectedId, nameOf, onSelect }: RosterProps) {
  return (
    <section className="roster" aria-label="Tình trạng các agent">
      <div className="cards">
        {agents.length === 0 && <p className="muted empty">Chưa có agent nào. Bấm Gửi để các agent bắt đầu làm việc.</p>}
        {agents.map((a) => {
          const info = ROLE_INFO[a.role];
          const working = a.status === 'thinking' || a.status === 'tool_call' || a.status === 'waiting';
          const pct = progress(a);
          const cls = ['card', working ? 'active' : '', a.status === 'error' ? 'error' : '', selectedId === a.id ? 'selected' : ''].filter(Boolean).join(' ');
          const name = nameOf(a.id) || info.label;
          return (
            <button
              key={a.id}
              type="button"
              className={cls}
              aria-pressed={selectedId === a.id}
              aria-label={`${name}, ${info.label}: ${stateText(a)}. Bấm để xem chi tiết`}
              style={{ ['--c' as string]: hex(zoneColor(info.zone)), ['--s' as string]: STATUS_COLOR[a.status] }}
              onClick={() => onSelect(a.id)}
            >
              <span className="avatar" aria-hidden="true">
                <i />
              </span>
              <span className="who">
                <b className="name">{name}</b>
                <span className="role">{info.label} · {formatTokens(a.inputTokens + a.outputTokens)} token</span>
              </span>
              <span className="badge-s">{badge(a)}</span>
              <span className="doing">{stateText(a)}</span>
              <span className="meter" aria-hidden="true"><span style={{ width: `${pct}%` }} /></span>
              <span className="pct">{pct}%</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
