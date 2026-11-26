import type { PlanFloor, Point } from '../api/types';
import { labelPointOf, needsReview, unitDir, wallQuad } from './plan';

/**
 * Đặt nhãn phòng và nhãn kích thước trên mặt bằng, tính trong không gian màn hình (px).
 * Hàm thuần: không phụ thuộc React hay DOM, nên kiểm thử được bằng node (xem scripts/room-labels.test.ts).
 *
 * Chướng ngại (mọi nhãn phải tránh): tường (đoạn có độ dày), cung mở cửa, cầu thang, ô kỹ thuật,
 * đường kích thước và vạch phụ, nút điều khiển, nhãn đã đặt, và biên khung nhìn.
 *
 * Nhãn phòng: thử nhiều vị trí ứng viên trong phòng (trọng tâm, tâm vùng lớn nhất, lưới quanh đó), với
 * các cỡ chữ từ đầy đủ xuống chỉ tên. Không vừa thì ẩn; phòng đang chọn/trỏ luôn hiện.
 * Nhãn kích thước: đặt hai bên đường kích thước, kẹp vào khung nhìn, né các nhãn khác.
 */

export type Pt = Point;

export interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

/** Đo bề rộng chữ (px). Trên trình duyệt dùng canvas với đúng phông; kiểm thử dùng ước lượng. */
export type MeasureFn = (text: string, px: number, weight: number) => number;

export interface LabelView {
  zoom: number;
  tx: number;
  ty: number;
}

export interface RoomLabelInput {
  id: string;
  name: string;
  areaText: string;
  review: boolean;
  polygon: Point[];
}

export interface DimLabelInput {
  id: string;
  text: string;
  /** Đường kích thước (mm), đã lệch ra khỏi tường. */
  a: Point;
  b: Point;
}

/** Hình học cản đã đổi sang mm. Màn hình sẽ được tính trong layoutLabels. */
export interface LabelScene {
  rooms: RoomLabelInput[];
  dims: DimLabelInput[];
  /** Đa giác cản (mm): tường, cung mở cửa, cầu thang, ô kỹ thuật. */
  polys: Point[][];
  /** Đoạn cản mỏng (mm), vẽ thành dải vài px: đường kích thước, vạch phụ. */
  segs: { a: Point; b: Point }[];
  /** Điểm cản dạng hình vuông, bán kính tính theo px màn hình (ví dụ tủ rack gợi ý). */
  markers: { p: Point; rPx: number }[];
}

export interface PlacedRoomLabel {
  id: string;
  /** Tâm nhãn, tọa độ mm (đã đổi ngược từ màn hình). */
  cx: number;
  cy: number;
  nameSize: number;
  /** Cỡ chữ theo px màn hình; 0 nghĩa là không hiện dòng đó. */
  areaSize: number;
  reviewSize: number;
  /** Chiều cao và rộng khối nhãn theo px màn hình. */
  height: number;
  width: number;
}

export interface PlacedDimLabel {
  id: string;
  cx: number;
  cy: number;
  size: number;
  text: string;
  width: number;
  height: number;
}

export interface LabelLayout {
  rooms: PlacedRoomLabel[];
  dims: PlacedDimLabel[];
  hiddenRooms: string[];
  hiddenDims: string[];
}

export interface LabelOptions {
  selectedRoom: string | null;
  selectedDim: string | null;
  hovered: string | null;
  /** Có chú giải ở góc dưới trái (chiếm chỗ). */
  legend: boolean;
  /** Màn hình hẹp (điện thoại): mật độ nhãn thấp khi thu nhỏ. */
  compact: boolean;
  /** Chữ của nhãn cảnh báo "cần xem lại". */
  reviewText: string;
  measure?: MeasureFn;
}

/** Ước lượng bề rộng chữ khi không có canvas. Hệ số hơi rộng để không đánh giá thấp. */
export function estimateTextWidth(text: string, px: number, weight: number): number {
  const factor = weight >= 600 ? 0.62 : 0.56;
  return [...text].length * px * factor;
}

export function formatArea(m2: number): string {
  return `${m2.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²`;
}

/** Khoảng cách vẽ kích thước so với tường và độ dài vạch phụ (mm), giữ đồng bộ với PlanCanvas. */
const DIM_OFFSET_MM = 380;
const DIM_EXT_START_MM = 60;
const DIM_TICK_MM = 40;

