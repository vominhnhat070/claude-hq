import { createContext, useContext, useEffect, useState, type KeyboardEvent } from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import type { PlanDoc, PlanFloor, PlanIssueItem, PlanValidation, PlanWall, Point, RoomType, StoredAnalysisWarning } from '../../api/types';
import { vi } from '../../i18n/vi';
import {
  confirmElement,
  deleteDimension,
  deleteOpening,
  deleteWall,
  hasAssumed,
  locateElement,
  needsReview,
  openingCenterAt,
  projectAlongWall,
  addOpening,
  setDimensionValue,
  setOpening,
  setRoom,
  setWallLength,
  setWallPoint,
  wallLength,
  ROOM_TYPE_ORDER,
} from '../../lib/plan';
import { cx } from '../../lib/format';
import { Badge } from '../Badge';
import { Button } from '../Button';
import { SelectField, TextField } from '../Field';
import type { Selection } from './PlanCanvas';

type Tab = 'props' | 'issues' | 'list';

export interface IssueRow {
  key: string;
  group: 'analysis' | 'review' | 'validation';
  text: string;
  severity: 'info' | 'warning' | 'error';
  /** Có thể bấm để nhảy tới phần tử. */
  jump?: { floorIndex: number; kind: 'room' | 'wall' | 'opening' | 'dimension'; id: string };
  /** Chỉ với cảnh báo phân tích: id để xác nhận và trạng thái hiện tại. */
  warningId?: string;
  confirmed?: boolean;
}

interface PlanInspectorProps {
  plan: PlanDoc;
  /** Số phiên bản của mặt bằng (tăng sau mỗi thay đổi, kể cả hoàn tác). Ô nhập đồng bộ lại theo số này. */
  revision: number;
  floorIndex: number;
  floor: PlanFloor;
  selection: Selection;
  mmPerPx: number | null;
  scaleAssumed: boolean;
  sourceKey: 'dxf' | 'ai' | 'mock' | 'claude_code' | null;
  analysisWarnings: StoredAnalysisWarning[] | null;
  onToggleWarning: (id: string, confirmed: boolean) => void;
  validation: PlanValidation | null;
  validationState: 'idle' | 'running' | 'failed';
  onRevalidate: () => void;
  onSelect: (sel: Selection) => void;
  onFloorEdit: (fn: (floor: PlanFloor) => PlanFloor) => void;
  onPlanEdit: (fn: (plan: PlanDoc) => PlanDoc) => void;
  onJump: (target: { floorIndex: number; kind: 'room' | 'wall' | 'opening' | 'dimension'; id: string }) => void;
  onCalibrate: (factor: number) => void;
}

/** Bảng bên cạnh (máy tính) hoặc ngăn kéo dưới (điện thoại): thuộc tính, cảnh báo, danh sách phần tử. */
/**
 * Khóa đồng bộ cho mọi ô nhập: đổi khi phần tử chọn, tầng hoặc mặt bằng đổi (kể cả hoàn tác/làm lại).
 * Ô nhập nạp lại giá trị từ mặt bằng khi khóa đổi, nên không hiện số cũ.
 */
const SyncContext = createContext('');

