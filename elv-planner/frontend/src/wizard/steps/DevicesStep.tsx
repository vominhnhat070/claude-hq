import { useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Check, Loader2, RefreshCw, Save } from 'lucide-react';
import { ApiError, errorMessage } from '../../api/client';
import { proposalApi, projectsApi } from '../../api/endpoints';
import type { Device, DeviceWarning, DeviceIssue, PlanDoc, Point, ProjectDetail } from '../../api/types';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../../components/States';
import { useToast } from '../../components/Toast';
import { vi } from '../../i18n/vi';
import {
  asCameraType,
  buildDesign,
  countByType,
  GRID_MM,
  makeDevice,
  mergeWithLocked,
  pickDeviceAt,
  planFingerprint,
  relocated,
  roomAt,
  savedDevices,
  snapMm,
  withDirection,
} from '../../lib/devices';
import { DEFAULT_LAYERS, DevicePlan, HIT_PX, type Layers, type PlanMode } from './DevicePlan';
import { DeviceInspector } from './DeviceInspector';
import { DeviceTable } from './DeviceTable';

/* ------------------------------------------------------------------ */
/* Lịch sử hoàn tác: mỗi thao tác rời rạc là một bước; một lần kéo là một bước. */
/* ------------------------------------------------------------------ */

interface HistState {
  present: Device[];
  past: Device[][];
  future: Device[][];
  /** Tăng sau mỗi thay đổi. Kiểm tra lỗi chạy theo số này. */
  version: number;
}

type HistAction =
  | { type: 'replace'; list: Device[] }
  | { type: 'live'; fn: (list: Device[]) => Device[] }
  | { type: 'edit'; fn: (list: Device[]) => Device[] }
  | { type: 'end'; base: Device[] }
  | { type: 'undo' }
  | { type: 'redo' };

const HISTORY_LIMIT = 100;

function histReducer(state: HistState, action: HistAction): HistState {
  switch (action.type) {
    case 'replace':
      return { present: action.list, past: [], future: [], version: state.version + 1 };
    case 'live': {
      const next = action.fn(state.present);
      if (next === state.present) return state;
      return { ...state, present: next, version: state.version + 1 };
    }
    case 'edit': {
      const next = action.fn(state.present);
      if (next === state.present) return state;
      return { present: next, past: [...state.past.slice(-(HISTORY_LIMIT - 1)), state.present], future: [], version: state.version + 1 };
    }
    case 'end': {
      if (action.base === state.present) return state;
      return { ...state, past: [...state.past.slice(-(HISTORY_LIMIT - 1)), action.base], future: [], version: state.version + 1 };
    }
    case 'undo': {
      if (state.past.length === 0) return state;
      const prev = state.past[state.past.length - 1];
      return { present: prev, past: state.past.slice(0, -1), future: [state.present, ...state.future], version: state.version + 1 };
    }
    case 'redo': {
      if (state.future.length === 0) return state;
      const [next, ...rest] = state.future;
      return { present: next, past: [...state.past, state.present], future: rest, version: state.version + 1 };
    }
  }
}

/* ------------------------------------------------------------------ */
/* Lưu dấu vân tay mặt bằng đã áp dụng (để biết phương án có còn khớp mặt bằng).   */
/* ------------------------------------------------------------------ */

const fpKey = (projectId: number) => `elv-planner:design-fp:${projectId}`;

function readFingerprint(projectId: number): string | null {
  try {
    return window.localStorage.getItem(fpKey(projectId));
  } catch {
    return null;
  }
}

function writeFingerprint(projectId: number, fp: string): void {
  try {
    window.localStorage.setItem(fpKey(projectId), fp);
  } catch {
    // Trình duyệt chặn bộ nhớ cục bộ: bỏ qua, chỉ mất cảnh báo "cần đề xuất lại".
  }
}

interface ValidationState {
  /** Phiên bản danh sách đã được kiểm tra thành công. */
  validatedVersion: number;
  /** Phiên bản có lần kiểm tra lỗi gần nhất (mạng). */
  failedVersion: number;
  errors: DeviceIssue[];
  warnings: DeviceWarning[];
}

/** Gộp các thao tác liên tiếp trước khi gọi kiểm tra lỗi (ms). */
const VALIDATE_DEBOUNCE_MS = 400;

