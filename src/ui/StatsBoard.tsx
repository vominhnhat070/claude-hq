import type { AgentState } from '../../shared/agentMachine';
import { ROLE_INFO } from '../../shared/roles';
import { formatTokens, leaderboards, overview, type Leader } from './insights';

interface Props {
  agents: AgentState[];
  nameOf: (agentId: string) => string;
  onSelect: (agentId: string) => void;
}

function Board({ title, hint, leader, format, nameOf, onSelect }: { title: string; hint: string; leader: Leader | null; format: (v: number) => string; nameOf: (id: string) => string; onSelect: (id: string) => void }) {
  return (
    <section className="board">
      <h4>{title}</h4>
      {leader ? (
        <button type="button" className="ghost winner" onClick={() => onSelect(leader.id)} aria-label={`${nameOf(leader.id) || ROLE_INFO[leader.role].label}, ${format(leader.value)}. Bấm để xem chi tiết`}>
          <span className="name">{nameOf(leader.id) || ROLE_INFO[leader.role].label}</span>
          <span className="value">{format(leader.value)}</span>
        </button>
      ) : (
        <p className="muted">Chưa có ai.</p>
      )}
      <p className="hint">{hint}</p>
    </section>
  );
}

/** Totals for the whole office plus three "who is the most…" boards. */
export function StatsBoard({ agents, nameOf, onSelect }: Props) {
  const o = overview(agents);
  const lb = leaderboards(agents);
  const maxTool = o.tools[0]?.count ?? 1;

  return (
    <div className="stats">
      <div className="numbers">
        <div><b>{o.agents}</b><span>agent</span></div>
        <div><b>{o.tasks}</b><span>việc xong</span></div>
        <div><b>{o.toolCalls}</b><span>lần dùng tool</span></div>
        <div><b>{formatTokens(o.tokens)}</b><span>token</span></div>
        <div><b>${o.costUsd.toFixed(2)}</b><span>chi phí</span></div>
        <div className={o.errors > 0 ? 'bad' : ''}><b>{o.errors}</b><span>lỗi</span></div>
      </div>

      <div className="boards">
        <Board title="Chăm chỉ nhất" hint="Việc xong + số lần dùng tool" leader={lb.busiest} format={(v) => `${v}`} nameOf={nameOf} onSelect={onSelect} />
        <Board title="Tốn token nhất" hint="Tính theo chi phí (USD)" leader={lb.costliest} format={(v) => `$${v.toFixed(2)}`} nameOf={nameOf} onSelect={onSelect} />
        <Board title="Nhiều lỗi nhất" hint="Số lần báo lỗi" leader={lb.mostErrors} format={(v) => `${v} lỗi`} nameOf={nameOf} onSelect={onSelect} />
      </div>

      <h4>Tool dùng nhiều nhất</h4>
      {o.tools.length === 0 ? (
        <p className="muted">Chưa dùng tool nào.</p>
      ) : (
        <ul className="bars">
          {o.tools.map((t) => (
            <li key={t.tool}>
              <span className="label">{t.tool}</span>
              <span className="track"><span style={{ width: `${Math.max(6, (t.count / maxTool) * 100)}%` }} /></span>
              <span className="n">{t.count}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
