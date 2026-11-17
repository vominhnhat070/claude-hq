import { useEffect, useRef, useState } from 'react';
import type { PermissionPrompt } from '../../server/hub';
import { decodeText, formatCountdown, riskOf } from './format';

const DEFAULT_TIMEOUT = 5 * 60_000;

/** Types out `text` as scrambled characters that settle, unless the user prefers less motion. */
function useDecode(text: string, ms = 650): string {
  const [shown, setShown] = useState(text);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setShown(text);
      return;
    }
    const start = performance.now();
    let raf = 0;
    const tick = () => {
      const p = (performance.now() - start) / ms;
      setShown(decodeText(text, p, 3));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [text, ms]);
  return shown;
}

interface Props {
  prompt: PermissionPrompt;
  agentLabel: string;
  queued: number;
  onDecide: (allow: boolean) => void;
}

/** The approval dialog, styled as an "access request". Colour shows how risky the action is. */
export function Clearance({ prompt, agentLabel, queued, onDecide }: Props) {
  const risk = riskOf(prompt.tool);
  const total = prompt.timeoutMs ?? DEFAULT_TIMEOUT;
  const startedAt = useRef(Date.now());
  const [now, setNow] = useState(Date.now());
  const title = useDecode('ACCESS REQUEST');

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onDecide(false);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onDecide]);

  const left = Math.max(0, total - (now - startedAt.current));

  return (
    <div className="hud scrim" role="dialog" aria-modal="true" aria-labelledby="ask-title">
      <div className="panel clearance" style={{ ['--risk' as string]: risk.color }}>
        <div className="eyebrow">{agentLabel.toUpperCase()}</div>
        <h3 id="ask-title" aria-label="Yêu cầu cấp quyền">{title}</h3>
        <p className="muted" style={{ margin: '2px 0 10px' }}>
          <span className="badge">{risk.label}</span>{' '}
          {agentLabel} muốn dùng <b>{prompt.tool}</b>
          {queued > 0 ? ` · còn ${queued} yêu cầu nữa` : ''}
        </p>
        <pre>{prompt.detail || prompt.summary || '(không có mô tả)'}</pre>
        <div className="timer" aria-hidden="true"><span style={{ width: `${(left / total) * 100}%` }} /></div>
        <div className="row">
          <span className="mono muted">tự từ chối sau {formatCountdown(left)}</span>
          <div className="btns">
            <button type="button" className="danger" autoFocus onClick={() => onDecide(false)}>Từ chối</button>
            <button type="button" className="allow" onClick={() => onDecide(true)}>Cho phép</button>
          </div>
        </div>
      </div>
    </div>
  );
}
