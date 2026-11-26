import { useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { Redo2, Undo2 } from 'lucide-react';
import type { Device, DeviceType, PlanDoc, PlanFloor, Point } from '../../api/types';
import { PlanCanvas, type PlanOverlayApi } from '../../components/plan/PlanCanvas';
import { DeviceGlyph, ErrorMark } from '../../components/plan/symbols/DeviceSymbols';
import { vi } from '../../i18n/vi';
import { cx } from '../../lib/format';
import { GRID_MM, headingBetween, headingVector, sectorPoints, snapMm } from '../../lib/devices';

export interface Layers {
  camera: boolean;
  fov: boolean;
  ap: boolean;
  coverage: boolean;
  rack: boolean;
  rooms: boolean;
}

export const DEFAULT_LAYERS: Layers = { camera: true, fov: true, ap: true, coverage: true, rack: true, rooms: true };

/** Chế độ thao tác: chọn và kéo, hoặc thêm một loại camera/AP bằng cách chạm vào mặt bằng. */
export type PlanMode = 'select' | 'camera_dome' | 'camera_body' | 'ap';

/** Bán kính vùng chạm (px màn hình): tối thiểu 44 px đường kính, theo WCAG và chuẩn cảm ứng. */
export const HIT_PX = 22;
const RING_PX = 18;
const KNOB_PX = 6;
const ROTATE_LEN_PX = 36;
/** Ngưỡng (px) trước khi một lần chạm thành một lần kéo. */
const DRAG_THRESHOLD_PX = 4;

type Patch = Partial<Pick<Device, 'x' | 'y' | 'direction_deg'>>;

interface DevicePlanProps {
  plan: PlanDoc;
  floorIndex: number;
  onFloorChange: (index: number) => void;
  devices: Device[];
  selectedId: string | null;
  /** Lỗi cứng theo mã thiết bị, để vẽ dấu đỏ trên mặt bằng. */
  issues: Map<string, string[]>;
  layers: Layers;
  onLayersChange: (layers: Layers) => void;
  snap: boolean;
  onSnapChange: (snap: boolean) => void;
  mode: PlanMode;
  onModeChange: (mode: PlanMode) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSelect: (id: string | null) => void;
  /** Chạm vào khoảng trống trên mặt bằng (mm). Bên ngoài quyết định thêm thiết bị hay bỏ chọn. */
  onTapEmpty: (world: Point, zoom: number) => void;
  /** Bắt đầu kéo hoặc xoay: lưu mặt bằng trước khi đổi để hoàn tác được. */
  onDragStart: () => void;
  onLiveChange: (id: string, patch: Patch) => void;
  onDragEnd: () => void;
  /** Dời thiết bị bằng bàn phím (mm). */
  onNudge: (id: string, dx: number, dy: number) => void;
}

type Gesture =
  | { kind: 'move'; id: string; start: Point; base: Device; moved: boolean }
  | { kind: 'rotate'; id: string; center: Point; moved: boolean };

const LAYER_KEYS: Array<[keyof Layers, string]> = [
  ['camera', vi.step3.plan.layerCamera],
  ['fov', vi.step3.plan.layerFov],
  ['ap', vi.step3.plan.layerAp],
  ['coverage', vi.step3.plan.layerCoverage],
  ['rack', vi.step3.plan.layerRack],
  ['rooms', vi.step3.plan.layerRooms],
];

const MODES: Array<[PlanMode, string]> = [
  ['select', vi.step3.plan.modeSelect],
  ['camera_dome', vi.step3.plan.modeDome],
  ['camera_body', vi.step3.plan.modeBody],
  ['ap', vi.step3.plan.modeAp],
];

export function deviceTypeLabel(type: DeviceType): string {
  return vi.step3.types[type];
}

/** Mặt bằng thiết bị của bước 3: mặt bằng chỉ đọc, lớp thiết bị vẽ bằng SVG trên cùng hệ tọa độ. */
export function DevicePlan(props: DevicePlanProps) {
  const {
    plan, floorIndex, onFloorChange, devices, selectedId, issues, layers, onLayersChange, snap, onSnapChange,
    mode, onModeChange, canUndo, canRedo, onUndo, onRedo, onSelect, onTapEmpty, onDragStart, onLiveChange, onDragEnd, onNudge,
  } = props;
  const floor: PlanFloor = plan.floors[Math.min(floorIndex, plan.floors.length - 1)];
  const onFloor = devices.filter((d) => d.floor_id === floor.id);
  const [focusId, setFocusId] = useState<string | null>(null);
  // Cử chỉ đang chạy. Dùng ref để không vẽ lại mỗi lần con trỏ di chuyển.
  const gestureRef = useRef<Gesture | null>(null);
  // Bản mới nhất của thiết bị, đọc trong trình xử lý sự kiện (tránh dùng giá trị cũ).
  const devicesRef = useRef(devices);
  devicesRef.current = devices;

  const visible = (d: Device) => (d.type === 'rack' ? layers.rack : d.type === 'ap' ? layers.ap : layers.camera);

  const renderOverlay = (api: PlanOverlayApi): ReactNode => {
    const { k, toWorld } = api;

    const begin = (e: ReactPointerEvent<SVGElement>, g: Gesture) => {
      e.stopPropagation();
      e.currentTarget.setPointerCapture(e.pointerId);
      gestureRef.current = g;
      onDragStart();
      onSelect(g.id);
    };

    const move = (e: ReactPointerEvent<SVGElement>) => {
      const g = gestureRef.current;
      if (!g) return;
      const w = toWorld(e);
      if (g.kind === 'move') {
        const dx = w[0] - g.start[0];
        const dy = w[1] - g.start[1];
        if (!g.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD_PX * k) return;
        g.moved = true;
        const raw: Point = [g.base.x + dx, g.base.y + dy];
        const [x, y] = snap ? snapMm(raw, GRID_MM) : [Math.round(raw[0]), Math.round(raw[1])];
        onLiveChange(g.id, { x, y });
        return;
      }
      // Xoay: hướng từ tâm thiết bị tới con trỏ, làm tròn đến độ.
      g.moved = true;
      const deg = Math.round(headingBetween(g.center, w));
      const current = devicesRef.current.find((d) => d.id === g.id);
      if (current && current.direction_deg !== deg) onLiveChange(g.id, { direction_deg: deg });
    };

    const end = () => {
      if (!gestureRef.current) return;
      gestureRef.current = null;
      onDragEnd();
    };

    const keyNudge = (e: ReactKeyboardEvent<SVGElement>, id: string) => {
      const step = e.shiftKey ? GRID_MM * 5 : GRID_MM;
      const moves: Record<string, Point> = {
        ArrowUp: [0, -step],
        ArrowDown: [0, step],
        ArrowLeft: [-step, 0],
        ArrowRight: [step, 0],
      };
      const delta = moves[e.key];
      if (delta) {
        e.preventDefault();
        onNudge(id, delta[0], delta[1]);
      } else if (e.key === 'Escape') {
        onSelect(null);
      }
    };

    const coverage = onFloor.filter((d) => d.type === 'ap' && d.coverage && layers.coverage && layers.ap);
    const sectors = onFloor.filter((d) => (d.type === 'camera_dome' || d.type === 'camera_body') && d.fov && layers.fov && layers.camera);
    const glyphs = onFloor.filter(visible);

    return (
      <g>
        {/* Vùng phủ wifi: vòng mờ với nét đứt mảnh. */}
        {coverage.map((d) => (
          <circle
            key={`cov-${d.id}`}
            cx={d.x}
            cy={d.y}
            r={d.coverage!.radius_mm}
            fill="var(--color-wifi)"
            fillOpacity={0.08}
            stroke="var(--color-wifi)"
            strokeOpacity={0.6}
            strokeWidth={1 * k}
            strokeDasharray={`${4 * k} ${4 * k}`}
            pointerEvents="none"
          />
        ))}

        {/* Vùng nhìn camera: hình quạt nét đứt đúng góc, tầm và hướng. */}
        {sectors.map((d) => (
          <polygon
            key={`fov-${d.id}`}
            points={sectorPoints([d.x, d.y], d.fov!.dir_deg, d.fov!.angle_deg, d.fov!.range_mm)
              .map((p) => p.join(','))
              .join(' ')}
            fill="var(--color-camera)"
            fillOpacity={0.06}
            stroke="var(--color-camera)"
            strokeWidth={1.5 * k}
            strokeDasharray={`${6 * k} ${4 * k}`}
            pointerEvents="none"
          />
        ))}

        {glyphs.map((d) => {
          const hasError = issues.has(d.id);
          const selected = selectedId === d.id;
          const focused = focusId === d.id;
          const rad = headingVector(d.direction_deg);
          const label = [
            d.code,
            deviceTypeLabel(d.type),
            d.room_name,
            d.assumed ? vi.step3.assumedBadge : null,
            hasError ? vi.step3.errorBadge : null,
          ]
            .filter(Boolean)
            .join(', ');
          return (
            <g
              key={d.id}
              transform={`translate(${d.x} ${d.y})`}
              data-device-id={d.id}
              onPointerMove={move}
              onPointerUp={end}
              onPointerCancel={end}
            >
              {selected ? (
                <circle r={RING_PX * k} fill="none" stroke="var(--color-plan-select)" strokeWidth={2 * k} strokeDasharray={`${4 * k} ${3 * k}`} pointerEvents="none" />
              ) : null}
              {focused ? <circle r={(RING_PX + 5) * k} fill="none" stroke="var(--color-accent)" strokeWidth={3 * k} pointerEvents="none" /> : null}
              <DeviceGlyph device={d} k={k} error={hasError} />
              {hasError ? <ErrorMark k={k} radiusPx={RING_PX + 2} /> : null}
              {d.assumed ? (
                <circle cx={-(RING_PX + 2) * k} cy={-(RING_PX + 2) * k} r={4 * k} fill="var(--color-warn)" stroke="var(--color-surface)" strokeWidth={1 * k} pointerEvents="none" />
              ) : null}
              <text
                y={(RING_PX + 6) * k}
                textAnchor="middle"
                dominantBaseline="hanging"
                fontSize={11 * k}
                fontWeight={700}
                fill={hasError ? 'var(--color-danger)' : 'var(--color-ink)'}
                paintOrder="stroke"
                stroke="var(--color-plan-paper)"
                strokeWidth={3 * k}
                pointerEvents="none"
              >
                {d.code}
              </text>

              {/* Vùng chạm và kéo. Bàn phím: mũi tên dời 100 mm (Shift: 500 mm), Esc bỏ chọn. */}
              <circle
                r={HIT_PX * k}
                fill="transparent"
                tabIndex={0}
                role="button"
                aria-label={label}
                aria-pressed={selected}
                style={{ cursor: 'grab', outline: 'none' }}
                onPointerDown={(e) => begin(e, { kind: 'move', id: d.id, start: toWorld(e), base: d, moved: false })}
                onFocus={() => {
                  setFocusId(d.id);
                  onSelect(d.id);
                }}
                onBlur={() => setFocusId((f) => (f === d.id ? null : f))}
                onKeyDown={(e) => keyNudge(e, d.id)}
              />

              {/* Tay nắm xoay hướng, chỉ hiện khi đang chọn. */}
              {selected ? (
                <g>
                  <line x1={0} y1={0} x2={rad[0] * ROTATE_LEN_PX * k} y2={rad[1] * ROTATE_LEN_PX * k} stroke="var(--color-plan-select)" strokeWidth={2 * k} pointerEvents="none" />
                  <circle
                    cx={rad[0] * ROTATE_LEN_PX * k}
                    cy={rad[1] * ROTATE_LEN_PX * k}
                    r={(KNOB_PX + 8) * k}
                    fill="transparent"
                    style={{ cursor: 'alias' }}
                    onPointerDown={(e) => begin(e, { kind: 'rotate', id: d.id, center: [d.x, d.y], moved: false })}
                  />
                  <circle
                    cx={rad[0] * ROTATE_LEN_PX * k}
                    cy={rad[1] * ROTATE_LEN_PX * k}
                    r={KNOB_PX * k}
                    fill="var(--color-surface)"
                    stroke="var(--color-plan-select)"
                    strokeWidth={2 * k}
                    pointerEvents="none"
                  />
                </g>
              ) : null}
            </g>
          );
        })}
      </g>
    );
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2" role="toolbar" aria-label={vi.step3.plan.toolbar}>
        {plan.floors.length > 1 ? (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label={vi.step3.plan.floor}>
            {plan.floors.map((f, i) => (
              <button
                key={f.id}
                type="button"
                aria-pressed={i === floorIndex}
                onClick={() => onFloorChange(i)}
                className={cx(
                  'min-h-11 rounded-control px-3 text-sm font-semibold ring-1 transition-colors duration-150',
                  i === floorIndex ? 'bg-accent text-white ring-accent' : 'bg-surface text-ink ring-line-strong/50 hover:bg-surface-muted',
                )}
              >
                {f.name}
              </button>
            ))}
          </div>
        ) : null}

        <div className="flex flex-wrap gap-1.5" role="group" aria-label={vi.step3.plan.modeLabel}>
          {MODES.map(([m, label]) => (
            <button
              key={m}
              type="button"
              aria-pressed={mode === m}
              onClick={() => onModeChange(m)}
              className={cx(
                'min-h-11 rounded-control px-3 text-sm font-semibold ring-1 transition-colors duration-150',
                mode === m ? 'bg-accent-soft text-accent-ink ring-accent' : 'bg-surface text-ink ring-line-strong/50 hover:bg-surface-muted',
              )}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex gap-1.5 sm:ml-auto">
          <IconButton label={vi.step3.plan.undo} disabled={!canUndo} onClick={onUndo}>
            <Undo2 className="size-5" aria-hidden="true" />
          </IconButton>
          <IconButton label={vi.step3.plan.redo} disabled={!canRedo} onClick={onRedo}>
            <Redo2 className="size-5" aria-hidden="true" />
          </IconButton>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <fieldset className="flex flex-wrap gap-x-3 gap-y-1">
          <legend className="mr-2 font-semibold text-ink-soft">{vi.step3.plan.layers}</legend>
          {LAYER_KEYS.map(([key, label]) => (
            <label key={key} className="inline-flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={layers[key]}
                onChange={(e) => onLayersChange({ ...layers, [key]: e.target.checked })}
                className="size-4 accent-accent"
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2">
          <input type="checkbox" checked={snap} onChange={(e) => onSnapChange(e.target.checked)} className="size-4 accent-accent" />
          <span>{vi.step3.plan.snap}</span>
        </label>
      </div>

      <PlanCanvas
        floor={floor}
        selection={null}
        tool="select"
        snapGrid={snap}
        ortho={false}
        showGrid
        background={null}
        northDeg={plan.project.north_deg}
        focus={null}
        onSelect={() => undefined}
        onDragStart={() => undefined}
        onDragChange={() => undefined}
        onDragEnd={() => undefined}
        onAddWall={() => undefined}
        readOnly
        showRoomNames={layers.rooms}
        renderOverlay={renderOverlay}
        onWorldTap={onTapEmpty}
      />
      <p className="text-sm text-ink-soft">
        {mode === 'select' ? vi.step3.plan.hintSelect : vi.step3.plan.hintAdd(vi.step3.types[mode])}
      </p>
    </div>
  );
}

function IconButton({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title={label}
      className="inline-flex size-11 items-center justify-center rounded-control bg-surface text-ink ring-1 ring-line-strong/60 hover:bg-surface-muted disabled:text-ink-soft disabled:opacity-60"
    >
      {children}
    </button>
  );
}
