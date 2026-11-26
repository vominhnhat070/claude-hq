import type { ReactNode } from 'react';
import type { CableRun, Device, PlanDoc, PlanFloor, Point } from '../../api/types';
import { PlanCanvas, type PlanOverlayApi } from '../../components/plan/PlanCanvas';
import { DeviceGlyph } from '../../components/plan/symbols/DeviceSymbols';
import { vi } from '../../i18n/vi';
import { cx } from '../../lib/format';
import { floorPolylines, hitTestRun } from '../../lib/cabling';
import { sectorPoints } from '../../lib/devices';

export interface CableLayers {
  camera: boolean;
  wifi: boolean;
  devices: boolean;
  fov: boolean;
  labels: boolean;
}

export const DEFAULT_CABLE_LAYERS: CableLayers = { camera: true, wifi: true, devices: true, fov: true, labels: true };

/** Vùng chạm chọn tuyến (px màn hình). Tối thiểu 44 px đường kính, như bước 3. */
const RUN_HIT_PX = 22;
/** Nét tuyến (px màn hình). Tuyến được chọn dày hơn; nền trắng viền ngoài để đọc rõ trên tường. */
const RUN_PX = 2.5;
const RUN_SELECTED_PX = 4.5;
const RUN_HALO_PX = 3;