/** Chuyển bản vẽ thành hình học cản và danh sách nhãn (mm). */
export function buildLabelScene(floor: PlanFloor): LabelScene {
  const rooms: RoomLabelInput[] = floor.rooms.map((r) => ({
    id: r.id,
    name: r.name,
    areaText: formatArea(r.area_m2),
    review: needsReview(r),
    polygon: r.polygon,
  }));
  const polys: Point[][] = [];
  const segs: LabelScene['segs'] = [];
  const markers: LabelScene['markers'] = [];
  const dims: DimLabelInput[] = [];

  for (const w of floor.walls) polys.push(wallQuad(w));

  for (const o of floor.openings ?? []) {
    if (o.kind !== 'cua_di') continue;
    const wall = floor.walls.find((w) => w.id === o.wall_id);
    if (!wall) continue;
    // Cánh cửa mở ra: quạt bán kính W quanh bản lề a, từ hướng tường (b) đến hướng cánh (a + n*W).
    const dir = unitDir(wall.p1, wall.p2);
    const n: Point = [-dir[1], dir[0]];
    const W = o.width_mm;
    const c = o.center_mm;
    const a: Point = [c[0] - (dir[0] * W) / 2, c[1] - (dir[1] * W) / 2];
    const fan: Point[] = [a];
    const STEPS = 12;
    for (let i = 0; i <= STEPS; i++) {
      const t = (i / STEPS) * (Math.PI / 2);
      const cs = Math.cos(t);
      const sn = Math.sin(t);
      fan.push([a[0] + (dir[0] * cs + n[0] * sn) * W, a[1] + (dir[1] * cs + n[1] * sn) * W]);
    }
    polys.push(fan);
  }

  for (const s of floor.stairs ?? []) polys.push(s.polygon);
  for (const rs of floor.risers ?? []) {
    const [x, y] = rs.position_mm;
    const [w, h] = rs.size_mm;
    polys.push([
      [x, y],
      [x + w, y],
      [x + w, y + h],
      [x, y + h],
    ]);
  }
  for (const rc of floor.rack_candidates ?? []) markers.push({ p: rc.position_mm, rPx: 8 });

  for (const d of floor.dimensions ?? []) {
    const dir = unitDir(d.p1, d.p2);
    const n: Point = [-dir[1], dir[0]];
    const a: Point = [d.p1[0] + n[0] * DIM_OFFSET_MM, d.p1[1] + n[1] * DIM_OFFSET_MM];
    const b: Point = [d.p2[0] + n[0] * DIM_OFFSET_MM, d.p2[1] + n[1] * DIM_OFFSET_MM];
    dims.push({ id: d.id, text: d.value_mm.toLocaleString('vi-VN'), a, b });
    segs.push({ a, b });
    segs.push({
      a: [d.p1[0] + n[0] * DIM_EXT_START_MM, d.p1[1] + n[1] * DIM_EXT_START_MM],
      b: [a[0] + n[0] * DIM_EXT_START_MM, a[1] + n[1] * DIM_EXT_START_MM],
    });
    segs.push({
      a: [d.p2[0] + n[0] * DIM_EXT_START_MM, d.p2[1] + n[1] * DIM_EXT_START_MM],
      b: [b[0] + n[0] * DIM_EXT_START_MM, b[1] + n[1] * DIM_EXT_START_MM],
    });
    const tk: Point = [dir[0] + n[0], dir[1] + n[1]];
    for (const e of [a, b]) {
      segs.push({ a: [e[0] - tk[0] * DIM_TICK_MM, e[1] - tk[1] * DIM_TICK_MM], b: [e[0] + tk[0] * DIM_TICK_MM, e[1] + tk[1] * DIM_TICK_MM] });
    }
  }
  return { rooms, dims, polys, segs, markers };
}

/* ---------- Hình học trên màn hình ---------- */

const PAD = 4; // khoảng cách tối thiểu từ nhãn đến mép khung nhìn (px)
const GAP = 3; // khoảng cách tối thiểu giữa hai nhãn (px)
const CLEAR = 2; // đệm quanh tường, cửa, kích thước (px)
const SEG_HALF = 2; // nửa độ dày của đoạn cản mỏng (px)
const DIM_GAP = 6; // khoảng từ đường kích thước đến mép nhãn (px)
const DIM_SIZE = 12;
const LOW_DETAIL_ZOOM = 0.045; // px trên mm; dưới mức này trên điện thoại chỉ hiện tên phòng
const DIM_LIMIT_LOW = 3; // khi mật độ thấp, chỉ hiện nhãn của 3 kích thước dài nhất
const MAX_GRID = 40; // số ô lưới ứng viên tối đa mỗi chiều

