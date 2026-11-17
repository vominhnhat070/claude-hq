import type { AgentEvent } from '../../shared/events';
import { tickerLine } from './format';

/** The live event strip above the command bar: the last few things that happened. */
export function Ticker({ events, labelOf }: { events: AgentEvent[]; labelOf: (agentId: string) => string }) {
  const recent = events.filter((e) => e.type !== 'thinking' && e.type !== 'usage').slice(-6);
  return (
    <div className="hud ticker panel" role="log" aria-live="off" aria-label="Sự kiện gần đây">
      <span className="tag">LIVE FEED</span>
      {recent.length === 0 && <span className="muted">chưa có sự kiện nào…</span>}
      {recent.map((e, i) => {
        const l = tickerLine(e, labelOf);
        return (
          <span key={`${e.ts}-${i}-${recent.length}`} className={`tick ${l.tone}`}>
            <b>{l.label}</b>
            <span>{l.text}</span>
          </span>
        );
      })}
    </div>
  );
}
