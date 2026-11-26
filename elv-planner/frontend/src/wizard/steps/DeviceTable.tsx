import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react';
import type { Device, DeviceType, PlanFloor } from '../../api/types';
import { Badge } from '../../components/Badge';
import { vi } from '../../i18n/vi';
import { cx } from '../../lib/format';
import { DEVICE_TYPES, filterSortDevices, type SortKey } from '../../lib/devices';

interface DeviceTableProps {
  devices: Device[];
  floors: PlanFloor[];
  selectedId: string | null;
  /** Lỗi cứng theo mã thiết bị. */
  issues: Map<string, string[]>;
  onSelect: (id: string) => void;
}

const SORTABLE: Array<[SortKey, string]> = [
  ['code', vi.step3.table.code],
  ['type', vi.step3.table.type],
  ['floor', vi.step3.table.floor],
  ['room', vi.step3.table.room],
];

const fmtMeters = (mm: number) => (mm / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 2, minimumFractionDigits: 2 });

/**
 * Bảng phương án: lọc theo loại và tầng, sắp xếp theo cột. Máy tính là bảng; điện thoại là danh sách thẻ.
 * Hàng có lỗi cứng được tô đỏ và ghi rõ lỗi. Hàng giả định có nhãn "giả định".
 */
export function DeviceTable({ devices, floors, selectedId, issues, onSelect }: DeviceTableProps) {
  const [typeFilter, setTypeFilter] = useState<DeviceType | null>(null);
  const [floorFilter, setFloorFilter] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; dir: 'asc' | 'desc' }>({ key: 'code', dir: 'asc' });

  const rows = useMemo(
    () => filterSortDevices(devices, { type: typeFilter, floorId: floorFilter }, sort, floors),
    [devices, typeFilter, floorFilter, sort, floors],
  );

  const floorName = (id: string) => floors.find((f) => f.id === id)?.name ?? id;

  const toggleSort = (key: SortKey) =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'asc' }));

  const ariaSort = (key: SortKey): 'ascending' | 'descending' | 'none' =>
    sort.key === key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none';

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-[10rem] flex-col gap-1 text-sm font-semibold">
          {vi.step3.table.filterType}
          <select
            value={typeFilter ?? ''}
            onChange={(e) => setTypeFilter((e.target.value || null) as DeviceType | null)}
            className="min-h-11 rounded-control border border-line-strong bg-surface px-3 text-base font-normal"
          >
            <option value="">{vi.step3.table.all}</option>
            {DEVICE_TYPES.map((t) => (
              <option key={t} value={t}>
                {vi.step3.types[t]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-w-[10rem] flex-col gap-1 text-sm font-semibold">
          {vi.step3.table.filterFloor}
          <select
            value={floorFilter ?? ''}
            onChange={(e) => setFloorFilter(e.target.value || null)}
            className="min-h-11 rounded-control border border-line-strong bg-surface px-3 text-base font-normal"
          >
            <option value="">{vi.step3.table.allFloors}</option>
            {floors.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </label>
        <p className="pb-2 text-sm text-ink-soft tabular" aria-live="polite">
          {vi.step3.table.count(rows.length, devices.length)}
        </p>
      </div>

      {rows.length === 0 ? (
        <p className="rounded-card border border-dashed border-line-strong bg-surface px-4 py-6 text-center text-ink-soft">
          {devices.length === 0 ? vi.step3.table.noDevices : vi.step3.table.noMatch}
        </p>
      ) : null}

      {/* Máy tính: bảng */}
      {rows.length > 0 ? (
        <div className="hidden overflow-x-auto rounded-card bg-surface ring-1 ring-line md:block">
          <table className="w-full min-w-[46rem] border-collapse text-left text-sm">
            <caption className="sr-only">{vi.step3.table.caption}</caption>
            <thead className="bg-surface-muted text-ink-soft">
              <tr>
                {SORTABLE.map(([key, label]) => (
                  <th key={key} scope="col" aria-sort={ariaSort(key)} className="px-3 py-2.5 font-semibold">
                    <button
                      type="button"
                      onClick={() => toggleSort(key)}
                      className="inline-flex min-h-9 items-center gap-1 rounded-control hover:text-ink"
                    >
                      {label}
                      <SortIcon active={sort.key === key} dir={sort.dir} />
                    </button>
                  </th>
                ))}
                <th scope="col" className="px-3 py-2.5 font-semibold">{vi.step3.table.position}</th>
                <th scope="col" className="px-3 py-2.5 font-semibold">{vi.step3.table.direction}</th>
                <th scope="col" className="px-3 py-2.5 font-semibold">{vi.step3.table.reason}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => {
                const selected = d.id === selectedId;
                const errs = issues.get(d.id);
                return (
                  <tr
                    key={d.id}
                    className={cx(
                      'border-t border-line align-top',
                      selected ? 'bg-accent-soft' : 'hover:bg-surface-muted',
                      errs && 'bg-camera-soft/50',
                    )}
                  >
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        aria-pressed={selected}
                        onClick={() => onSelect(d.id)}
                        className={cx('min-h-11 rounded-control text-left font-bold tabular hover:underline', errs ? 'text-danger' : 'text-ink')}
                      >
                        {d.code}
                      </button>
                      <RowBadges device={d} hasError={!!errs} />
                      {errs ? <p className="mt-1 text-danger">{errs.join(' ')}</p> : null}
                    </td>
                    <td className="px-3 py-2.5">{vi.step3.types[d.type]}</td>
                    <td className="px-3 py-2.5">{floorName(d.floor_id)}</td>
                    <td className={cx('px-3 py-2.5', !d.room_name && 'text-ink-soft')}>{d.room_name ?? vi.step3.table.noRoom}</td>
                    <td className="px-3 py-2.5 tabular whitespace-nowrap">
                      {fmtMeters(d.x)}; {fmtMeters(d.y)} m
                    </td>
                    <td className="px-3 py-2.5 tabular">{Math.round(d.direction_deg)}°</td>
                    <td className="max-w-[22rem] px-3 py-2.5 text-ink-soft wrap-anywhere">{d.reason}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Điện thoại: thẻ, không cần cuộn ngang */}
      {rows.length > 0 ? (
        <ul className="flex flex-col gap-2 md:hidden" aria-label={vi.step3.table.caption}>
          {rows.map((d) => {
            const selected = d.id === selectedId;
            const errs = issues.get(d.id);
            return (
              <li
                key={d.id}
                className={cx('flex flex-col rounded-card bg-surface p-4 ring-1', selected ? 'bg-accent-soft ring-accent' : errs ? 'ring-danger/60' : 'ring-line')}
              >
                <button
                  type="button"
                  aria-pressed={selected}
                  onClick={() => onSelect(d.id)}
                  className="flex w-full min-h-11 flex-wrap items-center gap-2 text-left"
                >
                  <span className={cx('text-lg font-bold tabular', errs && 'text-danger')}>{d.code}</span>
                  <span className="text-ink-soft">{vi.step3.types[d.type]}</span>
                  <RowBadges device={d} hasError={!!errs} />
                </button>
                <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
                  <dt className="text-ink-soft">{vi.step3.table.floor}</dt>
                  <dd>{floorName(d.floor_id)}</dd>
                  <dt className="text-ink-soft">{vi.step3.table.room}</dt>
                  <dd>{d.room_name ?? vi.step3.table.noRoom}</dd>
                  <dt className="text-ink-soft">{vi.step3.table.position}</dt>
                  <dd className="tabular">
                    {fmtMeters(d.x)}; {fmtMeters(d.y)} m
                  </dd>
                  <dt className="text-ink-soft">{vi.step3.table.direction}</dt>
                  <dd className="tabular">{Math.round(d.direction_deg)}°</dd>
                </dl>
                {errs ? <p className="mt-2 text-sm font-semibold text-danger">{errs.join(' ')}</p> : null}
                <p className="mt-2 text-sm text-ink-soft wrap-anywhere">{d.reason}</p>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

function RowBadges({ device, hasError }: { device: Device; hasError: boolean }) {
  return (
    <span className="inline-flex flex-wrap gap-1.5">
      {hasError ? <Badge tone="camera">{vi.step3.errorBadge}</Badge> : null}
      {device.assumed ? <Badge tone="confirm">{vi.step3.assumedBadge}</Badge> : null}
      {device.locked ? <Badge tone="accent">{vi.step3.lockedBadge}</Badge> : null}
    </span>
  );
}

function SortIcon({ active, dir }: { active: boolean; dir: 'asc' | 'desc' }) {
  if (!active) return <ArrowUpDown className="size-4 opacity-50" aria-hidden="true" />;
  return dir === 'asc' ? <ArrowUp className="size-4" aria-hidden="true" /> : <ArrowDown className="size-4" aria-hidden="true" />;
}
