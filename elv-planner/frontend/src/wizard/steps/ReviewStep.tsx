import { useEffect, useReducer, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Check, Grid3x3, Image as ImageIcon, Loader2, Magnet, MousePointer2, Pencil, Redo2, Ruler, Undo2 } from 'lucide-react';
import { ApiError, errorMessage } from '../../api/client';
import { filesApi, planApi, projectsApi } from '../../api/endpoints';
import type { PlanDoc, PlanFloor, PlanValidation, Point, ProjectAnalysis, ProjectDetail } from '../../api/types';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { EmptyBlock } from '../../components/States';
import { PlanCanvas, type BackgroundConfig, type FocusRequest, type Selection, type Tool } from '../../components/plan/PlanCanvas';
import { PlanInspector } from '../../components/plan/PlanInspector';
import { useToast } from '../../components/Toast';
import { vi } from '../../i18n/vi';
import { cx } from '../../lib/format';
import { addWall, deleteDimension, deleteOpening, deleteWall, reviewCount, scalePlan, updateFloor } from '../../lib/plan';

/* ------------------------------------------------------------------ */
/* Lịch sử hoàn tác: mỗi thay đổi rời rạc là một bước; kéo là một bước.  */
/* ------------------------------------------------------------------ */

interface HistState {
  present: PlanDoc;
  past: PlanDoc[];
  future: PlanDoc[];
  /** Tăng sau mỗi thay đổi, dùng để kích hoạt lưu tự động và kiểm tra. */
  version: number;
}

type HistAction =
  | { type: 'live'; fn: (p: PlanDoc) => PlanDoc }
  | { type: 'edit'; fn: (p: PlanDoc) => PlanDoc }
  | { type: 'end'; base: PlanDoc }
  | { type: 'undo' }
  | { type: 'redo' };

const HISTORY_LIMIT = 100;