const FULL_SIZES = [14, 13, 12];
const NAME_SIZES = [14, 13, 12, 11, 10];

interface Obs {
  pts: Pt[];
  bb: Box;
}

interface Sz {
  nameSize: number;
  withArea: boolean;
  withReview: boolean;
}

interface Block {
  width: number;
  height: number;
  areaSize: number;
  reviewSize: number;
}

function bboxPts(pts: Pt[]): Box | null {
  if (pts.length === 0) return null;
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const [x, y] of pts) {
    if (x < x0) x0 = x;
    if (y < y0) y0 = y;
    if (x > x1) x1 = x;
    if (y > y1) y1 = y;
  }
  return { x0, y0, x1, y1 };
}

function rectPts(r: Box): Pt[] {
  return [
    [r.x0, r.y0],
    [r.x1, r.y0],
    [r.x1, r.y1],
    [r.x0, r.y1],
  ];
}

function inflate(r: Box, m: number): Box {
  return { x0: r.x0 - m, y0: r.y0 - m, x1: r.x1 + m, y1: r.y1 + m };
}

function bbOverlap(a: Box, b: Box): boolean {
  return a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
}

function inBox(p: Pt, r: Box): boolean {
  return p[0] >= r.x0 && p[0] <= r.x1 && p[1] >= r.y0 && p[1] <= r.y1;
}

function pointInPoly(p: Pt, poly: Pt[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function orient(a: Pt, b: Pt, c: Pt): number {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

function segsCross(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const d1 = orient(c, d, a);
  const d2 = orient(c, d, b);
  const d3 = orient(a, b, c);
  const d4 = orient(a, b, d);
  return d1 * d2 <= 0 && d3 * d4 <= 0;
}

function distPtSeg(p: Pt, a: Pt, b: Pt): number {
  const vx = b[0] - a[0];
  const vy = b[1] - a[1];
  const l2 = vx * vx + vy * vy;
  let t = l2 > 0 ? ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2 : 0;
  t = Math.min(1, Math.max(0, t));
  const dx = a[0] + vx * t - p[0];
  const dy = a[1] + vy * t - p[1];
  return Math.hypot(dx, dy);
}

function edgeClearance(p: Pt, poly: Pt[]): number {
  let best = Infinity;
  for (let i = 0; i < poly.length; i++) {
    best = Math.min(best, distPtSeg(p, poly[i], poly[(i + 1) % poly.length]));
  }
  return best;
}

/** Đa giác (có thể lõm) có chạm hình chữ nhật không (kể cả nằm trọn trong nhau). */
function polyRectHit(poly: Pt[], r: Box): boolean {
  for (const p of poly) if (inBox(p, r)) return true;
  const rc = rectPts(r);
  if (pointInPoly(rc[0], poly)) return true;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i];
    const b = poly[(i + 1) % poly.length];
    for (let j = 0; j < 4; j++) {
      if (segsCross(a, b, rc[j], rc[(j + 1) % 4])) return true;
    }
  }
  return false;
}

/** Hình chữ nhật nằm trọn trong đa giác: bốn góc trong, và không đỉnh nào lọt vào hình chữ nhật. */
function rectInsidePoly(r: Box, poly: Pt[]): boolean {
  const rc = rectPts(r);
  for (const c of rc) if (!pointInPoly(c, poly)) return false;
  for (const p of poly) if (inBox(p, r)) return false;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i];
    const b = poly[(i + 1) % poly.length];
    for (let j = 0; j < 4; j++) {
      if (segsCross(a, b, rc[j], rc[(j + 1) % 4])) return false;
    }
  }
  return true;
}

function thickQuad(a: Pt, b: Pt, h: number): Pt[] {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len = Math.hypot(dx, dy) || 1;
  const nx = (-dy / len) * h;
  const ny = (dx / len) * h;
  return [
    [a[0] + nx, a[1] + ny],
    [b[0] + nx, b[1] + ny],
    [b[0] - nx, b[1] - ny],
    [a[0] - nx, a[1] - ny],
  ];
}

