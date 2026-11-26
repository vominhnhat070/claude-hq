import { useEffect, useState, type KeyboardEvent } from 'react';
import { AlertTriangle, Check, CircleX } from 'lucide-react';
import type { CableRun, TiaStatus } from '../../api/types';
import { Badge, type BadgeTone } from '../../components/Badge';
import { vi } from '../../i18n/vi';
import { cx } from '../../lib/format';
import { metersInput, parseMeters, runTone, type RunTone } from '../../lib/cabling';

export type LengthField = 'horizontal_mm' | 'vertical_mm' | 'slack_mm';

interface CableTableProps {
  runs: CableRun[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onEdit: (runId: string, field: LengthField, mm: number) => void;
}

const TONE_BADGE: Record<RunTone, BadgeTone> = { ok: 'success', warn: 'confirm', error: 'camera' };

/** Hiển thị tổng và cảnh báo của một tuyến: huy hiệu có chữ, không chỉ dựa vào màu. */
export function RunToneBadge({ totalM }: { totalM: number }) {
  const tone = runTone(totalM);
  const icon =
    tone === 'error' ? <CircleX className="size-4" aria-hidden="true" /> : tone === 'warn' ? <AlertTriangle className="size-4" aria-hidden="true" /> : <Check className="size-4" aria-hidden="true" />;
  return (
    <Badge tone={TONE_BADGE[tone]} icon={icon}>
      {vi.step4.tone[tone]}
    </Badge>
  );
}

const TIA_LABEL: Record<TiaStatus, string> = {
  dat_chuan: vi.step4.tia.ok,
  canh_bao: vi.step4.tone.warn,
  vuot_90m: vi.step4.tone.error,
  khong_co_duong: vi.step4.table.noBin,
  loi_khac: vi.step4.tia.failed,
};

const fmtM = (m: number, digits = 2) =>
  m.toLocaleString('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** Bảng tuyến dây: bảng trên máy tính, danh sách thẻ trên điện thoại. Số đo ba thành phần sửa được bằng tay. */
export function CableTable({ runs, selectedId, onSelect, onEdit }: CableTableProps) {
  return (
    <div className="flex flex-col gap-3">
      <div className="hidden overflow-x-auto rounded-card bg-surface ring-1 ring-line md:block">
        <table className="w-full min-w-[60rem] border-collapse text-left text-sm">
          <caption className="sr-only">{vi.step4.table.caption}</caption>
          <thead className="bg-surface-muted text-ink-soft">
            <tr>
              <th scope="col" className="px-3 py-3 font-semibold">{vi.step4.table.stt}</th>
              <th scope="col" className="px-3 py-3 font-semibold">{vi.step4.table.code}</th>
              <th scope="col" className="px-3 py-3 font-semibold">{vi.step4.table.device}</th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">{vi.step4.table.horizontal}</th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">{vi.step4.table.vertical}</th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">{vi.step4.table.spare}</th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">{vi.step4.table.waste}</th>
              <th scope="col" className="px-3 py-3 text-right font-semibold">{vi.step4.table.total}</th>
              <th scope="col" className="px-3 py-3 font-semibold">{vi.step4.table.tia}</th>
              <th scope="col" className="px-3 py-3 font-semibold">{vi.step4.table.bin}</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run, i) => {
              const selected = run.id === selectedId;
              return (
                <tr
                  key={run.id}
                  data-run-row={run.id}
                  className={cx('border-t border-line align-middle', selected ? 'bg-accent-soft' : 'hover:bg-surface-muted')}
                >
                  <td className="px-3 py-2 tabular">{i + 1}</td>
                  <td className="px-3 py-2">
                    <button
                      type="button"
                      aria-pressed={selected}
                      aria-label={vi.step4.table.select(run.code)}
                      onClick={() => onSelect(run.id)}
                      className="min-h-11 rounded-control px-1 font-semibold text-accent-ink underline-offset-2 hover:underline"
                    >
                      {run.code}
                    </button>
                  </td>
                  <td className="px-3 py-2">{run.device_code}</td>
                  <td className="px-3 py-2 text-right">
                    <LengthInput label={`${vi.step4.table.horizontal} ${run.code}`} valueMm={run.horizontal_mm} manual={run.manual_fields.includes('horizontal_mm')} onCommit={(mm) => onEdit(run.id, 'horizontal_mm', mm)} />
                  </td>
                  <td className="px-3 py-2 text-right">
                    <LengthInput label={`${vi.step4.table.vertical} ${run.code}`} valueMm={run.vertical_mm} manual={run.manual_fields.includes('vertical_mm')} onCommit={(mm) => onEdit(run.id, 'vertical_mm', mm)} />
                  </td>
                  <td className="px-3 py-2 text-right">
                    <LengthInput label={`${vi.step4.table.spare} ${run.code}`} valueMm={run.slack_mm} manual={run.manual_fields.includes('slack_mm')} onCommit={(mm) => onEdit(run.id, 'slack_mm', mm)} />
                  </td>
                  <td className="px-3 py-2 text-right tabular">{fmtM(run.waste_pct, 0)}</td>
                  <td className="px-3 py-2 text-right tabular font-bold">{fmtM(run.total_m, 1)}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-col items-start gap-1">
                      <RunToneBadge totalM={run.total_m} />
                      <span className="text-xs text-ink-soft">{TIA_LABEL[run.tia_status]}</span>
                    </div>
                  </td>
                  <td className="px-3 py-2">{binText(run)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <ul className="flex flex-col gap-3 md:hidden" aria-label={vi.step4.table.caption}>
        {runs.map((run, i) => {
          const selected = run.id === selectedId;
          return (
            <li
              key={run.id}
              data-run-card={run.id}
              className={cx('flex flex-col gap-3 rounded-card bg-surface p-4 ring-1', selected ? 'ring-accent ring-2' : 'ring-line')}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  aria-pressed={selected}
                  onClick={() => onSelect(run.id)}
                  className="min-h-11 rounded-control text-left font-bold text-accent-ink"
                >
                  <span className="text-ink-soft">{i + 1}. </span>
                  {run.code}
                  <span className="block text-sm font-normal text-ink-soft">{run.device_code}</span>
                </button>
                <RunToneBadge totalM={run.total_m} />
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <div className="flex justify-between gap-2">
                  <dt className="text-ink-soft">{vi.step4.table.waste}</dt>
                  <dd className="tabular">{fmtM(run.waste_pct, 0)}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-ink-soft">{vi.step4.table.total}</dt>
                  <dd className="font-bold tabular">{fmtM(run.total_m, 1)} m</dd>
                </div>
                <div className="col-span-2 flex justify-between gap-2">
                  <dt className="text-ink-soft">{vi.step4.table.bin}</dt>
                  <dd>{binText(run)}</dd>
                </div>
              </dl>
              <div className="grid grid-cols-3 gap-2">
                <LengthField label={vi.step4.table.horizontal} run={run} field="horizontal_mm" valueMm={run.horizontal_mm} onCommit={(mm) => onEdit(run.id, 'horizontal_mm', mm)} />
                <LengthField label={vi.step4.table.vertical} run={run} field="vertical_mm" valueMm={run.vertical_mm} onCommit={(mm) => onEdit(run.id, 'vertical_mm', mm)} />
                <LengthField label={vi.step4.table.spare} run={run} field="slack_mm" valueMm={run.slack_mm} onCommit={(mm) => onEdit(run.id, 'slack_mm', mm)} />
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function binText(run: CableRun): string {
  if (!run.bin) return vi.step4.table.noBin;
  return vi.step4.table.binCut(run.bin.index, Number(run.bin.offset_m.toFixed(1)));
}

function LengthField({
  label,
  run,
  field,
  valueMm,
  onCommit,
}: {
  label: string;
  run: CableRun;
  field: LengthField;
  valueMm: number;
  onCommit: (mm: number) => void;
}) {
  return (
    <div className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
      <span>{label}</span>
      <LengthInput label={`${label} ${run.code}`} valueMm={valueMm} manual={run.manual_fields.includes(field)} onCommit={onCommit} block />
    </div>
  );
}

/**
 * Ô nhập mét. Giữ bản nháp khi gõ; chỉ ghi khi rời ô hoặc nhấn Enter. Giá trị sai (ngoài 0 đến 1000 m) hiện lỗi, không gửi.
 */
export function LengthInput({
  label,
  valueMm,
  manual,
  onCommit,
  block = false,
}: {
  label: string;
  valueMm: number;
  manual: boolean;
  onCommit: (mm: number) => void;
  block?: boolean;
}) {
  const [draft, setDraft] = useState(metersInput(valueMm));
  const [error, setError] = useState<string | null>(null);
  const errId = `${label.replace(/\s+/g, '-')}-err`;

  // Giá trị từ máy chủ đổi (sau khi tính lại): đồng bộ bản nháp.
  useEffect(() => {
    setDraft(metersInput(valueMm));
    setError(null);
  }, [valueMm]);

  const commit = () => {
    const mm = parseMeters(draft);
    if (mm === null) {
      setError(vi.step4.editInvalid);
      return;
    }
    setError(null);
    if (Math.round(mm) !== Math.round(valueMm)) onCommit(Math.round(mm));
    else setDraft(metersInput(valueMm));
  };

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      commit();
    }
  };

  return (
    <div className={cx('flex flex-col items-end gap-1', block && 'items-stretch')}>
      <div className="flex items-center justify-end gap-1">
        <input
          type="text"
          inputMode="decimal"
          aria-label={label}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errId : undefined}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commit}
          onKeyDown={onKey}
          className={cx(
            'min-h-11 w-24 rounded-control border bg-surface px-2 text-right text-base tabular',
            error ? 'border-danger' : 'border-line-strong',
            block && 'w-full',
          )}
        />
        {manual ? <span className="rounded-control bg-warn-soft px-1.5 py-0.5 text-xs font-semibold text-warn-ink">{vi.step4.manualBadge}</span> : null}
      </div>
      {error ? (
        <span id={errId} role="alert" className="text-xs font-semibold text-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}

