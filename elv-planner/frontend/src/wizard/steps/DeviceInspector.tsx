import { useEffect, useId, useState, type KeyboardEvent } from 'react';
import { Trash2, X } from 'lucide-react';
import type { Device, PlanFloor } from '../../api/types';
import { Badge } from '../../components/Badge';
import { vi } from '../../i18n/vi';

interface DeviceInspectorProps {
  device: Device | null;
  floors: PlanFloor[];
  errors: string[];
  onType: (type: 'camera_dome' | 'camera_body') => void;
  onFloor: (floorId: string) => void;
  onPosition: (x: number, y: number) => void;
  onDirection: (deg: number) => void;
  onLock: (locked: boolean) => void;
  onDelete: () => void;
  onClose: () => void;
}

const FIELD = 'min-h-11 w-full rounded-control border border-line-strong bg-surface px-3 text-base tabular';

/** Ô số: giữ chữ đang gõ cục bộ, chỉ ghi khi rời ô hoặc nhấn Enter. Nhập sai thì báo lỗi, không ghi. */
function NumberField({
  id,
  label,
  value,
  min,
  max,
  hint,
  onCommit,
}: {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  hint?: string;
  onCommit: (n: number) => void;
}) {
  const [draft, setDraft] = useState(String(value));
  const [invalid, setInvalid] = useState(false);
  useEffect(() => {
    setDraft(String(value));
    setInvalid(false);
  }, [value]);

  const commit = () => {
    const n = Number(draft.replace(',', '.'));
    if (draft.trim() === '' || !Number.isFinite(n) || n < min || n > max) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    if (n !== value) onCommit(Math.round(n));
  };

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      commit();
    }
  };

  const msgId = `${id}-msg`;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <input
        id={id}
        type="text"
        inputMode="decimal"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={onKey}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid || hint ? msgId : undefined}
        className={`${FIELD} ${invalid ? 'border-danger' : ''}`}
      />
      {invalid ? (
        <p id={msgId} className="text-sm text-danger">
          {vi.step3.inspector.invalidNumber(min, max)}
        </p>
      ) : hint ? (
        <p id={msgId} className="text-sm text-ink-soft">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

/** Khung chỉnh sửa thiết bị đang chọn. Mọi thay đổi đi qua cùng một luồng với kéo, nên hoàn tác được. */
export function DeviceInspector({ device, floors, errors, onType, onFloor, onPosition, onDirection, onLock, onDelete, onClose }: DeviceInspectorProps) {
  const uid = useId().replace(/[^A-Za-z0-9_-]/g, '');
  const headingId = `${uid}-title`;

  if (!device) {
    return (
      <section aria-labelledby={headingId} className="rounded-card border border-dashed border-line-strong bg-surface p-4">
        <h3 id={headingId} className="font-bold">{vi.step3.inspector.title}</h3>
        <p className="mt-2 text-ink-soft">{vi.step3.inspector.empty}</p>
      </section>
    );
  }

  const isCamera = device.type === 'camera_dome' || device.type === 'camera_body';
  const hasDirection = device.type !== 'rack';
  const typeName = vi.step3.types[device.type];

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card ring-1 ring-line">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id={headingId} className="text-lg font-bold tabular wrap-anywhere">
            {device.code}
          </h3>
          <p className="text-ink-soft">{typeName}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={vi.step3.inspector.close}
          className="inline-flex size-11 shrink-0 items-center justify-center rounded-control text-ink hover:bg-surface-muted"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {errors.length > 0 ? <Badge tone="camera">{vi.step3.errorBadge}</Badge> : null}
        {device.assumed ? <Badge tone="confirm">{vi.step3.assumedBadge}</Badge> : null}
        {device.locked ? <Badge tone="accent">{vi.step3.lockedBadge}</Badge> : null}
      </div>

      {errors.length > 0 ? (
        <ul className="flex flex-col gap-1 rounded-control bg-camera-soft p-3 text-sm font-semibold text-camera-ink" role="alert">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-1">
        {isCamera ? (
          <div className="flex flex-col gap-1">
            <label htmlFor={`${uid}-type`} className="text-sm font-semibold">
              {vi.step3.inspector.type}
            </label>
            <select
              id={`${uid}-type`}
              value={device.type}
              onChange={(e) => onType(e.target.value as 'camera_dome' | 'camera_body')}
              className={FIELD}
            >
              <option value="camera_dome">{vi.step3.types.camera_dome}</option>
              <option value="camera_body">{vi.step3.types.camera_body}</option>
            </select>
          </div>
        ) : null}

        <div className="flex flex-col gap-1">
          <label htmlFor={`${uid}-floor`} className="text-sm font-semibold">
            {vi.step3.inspector.floor}
          </label>
          <select id={`${uid}-floor`} value={device.floor_id} onChange={(e) => onFloor(e.target.value)} className={FIELD}>
            {floors.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        <NumberField id={`${uid}-x`} label={vi.step3.inspector.x} value={Math.round(device.x)} min={-1e6} max={1e6} onCommit={(n) => onPosition(n, device.y)} />
        <NumberField id={`${uid}-y`} label={vi.step3.inspector.y} value={Math.round(device.y)} min={-1e6} max={1e6} onCommit={(n) => onPosition(device.x, n)} />

        {hasDirection ? (
          <NumberField
            id={`${uid}-dir`}
            label={vi.step3.inspector.direction}
            value={Math.round(device.direction_deg)}
            min={0}
            max={360}
            hint={vi.step3.inspector.directionHint}
            onCommit={onDirection}
          />
        ) : null}
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        <dt className="text-ink-soft">{vi.step3.inspector.room}</dt>
        <dd>{device.room_name ?? vi.step3.table.noRoom}</dd>
        <dt className="text-ink-soft">{vi.step3.inspector.reason}</dt>
        <dd className="wrap-anywhere">{device.reason}</dd>
      </dl>

      <label className="inline-flex min-h-11 cursor-pointer items-center gap-2">
        <input type="checkbox" checked={device.locked} onChange={(e) => onLock(e.target.checked)} className="size-4 accent-accent" />
        <span>{vi.step3.inspector.lock}</span>
      </label>
      <p className="text-sm text-ink-soft">{vi.step3.inspector.keyboardHint}</p>

      <button
        type="button"
        onClick={onDelete}
        className="inline-flex min-h-11 items-center justify-center gap-2 rounded-control border border-danger/40 bg-surface px-4 font-semibold text-danger hover:bg-camera-soft"
      >
        <Trash2 className="size-5" aria-hidden="true" />
        {vi.step3.inspector.remove}
      </button>
    </section>
  );
}