/** Các ô lưới (tâm ô) trong hình chữ nhật, bước tối thiểu 4px và không quá MAX_GRID ô mỗi chiều. */
function gridCenters(r: Box): Pt[] {
  const w = r.x1 - r.x0;
  const h = r.y1 - r.y0;
  if (w <= 0 || h <= 0) return [];
  const sx = Math.max(4, w / MAX_GRID);
  const sy = Math.max(4, h / MAX_GRID);
  const out: Pt[] = [];
  for (let y = r.y0 + sy / 2; y < r.y1; y += sy) {
    for (let x = r.x0 + sx / 2; x < r.x1; x += sx) out.push([x, y]);
  }
  return out;
}

/* ---------- Đặt nhãn ---------- */

function blockOf(room: RoomLabelInput, sz: Sz, reviewText: string, measure: MeasureFn): Block {
  const areaSize = sz.withArea ? (sz.nameSize * 12) / 14 : 0;
  const reviewSize = sz.withReview ? (sz.nameSize * 11) / 14 : 0;
  let height = sz.nameSize;
  let width = measure(room.name, sz.nameSize, 600);
  if (areaSize) {
    height += 4 + areaSize;
    width = Math.max(width, measure(room.areaText, areaSize, 400));
  }
  if (reviewSize) {
    height += 3 + reviewSize;
    width = Math.max(width, measure(reviewText, reviewSize, 700));
  }
  return { width: width + 6, height, areaSize, reviewSize };
}

/**
 * Đặt nhãn cho mặt bằng trong khung nhìn có kích thước width x height (px).
 * Trả về nhãn đã đặt (tâm tính bằng mm để vẽ theo phép biến đổi hiện tại) và danh sách bị ẩn.
 */
