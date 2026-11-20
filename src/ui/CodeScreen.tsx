import { useEffect, useRef, useState } from 'react';
import type { CodeEntry } from '../../shared/codeFeed';

interface Props {
  entries: CodeEntry[];
  /** Name shown for an agent id (already upper-cased by the caller). */
  labelOf: (agentId: string) => string;
  running: boolean;
}

const KIND_LABEL: Record<CodeEntry['kind'], string> = {
  write: 'TẠO FILE',
  edit: 'SỬA FILE',
  command: 'CHẠY LỆNH',
  read: 'ĐỌC',
  delegate: 'GIAO VIỆC',
  warn: 'CẢNH BÁO',
  info: 'ĐỘI HÌNH',
};

const baseName = (p: string) => p.split(/[\\/]/).filter(Boolean).pop() ?? p;

/** The "live code screen": every file an agent writes or edits, and every command it runs, as it happens. */
export function CodeScreen({ entries, labelOf, running }: Props) {
  const [quiet, setQuiet] = useState(false);
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLDivElement>(null);
  const shown = quiet ? entries.filter((e) => e.kind !== 'read') : entries;

  // Keep the newest line in view while the agents work, unless the user scrolled up to read.
  useEffect(() => {
    const el = box.current;
    if (follow && el) el.scrollTop = el.scrollHeight;
  }, [shown.length, follow]);

  return (
    <div className="codescreen">
      <div className="bar">
        <span className={running ? 'dot live' : 'dot'} aria-hidden="true" />
        <b>{running ? 'Đang viết code…' : 'Màn hình code'}</b>
        <span className="muted">{entries.length} bước</span>
        <label className="toggle" title="Ẩn các bước chỉ đọc file hoặc tìm kiếm">
          <input type="checkbox" name="quietCode" checked={quiet} onChange={(e) => setQuiet(e.target.checked)} /> Chỉ ghi/lệnh
        </label>
        <label className="toggle" title="Tự cuộn tới bước mới nhất">
          <input type="checkbox" name="followCode" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> Tự cuộn
        </label>
      </div>
      <div
        className="feed"
        ref={box}
        role="log"
        aria-label="Code các agent đang viết"
        onScroll={(e) => {
          const el = e.currentTarget;
          if (el.scrollHeight - el.scrollTop - el.clientHeight > 80 && follow) setFollow(false);
        }}
      >
        {shown.length === 0 && <p className="muted">Chưa có gì. Khi agent ghi file hoặc chạy lệnh, bạn sẽ thấy tên file, đoạn code và lệnh ở đây.</p>}
        {shown.map((e) => (
          <section key={e.id} className={`step ${e.kind}`}>
            <header>
              <span className="who">{labelOf(e.agentId)}</span>
              <span className="what">{KIND_LABEL[e.kind]}</span>
              {e.file && <code className="file" title={e.file}>{baseName(e.file)}</code>}
            </header>
            {e.file && <div className="path" title={e.file}>{e.file}</div>}
            {e.kind === 'command' && <pre className="cmd"><span className="prompt">$ </span>{e.text}</pre>}
            {e.kind === 'edit' && e.before && <pre className="del">{e.before.split('\n').map((l) => `- ${l}`).join('\n')}</pre>}
            {(e.kind === 'write' || e.kind === 'edit') && e.text && <pre className={e.kind === 'edit' ? 'add' : 'code'}>{e.kind === 'edit' ? e.text.split('\n').map((l) => `+ ${l}`).join('\n') : e.text}</pre>}
            {(e.kind === 'delegate' || e.kind === 'warn' || e.kind === 'info' || (e.kind === 'read' && e.text)) && <div className="note">{e.text}</div>}
          </section>
        ))}
      </div>
    </div>
  );
}