interface DevicesStepProps {
  project: ProjectDetail;
  onSaved: (project: ProjectDetail) => void;
}

/** Bước 3. Nếu chưa có mặt bằng thì hiện hướng dẫn quay lại bước 1. */
export function DevicesStep({ project, onSaved }: DevicesStepProps) {
  const plan = project.plan as unknown as PlanDoc | null;
  if (!plan || !Array.isArray(plan.floors) || plan.floors.length === 0) {
    return (
      <EmptyBlock
        title={vi.step3.noPlanTitle}
        body={vi.step3.noPlanBody}
        action={
          <Link
            to={`/projects/${project.id}/steps/1`}
            className="inline-flex min-h-11 items-center justify-center rounded-control bg-accent px-4 font-semibold text-white hover:bg-accent-hover"
          >
            {vi.step3.backToUpload}
          </Link>
        }
      />
    );
  }
  // Khóa theo thời điểm cập nhật: sau khi áp dụng (dự án đổi), bộ soạn thảo dựng lại từ dữ liệu đã lưu.
  return <DevicesEditor key={`${project.id}:${project.updated_at}`} project={project} plan={plan} onSaved={onSaved} />;
}

function DevicesEditor({ project, plan, onSaved }: { project: ProjectDetail; plan: PlanDoc; onSaved: (p: ProjectDetail) => void }) {
  const toast = useToast();
  const [hist, dispatch] = useReducer(histReducer, { present: [], past: [], future: [], version: 0 });
  const histRef = useRef(hist);
  histRef.current = hist;
  const devices = hist.present;

  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const [loadError, setLoadError] = useState<{ message: string; noPlan: boolean } | null>(null);
  const [busy, setBusy] = useState<null | 'regen' | 'apply'>(null);
  const [baseline, setBaseline] = useState<Device[] | null>(null);
  const [meta, setMeta] = useState<{ warnings: DeviceWarning[]; assumptions: string[] }>({ warnings: [], assumptions: [] });
  const [hasSaved, setHasSaved] = useState(false);
  const [storedFp, setStoredFp] = useState<string | null>(null);
  const [proposalFp, setProposalFp] = useState<string | null>(null);
  const [validation, setValidation] = useState<ValidationState>({ validatedVersion: -1, failedVersion: -1, errors: [], warnings: [] });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [floorIndex, setFloorIndex] = useState(0);
  const [layers, setLayers] = useState<Layers>(DEFAULT_LAYERS);
  const [snap, setSnap] = useState(true);
  const [mode, setMode] = useState<PlanMode>('select');
  const [confirmRegen, setConfirmRegen] = useState(false);
  const [applyError, setApplyError] = useState<string | null>(null);

  const dragBaseRef = useRef<Device[] | null>(null);
  const validateSeq = useRef(0);
  const started = useRef(false);

  const floorIdx = Math.min(floorIndex, plan.floors.length - 1);
  const floorOf = (id: string) => plan.floors.find((f) => f.id === id);
  const currentFp = useMemo(() => planFingerprint(plan), [plan]);

  const edited = baseline !== null && devices !== baseline;
  // Phương án đã lưu không còn khớp mặt bằng: mặt bằng đã đổi sau khi áp dụng và chưa đề xuất lại.
  const stale = hasSaved && storedFp !== null && storedFp !== currentFp && proposalFp !== currentFp;

  const issues = useMemo(() => {
    const m = new Map<string, string[]>();
    for (const e of validation.errors) {
      if (e.device_id) m.set(e.device_id, [...(m.get(e.device_id) ?? []), e.message]);
    }
    return m;
  }, [validation.errors]);
  const generalErrors = validation.errors.filter((e) => !e.device_id);

  const upToDate = validation.validatedVersion === hist.version;
  const validationFailed = validation.failedVersion === hist.version && !upToDate;
  const canApply =
    phase === 'ready' && busy === null && !stale && upToDate && !validationFailed && validation.errors.length === 0 && devices.length > 0;

  const selected = selectedId ? devices.find((d) => d.id === selectedId) ?? null : null;
  const selectedIssues = selected ? issues.get(selected.id) ?? [] : [];
  const counts = countByType(devices);
  const assumedTotal = devices.filter((d) => d.assumed).length;

  /* ---------- Tải và đề xuất ---------- */

  const runValidate = async () => {
    const snapshot = histRef.current;
    const seq = ++validateSeq.current;
    try {
      const res = await proposalApi.validate(project.id, snapshot.present);
      if (seq !== validateSeq.current) return;
      setValidation({ validatedVersion: snapshot.version, failedVersion: -1, errors: res.errors, warnings: res.warnings });
    } catch {
      if (seq !== validateSeq.current) return;
      setValidation((v) => ({ ...v, failedVersion: snapshot.version }));
    }
  };

  const regenerate = async (initial: boolean) => {
    if (initial) setPhase('loading');
    else setBusy('regen');
    try {
      const p = await proposalApi.propose(project.id);
      const current = histRef.current.present;
      const merged = mergeWithLocked(initial ? [] : current.filter((d) => d.locked), p.devices);
      if (initial) {
        dispatch({ type: 'replace', list: merged });
      } else {
        dispatch({ type: 'edit', fn: () => merged });
      }
      setBaseline(merged);
      setMeta({ warnings: p.warnings, assumptions: p.assumptions });
      setProposalFp(currentFp);
      setSelectedId((prev) => (prev && merged.some((d) => d.id === prev) ? prev : null));
      setApplyError(null);
      setPhase('ready');
    } catch (err) {
      const message = errorMessage(err) || vi.step3.failed;
      if (initial) {
        setLoadError({ message, noPlan: err instanceof ApiError && err.status === 409 });
        setPhase('error');
      } else {
        toast.show(message, 'error');
      }
    } finally {
      if (!initial) setBusy(null);
    }
  };

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    setStoredFp(readFingerprint(project.id));
    const saved = savedDevices(project.design);
    if (saved) {
      // Đã có phương án được áp dụng: hiện đúng phương án đó. Cảnh báo lấy từ đề xuất hiện tại (không ghi đè).
      setHasSaved(true);
      dispatch({ type: 'replace', list: saved });
      setBaseline(saved);
      setPhase('ready');
      proposalApi
        .propose(project.id)
        .then((p) => setMeta({ warnings: p.warnings, assumptions: p.assumptions }))
        .catch(() => undefined);
    } else {
      void regenerate(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Kiểm tra lỗi cứng sau mỗi thay đổi, gộp các thao tác liên tiếp (400 ms).
  useEffect(() => {
    if (phase !== 'ready') return;
    const t = window.setTimeout(() => void runValidate(), VALIDATE_DEBOUNCE_MS);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hist.version, phase]);

  // Bỏ chọn khi thiết bị đã bị xóa (qua hoàn tác hoặc đề xuất lại).
  useEffect(() => {
    if (selectedId && !devices.some((d) => d.id === selectedId)) setSelectedId(null);
  }, [devices, selectedId]);

  /* ---------- Chỉnh sửa ---------- */

  const edit = (fn: (list: Device[]) => Device[]) => dispatch({ type: 'edit', fn });
  const live = (fn: (list: Device[]) => Device[]) => dispatch({ type: 'live', fn });
  const mapOne = (id: string, fn: (d: Device) => Device) => (list: Device[]) => list.map((d) => (d.id === id ? fn(d) : d));

  const onDragStart = () => {
    dragBaseRef.current = histRef.current.present;
  };
  const onDragEnd = () => {
    const base = dragBaseRef.current;
    dragBaseRef.current = null;
    if (base) dispatch({ type: 'end', base });
  };

  /** Đổi vị trí hoặc hướng trong lúc kéo: không ghi lịch sử cho đến khi thả. */
  const onLiveChange = (id: string, patch: Partial<Pick<Device, 'x' | 'y' | 'direction_deg'>>) => {
    const d = histRef.current.present.find((x) => x.id === id);
    if (!d) return;
    if (patch.x !== undefined && patch.y !== undefined) {
      const f = floorOf(d.floor_id);
      live(mapOne(id, (x) => relocated(x, f, patch.x!, patch.y!)));
    }
    if (patch.direction_deg !== undefined) {
      const deg = patch.direction_deg;
      live(mapOne(id, (x) => withDirection(x, deg)));
    }
  };

  const onNudge = (id: string, dx: number, dy: number) => {
    const d = histRef.current.present.find((x) => x.id === id);
    if (!d) return;
    const f = floorOf(d.floor_id);
    edit(mapOne(id, (x) => relocated(x, f, x.x + dx, x.y + dy)));
  };

  const onTapEmpty = (world: Point, zoom: number) => {
    const f = plan.floors[floorIdx];
    const cur = histRef.current.present;
    if (mode === 'select') {
      // Chạm gần thiết bị (trong vùng chạm 44 px) thì chọn thiết bị đó; còn lại bỏ chọn.
      const hit = pickDeviceAt(world, cur.filter((d) => d.floor_id === f.id), HIT_PX / zoom);
      setSelectedId(hit ? hit.id : null);
      return;
    }
    const at: Point = snap ? snapMm(world, GRID_MM) : world;
    const room = roomAt(f, at);
    const d = makeDevice(cur, mode, f, at, room);
    edit((list) => [...list, d]);
    setSelectedId(d.id);
  };

  const deleteSelected = () => {
    if (!selectedId) return;
    const id = selectedId;
    edit((list) => list.filter((d) => d.id !== id));
    setSelectedId(null);
  };

  const undo = () => dispatch({ type: 'undo' });
  const redo = () => dispatch({ type: 'redo' });

  // Phím tắt: Ctrl+Z / Ctrl+Y hoàn tác, Delete/Backspace xóa thiết bị đang chọn. Không áp dụng khi đang gõ ô nhập.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      // Ô chữ, ô số, ô chọn: để trình duyệt xử lý phím. Ô tick, nút, vùng vẽ: vẫn áp dụng phím tắt.
      const textEntry = t instanceof HTMLInputElement && !['checkbox', 'radio', 'button'].includes(t.type);
      const typing = textEntry || t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement || !!t?.isContentEditable;
      if (typing) return;
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      if (mod && key === 'z' && !e.shiftKey) {
        e.preventDefault();
        dispatch({ type: 'undo' });
      } else if (mod && (key === 'y' || (key === 'z' && e.shiftKey))) {
        e.preventDefault();
        dispatch({ type: 'redo' });
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && selectedId) {
        e.preventDefault();
        deleteSelected();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, plan]);

  const onRegenerateClick = () => {
    if (edited) setConfirmRegen(true);
    else void regenerate(false);
  };

  const confirmRegenerate = () => {
    setConfirmRegen(false);
    void regenerate(false);
  };

  /* ---------- Áp dụng ---------- */

  const apply = async () => {
    if (!canApply) return;
    setBusy('apply');
    setApplyError(null);
    try {
      const present = histRef.current.present;
      const design = buildDesign({ plan, devices: present, buildingType: project.building_type, previous: project.design });
      const updated = await projectsApi.save(project.id, { design });
      writeFingerprint(project.id, currentFp);
      setStoredFp(currentFp);
      setHasSaved(true);
      setBaseline(present);
      toast.show(vi.step3.applied);
      onSaved(updated);
    } catch (err) {
      setApplyError(errorMessage(err) || vi.step3.applyFailed);
    } finally {
      setBusy(null);
    }
  };

  /* ---------- Hiển thị ---------- */

  const warningList = useMemo(() => {
    const seen = new Set<string>();
    const out: DeviceWarning[] = [];
    for (const w of [...meta.warnings, ...validation.warnings]) {
      const key = `${w.code}|${w.ref ?? ''}|${w.message}`;
      if (!seen.has(key)) {
        seen.add(key);
        out.push(w);
      }
    }
    return out;
  }, [meta.warnings, validation.warnings]);

  if (phase === 'loading') {
    return <LoadingBlock label={vi.step3.loading} />;
  }

  if (phase === 'error' && loadError) {
    return (
      <div className="flex flex-col gap-3">
        <ErrorBlock message={loadError.message || vi.step3.failed} onRetry={() => void regenerate(true)} />
        {loadError.noPlan ? (
          <Link to={`/projects/${project.id}/steps/1`} className="inline-flex min-h-11 w-fit items-center font-semibold text-accent-ink hover:underline">
            {vi.step3.backToUpload}
          </Link>
        ) : null}
      </div>
    );
  }

  const statusTone = stale ? 'stale' : validationFailed ? 'failed' : !upToDate ? 'checking' : validation.errors.length > 0 ? 'errors' : 'ok';

  return (
    <div className="flex flex-col gap-6">
      {/* Tóm tắt và thao tác */}
      <section aria-labelledby="step3-summary" className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card ring-1 ring-line sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <h2 id="step3-summary" className="text-base font-bold">
              {vi.step3.summary.title}: <span className="tabular">{vi.step3.summary.total(devices.length)}</span>
            </h2>
            <ul className="mt-2 flex flex-wrap gap-2" aria-label={vi.step3.summary.title}>
              <CountChip tone="camera" label={vi.step3.summary.dome} value={counts.camera_dome} />
              <CountChip tone="camera" label={vi.step3.summary.body} value={counts.camera_body} />
              <CountChip tone="wifi" label={vi.step3.summary.ap} value={counts.ap} />
              <CountChip tone="neutral" label={vi.step3.summary.rack} value={counts.rack} />
              {assumedTotal > 0 ? <CountChip tone="confirm" label={vi.step3.summary.assumed} value={assumedTotal} /> : null}
            </ul>
          </div>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <Button
              onClick={onRegenerateClick}
              loading={busy === 'regen'}
              loadingLabel={vi.step3.regenerating}
              disabled={busy !== null && busy !== 'regen'}
              icon={<RefreshCw className="size-5" />}
              className="w-full sm:w-auto"
            >
              {vi.step3.regenerate}
            </Button>
            <Button
              variant="primary"
              onClick={() => void apply()}
              disabled={!canApply}
              loading={busy === 'apply'}
              loadingLabel={vi.step3.applying}
              icon={<Save className="size-5" />}
              className="w-full sm:w-auto"
            >
              {vi.step3.apply}
            </Button>
          </div>
        </div>

        <div role="status" aria-live="polite" className="flex flex-col gap-2 text-sm">
          {statusTone === 'stale' ? (
            <p className="flex items-start gap-2 rounded-control bg-warn-soft p-3 font-semibold text-warn-ink">
              <AlertTriangle className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
              <span>
                {vi.step3.staleTitle} {vi.step3.staleBody}
              </span>
            </p>
          ) : null}
          {statusTone === 'failed' ? (
            <p className="flex flex-wrap items-center gap-3 font-semibold text-danger">
              <span>{vi.step3.validationFailed}</span>
              <Button onClick={() => void runValidate()} className="min-h-11">
                {vi.step3.checkAgain}
              </Button>
            </p>
          ) : null}
          {statusTone === 'checking' ? (
            <p className="flex items-center gap-2 text-ink-soft">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              {vi.step3.validating}
            </p>
          ) : null}
          {statusTone === 'errors' ? (
            <p className="flex items-center gap-2 font-semibold text-danger">
              <AlertTriangle className="size-4 shrink-0" aria-hidden="true" />
              {vi.step3.validationErrors(validation.errors.length)}
            </p>
          ) : null}
          {statusTone === 'ok' && devices.length > 0 ? (
            <p className="flex items-center gap-2 text-success">
              <Check className="size-4 shrink-0" aria-hidden="true" />
              {vi.step3.validationOk}
            </p>
          ) : null}
          {hasSaved && !edited && !stale ? <p className="text-ink-soft">{vi.step3.savedNote}</p> : null}
          {!hasSaved ? <p className="text-ink-soft">{vi.step3.unsavedNote}</p> : null}
          {applyError ? (
            <p role="alert" className="rounded-control bg-camera-soft p-3 font-semibold text-camera-ink">
              {applyError}
            </p>
          ) : null}
          {generalErrors.length > 0 ? (
            <ul className="flex flex-col gap-1 text-danger">
              {generalErrors.map((e) => (
                <li key={e.code + e.message}>{e.message}</li>
              ))}
            </ul>
          ) : null}
        </div>
      </section>

      {/* Cảnh báo và giả định (từ API, không phải ràng buộc cứng) */}
      <section aria-labelledby="step3-warnings" className="grid gap-4 md:grid-cols-2">
        <div className="rounded-card bg-surface p-4 ring-1 ring-line">
          <h2 id="step3-warnings" className="text-base font-bold">
            {vi.step3.warnings.title} ({warningList.length})
          </h2>
          {warningList.length === 0 ? (
            <p className="mt-2 text-ink-soft">{vi.step3.warnings.none}</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-2">
              {warningList.map((w) => (
                <li key={`${w.code}|${w.ref ?? ''}|${w.message}`} className="flex items-start gap-2 text-sm">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn-ink" aria-hidden="true" />
                  <span className="wrap-anywhere">{w.message}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded-card bg-surface p-4 ring-1 ring-line">
          <h2 className="text-base font-bold">{vi.step3.warnings.assumptionsTitle}</h2>
          {meta.assumptions.length === 0 ? (
            <p className="mt-2 text-ink-soft">{vi.step3.warnings.assumptionsNone}</p>
          ) : (
            <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-5 text-sm">
              {meta.assumptions.map((a) => (
                <li key={a} className="wrap-anywhere">
                  {a}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Bảng phương án: đọc trước khi vẽ */}
      <section aria-labelledby="step3-table-title" className="flex flex-col gap-3">
        <h2 id="step3-table-title" className="text-lg font-bold">
          {vi.step3.table.caption}
        </h2>
        {devices.length === 0 ? (
          <p className="rounded-card border border-dashed border-line-strong bg-surface px-4 py-6 text-center text-ink-soft">{vi.step3.empty}</p>
        ) : (
          <DeviceTable devices={devices} floors={plan.floors} selectedId={selectedId} issues={issues} onSelect={(id) => {
            const d = devices.find((x) => x.id === id);
            if (d) {
              const idx = plan.floors.findIndex((f) => f.id === d.floor_id);
              if (idx >= 0) setFloorIndex(idx);
            }
            setSelectedId(id);
          }} />
        )}
      </section>

      {/* Mặt bằng và ngăn chỉnh sửa */}
      <section aria-labelledby="step3-plan-title" className="flex flex-col gap-3">
        <h2 id="step3-plan-title" className="text-lg font-bold">
          {vi.step3.plan.toolbar}
        </h2>
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
          <DevicePlan
            plan={plan}
            floorIndex={floorIdx}
            onFloorChange={setFloorIndex}
            devices={devices}
            selectedId={selectedId}
            issues={issues}
            layers={layers}
            onLayersChange={setLayers}
            snap={snap}
            onSnapChange={setSnap}
            mode={mode}
            onModeChange={setMode}
            canUndo={hist.past.length > 0}
            canRedo={hist.future.length > 0}
            onUndo={undo}
            onRedo={redo}
            onSelect={setSelectedId}
            onTapEmpty={onTapEmpty}
            onDragStart={onDragStart}
            onLiveChange={onLiveChange}
            onDragEnd={onDragEnd}
            onNudge={onNudge}
          />
          <div className="lg:sticky lg:top-4">
            <DeviceInspector
              device={selected}
              floors={plan.floors}
              errors={selectedIssues}
              onType={(type) => {
                if (selected) edit(mapOne(selected.id, (d) => asCameraType(d, type)));
              }}
              onFloor={(floorId) => {
                const f = floorOf(floorId);
                if (f && selected) edit(mapOne(selected.id, (d) => relocated(d, f, d.x, d.y)));
              }}
              onPosition={(x, y) => {
                if (!selected) return;
                const f = floorOf(selected.floor_id);
                edit(mapOne(selected.id, (d) => relocated(d, f, x, y)));
              }}
              onDirection={(deg) => {
                if (selected) edit(mapOne(selected.id, (d) => withDirection(d, deg)));
              }}
              onLock={(locked) => {
                if (selected) edit(mapOne(selected.id, (d) => ({ ...d, locked })));
              }}
              onDelete={deleteSelected}
              onClose={() => setSelectedId(null)}
            />
          </div>
        </div>
      </section>

      <p className="text-sm text-ink-soft">{vi.step3.applyHint}</p>

      <ConfirmDialog
        open={confirmRegen}
        title={vi.step3.regenConfirmTitle}
        body={vi.step3.regenConfirmBody}
        confirmLabel={vi.step3.regenConfirm}
        cancelLabel={vi.step3.cancel}
        onConfirm={confirmRegenerate}
        onCancel={() => setConfirmRegen(false)}
      />
    </div>
  );
}

function CountChip({ tone, label, value }: { tone: 'camera' | 'wifi' | 'confirm' | 'neutral'; label: string; value: number }) {
  return (
    <li className="contents">
      <Badge tone={tone}>
        <span>{label}</span>
        <span className="tabular font-bold">{value}</span>
      </Badge>
    </li>
  );
}