function histReducer(state: HistState, action: HistAction): HistState {
  switch (action.type) {
    case 'live': {
      const next = action.fn(state.present);
      if (next === state.present) return state;
      return { ...state, present: next, version: state.version + 1 };
    }
    case 'edit': {
      const next = action.fn(state.present);
      if (next === state.present) return state;
      return {
        present: next,
        past: [...state.past.slice(-(HISTORY_LIMIT - 1)), state.present],
        future: [],
        version: state.version + 1,
      };
    }
    case 'end': {
      if (action.base === state.present) return state;
      return {
        ...state,
        past: [...state.past.slice(-(HISTORY_LIMIT - 1)), action.base],
        future: [],
        version: state.version + 1,
      };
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

interface ReviewStepProps {
  project: ProjectDetail;
}

/** Bước 2. Nếu dự án chưa có mặt bằng thì hiện hướng dẫn quay lại bước 1. */
export function ReviewStep({ project }: ReviewStepProps) {
  const plan = project.plan as unknown as PlanDoc | null;
  if (!plan || !Array.isArray(plan.floors) || plan.floors.length === 0) {
    return (
      <EmptyBlock
        title={vi.review.noPlan}
        body={vi.review.noPlanBody}
        action={
          <Link
            to={`/projects/${project.id}/steps/1`}
            className="inline-flex min-h-11 items-center justify-center rounded-control bg-accent px-4 font-semibold text-white hover:bg-accent-hover"
          >
            {vi.review.goUpload}
          </Link>
        }
      />
    );
  }
  // Khóa theo thời điểm cập nhật: khi dự án được tải lại (sau bước 1), bộ soạn thảo dựng lại từ dữ liệu mới.
  return (
    <ReviewEditor
      key={`${project.id}:${project.updated_at}`}
      projectId={project.id}
      initialPlan={plan}
      initialAnalysis={project.analysis}
    />
  );
}

type SaveState = { status: 'saved' | 'dirty' | 'saving' | 'error'; at?: string; message?: string };

function ReviewEditor({
  projectId,
  initialPlan,
  initialAnalysis,
}: {
  projectId: number;
  initialPlan: PlanDoc;
  initialAnalysis: ProjectAnalysis | null;
}) {
  const toast = useToast();
  const [hist, dispatch] = useReducer(histReducer, { present: initialPlan, past: [], future: [], version: 0 });
  const plan = hist.present;
  // Đọc giá trị mới nhất trong các trình xử lý sự kiện và bộ hẹn giờ.
  const latestRef = useRef(plan);
  latestRef.current = plan;

  const [floorIndex, setFloorIndex] = useState(0);
  const floorIdx = Math.min(floorIndex, plan.floors.length - 1);
  const floor: PlanFloor = plan.floors[floorIdx];

  const [tool, setTool] = useState<Tool>('select');
  const [selection, setSelection] = useState<Selection>(null);
  const [focus, setFocus] = useState<FocusRequest | null>(null);
  const [snapGrid, setSnapGrid] = useState(true);
  const [ortho, setOrtho] = useState(true);
  const [showGrid, setShowGrid] = useState(true);
  const [bgOn, setBgOn] = useState(true);
  const [bgOpacity, setBgOpacity] = useState(0.4);
  const [drawerOpen, setDrawerOpen] = useState(false);
  // Bản sao cục bộ của phân tích để phản hồi ngay. Mỗi thay đổi được gửi lên máy chủ; lỗi thì hoàn lại.
  const [meta, setMeta] = useState<ProjectAnalysis | null>(initialAnalysis);

  const [saveState, setSaveState] = useState<SaveState>({ status: 'saved' });
  const lastSavedRef = useRef<PlanDoc>(initialPlan);
  const savingRef = useRef(false);
  const pendingRef = useRef(false);
  const saveTimer = useRef<number | undefined>(undefined);
  const validateTimer = useRef<number | undefined>(undefined);
  const dragBaseRef = useRef<PlanDoc | null>(null);
  const [validation, setValidation] = useState<{ state: 'idle' | 'running' | 'failed'; data: PlanValidation | null }>({ state: 'idle', data: null });
  const sheetRef = useRef<HTMLElement>(null);

  // Chiều cao ngăn dưới (điện thoại) để khung điều hướng bước phía dưới không bị che.
  useEffect(() => {
    const el = sheetRef.current;
    if (!el) return;
    const apply = () => document.documentElement.style.setProperty('--plan-sheet-h', `${el.offsetHeight}px`);
    apply();
    const ro = new ResizeObserver(apply);
    ro.observe(el);
    return () => {
      ro.disconnect();
      document.documentElement.style.removeProperty('--plan-sheet-h');
    };
  }, []);

  // ---- Lưu tự động ----
  const saveNow = async () => {
    const snapshot = latestRef.current;
    if (snapshot === lastSavedRef.current) {
      setSaveState((s) => (s.status === 'saving' ? { status: 'saved', at: new Date().toISOString() } : s));
      return;
    }
    if (savingRef.current) {
      pendingRef.current = true;
      return;
    }
    savingRef.current = true;
    setSaveState({ status: 'saving' });
    try {
      await projectsApi.save(projectId, { plan: snapshot });
      lastSavedRef.current = snapshot;
      savingRef.current = false;
      if (latestRef.current !== snapshot || pendingRef.current) {
        pendingRef.current = false;
        setSaveState({ status: 'dirty' });
        window.clearTimeout(saveTimer.current);
        saveTimer.current = window.setTimeout(() => void saveNow(), 400);
      } else {
        setSaveState({ status: 'saved', at: new Date().toISOString() });
      }
    } catch (err) {
      savingRef.current = false;
      const message = err instanceof ApiError && err.status === 422 ? errorMessage(err) : vi.review.save.failed;
      setSaveState({ status: 'error', message });
    }
  };

  const runValidate = async () => {
    setValidation((v) => ({ ...v, state: 'running' }));
    try {
      const data = await planApi.validate(latestRef.current);
      setValidation({ state: 'idle', data });
    } catch {
      setValidation({ state: 'failed', data: null });
    }
  };

  // Mỗi thay đổi: đặt lịch lưu sau 800 ms và kiểm tra sau 1,2 s (gộp các thao tác liên tiếp).
  useEffect(() => {
    if (hist.version === 0) return;
    setSaveState((s) => (s.status === 'saving' ? s : { status: 'dirty' }));
    window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => void saveNow(), 800);
    window.clearTimeout(validateTimer.current);
    validateTimer.current = window.setTimeout(() => void runValidate(), 1200);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hist.version]);

  // Kiểm tra lần đầu khi mở bước.
  useEffect(() => {
    void runValidate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Rời bước khi còn thay đổi chưa lưu: lưu nốt, và cảnh báo khi đóng trang.
  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (latestRef.current !== lastSavedRef.current) {
        e.preventDefault();
        e.returnValue = vi.review.save.unsavedWarning;
      }
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload);
      window.clearTimeout(saveTimer.current);
      window.clearTimeout(validateTimer.current);
      if (latestRef.current !== lastSavedRef.current) {
        void projectsApi.save(projectId, { plan: latestRef.current }).catch(() => undefined);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // ---- Chỉnh sửa ----
  const editPlan = (fn: (p: PlanDoc) => PlanDoc) => dispatch({ type: 'edit', fn });
  const editFloor = (fn: (f: PlanFloor) => PlanFloor) => {
    const idx = floorIdx;
    dispatch({ type: 'edit', fn: (p) => updateFloor(p, idx, fn(p.floors[idx])) });
  };
  const onDragStart = () => {
    dragBaseRef.current = latestRef.current;
  };
  const onDragChange = (f: PlanFloor) => {
    const idx = floorIdx;
    dispatch({ type: 'live', fn: (p) => updateFloor(p, idx, f) });
  };
  const onDragEnd = () => {
    const base = dragBaseRef.current;
    dragBaseRef.current = null;
    if (base) dispatch({ type: 'end', base });
  };
  const onAddWall = (p1: Point, p2: Point) => {
    const idx = floorIdx;
    const res = addWall(latestRef.current.floors[idx], p1, p2, 200, 'gach');
    dispatch({ type: 'edit', fn: (p) => updateFloor(p, idx, res.floor) });
    setSelection({ kind: 'wall', id: res.id });
  };
  const deleteSelection = () => {
    if (!selection) return;
    if (selection.kind === 'wall') editFloor((f) => deleteWall(f, selection.id));
    else if (selection.kind === 'opening') editFloor((f) => deleteOpening(f, selection.id));
    else if (selection.kind === 'dimension') editFloor((f) => deleteDimension(f, selection.id));
    else return;
    setSelection(null);
  };
  const undo = () => dispatch({ type: 'undo' });
  const redo = () => dispatch({ type: 'redo' });

  const onJump = (t: { floorIndex: number; kind: 'room' | 'wall' | 'opening' | 'dimension'; id: string }) => {
    setFloorIndex(t.floorIndex);
    setSelection({ kind: t.kind, id: t.id });
    setFocus({ kind: t.kind, id: t.id, nonce: Date.now() + Math.random() });
    setDrawerOpen(false);
  };

  const onCalibrate = (factor: number) => {
    dispatch({ type: 'edit', fn: (p) => scalePlan(p, factor) });
    if (meta && meta.mm_per_px) {
      const nextMm = meta.mm_per_px * factor;
      const previous = meta;
      setMeta({ ...meta, mm_per_px: nextMm });
      projectsApi.save(projectId, { analysis: { mm_per_px: nextMm } }).catch(() => {
        setMeta(previous);
        toast.show(vi.review.warnings.saveFailed, 'error');
      });
    }
    toast.show(vi.review.calibrated(factor.toFixed(3).replace('.', ',')));
  };

  /** Xác nhận hoặc bỏ xác nhận một cảnh báo phân tích. Lưu lên máy chủ, lỗi thì hoàn lại trạng thái. */
  const onToggleWarning = (id: string, confirmed: boolean) => {
    if (!meta) return;
    const previous = meta;
    const warnings = meta.warnings.map((w) => (w.id === id ? { ...w, confirmed } : w));
    setMeta({ ...meta, warnings });
    const confirmedIds = warnings.filter((w) => w.confirmed).map((w) => w.id);
    projectsApi.save(projectId, { analysis: { confirmed_ids: confirmedIds } }).catch(() => {
      setMeta(previous);
      toast.show(vi.review.warnings.saveFailed, 'error');
    });
  };

  // Phím tắt. Quy tắc:
  //  - Đang gõ trong ô chữ/số (input kiểu văn bản, textarea): để trình duyệt xử lý Ctrl+Z, Ctrl+Y cho chữ.
  //  - Ở mọi nơi khác (kể cả ô chọn, ô tick, thanh trượt, nút): Ctrl+Z/Ctrl+Y hoàn tác/làm lại mặt bằng.
  //  - Delete/Backspace xóa phần tử đang chọn, trừ khi đang ở ô nhập hoặc ô chọn.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const textEntry = isTextEntry(target);
      const formControl = textEntry || target instanceof HTMLSelectElement || isOtherFormControl(target);
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      if (mod && !textEntry && key === 'z' && !e.shiftKey) {
        e.preventDefault();
        undo();
      } else if (mod && !textEntry && (key === 'y' || (key === 'z' && e.shiftKey))) {
        e.preventDefault();
        redo();
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && selection && !formControl) {
        e.preventDefault();
        deleteSelection();
      } else if (e.key === 'Escape' && !textEntry) {
        setSelection(null);
        setTool('select');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  // ---- Hiển thị ----
  const mmPerPx = meta?.mm_per_px ?? null;
  const background: BackgroundConfig | null =
    meta && meta.file_id && mmPerPx
      ? { url: filesApi.previewUrl(projectId, meta.file_id), mmPerPx, opacity: bgOpacity, visible: bgOn }
      : null;
  const issueCount = (meta?.warnings.filter((w) => !w.confirmed).length ?? 0) + plan.floors.reduce((n, f) => n + reviewCount(f), 0) +
    ((validation.data?.errors.length ?? 0) + (validation.data?.warnings.length ?? 0));
  const ceilingM = plan.project.ceiling_height_mm / 1000;
  const selectionLabel = selection ? `${vi.review.selectionTitle[selection.kind]} ${selection.id}` : null;

  return (
    <div className="flex flex-col gap-5 pb-16 md:pb-0">
      <header className="flex flex-col gap-2">
        <p className="max-w-3xl text-ink-soft">{vi.review.lead}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-ink">
          <span>{mmPerPx !== null ? vi.review.scaleUsing(mmPerPx) : vi.review.scaleUnknown}</span>
          <span className="text-ink-soft">·</span>
          <span>
            {vi.review.ceilingShort}: {ceilingM.toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m
          </span>
          {meta ? <Badge tone={meta.source === 'mock' ? 'confirm' : 'accent'}>{vi.review.sourceLabel[meta.source]}</Badge> : null}
          {meta?.scale_assumed ? <span className="text-warn-ink">{vi.review.scaleAssumed}</span> : null}
        </div>
        <SaveStatus state={saveState} onRetry={() => void saveNow()} />
      </header>

      <div role="group" aria-label={vi.review.floorTabs} className="flex flex-wrap gap-2">
        {plan.floors.map((f, i) => {
          const n = reviewCount(f);
          const active = i === floorIdx;
          return (
            <button
              key={f.id}
              type="button"
              aria-pressed={active}
              onClick={() => {
                setFloorIndex(i);
                setSelection(null);
              }}
              className={cx(
                'inline-flex min-h-11 items-center gap-2 rounded-control border px-4 text-base font-semibold',
                active ? 'border-accent bg-accent text-white' : 'border-line-strong bg-surface text-ink hover:bg-surface-muted',
              )}
            >
              {f.name}
              {n > 0 ? (
                <span className={cx('rounded-full px-2 py-0.5 text-sm', active ? 'bg-white/20' : 'bg-plan-confirm text-plan-confirm-ink')}>
                  {vi.review.floorReview(n)}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>

      <div role="toolbar" aria-label={vi.review.title} className="flex flex-wrap items-center gap-2">
        <ToolButton pressed={tool === 'select'} icon={<MousePointer2 className="size-5" />} onClick={() => setTool('select')}>
          {vi.review.tools.select}
        </ToolButton>
        <ToolButton pressed={tool === 'wall'} icon={<Pencil className="size-5" />} onClick={() => setTool(tool === 'wall' ? 'select' : 'wall')}>
          {vi.review.tools.wall}
        </ToolButton>
        <span className="mx-1 hidden h-8 w-px bg-line sm:block" aria-hidden="true" />
        <ToolButton disabled={hist.past.length === 0} icon={<Undo2 className="size-5" />} onClick={undo}>
          {vi.review.tools.undo}
        </ToolButton>
        <ToolButton disabled={hist.future.length === 0} icon={<Redo2 className="size-5" />} onClick={redo}>
          {vi.review.tools.redo}
        </ToolButton>
        <span className="mx-1 hidden h-8 w-px bg-line sm:block" aria-hidden="true" />
        <ToolButton pressed={showGrid} icon={<Grid3x3 className="size-5" />} onClick={() => setShowGrid((v) => !v)}>
          {vi.review.tools.grid}
        </ToolButton>
        <ToolButton pressed={snapGrid} icon={<Magnet className="size-5" />} onClick={() => setSnapGrid((v) => !v)}>
          {vi.review.tools.snap}
        </ToolButton>
        <ToolButton pressed={ortho} icon={<Ruler className="size-5" />} onClick={() => setOrtho((v) => !v)}>
          {vi.review.tools.ortho}
        </ToolButton>
        {background ? (
          <ToolButton pressed={bgOn} icon={<ImageIcon className="size-5" />} onClick={() => setBgOn((v) => !v)}>
            {vi.review.tools.background}
          </ToolButton>
        ) : null}
      </div>

      {background && bgOn ? (
        <label className="flex min-h-11 w-full max-w-md items-center gap-3 text-sm font-semibold text-ink">
          <span className="shrink-0">{vi.review.tools.opacity}</span>
          <input
            type="range"
            min={0.1}
            max={1}
            step={0.05}
            value={bgOpacity}
            onChange={(e) => setBgOpacity(Number(e.target.value))}
            className="h-11 w-full accent-accent"
          />
          <span className="w-12 shrink-0 text-right tabular text-ink-soft">{Math.round(bgOpacity * 100)}%</span>
        </label>
      ) : null}
      {!background ? <p className="text-sm text-ink-soft">{vi.review.tools.noBackground}</p> : null}
      {tool === 'wall' ? <p className="text-sm font-semibold text-accent-ink">{vi.review.tools.wallHint}</p> : null}

      <div className="flex flex-col gap-5 md:grid md:grid-cols-[minmax(0,1fr)_360px] md:items-start md:gap-4">
        <div className="-mx-4 sm:mx-0">
          <PlanCanvas
            floor={floor}
            selection={selection}
            tool={tool}
            snapGrid={snapGrid}
            ortho={ortho}
            showGrid={showGrid}
            background={background}
            northDeg={plan.project.north_deg}
            focus={focus}
            onSelect={setSelection}
            onDragStart={onDragStart}
            onDragChange={onDragChange}
            onDragEnd={onDragEnd}
            onAddWall={onAddWall}
          />
          <p className="mt-2 hidden text-sm text-ink-soft md:block">{vi.review.keyboardHint}</p>
          <p className="mt-2 text-sm text-ink-soft md:hidden">{vi.review.canvasHint}</p>
        </div>

        {/* Điện thoại: ngăn kéo dưới. Máy tính: cột bên phải. */}
        <aside
          ref={sheetRef}
          aria-label={vi.review.tabs.props}
          className={cx(
            'fixed inset-x-0 bottom-0 z-30 flex flex-col rounded-t-card bg-surface shadow-pop ring-1 ring-line',
            'md:static md:z-auto md:rounded-card md:shadow-card',
            drawerOpen ? 'max-h-[72dvh]' : '',
          )}
        >
          <button
            type="button"
            onClick={() => setDrawerOpen((v) => !v)}
            aria-expanded={drawerOpen}
            aria-controls="plan-inspector-body"
            className="flex min-h-11 w-full items-center justify-between gap-3 border-b border-line px-4 text-left font-semibold text-accent-ink md:hidden"
          >
            <span className="min-w-0 truncate wrap-anywhere">{drawerOpen ? vi.common.close : selectionLabel ?? vi.review.tabs.props}</span>
            <span className="shrink-0 text-sm text-ink-soft">{vi.review.issuesCount(issueCount)}</span>
          </button>
          <div
            id="plan-inspector-body"
            className={cx('min-h-0 overflow-y-auto p-4', drawerOpen ? 'block' : 'hidden', 'md:block md:overflow-visible md:p-5')}
          >
            <PlanInspector
              plan={plan}
              revision={hist.version}
              floorIndex={floorIdx}
              floor={floor}
              selection={selection}
              mmPerPx={mmPerPx}
              scaleAssumed={meta?.scale_assumed ?? false}
              sourceKey={meta?.source ?? null}
              analysisWarnings={meta ? meta.warnings : null}
              onToggleWarning={onToggleWarning}
              validation={validation.data}
              validationState={validation.state}
              onRevalidate={() => void runValidate()}
              onSelect={setSelection}
              onFloorEdit={editFloor}
              onPlanEdit={editPlan}
              onJump={onJump}
              onCalibrate={onCalibrate}
            />
          </div>
        </aside>
      </div>
    </div>
  );
}

/** Các kiểu ô nhập chữ/số: trình duyệt tự hoàn tác chữ trong đó. */
const TEXT_INPUT_TYPES = new Set(['text', 'search', 'number', 'tel', 'email', 'url', 'password', '']);

function isTextEntry(t: EventTarget | null): boolean {
  if (t instanceof HTMLTextAreaElement) return true;
  if (t instanceof HTMLInputElement) return TEXT_INPUT_TYPES.has(t.type);
  return t instanceof HTMLElement && t.isContentEditable;
}

/** Ô tick, thanh trượt, nút...: không phải ô chữ nên Ctrl+Z vẫn hoàn tác mặt bằng; Delete thì không xóa phần tử. */
function isOtherFormControl(t: EventTarget | null): boolean {
  if (t instanceof HTMLInputElement) return !TEXT_INPUT_TYPES.has(t.type);
  return t instanceof HTMLButtonElement;
}

function ToolButton({
  pressed,
  disabled,
  icon,
  onClick,
  children,
}: {
  pressed?: boolean;
  disabled?: boolean;
  icon: ReactNode;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={pressed}
      className={cx(
        'inline-flex min-h-11 items-center gap-2 rounded-control border px-3 text-sm font-semibold transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50',
        pressed ? 'border-accent bg-accent-soft text-accent-ink' : 'border-line-strong bg-surface text-ink hover:bg-surface-muted',
      )}
    >
      <span aria-hidden="true" className="inline-flex shrink-0">
        {icon}
      </span>
      {children}
    </button>
  );
}

function SaveStatus({ state, onRetry }: { state: SaveState; onRetry: () => void }) {
  let body: ReactNode;
  if (state.status === 'saving') {
    body = (
      <span className="inline-flex items-center gap-2 text-ink-soft">
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        {vi.review.save.saving}
      </span>
    );
  } else if (state.status === 'saved') {
    const time = state.at ? new Date(state.at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) : '';
    body = (
      <span className="inline-flex items-center gap-2 font-medium text-success">
        <Check className="size-4" aria-hidden="true" />
        {time ? vi.review.save.saved(time) : vi.review.save.opened}
      </span>
    );
  } else if (state.status === 'dirty') {
    body = <span className="font-medium text-ink-soft">{vi.review.save.dirty}</span>;
  } else {
    body = (
      <span className="inline-flex flex-wrap items-center gap-3 font-medium text-danger">
        <span className="inline-flex items-center gap-2">
          <AlertTriangle className="size-4" aria-hidden="true" />
          {state.message ?? vi.review.save.failed}
        </span>
        <Button onClick={onRetry} className="min-h-11 px-3">
          {vi.review.save.retry}
        </Button>
      </span>
    );
  }
  return (
    <div role="status" aria-live="polite" className="text-sm">
      {body}
    </div>
  );
}
