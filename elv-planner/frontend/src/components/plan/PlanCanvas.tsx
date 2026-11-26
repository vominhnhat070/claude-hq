import { useEffect, useId, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { Maximize2, Minus, Plus } from 'lucide-react';
import type { PlanFloor, PlanRoom, Point } from '../../api/types';
import { vi } from '../../i18n/vi';
import type { PlacedDimLabel, PlacedRoomLabel } from '../../lib/roomLabels';
import {
  bboxOf,
  dist,
  moveWall,
  needsReview,
  hasAssumed,
  openingCenterAt,
  projectAlongWall,
  pointsEqual,
  setOpening,
  setWallPoint,
  snapPoint,
  snapValue,
  unitDir,
  wallQuad,
} from '../../lib/plan';
import { cx } from '../../lib/format';
import { buildLabelScene, estimateTextWidth, layoutLabels } from '../../lib/roomLabels';
import { fitView, floorBounds, type PlanFloorBounds } from '../../lib/planView';

/** Đo bề rộng chữ bằng canvas với đúng phông của trang (để nhãn không bị cắt hay đè khi phông đã tải). */
let measureCtx: CanvasRenderingContext2D | null | undefined;
const measureCache = new Map<string, number>();
function measureText(text: string, px: number, weight: number): number {
  if (measureCtx === undefined) {
    try {
      measureCtx = document.createElement('canvas').getContext('2d');
    } catch {
      measureCtx = null;
    }
  }
  if (!measureCtx) return estimateTextWidth(text, px, weight);
  const family = getComputedStyle(document.body).fontFamily || 'sans-serif';
  const key = `${weight}|${px}|${family}|${text}`;
  const hit = measureCache.get(key);
  if (hit !== undefined) return hit;
  measureCtx.font = `${weight} ${px}px ${family}`;
  const w = measureCtx.measureText(text).width;
  if (measureCache.size > 4000) measureCache.clear();
  measureCache.set(key, w);
  return w;
}

export type Selection = { kind: 'room' | 'wall' | 'opening' | 'dimension'; id: string } | null;
export type Tool = 'select' | 'wall';

export interface BackgroundConfig {
  url: string;
  /** Tỉ lệ đang dùng: mm trên mỗi pixel của ảnh. */
  mmPerPx: number;
  opacity: number;
  visible: boolean;
}

export interface FocusRequest {
  kind: 'room' | 'wall' | 'opening' | 'dimension';
  id: string;
  nonce: number;
}

/** Công cụ cho lớp phủ (ví dụ thiết bị ở bước 3): đổi từ điểm màn hình sang tọa độ mặt bằng (mm). */
export interface PlanOverlayApi {
  zoom: number; // px trên mỗi mm
  /** Kích thước 1 px màn hình tính theo mm: nhân với số này để giữ cỡ hình khi phóng to. */
  k: number;
  toWorld: (e: { clientX: number; clientY: number }) => Point;
}

interface PlanCanvasProps {
  floor: PlanFloor;
  selection: Selection;
  tool: Tool;
  snapGrid: boolean;
  ortho: boolean;
  showGrid: boolean;
  background: BackgroundConfig | null;
  northDeg: number;
  focus: FocusRequest | null;
  onSelect: (sel: Selection) => void;
  /** Bắt đầu một thao tác kéo: lưu lại mặt bằng trước khi đổi. */
  onDragStart: () => void;
  /** Mặt bằng tầng đang đổi trong lúc kéo (chưa ghi vào lịch sử). */
  onDragChange: (floor: PlanFloor) => void;
  /** Kết thúc kéo: ghi vào lịch sử nếu có thay đổi. */
  onDragEnd: () => void;
  onAddWall: (p1: Point, p2: Point) => void;
  /** Chỉ đọc: không chọn, không kéo tường/phòng/cửa, chỉ xem và phóng to, thu nhỏ, kéo khung nhìn. */
  readOnly?: boolean;
  /** Hiện tên và diện tích phòng. Mặc định hiện. */
  showRoomNames?: boolean;
  /** Lớp phủ vẽ trong hệ tọa độ mặt bằng, nằm trên tường và phòng, dưới nhãn phòng. */
  renderOverlay?: (api: PlanOverlayApi) => ReactNode;
  /** Chạm vào khoảng trống (không kéo): tọa độ mặt bằng (mm) và độ phóng (px trên mm) để đổi bán kính chạm. */
  onWorldTap?: (world: Point, zoom: number) => void;
}

interface View {
  zoom: number; // px trên mỗi mm
  tx: number;
  ty: number;
}

type HitTarget =
  | { kind: 'room' | 'wall' | 'opening' | 'dimension'; id: string }
  | { kind: 'handle'; wallId: string; end: 0 | 1 }
  | null;

type Gesture =
  | { kind: 'pan'; startSp: Point; startView: View; moved: boolean; deselectOnTap: boolean }
  | { kind: 'pinch'; d0: number; z0: number; mid0: Point; t0: Point }
  | { kind: 'draw'; start: Point; end: Point }
  | { kind: 'handle'; wallId: string; end: 0 | 1; base: PlanFloor; moved: boolean }
  | { kind: 'wall'; wallId: string; startWorld: Point; base: PlanFloor; moved: boolean; origP1: Point }
  | { kind: 'opening'; openingId: string; base: PlanFloor; moved: boolean };

/** Lưới bắt điểm (mm) và độ dài tối thiểu của tường vẽ mới (mm). */
const GRID_MM = 100;
const MIN_WALL_MM = 300;
/** Khoảng cách màn hình (px) để bắt vào đầu tường/đỉnh phòng gần đó. */
const POINT_SNAP_PX = 12;
const MIN_ZOOM = 0.002;
const MAX_ZOOM = 0.6;
const HANDLE_R_PX = 8;
const HANDLE_HIT_PX = 22;

const WALL_FILL: Record<string, string> = {
  gach: '#4B5563',
  be_tong: '#1F2937',
  vach_nhe: '#9CA3AF',
};

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Khung bao của một phần tử, để nhảy tới khi bấm từ danh sách cảnh báo. */
function elementBounds(floor: PlanFloor, sel: { kind: string; id: string }) {
  const pts: Point[] = [];
  if (sel.kind === 'room') {
    const r = floor.rooms.find((x) => x.id === sel.id);
    if (r) pts.push(...r.polygon);
  } else if (sel.kind === 'wall') {
    const w = floor.walls.find((x) => x.id === sel.id);
    if (w) pts.push(...wallQuad(w));
  } else if (sel.kind === 'opening') {
    const o = floor.openings?.find((x) => x.id === sel.id);
    if (o) {
      const w = floor.walls.find((x) => x.id === o.wall_id);
      pts.push(o.center_mm);
      if (w) pts.push(...wallQuad(w));
    }
  } else if (sel.kind === 'dimension') {
    const d = floor.dimensions?.find((x) => x.id === sel.id);
    if (d) pts.push(d.p1, d.p2);
  }
  const bb = bboxOf(pts);
  if (!bb) return null;
  // Giữ khung hình đủ rộng để phần tử không dính sát mép.
  const cx = (bb.minX + bb.maxX) / 2;
  const cy = (bb.minY + bb.maxY) / 2;
  const half = Math.max(bb.maxX - bb.minX, bb.maxY - bb.minY, 1500) * 0.8;
  return { minX: cx - half, maxX: cx + half, minY: cy - half, maxY: cy + half };
}

export function PlanCanvas({
  floor,
  selection,
  tool,
  snapGrid,
  ortho,
  showGrid,
  background,
  northDeg,
  focus,
  onSelect,
  onDragStart,
  onDragChange,
  onDragEnd,
  onAddWall,
  readOnly = false,
  showRoomNames = true,
  renderOverlay,
  onWorldTap,
}: PlanCanvasProps) {
  const uid = useId().replace(/[^A-Za-z0-9_-]/g, '');
  const gridId = `grid-${uid}`;
  const containerRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [view, setViewState] = useState<View>({ zoom: 0.02, tx: 0, ty: 0 });
  const viewRef = useRef(view);
  const [draft, setDraft] = useState<{ p1: Point; p2: Point } | null>(null);
  const [bgSize, setBgSize] = useState<{ url: string; width: number; height: number } | null>(null);
  const [hoverRoom, setHoverRoom] = useState<string | null>(null);
  // Phông chữ tải xong sau khi vẽ lần đầu: đo lại nhãn để kích thước đúng.
  const [fontTick, setFontTick] = useState(0);
  useEffect(() => {
    let cancelled = false;
    void document.fonts?.ready.then(() => {
      if (!cancelled) setFontTick((t) => t + 1);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const pointersRef = useRef(new Map<number, Point>());
  const gestureRef = useRef<Gesture | null>(null);
  const hitRef = useRef<HitTarget>(null);
  const userViewedRef = useRef(false);
  const fittedFloorRef = useRef<string | null>(null);
  const lastFocusNonce = useRef<number | null>(null);

  const setView = (v: View) => {
    viewRef.current = v;
    setViewState(v);
  };

  // Đo kích thước khung vẽ để SVG luôn vừa khít (không co giãn bằng viewBox).
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => {
      const rect = el.getBoundingClientRect();
      setSize({ w: Math.floor(rect.width), h: Math.floor(rect.height) });
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Nạp kích thước ảnh nền khi có địa chỉ mới.
  useEffect(() => {
    if (!background) return;
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (!cancelled) setBgSize({ url: background.url, width: img.naturalWidth * background.mmPerPx, height: img.naturalHeight * background.mmPerPx });
    };
    img.onerror = () => {
      if (!cancelled) setBgSize(null);
    };
    img.src = background.url;
    return () => {
      cancelled = true;
    };
  }, [background?.url, background?.mmPerPx]);

  const bgBounds: PlanFloorBounds | null =
    background && background.visible && bgSize && bgSize.url === background.url ? { width: bgSize.width, height: bgSize.height } : null;

  // Vừa khung: khi đổi tầng, khi canvas đo được kích thước, khi tầng có nội dung đầu tiên (sau khi tải lại
  // dự án mặt bằng có thể còn trống), và khi ảnh nền có kích thước thật. Khi người dùng đã tự kéo/phóng to
  // trên cùng tầng thì không vừa khung lại, để không giật khung nhìn.
  const fitBounds = floorBounds(floor, bgBounds);
  const hasContent = fitBounds !== null;
  const bgW = bgBounds?.width ?? 0;
  const bgH = bgBounds?.height ?? 0;
  useEffect(() => {
    if (size.w === 0 || size.h === 0) return;
    if (fittedFloorRef.current === floor.id && userViewedRef.current) return;
    const bb = floorBounds(floor, bgBounds);
    if (!bb) return;
    setView(fitView(bb, size.w, size.h));
    fittedFloorRef.current = floor.id;
    userViewedRef.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [floor.id, size.w, size.h, hasContent, bgW, bgH]);

  // Nhảy tới phần tử khi người dùng bấm từ danh sách cảnh báo.
  useEffect(() => {
    if (!focus || size.w === 0) return;
    if (lastFocusNonce.current === focus.nonce) return;
    lastFocusNonce.current = focus.nonce;
    const bb = elementBounds(floor, focus);
    if (!bb) return;
    setView(fitView(bb, size.w, size.h, 40));
    userViewedRef.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus?.nonce, size.w, size.h]);

  // Cuộn chuột để phóng to, thu nhỏ quanh con trỏ. Cần passive: false để chặn cuộn trang.
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const v = viewRef.current;
      const z = clamp(v.zoom * Math.exp(-e.deltaY * 0.0015), MIN_ZOOM, MAX_ZOOM);
      const wx = (sx - v.tx) / v.zoom;
      const wy = (sy - v.ty) / v.zoom;
      userViewedRef.current = true;
      setView({ zoom: z, tx: sx - wx * z, ty: sy - wy * z });
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const localPoint = (e: { clientX: number; clientY: number }): Point => {
    const rect = svgRef.current!.getBoundingClientRect();
    return [e.clientX - rect.left, e.clientY - rect.top];
  };
  const toWorld = (sp: Point): Point => {
    const v = viewRef.current;
    return [(sp[0] - v.tx) / v.zoom, (sp[1] - v.ty) / v.zoom];
  };
  /** Như toWorld, nhưng nhận sự kiện chuột (dùng cho lớp phủ). */
  const toWorldFromEvent = (e: { clientX: number; clientY: number }): Point => {
    const rect = svgRef.current!.getBoundingClientRect();
    return toWorld([e.clientX - rect.left, e.clientY - rect.top]);
  };

  /** Các điểm để bắt vào: đầu tường và đỉnh phòng, trừ các điểm đang kéo (và neo của chúng). */
  const candidatesFor = (base: PlanFloor, exclude: Point[] = []): Point[] => {
    const skip = (p: Point) => exclude.some((e) => pointsEqual(e, p));
    const out: Point[] = [];
    for (const w of base.walls) {
      if (!skip(w.p1)) out.push(w.p1);
      if (!skip(w.p2)) out.push(w.p2);
    }
    for (const r of base.rooms) {
      for (const p of r.polygon) if (!skip(p)) out.push(p);
    }
    return out;
  };

  /**
   * Chỉnh một điểm đang kéo: bắt vào điểm gần, rồi thẳng góc với neo, rồi bắt lưới.
   * Khi thẳng góc, chỉ bắt lưới trục còn lại để giữ đúng hướng.
   */
  const constrain = (world: Point, anchor: Point | null, candidates: Point[]): Point => {
    const tol = POINT_SNAP_PX / viewRef.current.zoom;
    let best: Point | null = null;
    let bestD = tol;
    for (const c of candidates) {
      const d = dist(c, world);
      if (d <= bestD) {
        bestD = d;
        best = c;
      }
    }
    if (best) return [best[0], best[1]];

    let p: Point = [world[0], world[1]];
    let lock: 0 | 1 | null = null;
    if (ortho && anchor) {
      if (Math.abs(p[0] - anchor[0]) >= Math.abs(p[1] - anchor[1])) {
        p = [p[0], anchor[1]];
        lock = 1;
      } else {
        p = [anchor[0], p[1]];
        lock = 0;
      }
    }
    if (snapGrid) {
      if (lock !== 0) p[0] = snapValue(p[0], GRID_MM);
      if (lock !== 1) p[1] = snapValue(p[1], GRID_MM);
    }
    return p;
  };

  const startPinch = () => {
    const pts = [...pointersRef.current.values()];
    if (pts.length < 2) return;
    const d0 = dist(pts[0], pts[1]) || 1;
    const mid0: Point = [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
    const v = viewRef.current;
    gestureRef.current = { kind: 'pinch', d0, z0: v.zoom, mid0, t0: [v.tx, v.ty] };
    userViewedRef.current = true;
  };

  /** Kết thúc thao tác kéo đang chạy (nếu có) trước khi chuyển sang chế độ khác. */
  const endCurrentDrag = () => {
    const g = gestureRef.current;
    if (g && (g.kind === 'handle' || g.kind === 'wall' || g.kind === 'opening')) onDragEnd();
  };

  const handlePointerDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    const sp = localPoint(e);
    const svg = svgRef.current!;
    svg.setPointerCapture(e.pointerId);
    pointersRef.current.set(e.pointerId, sp);
    // Chế độ chỉ đọc: bỏ qua mọi vùng bấm trên tường, phòng, cửa; chỉ còn kéo khung nhìn.
    const hit = readOnly ? null : hitRef.current;
    hitRef.current = null;

    if (pointersRef.current.size >= 2) {
      // Hai ngón: hủy kéo đang làm, chuyển sang chụm để phóng to.
      endCurrentDrag();
      startPinch();
      setDraft(null);
      return;
    }

    if (tool === 'wall' && !readOnly && !(hit && hit.kind === 'handle')) {
      const start = constrain(toWorld(sp), null, candidatesFor(floor));
      gestureRef.current = { kind: 'draw', start, end: start };
      setDraft({ p1: start, p2: start });
      return;
    }

    const v = viewRef.current;
    if (!hit) {
      gestureRef.current = { kind: 'pan', startSp: sp, startView: v, moved: false, deselectOnTap: true };
      return;
    }

    switch (hit.kind) {
      case 'handle': {
        onSelect({ kind: 'wall', id: hit.wallId });
        onDragStart();
        gestureRef.current = { kind: 'handle', wallId: hit.wallId, end: hit.end, base: floor, moved: false };
        return;
      }
      case 'wall': {
        const wall = floor.walls.find((w) => w.id === hit.id);
        onSelect({ kind: 'wall', id: hit.id });
        if (!wall) return;
        onDragStart();
        gestureRef.current = { kind: 'wall', wallId: hit.id, startWorld: toWorld(sp), base: floor, moved: false, origP1: wall.p1 };
        return;
      }
      case 'opening': {
        onSelect({ kind: 'opening', id: hit.id });
        onDragStart();
        gestureRef.current = { kind: 'opening', openingId: hit.id, base: floor, moved: false };
        return;
      }
      default: {
        // Phòng và kích thước: chọn, nhưng kéo trên đó vẫn là di chuyển khung nhìn.
        onSelect({ kind: hit.kind, id: hit.id });
        gestureRef.current = { kind: 'pan', startSp: sp, startView: v, moved: false, deselectOnTap: false };
      }
    }
  };

  const handlePointerMove = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!pointersRef.current.has(e.pointerId)) return;
    const sp = localPoint(e);
    pointersRef.current.set(e.pointerId, sp);
    const g = gestureRef.current;
    if (!g) return;

    if (g.kind === 'pinch') {
      const pts = [...pointersRef.current.values()];
      if (pts.length < 2) return;
      const d = dist(pts[0], pts[1]) || 1;
      const mid: Point = [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
      const z = clamp(g.z0 * (d / g.d0), MIN_ZOOM, MAX_ZOOM);
      // Điểm thế giới dưới trung điểm ban đầu vẫn nằm dưới trung điểm hiện tại.
      const wx = (g.mid0[0] - g.t0[0]) / g.z0;
      const wy = (g.mid0[1] - g.t0[1]) / g.z0;
      setView({ zoom: z, tx: mid[0] - wx * z, ty: mid[1] - wy * z });
      return;
    }

    const world = toWorld(sp);
    switch (g.kind) {
      case 'pan': {
        if (!g.moved && dist(sp, g.startSp) < 4) return;
        g.moved = true;
        userViewedRef.current = true;
        const v = g.startView;
        setView({ zoom: v.zoom, tx: v.tx + (sp[0] - g.startSp[0]), ty: v.ty + (sp[1] - g.startSp[1]) });
        return;
      }
      case 'draw': {
        const end = constrain(world, g.start, candidatesFor(floor));
        g.end = end;
        setDraft({ p1: g.start, p2: end });
        return;
      }
      case 'handle': {
        const wall = g.base.walls.find((w) => w.id === g.wallId);
        if (!wall) return;
        const origin = g.end === 0 ? wall.p1 : wall.p2;
        const anchor = g.end === 0 ? wall.p2 : wall.p1;
        // Không bắt vào chính điểm đang kéo hoặc đầu còn lại của tường (tránh tường độ dài 0).
        const target = constrain(world, anchor, candidatesFor(g.base, [origin, anchor]));
        g.moved = true;
        onDragChange(setWallPoint(g.base, g.wallId, g.end, target));
        return;
      }
      case 'wall': {
        let delta: Point = [world[0] - g.startWorld[0], world[1] - g.startWorld[1]];
        if (snapGrid) {
          const np = snapPoint([g.origP1[0] + delta[0], g.origP1[1] + delta[1]], GRID_MM);
          delta = [np[0] - g.origP1[0], np[1] - g.origP1[1]];
        }
        g.moved = true;
        onDragChange(moveWall(g.base, g.wallId, delta));
        return;
      }
      case 'opening': {
        const opening = g.base.openings?.find((o) => o.id === g.openingId);
        const wall = opening && g.base.walls.find((w) => w.id === opening.wall_id);
        if (!opening || !wall) return;
        let t = projectAlongWall(wall, world);
        if (snapGrid) t = snapValue(t, GRID_MM);
        g.moved = true;
        const center = openingCenterAt(wall, t, opening.width_mm);
        onDragChange(setOpening(g.base, g.openingId, { center_mm: center }));
        return;
      }
    }
  };

  const finishGesture = (e: ReactPointerEvent<SVGSVGElement>) => {
    const had = pointersRef.current.has(e.pointerId);
    pointersRef.current.delete(e.pointerId);
    if (!had) return;
    const svg = svgRef.current;
    if (svg && svg.hasPointerCapture(e.pointerId)) svg.releasePointerCapture(e.pointerId);

    const g = gestureRef.current;
    if (!g) return;

    if (pointersRef.current.size === 1 && g.kind === 'pinch') {
      // Còn một ngón: tiếp tục kéo khung nhìn từ vị trí ngón còn lại.
      const [rest] = [...pointersRef.current.values()];
      gestureRef.current = { kind: 'pan', startSp: rest, startView: viewRef.current, moved: true, deselectOnTap: false };
      return;
    }
    if (pointersRef.current.size > 0) return;

    gestureRef.current = null;
    switch (g.kind) {
      case 'pan':
        if (!g.moved && g.deselectOnTap) onSelect(null);
        if (!g.moved && onWorldTap) onWorldTap(toWorld(g.startSp), viewRef.current.zoom);
        break;
      case 'draw':
        setDraft(null);
        if (dist(g.start, g.end) >= MIN_WALL_MM) onAddWall(g.start, g.end);
        break;
      case 'handle':
      case 'wall':
      case 'opening':
        onDragEnd();
        break;
      case 'pinch':
        break;
    }
  };

  const zoomAt = (factor: number) => {
    if (size.w === 0) return;
    const v = viewRef.current;
    const cx = size.w / 2;
    const cy = size.h / 2;
    const z = clamp(v.zoom * factor, MIN_ZOOM, MAX_ZOOM);
    const wx = (cx - v.tx) / v.zoom;
    const wy = (cy - v.ty) / v.zoom;
    userViewedRef.current = true;
    setView({ zoom: z, tx: cx - wx * z, ty: cy - wy * z });
  };

  const fitNow = () => {
    const bb = floorBounds(floor, bgBounds);
    if (!bb || size.w === 0) return;
    userViewedRef.current = false;
    setView(fitView(bb, size.w, size.h));
  };

  // ---- Hình vẽ ----
  const k = 1 / view.zoom; // đổi px màn hình thành đơn vị mm để chữ và nét giữ cỡ
  const { zoom, tx, ty } = view;
  const showGridNow = showGrid && zoom * GRID_MM >= 5;
  const visible = {
    x0: -tx / zoom,
    y0: -ty / zoom,
    x1: (size.w - tx) / zoom,
    y1: (size.h - ty) / zoom,
  };
  const hasReview = floor.rooms.some(needsReview) || floor.walls.some(needsReview) || (floor.openings ?? []).some(needsReview);
  const selWall = selection?.kind === 'wall' ? floor.walls.find((w) => w.id === selection.id) : undefined;

  const hit = (target: HitTarget) => () => {
    hitRef.current = target;
  };

  // Nhãn phòng và nhãn kích thước: né tường, cửa, đường kích thước, nhãn khác và nút điều khiển (xem lib/roomLabels.ts).
  const labelScene = useMemo(() => buildLabelScene(floor), [floor]);
  // fontTick đổi khi phông tải xong; phép đo đọc phông từ trang nên cần vẽ lại.
  const selRoom = selection?.kind === 'room' ? selection.id : null;
  const selDim = selection?.kind === 'dimension' ? selection.id : null;
  const legendShown = hasReview || floor.walls.some(hasAssumed);
  const labels = useMemo(
    () =>
      layoutLabels(labelScene, { zoom, tx, ty }, size.w, size.h, {
        selectedRoom: selRoom,
        selectedDim: selDim,
        hovered: hoverRoom,
        legend: legendShown,
        compact: size.w < 640,
        reviewText: vi.review.needsReviewBadge,
        measure: measureText,
      }),
    // fontTick: đo lại khi phông tải xong.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [labelScene, zoom, tx, ty, size.w, size.h, selRoom, selDim, hoverRoom, legendShown, fontTick],
  );
  const labelById = new Map(labels.rooms.map((l) => [l.id, l]));
  const dimLabelById = new Map(labels.dims.map((l) => [l.id, l]));

  const openingRender = (floor.openings ?? []).map((o) => {
    const wall = floor.walls.find((w) => w.id === o.wall_id);
    if (!wall) return null;
    const dir = unitDir(wall.p1, wall.p2);
    const n: Point = [-dir[1], dir[0]];
    const W = o.width_mm;
    const c = o.center_mm;
    const a: Point = [c[0] - (dir[0] * W) / 2, c[1] - (dir[1] * W) / 2];
    const b: Point = [c[0] + (dir[0] * W) / 2, c[1] + (dir[1] * W) / 2];
    const h = wall.thickness_mm / 2 + 1;
    const gap: Point[] = [
      [a[0] + n[0] * h, a[1] + n[1] * h],
      [b[0] + n[0] * h, b[1] + n[1] * h],
      [b[0] - n[0] * h, b[1] - n[1] * h],
      [a[0] - n[0] * h, a[1] - n[1] * h],
    ];
    const sel = selection?.kind === 'opening' && selection.id === o.id;
    const review = needsReview(o);
    const ink = review ? 'var(--color-plan-confirm-stroke)' : 'var(--color-plan-wall)';
    const isDoor = o.kind === 'cua_di';
    const hinge = a;
    const leafEnd: Point = [a[0] + n[0] * W, a[1] + n[1] * W];
    const arcStart = b;
    const t4 = wall.thickness_mm / 4;
    return (
      <g key={o.id}>
        <polygon
          points={gap.map((p) => p.join(',')).join(' ')}
          fill="var(--color-plan-paper)"
          stroke="none"
        />
        {isDoor ? (
          <>
            <line x1={hinge[0]} y1={hinge[1]} x2={leafEnd[0]} y2={leafEnd[1]} stroke={ink} strokeWidth={2} vectorEffect="non-scaling-stroke" />
            <path
              d={`M ${arcStart[0]} ${arcStart[1]} A ${W} ${W} 0 0 1 ${leafEnd[0]} ${leafEnd[1]}`}
              fill="none"
              stroke={ink}
              strokeWidth={1}
              strokeDasharray="4 3"
              vectorEffect="non-scaling-stroke"
            />
          </>
        ) : (
          <>
            <line x1={a[0] + n[0] * t4} y1={a[1] + n[1] * t4} x2={b[0] + n[0] * t4} y2={b[1] + n[1] * t4} stroke="var(--color-plan-wall-soft)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
            <line x1={a[0] - n[0] * t4} y1={a[1] - n[1] * t4} x2={b[0] - n[0] * t4} y2={b[1] - n[1] * t4} stroke="var(--color-plan-wall-soft)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
          </>
        )}
        <polygon
          points={gap.map((p) => p.join(',')).join(' ')}
          fill="transparent"
          className="plan-hit"
          onPointerDown={hit({ kind: 'opening', id: o.id })}
          aria-hidden="true"
        />
        {sel || review ? (
          <polygon
            points={gap.map((p) => p.join(',')).join(' ')}
            fill="none"
            stroke={sel ? 'var(--color-plan-select)' : 'var(--color-plan-confirm-stroke)'}
            strokeWidth={sel ? 2.5 : 2}
            strokeDasharray={review && !sel ? '6 4' : undefined}
            vectorEffect="non-scaling-stroke"
            pointerEvents="none"
          />
        ) : null}
      </g>
    );
  });

  return (
    <div
      ref={containerRef}
      className="relative h-[60dvh] min-h-[320px] w-full overflow-hidden rounded-card bg-plan-paper ring-1 ring-line md:h-[66vh] md:min-h-[460px]"
    >
      <svg
        ref={svgRef}
        role="group"
        aria-label={vi.review.canvasLabel}
        width={size.w}
        height={size.h}
        className={cx('block select-none', tool === 'wall' ? 'cursor-crosshair' : 'cursor-grab')}
        style={{ touchAction: 'none' }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={finishGesture}
        onPointerCancel={finishGesture}
      >
        <defs>
          <pattern id={gridId} width={GRID_MM} height={GRID_MM} patternUnits="userSpaceOnUse">
            <path d={`M ${GRID_MM} 0 L 0 0 0 ${GRID_MM}`} fill="none" stroke="var(--color-plan-grid)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
          </pattern>
        </defs>

        {/* Lớp màn hình: không đổi theo zoom */}
        {size.w > 0 ? (
          <g>
            <rect x={0} y={0} width={size.w} height={size.h} fill="transparent" />
            <NorthArrow deg={northDeg} />
          </g>
        ) : null}

        <g transform={`translate(${tx} ${ty}) scale(${zoom})`}>
          {showGridNow ? (
            <rect x={visible.x0} y={visible.y0} width={visible.x1 - visible.x0} height={visible.y1 - visible.y0} fill={`url(#${gridId})`} pointerEvents="none" />
          ) : null}

          {bgBounds && background && bgSize ? (
            <image
              href={background.url}
              x={0}
              y={0}
              width={bgBounds.width}
              height={bgBounds.height}
              opacity={background.opacity}
              preserveAspectRatio="none"
              pointerEvents="none"
            />
          ) : null}

          {/* Phòng */}
          {floor.rooms.map((r) => {
            const review = needsReview(r);
            const sel = selection?.kind === 'room' && selection.id === r.id;
            const pts = r.polygon.map((p) => p.join(',')).join(' ');
            return (
              <g key={r.id}>
                <polygon
                  points={pts}
                  className="plan-room"
                  fill={review ? 'var(--color-plan-confirm)' : 'var(--color-plan-room)'}
                  fillOpacity={review ? 0.75 : 1}
                  stroke={sel ? 'var(--color-plan-select)' : hasAssumed(r) ? 'var(--color-plan-wall-soft)' : 'none'}
                  strokeWidth={sel ? 2.5 : 1}
                  strokeDasharray={!sel && hasAssumed(r) ? '6 4' : undefined}
                  vectorEffect="non-scaling-stroke"
                  onPointerDown={hit({ kind: 'room', id: r.id })}
                  onPointerEnter={(e) => {
                    if (e.pointerType === 'mouse') setHoverRoom(r.id);
                  }}
                  onPointerLeave={() => setHoverRoom((h) => (h === r.id ? null : h))}
                />
              </g>
            );
          })}

          {/* Tường */}
          {floor.walls.map((w) => {
            const review = needsReview(w);
            const sel = selection?.kind === 'wall' && selection.id === w.id;
            return (
              <polygon
                key={w.id}
                points={wallQuad(w).map((p) => p.join(',')).join(' ')}
                className="plan-hit"
                fill={WALL_FILL[w.material] ?? WALL_FILL.gach}
                stroke={sel ? 'var(--color-plan-select)' : review ? 'var(--color-plan-confirm-stroke)' : 'none'}
                strokeWidth={sel ? 2.5 : review ? 3 : 0}
                strokeDasharray={review && !sel ? '6 3' : undefined}
                vectorEffect="non-scaling-stroke"
                onPointerDown={hit({ kind: 'wall', id: w.id })}
              />
            );
          })}

          {/* Cửa */}
          {openingRender}

          {/* Kích thước */}
          {(floor.dimensions ?? []).map((d) => {
            const dir = unitDir(d.p1, d.p2);
            const n: Point = [-dir[1], dir[0]];
            const off = 380;
            const a: Point = [d.p1[0] + n[0] * off, d.p1[1] + n[1] * off];
            const b: Point = [d.p2[0] + n[0] * off, d.p2[1] + n[1] * off];
            const sel = selection?.kind === 'dimension' && selection.id === d.id;
            const color = sel ? 'var(--color-plan-select)' : 'var(--color-ink-soft)';
            const tick = 40;
            return (
              <g key={d.id}>
                <line x1={d.p1[0] + n[0] * 60} y1={d.p1[1] + n[1] * 60} x2={a[0] + n[0] * 60} y2={a[1] + n[1] * 60} stroke={color} strokeWidth={1} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                <line x1={d.p2[0] + n[0] * 60} y1={d.p2[1] + n[1] * 60} x2={b[0] + n[0] * 60} y2={b[1] + n[1] * 60} stroke={color} strokeWidth={1} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={color} strokeWidth={sel ? 2 : 1} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                <line x1={a[0] - (dir[0] + n[0]) * tick} y1={a[1] - (dir[1] + n[1]) * tick} x2={a[0] + (dir[0] + n[0]) * tick} y2={a[1] + (dir[1] + n[1]) * tick} stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                <line x1={b[0] - (dir[0] + n[0]) * tick} y1={b[1] - (dir[1] + n[1]) * tick} x2={b[0] + (dir[0] + n[0]) * tick} y2={b[1] + (dir[1] + n[1]) * tick} stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="transparent" strokeWidth={14} vectorEffect="non-scaling-stroke" onPointerDown={hit({ kind: 'dimension', id: d.id })} />
              </g>
            );
          })}

          {/* Cầu thang, trục kỹ thuật, vị trí tủ rack gợi ý */}
          {(floor.stairs ?? []).map((s) => (
            <polygon key={s.id} points={s.polygon.map((p) => p.join(',')).join(' ')} fill="#F3F4F6" stroke="var(--color-plan-wall-soft)" strokeWidth={1} strokeDasharray="8 4" vectorEffect="non-scaling-stroke" pointerEvents="none" />
          ))}
          {(floor.risers ?? []).map((rs) => (
            <g key={rs.id} pointerEvents="none">
              <rect x={rs.position_mm[0]} y={rs.position_mm[1]} width={rs.size_mm[0]} height={rs.size_mm[1]} fill="#D1FAE5" stroke="#065F46" strokeWidth={1} vectorEffect="non-scaling-stroke" />
            </g>
          ))}
          {(floor.rack_candidates ?? []).map((rc) => (
            <circle key={rc.id} cx={rc.position_mm[0]} cy={rc.position_mm[1]} r={8 * k} fill="var(--color-wifi-soft)" stroke="var(--color-wifi-ink)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" pointerEvents="none" />
          ))}

          {/* Lớp phủ do bên ngoài vẽ (thiết bị, vùng nhìn). Nằm dưới nhãn phòng để chữ vẫn đọc được. */}
          {renderOverlay ? <g>{renderOverlay({ zoom, k, toWorld: (e) => toWorldFromEvent(e) })}</g> : null}

          {/* Nhãn phòng nằm trên mọi nét vẽ (tường, cửa, kích thước, cầu thang) để không bị che. Không nhận chuột. */}
          <g pointerEvents="none" fontFamily="inherit" textAnchor="middle">
            {showRoomNames
              ? floor.rooms.map((r) => {
                  const label = labelById.get(r.id);
                  return label ? <RoomLabelText key={r.id} label={label} r={r} review={needsReview(r)} k={k} /> : null;
                })
              : null}
            {(floor.dimensions ?? []).map((d) => {
              const label = dimLabelById.get(d.id);
              const sel = selection?.kind === 'dimension' && selection.id === d.id;
              return label ? <DimLabelText key={d.id} label={label} selected={sel} k={k} /> : null;
            })}
          </g>

          {/* Tay nắm đầu tường đang chọn */}
          {selWall && tool === 'select'
            ? ([0, 1] as const).map((end) => {
                const p = end === 0 ? selWall.p1 : selWall.p2;
                return (
                  <g key={end}>
                    <circle
                      cx={p[0]}
                      cy={p[1]}
                      r={HANDLE_HIT_PX * k}
                      fill="transparent"
                      onPointerDown={hit({ kind: 'handle', wallId: selWall.id, end })}
                      className="cursor-move"
                    />
                    <circle
                      cx={p[0]}
                      cy={p[1]}
                      r={HANDLE_R_PX * k}
                      fill="var(--color-surface)"
                      stroke="var(--color-plan-select)"
                      strokeWidth={2}
                      vectorEffect="non-scaling-stroke"
                      pointerEvents="none"
                    />
                  </g>
                );
              })
            : null}

          {/* Nét vẽ tường mới */}
          {draft ? (
            <g pointerEvents="none">
              <line x1={draft.p1[0]} y1={draft.p1[1]} x2={draft.p2[0]} y2={draft.p2[1]} stroke="var(--color-plan-select)" strokeWidth={3} strokeDasharray="10 6" vectorEffect="non-scaling-stroke" />
              <text x={(draft.p1[0] + draft.p2[0]) / 2} y={(draft.p1[1] + draft.p2[1]) / 2 - 14 * k} fontSize={12 * k} fontWeight={600} fill="var(--color-plan-select)" textAnchor="middle" paintOrder="stroke" stroke="var(--color-plan-paper)" strokeWidth={3 * k}>
                {`${Math.round(dist(draft.p1, draft.p2)).toLocaleString('vi-VN')} mm`}
              </text>
            </g>
          ) : null}
        </g>
      </svg>

      <div className="absolute right-2 top-2 flex flex-col gap-2" role="group" aria-label={vi.review.zoomGroup}>
        <ZoomButton label={vi.review.tools.zoomIn} onClick={() => zoomAt(1.25)}>
          <Plus className="size-5" aria-hidden="true" />
        </ZoomButton>
        <ZoomButton label={vi.review.tools.zoomOut} onClick={() => zoomAt(0.8)}>
          <Minus className="size-5" aria-hidden="true" />
        </ZoomButton>
        <ZoomButton label={vi.review.tools.fit} onClick={fitNow}>
          <Maximize2 className="size-5" aria-hidden="true" />
        </ZoomButton>
      </div>

      {hasReview || floor.walls.some(hasAssumed) ? (
        <div className="pointer-events-none absolute bottom-2 left-2 flex flex-col gap-1 rounded-control bg-surface/90 px-2.5 py-1.5 text-sm text-ink ring-1 ring-line">
          {hasReview ? (
            <span className="flex items-center gap-2">
              <span className="inline-block size-3 rounded-sm bg-plan-confirm ring-1 ring-plan-confirm-stroke" aria-hidden="true" />
              {vi.review.legendReview}
            </span>
          ) : null}
          {floor.walls.some(hasAssumed) ? <span>{vi.review.legendAssumed}</span> : null}
        </div>
      ) : null}
    </div>
  );
}

/** Ba dòng nhãn phòng: tên, diện tích, cảnh báo. Cỡ chữ và khoảng cách tính bằng px màn hình (nhân với k). */
/** Nhãn kích thước: chữ đậm, có viền trắng để đọc được trên nét vẽ. Tâm nhãn đã được đặt ở lib/roomLabels.ts. */
function DimLabelText({ label, selected, k }: { label: PlacedDimLabel; selected: boolean; k: number }) {
  return (
    <text
      x={label.cx}
      y={label.cy}
      dominantBaseline="central"
      fontSize={label.size * k}
      fontWeight={600}
      fill={selected ? "var(--color-plan-select)" : "var(--color-ink-soft)"}
      paintOrder="stroke"
      stroke="var(--color-plan-paper)"
      strokeWidth={3 * k}
    >
      {label.text}
    </text>
  );
}

function RoomLabelText({ label, r, review, k }: { label: PlacedRoomLabel; r: PlanRoom; review: boolean; k: number }) {
  const top = -label.height / 2;
  const nameY = label.cy + (top + label.nameSize * 0.85) * k;
  const areaY = label.cy + (top + label.nameSize + 4 + label.areaSize * 0.85) * k;
  const reviewY = label.cy + (top + label.nameSize + (label.areaSize ? 4 + label.areaSize : 0) + 3 + label.reviewSize * 0.85) * k;
  const halo = { paintOrder: 'stroke' as const, stroke: 'var(--color-plan-paper)' };
  return (
    <>
      <text x={label.cx} y={nameY} fontSize={label.nameSize * k} fontWeight={600} fill="var(--color-ink)" {...halo} strokeWidth={3 * k}>
        {r.name}
      </text>
      {label.areaSize ? (
        <text x={label.cx} y={areaY} fontSize={label.areaSize * k} fill="var(--color-ink-soft)" {...halo} strokeWidth={3 * k}>
          {`${r.area_m2.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²`}
        </text>
      ) : null}
      {review && label.reviewSize ? (
        <text
          x={label.cx}
          y={reviewY}
          fontSize={label.reviewSize * k}
          fontWeight={700}
          fill="var(--color-plan-confirm-ink)"
          paintOrder="stroke"
          stroke="var(--color-plan-confirm)"
          strokeWidth={4 * k}
        >
          {vi.review.needsReviewBadge}
        </text>
      ) : null}
    </>
  );
}

function ZoomButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="inline-flex size-11 items-center justify-center rounded-control bg-surface text-ink ring-1 ring-line-strong/60 shadow-card hover:bg-surface-muted"
    >
      {children}
    </button>
  );
}

/**
 * Mũi tên Bắc, vẽ theo màn hình (không đổi theo zoom). Hướng: đo theo chiều kim đồng hồ từ trục +y,
 * nên đầu mũi tên là hướng Bắc. Nhãn đặt ngay đầu mũi tên và luôn đứng thẳng.
 */
function NorthArrow({ deg }: { deg: number }) {
  const r = (deg * Math.PI) / 180;
  const labelX = 30 - 26 * Math.sin(r);
  const labelY = 34 + 26 * Math.cos(r);
  return (
    <g pointerEvents="none">
      <g transform={`translate(30 34) rotate(${deg})`}>
        <path d="M 0 14 L 6 -6 L 0 -2 L -6 -6 Z" fill="var(--color-plan-wall)" />
      </g>
      <text x={labelX} y={labelY} dominantBaseline="middle" textAnchor="middle" fontSize={12} fontWeight={700} fill="var(--color-ink)">
        {vi.review.northLetter}
      </text>
    </g>
  );
}