interface CablePlanProps {
  plan: PlanDoc;
  floorIndex: number;
  onFloorChange: (index: number) => void;
  runs: CableRun[];
  devices: Device[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  layers: CableLayers;
  onLayersChange: (layers: CableLayers) => void;
}

/** Mặt bằng tuyến dây: tuyến đi trên mặt bằng, lớp hiển thị, chọn tầng. Chỉ đọc (không sửa hình học). */
export function CablePlan({
  plan,
  floorIndex,
  onFloorChange,
  runs,
  devices,
  selectedId,
  onSelect,
  layers,
  onLayersChange,
}: CablePlanProps) {
  const floor: PlanFloor = plan.floors[Math.min(floorIndex, plan.floors.length - 1)];
  const onFloor = devices.filter((d) => d.floor_id === floor.id);
  const shownRuns = runs.filter((r) => (r.color === 'camera' ? layers.camera : layers.wifi));
  const runsOnFloor = shownRuns.filter((r) => floorPolylines(r, floor.id).length > 0);

  const renderOverlay = (api: PlanOverlayApi): ReactNode => {
    const { k } = api;
    // Tuyến không được chọn vẽ trước, tuyến được chọn vẽ sau cùng để nổi lên trên giao cắt.
    const ordered = [...runsOnFloor].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
    const selectedOn = selectedId !== null;

    return (
      <g>
        {layers.fov
          ? onFloor
              .filter((d) => (d.type === 'camera_dome' || d.type === 'camera_body') && d.fov)
              .map((d) => (
                <polygon
                  key={`fov-${d.id}`}
                  points={sectorPoints([d.x, d.y], d.fov!.dir_deg, d.fov!.angle_deg, d.fov!.range_mm)
                    .map((p) => p.join(','))
                    .join(' ')}
                  fill="var(--color-camera)"
                  fillOpacity={0.05}
                  stroke="var(--color-camera)"
                  strokeOpacity={0.7}
                  strokeWidth={1.2 * k}
                  strokeDasharray={`${6 * k} ${4 * k}`}
                  pointerEvents="none"
                />
              ))
          : null}

        {ordered.map((run) => {
          const isSel = run.id === selectedId;
          const isCam = run.color === 'camera';
          const dim = selectedOn && !isSel;
          const stroke = isCam ? 'var(--color-camera)' : 'var(--color-wifi)';
          const width = (isSel ? RUN_SELECTED_PX : RUN_PX) * k;
          return (
            <g key={run.id} opacity={dim ? 0.3 : 1} data-run-id={run.id}>
              {floorPolylines(run, floor.id).map((pts, i) => (
                <g key={i}>
                  <polyline
                    points={pts.map((p) => p.join(',')).join(' ')}
                    fill="none"
                    stroke="var(--color-plan-paper)"
                    strokeWidth={(width + RUN_HALO_PX * k)}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    pointerEvents="none"
                  />
                  <polyline
                    points={pts.map((p) => p.join(',')).join(' ')}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={width}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    strokeDasharray={isCam ? undefined : `${6 * k} ${4 * k}`}
                    pointerEvents="none"
                  />
                </g>
              ))}
            </g>
          );
        })}

        {layers.devices
          ? onFloor.map((d) => (
              <g key={d.id} transform={`translate(${d.x} ${d.y})`} pointerEvents="none">
                <DeviceGlyph device={d} k={k} error={false} />
                {layers.labels ? (
                  <text
                    y={(18 + 6) * k}
                    textAnchor="middle"
                    dominantBaseline="hanging"
                    fontSize={11 * k}
                    fontWeight={700}
                    fill="var(--color-ink)"
                    paintOrder="stroke"
                    stroke="var(--color-plan-paper)"
                    strokeWidth={3 * k}
                  >
                    {d.code}
                  </text>
                ) : null}
              </g>
            ))
          : null}
      </g>
    );
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {plan.floors.length > 1 ? (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label={vi.step4.plan.floor}>
            {plan.floors.map((f, i) => (
              <button
                key={f.id}
                type="button"
                aria-pressed={i === floorIndex}
                onClick={() => onFloorChange(i)}
                className={cx(
                  'min-h-11 rounded-control px-3 font-semibold ring-1 transition-colors duration-150',
                  i === floorIndex ? 'bg-accent text-white ring-accent' : 'bg-surface text-ink ring-line-strong/50 hover:bg-surface-muted',
                )}
              >
                {f.name}
              </button>
            ))}
          </div>
        ) : null}
        <fieldset className="flex flex-wrap gap-x-3 gap-y-1">
          <legend className="mr-2 font-semibold text-ink-soft">{vi.step4.plan.layers}</legend>
          <LayerBox label={vi.step4.plan.layerCamera} checked={layers.camera} onChange={(v) => onLayersChange({ ...layers, camera: v })} />
          <LayerBox label={vi.step4.plan.layerWifi} checked={layers.wifi} onChange={(v) => onLayersChange({ ...layers, wifi: v })} />
          <LayerBox label={vi.step4.plan.layerDevices} checked={layers.devices} onChange={(v) => onLayersChange({ ...layers, devices: v })} />
          <LayerBox label={vi.step4.plan.layerFov} checked={layers.fov} onChange={(v) => onLayersChange({ ...layers, fov: v })} />
          <LayerBox label={vi.step4.plan.layerLabels} checked={layers.labels} onChange={(v) => onLayersChange({ ...layers, labels: v })} />
        </fieldset>
      </div>

      <PlanCanvas
        floor={floor}
        selection={null}
        tool="select"
        snapGrid={false}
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
        showRoomNames={layers.labels}
        renderOverlay={renderOverlay}
        onWorldTap={(world, zoom) => {
          const hit = hitTestRun(world as Point, runsOnFloor, floor.id, RUN_HIT_PX / zoom);
          onSelect(hit ? hit.id : null);
        }}
      />
      <p className="text-sm text-ink-soft">
        {selectedId ? vi.step4.plan.selected(runs.find((r) => r.id === selectedId)?.code ?? '') : vi.step4.plan.hint}
      </p>
      {runsOnFloor.length === 0 ? <p className="text-sm text-ink-soft">{vi.step4.plan.noneOnFloor}</p> : null}
    </div>
  );
}

function LayerBox({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="inline-flex min-h-11 cursor-pointer items-center gap-2">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="size-4 accent-accent" />
      <span>{label}</span>
    </label>
  );
}