export function layoutLabels(scene: LabelScene, view: LabelView, width: number, height: number, opts: LabelOptions): LabelLayout {
  const layout: LabelLayout = { rooms: [], dims: [], hiddenRooms: [], hiddenDims: [] };
  if (!(width > 0 && height > 0)) {
    layout.hiddenRooms = scene.rooms.map((r) => r.id);
    layout.hiddenDims = scene.dims.map((d) => d.id);
    return layout;
  }
  const measure = opts.measure ?? estimateTextWidth;
  const z = view.zoom;
  const { tx, ty } = view;
  const toS = (p: Pt): Pt => [p[0] * z + tx, p[1] * z + ty];
  const viewBox: Box = { x0: PAD, y0: PAD, x1: width - PAD, y1: height - PAD };
  const lowDetail = opts.compact && z < LOW_DETAIL_ZOOM;

  // Chướng ngại trên màn hình.
  const obs: Obs[] = [];
  const addObs = (pts: Pt[]) => {
    const bb = bboxPts(pts);
    if (bb) obs.push({ pts, bb });
  };
  for (const p of scene.polys) addObs(p.map(toS));
  for (const s of scene.segs) addObs(thickQuad(toS(s.a), toS(s.b), SEG_HALF));
  for (const m of scene.markers) {
    const c = toS(m.p);
    addObs(rectPts({ x0: c[0] - m.rPx, y0: c[1] - m.rPx, x1: c[0] + m.rPx, y1: c[1] + m.rPx }));
  }
  // Nút phóng to/thu nhỏ (góc trên phải, 3 nút 44px), mũi tên Bắc (góc trên trái), chú giải (dưới trái).
  const reserved: Box[] = [
    { x0: width - 60, y0: 0, x1: width, y1: 160 },
    { x0: 0, y0: 0, x1: 72, y1: 84 },
  ];
  if (opts.legend) reserved.push({ x0: 0, y0: height - 76, x1: Math.min(width, 240), y1: height });
  for (const r of reserved) addObs(rectPts(r));

  const hitsObs = (b: Box): boolean => {
    const bi = inflate(b, CLEAR);
    for (const o of obs) {
      if (bbOverlap(o.bb, bi) && polyRectHit(o.pts, bi)) return true;
    }
    return false;
  };
  const countObs = (b: Box): number => {
    const bi = inflate(b, CLEAR);
    let n = 0;
    for (const o of obs) if (bbOverlap(o.bb, bi) && polyRectHit(o.pts, bi)) n++;
    return n;
  };

  const placedBoxes: Box[] = [];
  const hitsLabel = (b: Box): boolean => placedBoxes.some((p) => bbOverlap(inflate(p, GAP), b));
  const countLabel = (b: Box): number => placedBoxes.filter((p) => bbOverlap(inflate(p, GAP), b)).length;

  const inViewport = (b: Box) => b.x0 >= PAD && b.y0 >= PAD && b.x1 <= width - PAD && b.y1 <= height - PAD;
  const clampBox = (b: Box): Box => {
    const w = b.x1 - b.x0;
    const h = b.y1 - b.y0;
    const x0 = Math.min(Math.max(b.x0, PAD), width - PAD - w);
    const y0 = Math.min(Math.max(b.y0, PAD), height - PAD - h);
    return { x0, y0, x1: x0 + w, y1: y0 + h };
  };
  const boxAt = (c: Pt, w: number, h: number): Box => ({ x0: c[0] - w / 2, y0: c[1] - h / 2, x1: c[0] + w / 2, y1: c[1] + h / 2 });

  // ---- Nhãn phòng ----
  const roomItems = scene.rooms.map((room) => {
    const rp = room.polygon.map(toS);
    const rbb = bboxPts(rp);
    const pri = room.id === opts.selectedRoom || room.id === opts.hovered;
    return { room, rp, rbb, pri, area: rbb ? (rbb.x1 - rbb.x0) * (rbb.y1 - rbb.y0) : 0 };
  });
  roomItems.sort((a, b) => {
    if (a.pri !== b.pri) return a.pri ? -1 : 1;
    if (a.pri && a.room.id === opts.selectedRoom && b.room.id !== opts.selectedRoom) return -1;
    if (b.pri && b.room.id === opts.selectedRoom && a.room.id !== opts.selectedRoom) return 1;
    return b.area - a.area;
  });

  for (const { room, rp, rbb, pri } of roomItems) {
    if (!rbb || rp.length < 3) {
      layout.hiddenRooms.push(room.id);
      continue;
    }
    if (!pri && !bbOverlap(rbb, viewBox)) {
      layout.hiddenRooms.push(room.id);
      continue;
    }
    // Ứng viên: lưới trong vùng phòng nhìn thấy, xếp theo khoảng cách tới tâm vùng lớn nhất (pole) và trọng tâm.
    const clip: Box = {
      x0: Math.max(rbb.x0, PAD),
      y0: Math.max(rbb.y0, PAD),
      x1: Math.min(rbb.x1, width - PAD),
      y1: Math.min(rbb.y1, height - PAD),
    };
    const cells = gridCenters(clip);
    const c0 = toS(labelPointOf(room.polygon));
    let pole: Pt = c0;
    let bestClear = -1;
    for (const p of cells) {
      if (!pointInPoly(p, rp)) continue;
      const clr = edgeClearance(p, rp);
      if (clr > bestClear) {
        bestClear = clr;
        pole = p;
      }
    }
    const centers = cells
      .map((c) => ({ c, s: Math.hypot(c[0] - pole[0], c[1] - pole[1]) + 0.35 * Math.hypot(c[0] - c0[0], c[1] - c0[1]) }))
      .sort((a, b) => a.s - b.s)
      .map((x) => x.c);

    // Các phương án cỡ chữ: đầy đủ (tên, diện tích, cảnh báo) trước, rồi chỉ tên.
    const fullAllowed = pri || !lowDetail;
    const options: Sz[] = [];
    if (fullAllowed) {
      for (const s of FULL_SIZES) options.push({ nameSize: s, withArea: true, withReview: room.review });
    }
    const minName = pri ? 11 : 10;
    for (const s of NAME_SIZES) if (s >= minName) options.push({ nameSize: s, withArea: false, withReview: false });

    let chosen: { box: Box; block: Block; sz: Sz } | null = null;
    outer: for (const sz of options) {
      const block = blockOf(room, sz, opts.reviewText, measure);
      for (const c of centers) {
        const b = boxAt(c, block.width, block.height);
        if (!inViewport(b)) continue;
        if (!rectInsidePoly(b, rp)) continue;
        if (hitsObs(b) || hitsLabel(b)) continue;
        chosen = { box: b, block, sz };
        break outer;
      }
    }

    if (!chosen && pri) {
      // Phòng đang chọn/trỏ luôn có nhãn. Không còn chỗ sạch: lấy phương án và vị trí ít va chạm nhất
      // (ưu tiên cỡ chữ lớn khi số va chạm bằng nhau), kẹp vào khung nhìn.
      let best: { box: Box; block: Block; sz: Sz; n: number } | null = null;
      // Vùng tìm rộng hơn phòng 40px (nhãn đang trỏ có thể lấn sang phòng bên cạnh), gần tâm phòng trước.
      const wide: Box = {
        x0: Math.max(rbb.x0 - 40, PAD),
        y0: Math.max(rbb.y0 - 40, PAD),
        x1: Math.min(rbb.x1 + 40, width - PAD),
        y1: Math.min(rbb.y1 + 40, height - PAD),
      };
      const pool = gridCenters(wide)
        .map((p) => ({ p, d: Math.hypot(p[0] - c0[0], p[1] - c0[1]) }))
        .sort((x, y) => x.d - y.d)
        .slice(0, 1200)
        .map((x) => x.p);
      search: for (const sz of options) {
        const block = blockOf(room, sz, opts.reviewText, measure);
        for (const c of pool) {
          const b = clampBox(boxAt(c, block.width, block.height));
          const n = countObs(b) + countLabel(b) * 4;
          if (!best || n < best.n) best = { box: b, block, sz, n };
          if (best.n === 0) break search;
        }
      }
      if (best) chosen = { box: best.box, block: best.block, sz: best.sz };
    }

    if (!chosen) {
      layout.hiddenRooms.push(room.id);
      continue;
    }
    placedBoxes.push(chosen.box);
    const { box, block, sz } = chosen;
    layout.rooms.push({
      id: room.id,
      cx: ((box.x0 + box.x1) / 2 - tx) / z,
      cy: ((box.y0 + box.y1) / 2 - ty) / z,
      nameSize: sz.nameSize,
      areaSize: block.areaSize,
      reviewSize: block.reviewSize,
      height: block.height,
      width: block.width,
    });
  }

  // ---- Nhãn kích thước ----
  const dimItems = scene.dims.map((d) => {
    const a = toS(d.a);
    const b = toS(d.b);
    return { d, a, b, len: Math.hypot(b[0] - a[0], b[1] - a[1]), pri: d.id === opts.selectedDim };
  });
  dimItems.sort((x, y) => {
    if (x.pri !== y.pri) return x.pri ? -1 : 1;
    return y.len - x.len;
  });
  let nonPriRank = 0;
  for (const { d, a, b, len, pri } of dimItems) {
    if (len < 1) {
      layout.hiddenDims.push(d.id);
      continue;
    }
    if (!pri) {
      if (lowDetail && nonPriRank >= DIM_LIMIT_LOW) {
        layout.hiddenDims.push(d.id);
        nonPriRank++;
        continue;
      }
      nonPriRank++;
    }
    const u: Pt = [(b[0] - a[0]) / len, (b[1] - a[1]) / len];
    const nrm: Pt = [-u[1], u[0]];
    const mid: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const w = measure(d.text, DIM_SIZE, 600) + 6;
    const h = DIM_SIZE + 2;
    const off = DIM_GAP + h / 2;

    // Ứng viên: hai bên đường kích thước, dịch dọc theo đường, ở khoảng cách sát rồi xa hơn.
    const cands: Box[] = [];
    for (const mult of [1, 2.2]) {
      for (const t of [0, 0.2, -0.2, 0.35, -0.35, 0.45, -0.45]) {
        for (const s of [1, -1]) {
          const c: Pt = [mid[0] + u[0] * t * len + nrm[0] * s * off * mult, mid[1] + u[1] * t * len + nrm[1] * s * off * mult];
          cands.push(clampBox(boxAt(c, w, h))); // kẹp vào khung nhìn thay vì bỏ
        }
      }
    }
    let chosen: Box | null = null;
    let fallback: Box | null = null;
    let fallbackN = Infinity;
    for (const b0 of cands) {
      if (!hitsObs(b0) && !hitsLabel(b0)) {
        chosen = b0;
        break;
      }
      if (pri) {
        const n = countObs(b0) + countLabel(b0) * 4;
        if (n < fallbackN) {
          fallbackN = n;
          fallback = b0;
        }
      }
    }
    if (!chosen && pri && fallback) chosen = fallback;
    if (!chosen) {
      layout.hiddenDims.push(d.id);
      continue;
    }
    placedBoxes.push(chosen);
    layout.dims.push({
      id: d.id,
      cx: ((chosen.x0 + chosen.x1) / 2 - tx) / z,
      cy: ((chosen.y0 + chosen.y1) / 2 - ty) / z,
      size: DIM_SIZE,
      text: d.text,
      width: w,
      height: h,
    });
  }
  return layout;
}