export function PlanInspector(props: PlanInspectorProps) {
  const [tab, setTab] = useState<Tab>('props');
  // Chọn phần tử (trên bản vẽ, từ cảnh báo hoặc từ danh sách) thì hiện thuộc tính của nó.
  const selKind = props.selection?.kind;
  const selId = props.selection?.id;
  useEffect(() => {
    if (selId) setTab('props');
  }, [selKind, selId]);
  const rows = buildIssueRows(props);
  const syncKey = `${selKind ?? ''}:${selId ?? ''}:${props.floorIndex}:${props.revision}`;
  const tabs: Array<{ id: Tab; label: string }> = [
    { id: 'props', label: vi.review.tabs.props },
    { id: 'issues', label: vi.review.issuesCount(rows.length) },
    { id: 'list', label: vi.review.tabs.list },
  ];

  return (
    <SyncContext.Provider value={syncKey}>
    <div className="flex min-h-0 flex-col">
      <div role="tablist" aria-label={vi.review.title} className="flex gap-1 border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`insp-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`insp-panel-${t.id}`}
            onClick={() => setTab(t.id)}
            className={cx(
              'min-h-11 flex-1 whitespace-nowrap border-b-2 px-2 text-sm font-semibold transition-colors',
              tab === t.id ? 'border-accent text-accent-ink' : 'border-transparent text-ink-soft hover:text-ink',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`insp-panel-${tab}`} aria-labelledby={`insp-tab-${tab}`} className="flex flex-col gap-5 pt-4">
        {tab === 'props' ? <PropsTab {...props} /> : null}
        {tab === 'issues' ? <IssuesTab rows={rows} onJump={props.onJump} onToggleWarning={props.onToggleWarning} validationState={props.validationState} onRevalidate={props.onRevalidate} validation={props.validation} /> : null}
        {tab === 'list' ? <ListTab {...props} /> : null}
      </div>
    </div>
    </SyncContext.Provider>
  );
}

/** Gom cảnh báo từ ba nguồn: phân tích, phần tử cần xác nhận, kiểm tra mặt bằng. */
function buildIssueRows(p: PlanInspectorProps): IssueRow[] {
  const rows: IssueRow[] = [];
  for (const [i, w] of (p.analysisWarnings ?? []).entries()) {
    const loc = w.ref ? locateElement(p.plan, w.ref) : null;
    rows.push({
      key: `a-${i}`,
      group: 'analysis',
      text: w.message,
      severity: w.severity,
      warningId: w.id,
      confirmed: w.confirmed,
      jump:
        loc && loc.kind !== 'floor'
          ? { floorIndex: loc.floorIndex, kind: loc.kind, id: w.ref! }
          : undefined,
    });
  }
  p.plan.floors.forEach((f, fi) => {
    const add = (list: Array<{ id: string; needs_confirmation?: boolean; confidence: number }> | undefined, kind: 'room' | 'wall' | 'opening' | 'dimension', label: string) => {
      for (const el of list ?? []) {
        if (!needsReview(el)) continue;
        rows.push({
          key: `r-${fi}-${el.id}`,
          group: 'review',
          text: `${f.name}: ${label} ${el.id} ${el.needs_confirmation ? vi.review.needsReviewBadge.toLowerCase() : vi.review.lowConfidence}`,
          severity: 'warning',
          jump: { floorIndex: fi, kind, id: el.id },
        });
      }
    };
    add(f.rooms, 'room', vi.review.selectionTitle.room);
    add(f.walls, 'wall', vi.review.selectionTitle.wall);
    add(f.openings, 'opening', vi.review.selectionTitle.opening);
    add(f.dimensions, 'dimension', vi.review.selectionTitle.dimension);
  });
  const addIssue = (items: PlanIssueItem[] | undefined, severity: 'error' | 'warning') => {
    (items ?? []).forEach((item, i) => {
      const message = typeof item === 'string' ? item : item.message;
      const ref = typeof item === 'string' ? undefined : item.ref;
      const loc = ref ? locateElement(p.plan, ref) : null;
      rows.push({
        key: `v-${severity}-${i}-${message}`,
        group: 'validation',
        text: message,
        severity,
        jump: loc && loc.kind !== 'floor' ? { floorIndex: loc.floorIndex, kind: loc.kind, id: ref! } : undefined,
      });
    });
  };
  if (p.validation) {
    addIssue(p.validation.errors, 'error');
    addIssue(p.validation.warnings, 'warning');
  }
  return rows;
}

/* ------------------------------------------------------------------ */
/* Tab: thuộc tính                                                     */
/* ------------------------------------------------------------------ */

function PropsTab(p: PlanInspectorProps) {
  const sel = p.selection;
  if (!sel) return <ProjectPanel {...p} />;
  switch (sel.kind) {
    case 'room':
      return <RoomEditor {...p} roomId={sel.id} />;
    case 'wall':
      return <WallEditor {...p} wallId={sel.id} />;
    case 'opening':
      return <OpeningEditor {...p} openingId={sel.id} />;
    case 'dimension':
      return <DimensionEditor {...p} dimId={sel.id} />;
  }
}

function ProjectPanel(p: PlanInspectorProps) {
  const project = p.plan.project;
  const ceilingAssumed = project.assumed_fields.includes('ceiling_height_mm');
  return (
    <div className="flex flex-col gap-5">
      <p className="text-ink-soft">{vi.review.selectionNone}</p>

      <section aria-labelledby="scale-title" className="flex flex-col gap-3 rounded-card border border-line bg-surface-muted p-4">
        <h3 id="scale-title" className="text-base font-bold">{vi.review.scaleTitle}</h3>
        {p.sourceKey ? (
          <Badge tone={p.sourceKey === 'mock' ? 'confirm' : 'accent'}>{vi.review.sourceLabel[p.sourceKey]}</Badge>
        ) : null}
        <p className="text-sm text-ink">
          {p.mmPerPx !== null ? vi.review.scaleUsing(p.mmPerPx) : vi.review.scaleUnknown}
        </p>
        {p.scaleAssumed ? <p className="text-sm text-warn-ink">{vi.review.scaleAssumed}</p> : null}
        <NumberInput
          id="ceiling-input"
          label={vi.review.ceilingLabel}
          value={project.ceiling_height_mm / 1000}
          min={2}
          max={10}
          hint={ceilingAssumed ? vi.review.ceilingAssumed : undefined}
          onCommit={(m) =>
            p.onPlanEdit((plan) => ({
              ...plan,
              project: {
                ...plan.project,
                ceiling_height_mm: Math.round(m * 1000),
                assumed_fields: plan.project.assumed_fields.filter((f) => f !== 'ceiling_height_mm'),
              },
            }))
          }
        />
        <p className="text-sm text-ink-soft">
          {vi.review.northLabel}: {project.north_deg}°
        </p>
      </section>

      <section aria-labelledby="calib-title" className="flex flex-col gap-2 text-sm text-ink-soft">
        <h3 id="calib-title" className="text-base font-bold text-ink">{vi.review.calibrateTitle}</h3>
        <p>{vi.review.calibrateHelp}</p>
      </section>
    </div>
  );
}

function RoomEditor(p: PlanInspectorProps & { roomId: string }) {
  const room = p.floor.rooms.find((r) => r.id === p.roomId);
  if (!room) return <p className="text-ink-soft">{vi.review.selectionNone}</p>;
  const review = needsReview(room);
  return (
    <div className="flex flex-col gap-4">
      <Header title={vi.review.selectionTitle.room} id={room.id} review={review} onDeselect={() => p.onSelect(null)} />
      <RoomNameField name={room.name} onCommit={(name) => p.onFloorEdit((f) => setRoom(f, room.id, { name }))} />
      <SelectField
        id="room-type"
        label={vi.review.roomType}
        value={room.type}
        options={ROOM_TYPE_ORDER.map((code) => ({ value: code, label: vi.plan.roomTypes[code] ?? code }))}
        onChange={(e) => p.onFloorEdit((f) => setRoom(f, room.id, { type: e.target.value as RoomType }))}
      />
      <p className="text-sm text-ink">
        <span className="font-semibold">{vi.review.roomArea}:</span>{' '}
        {`${room.area_m2.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²`}
      </p>
      <p className="text-sm text-ink-soft">{vi.review.roomAreaHelp}</p>
      <ReviewActions review={review} onConfirm={() => p.onFloorEdit((f) => confirmElement(f, 'room', room.id))} />
      <AssumedNote el={room} />
    </div>
  );
}

function WallEditor(p: PlanInspectorProps & { wallId: string }) {
  const wall = p.floor.walls.find((w) => w.id === p.wallId);
  if (!wall) return <p className="text-ink-soft">{vi.review.selectionNone}</p>;
  const len = wallLength(wall);
  const review = needsReview(wall);
  const openings = (p.floor.openings ?? []).filter((o) => o.wall_id === wall.id);
  return (
    <div className="flex flex-col gap-4">
      <Header title={vi.review.selectionTitle.wall} id={wall.id} review={review} onDeselect={() => p.onSelect(null)} />

      <NumberInput
        id="wall-length"
        label={vi.review.wallLength}
        value={Math.round(len)}
        min={1}
        max={100000}
        onCommit={(v) => p.onFloorEdit((f) => setWallLength(f, wall.id, v))}
      />

      <fieldset className="flex flex-col gap-3">
        <legend className="text-sm font-semibold text-ink">{vi.review.wallStart} / {vi.review.wallEnd}</legend>
        <div className="grid grid-cols-2 gap-3">
          <PointFields label={vi.review.wallStart} point={wall.p1} idPrefix={`w1-${wall.id}`} onCommit={(pt) => p.onFloorEdit((f) => setWallPoint(f, wall.id, 0, pt))} />
          <PointFields label={vi.review.wallEnd} point={wall.p2} idPrefix={`w2-${wall.id}`} onCommit={(pt) => p.onFloorEdit((f) => setWallPoint(f, wall.id, 1, pt))} />
        </div>
      </fieldset>

      <div className="grid grid-cols-2 gap-3">
        <NumberInput
          id="wall-thickness"
          label={vi.review.wallThickness}
          value={wall.thickness_mm}
          min={50}
          max={600}
          onCommit={(v) => patchWall(p, wall, { thickness_mm: Math.round(v) })}
        />
        <SelectField
          id="wall-material"
          label={vi.review.wallMaterial}
          value={wall.material}
          options={Object.entries(vi.review.materialOptions).map(([value, label]) => ({ value, label }))}
          onChange={(e) => patchWall(p, wall, { material: e.target.value as PlanWall['material'] })}
        />
      </div>

      <ReviewActions review={review} onConfirm={() => p.onFloorEdit((f) => confirmElement(f, 'wall', wall.id))} />
      <AssumedNote el={wall} />

      <section aria-labelledby={`openings-${wall.id}`} className="flex flex-col gap-3 border-t border-line pt-4">
        <h3 id={`openings-${wall.id}`} className="text-base font-bold">{vi.review.wallOpenings}</h3>
        {openings.length === 0 ? <p className="text-sm text-ink-soft">{vi.review.openingNone}</p> : null}
        <ul className="flex flex-col gap-2">
          {openings.map((o) => (
            <li key={o.id}>
              <button
                type="button"
                onClick={() => p.onSelect({ kind: 'opening', id: o.id })}
                className="flex min-h-11 w-full items-center justify-between gap-3 rounded-control border border-line bg-surface px-3 text-left text-sm font-semibold hover:bg-surface-muted"
              >
                <span>{vi.review.openingKindOptions[o.kind]} · {vi.review.openingRoleOptions[o.role]}</span>
                <span className="tabular text-ink-soft">{Math.round(o.width_mm).toLocaleString('vi-VN')} mm</span>
              </button>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-2">
          <Button
            onClick={() => {
              const res = addOpening(p.floor, wall.id, 'cua_di');
              if (res) {
                p.onFloorEdit(() => res.floor);
                p.onSelect({ kind: 'opening', id: res.id });
              }
            }}
          >
            {vi.review.addDoor}
          </Button>
          <Button
            onClick={() => {
              const res = addOpening(p.floor, wall.id, 'cua_so');
              if (res) {
                p.onFloorEdit(() => res.floor);
                p.onSelect({ kind: 'opening', id: res.id });
              }
            }}
          >
            {vi.review.addWindow}
          </Button>
        </div>
      </section>

      <CalibrateBlock wallLength={len} onCalibrate={p.onCalibrate} />

      <Button
        variant="danger"
        onClick={() => {
          p.onFloorEdit((f) => deleteWall(f, wall.id));
          p.onSelect(null);
        }}
      >
        {vi.review.deleteWall}
      </Button>
    </div>
  );
}

function patchWall(p: PlanInspectorProps, wall: PlanWall, patch: Partial<PlanWall>) {
  p.onFloorEdit((f) => ({ ...f, walls: f.walls.map((w) => (w.id === wall.id ? { ...w, ...patch } : w)) }));
}

function OpeningEditor(p: PlanInspectorProps & { openingId: string }) {
  const opening = p.floor.openings?.find((o) => o.id === p.openingId);
  const wall = opening && p.floor.walls.find((w) => w.id === opening.wall_id);
  if (!opening || !wall) return <p className="text-ink-soft">{vi.review.selectionNone}</p>;
  const review = needsReview(opening);
  const position = projectAlongWall(wall, opening.center_mm);
  return (
    <div className="flex flex-col gap-4">
      <Header title={vi.review.selectionTitle.opening} id={opening.id} review={review} onDeselect={() => p.onSelect(null)} />
      <SelectField
        id="opening-kind"
        label={vi.review.openingKind}
        value={opening.kind}
        options={Object.entries(vi.review.openingKindOptions).map(([value, label]) => ({ value, label }))}
        onChange={(e) => {
          const kind = e.target.value as 'cua_di' | 'cua_so';
          const width = kind === 'cua_di' ? 900 : 1200;
          p.onFloorEdit((f) => setOpening(f, opening.id, { kind, width_mm: width, center_mm: openingCenterAt(wall, position, width) }));
        }}
      />
      <SelectField
        id="opening-role"
        label={vi.review.openingRole}
        value={opening.role}
        options={Object.entries(vi.review.openingRoleOptions).map(([value, label]) => ({ value, label }))}
        onChange={(e) => p.onFloorEdit((f) => setOpening(f, opening.id, { role: e.target.value as 'chinh' | 'phu' }))}
      />
      <NumberInput
        id="opening-width"
        label={vi.review.openingWidth}
        value={Math.round(opening.width_mm)}
        min={300}
        max={6000}
        onCommit={(w) => p.onFloorEdit((f) => setOpening(f, opening.id, { width_mm: w, center_mm: openingCenterAt(wall, position, w) }))}
      />
      <NumberInput
        id="opening-position"
        label={vi.review.openingPosition}
        value={Math.round(position)}
        min={0}
        max={Math.round(wallLength(wall))}
        onCommit={(d) => p.onFloorEdit((f) => setOpening(f, opening.id, { center_mm: openingCenterAt(wall, d, opening.width_mm) }))}
      />
      <ReviewActions review={review} onConfirm={() => p.onFloorEdit((f) => confirmElement(f, 'opening', opening.id))} />
      <Button
        variant="danger"
        onClick={() => {
          p.onFloorEdit((f) => deleteOpening(f, opening.id));
          p.onSelect(null);
        }}
      >
        {vi.review.deleteOpening}
      </Button>
    </div>
  );
}

function DimensionEditor(p: PlanInspectorProps & { dimId: string }) {
  const dim = p.floor.dimensions?.find((d) => d.id === p.dimId);
  if (!dim) return <p className="text-ink-soft">{vi.review.selectionNone}</p>;
  const review = needsReview(dim);
  return (
    <div className="flex flex-col gap-4">
      <Header title={vi.review.selectionTitle.dimension} id={dim.id} review={review} onDeselect={() => p.onSelect(null)} />
      <NumberInput
        id="dim-value"
        label={vi.review.dimValue}
        value={Math.round(dim.value_mm)}
        min={1}
        max={100000}
        hint={vi.review.dimHelp}
        onCommit={(v) => p.onFloorEdit((f) => setDimensionValue(f, dim.id, v))}
      />
      <ReviewActions review={review} onConfirm={() => p.onFloorEdit((f) => confirmElement(f, 'dimension', dim.id))} />
      <Button
        variant="danger"
        onClick={() => {
          p.onFloorEdit((f) => deleteDimension(f, dim.id));
          p.onSelect(null);
        }}
      >
        {vi.review.deleteDimension}
      </Button>
    </div>
  );
}

/** Hiệu chỉnh: nhập chiều dài thật của bức tường đang chọn, cả mặt bằng co giãn theo tỉ lệ đó. */
function CalibrateBlock({ wallLength: len, onCalibrate }: { wallLength: number; onCalibrate: (factor: number) => void }) {
  const [known, setKnown] = useState('');
  const [error, setError] = useState<string | null>(null);
  const apply = () => {
    const n = parseNumber(known);
    if (n === null || n <= 0 || len <= 0) {
      setError(vi.review.invalidNumber);
      return;
    }
    setError(null);
    onCalibrate(n / len);
    setKnown('');
  };
  return (
    <section aria-labelledby="calib-wall" className="flex flex-col gap-3 border-t border-line pt-4">
      <h3 id="calib-wall" className="text-base font-bold">{vi.review.calibrateTitle}</h3>
      <p className="text-sm text-ink-soft">{vi.review.calibrateHelp}</p>
      <TextField
        id="calib-length"
        label={vi.review.calibrateLength}
        inputMode="decimal"
        value={known}
        onChange={(e) => setKnown(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            apply();
          }
        }}
        error={error}
      />
      <Button onClick={apply} disabled={known.trim() === ''}>
        {vi.review.calibrateApply}
      </Button>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Tab: cảnh báo                                                      */
/* ------------------------------------------------------------------ */

function IssuesTab({
  rows,
  onJump,
  onToggleWarning,
  validationState,
  onRevalidate,
  validation,
}: {
  rows: IssueRow[];
  onJump: PlanInspectorProps['onJump'];
  onToggleWarning: PlanInspectorProps['onToggleWarning'];
  validationState: PlanInspectorProps['validationState'];
  onRevalidate: () => void;
  validation: PlanValidation | null;
}) {
  const groups: Array<{ id: IssueRow['group']; title: string }> = [
    { id: 'analysis', title: vi.review.issuesFromAnalysis },
    { id: 'review', title: vi.review.issuesFromReview },
    { id: 'validation', title: vi.review.issuesFromValidation },
  ];
  const hasAnalysis = rows.some((r) => r.group === 'analysis');
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2 text-sm">
        {validationState === 'running' ? <p className="text-ink-soft">{vi.review.validation.running}</p> : null}
        {validationState === 'failed' ? (
          <p className="font-medium text-danger">{vi.review.validation.failed}</p>
        ) : validation && validation.errors.length === 0 && validation.warnings.length === 0 ? (
          <p className="flex items-center gap-2 font-medium text-success">
            <CheckCircle2 className="size-5" aria-hidden="true" />
            {vi.review.validation.ok}
          </p>
        ) : validation ? (
          <p className="font-medium text-ink">
            {vi.review.validation.errors(validation.errors.length)} · {vi.review.validation.warnings(validation.warnings.length)}
          </p>
        ) : null}
        <div>
          <Button onClick={onRevalidate} disabled={validationState === 'running'} className="min-h-11">
            {vi.review.validation.retry}
          </Button>
        </div>
      </div>

      {!hasAnalysis ? <p className="text-sm text-ink-soft">{vi.review.issuesAnalysisMissing}</p> : null}

      {rows.length === 0 ? (
        <p className="text-ink-soft">{vi.review.issuesEmpty}</p>
      ) : (
        groups.map((g) => {
          const items = rows.filter((r) => r.group === g.id);
          if (items.length === 0) return null;
          return (
            <section key={g.id} aria-labelledby={`issues-${g.id}`} className="flex flex-col gap-2">
              <h3 id={`issues-${g.id}`} className="text-sm font-bold uppercase tracking-wide text-ink-soft">
                {g.title} ({items.length})
              </h3>
              <ul className="flex flex-col gap-2">
                {items.map((r) => (
                  <li key={r.key} className={cx('flex flex-col gap-2', r.confirmed ? 'opacity-60' : '')}>
                    <IssueItem row={r} onJump={onJump} />
                    {r.warningId !== undefined ? (
                      <button
                        type="button"
                        aria-pressed={r.confirmed === true}
                        onClick={() => onToggleWarning(r.warningId!, !r.confirmed)}
                        className="inline-flex min-h-11 w-fit items-center gap-2 rounded-control border border-line-strong bg-surface px-3 text-sm font-semibold text-ink hover:bg-surface-muted"
                      >
                        {r.confirmed ? vi.review.warnings.unconfirm : vi.review.warnings.confirm}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          );
        })
      )}
    </div>
  );
}

function IssueItem({ row, onJump }: { row: IssueRow; onJump: PlanInspectorProps['onJump'] }) {
  const Icon = row.severity === 'info' ? CheckCircle2 : AlertTriangle;
  const tone = row.severity === 'error' ? 'text-danger' : row.severity === 'warning' ? 'text-warn-ink' : 'text-wifi-ink';
  const body = (
    <span className="flex items-start gap-2">
      <Icon className={cx('mt-0.5 size-5 shrink-0', tone)} aria-hidden="true" />
      <span className="min-w-0 text-left text-sm text-ink wrap-anywhere">{row.text}</span>
    </span>
  );
  if (!row.jump) {
    return <div className="rounded-control border border-line bg-surface px-3 py-2.5">{body}</div>;
  }
  const jump = row.jump;
  return (
    <button
      type="button"
      onClick={() => onJump(jump)}
      className="flex min-h-11 w-full flex-col items-start gap-1 rounded-control border border-line bg-surface px-3 py-2.5 hover:bg-surface-muted"
    >
      {body}
      <span className="pl-7 text-sm font-semibold text-accent-ink">{vi.review.jumpTo}</span>
    </button>
  );
}

/* ------------------------------------------------------------------ */
/* Tab: danh sách phần tử (cũng là đường đi bằng bàn phím)            */
/* ------------------------------------------------------------------ */

function ListTab(p: PlanInspectorProps) {
  const f = p.floor;
  const groups: Array<{ title: string; items: Array<{ id: string; label: string; kind: 'room' | 'wall' | 'opening' | 'dimension' }> }> = [
    {
      title: vi.review.listRooms,
      items: f.rooms.map((r) => ({ id: r.id, kind: 'room', label: r.name })),
    },
    {
      title: vi.review.listWalls,
      items: f.walls.map((w) => ({ id: w.id, kind: 'wall', label: `${w.id} · ${Math.round(wallLength(w)).toLocaleString('vi-VN')} mm` })),
    },
    {
      title: vi.review.listOpenings,
      items: (f.openings ?? []).map((o) => ({ id: o.id, kind: 'opening', label: `${vi.review.openingKindOptions[o.kind]} · ${o.id}` })),
    },
    {
      title: vi.review.listDimensions,
      items: (f.dimensions ?? []).map((d) => ({ id: d.id, kind: 'dimension', label: `${d.id} · ${Math.round(d.value_mm).toLocaleString('vi-VN')} mm` })),
    },
  ];
  const total = groups.reduce((n, g) => n + g.items.length, 0);
  if (total === 0) return <p className="text-ink-soft">{vi.review.listEmpty}</p>;
  return (
    <div className="flex flex-col gap-5">
      {groups.map((g) =>
        g.items.length === 0 ? null : (
          <section key={g.title} aria-labelledby={`list-${g.title}`} className="flex flex-col gap-2">
            <h3 id={`list-${g.title}`} className="text-sm font-bold text-ink-soft">
              {g.title} ({g.items.length})
            </h3>
            <ul className="flex flex-col gap-1.5">
              {g.items.map((it) => {
                const el = f.rooms.find((r) => r.id === it.id) ?? f.walls.find((w) => w.id === it.id) ?? f.openings?.find((o) => o.id === it.id) ?? f.dimensions?.find((d) => d.id === it.id);
                const review = el ? needsReview(el) : false;
                return (
                  <li key={it.id}>
                    <button
                      type="button"
                      onClick={() => p.onSelect({ kind: it.kind, id: it.id })}
                      aria-pressed={p.selection?.id === it.id}
                      className={cx(
                        'flex min-h-11 w-full items-center justify-between gap-2 rounded-control border px-3 text-left text-sm',
                        p.selection?.id === it.id ? 'border-accent bg-accent-soft text-accent-ink' : 'border-line bg-surface hover:bg-surface-muted',
                      )}
                    >
                      <span className="min-w-0 font-semibold wrap-anywhere">{it.label}</span>
                      {review ? <Badge tone="confirm" className="shrink-0">{vi.review.needsReviewBadge}</Badge> : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ),
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Thành phần dùng chung                                               */
/* ------------------------------------------------------------------ */

function Header({ title, id, review, onDeselect }: { title: string; id: string; review: boolean; onDeselect: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <h3 className="text-lg font-bold">{title}</h3>
        <span className="text-sm text-ink-soft tabular wrap-anywhere">{id}</span>
        {review ? <Badge tone="confirm">{vi.review.needsReviewBadge}</Badge> : null}
      </div>
      <Button variant="ghost" onClick={onDeselect} className="px-2">
        {vi.review.deselect}
      </Button>
    </div>
  );
}

function ReviewActions({ review, onConfirm }: { review: boolean; onConfirm: () => void }) {
  if (!review) return null;
  return (
    <div className="flex flex-col gap-2 rounded-card border border-plan-confirm-stroke/40 bg-plan-confirm/30 p-3">
      <p className="text-sm font-semibold text-plan-confirm-ink">{vi.review.lowConfidence}</p>
      <Button onClick={onConfirm} icon={<CheckCircle2 className="size-5" />}>
        {vi.review.confirm}
      </Button>
    </div>
  );
}

function AssumedNote({ el }: { el: { assumed_fields?: string[] } }) {
  if (!hasAssumed(el)) return null;
  const labels = (el.assumed_fields ?? []).map((f) => vi.review.fieldsList[f] ?? f).join(', ');
  return <p className="text-sm text-warn-ink">{vi.review.assumedNote(labels)}</p>;
}

function PointFields({ label, point, idPrefix, onCommit }: { label: string; point: Point; idPrefix: string; onCommit: (p: Point) => void }) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-semibold text-ink">{label}</span>
      <NumberInput id={`${idPrefix}-x`} label={vi.review.coordX} value={Math.round(point[0])} onCommit={(x) => onCommit([x, point[1]])} />
      <NumberInput id={`${idPrefix}-y`} label={vi.review.coordY} value={Math.round(point[1])} onCommit={(y) => onCommit([point[0], y])} />
    </div>
  );
}

/** Tên phòng: giữ chữ đang gõ, áp dụng khi rời ô hoặc Enter; nạp lại từ mặt bằng khi khóa đồng bộ đổi. */
function RoomNameField({ name, onCommit }: { name: string; onCommit: (name: string) => void }) {
  const syncKey = useContext(SyncContext);
  const [draft, setDraft] = useState(name);
  useEffect(() => {
    setDraft(name);
  }, [name, syncKey]);
  return (
    <TextField
      id="room-name"
      label={vi.review.roomName}
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => {
        const next = draft.trim();
        if (next && next !== name) onCommit(next);
        else setDraft(name);
      }}
      onKeyDown={commitOnEnter}
      maxLength={80}
    />
  );
}

/** Ô số: giữ chữ đang gõ, chỉ áp dụng khi rời ô hoặc bấm Enter. Nạp lại khi giá trị hoặc khóa đồng bộ đổi. */
function NumberInput({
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
  min?: number;
  max?: number;
  hint?: string;
  onCommit: (n: number) => void;
}) {
  const syncKey = useContext(SyncContext);
  const [draft, setDraft] = useState(formatNumber(value));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setDraft(formatNumber(value));
    setError(null);
  }, [value, syncKey]);

  const commit = () => {
    const n = parseNumber(draft);
    if (n === null) {
      setError(vi.review.invalidNumber);
      return;
    }
    if ((min !== undefined && n < min) || (max !== undefined && n > max)) {
      setError(min !== undefined && max !== undefined ? vi.review.rangeNumber(min, max) : vi.review.invalidNumber);
      return;
    }
    setError(null);
    if (n !== value) onCommit(n);
  };

  return (
    <TextField
      id={id}
      label={label}
      inputMode="decimal"
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={commitOnEnter}
      hint={hint}
      error={error}
    />
  );
}

function commitOnEnter(e: KeyboardEvent<HTMLInputElement>) {
  if (e.key === 'Enter') {
    e.preventDefault();
    e.currentTarget.blur();
  }
}

/** Đổi số thập phân kiểu Việt (dấu phẩy) hoặc dấu chấm; bỏ dấu phân cách hàng nghìn. */
export function parseNumber(raw: string): number | null {
  let s = raw.trim().replace(/\s/g, '');
  if (s === '') return null;
  if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, '');
  s = s.replace(',', '.');
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

function formatNumber(v: number): string {
  if (!Number.isFinite(v)) return '';
  return String(Math.round(v * 100) / 100).replace('.', ',');
}
