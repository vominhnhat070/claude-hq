/**
 * Kiểm tra độc lập cho nhãn mặt bằng. Không dùng lại thuật toán đặt nhãn: hình học tường, cửa và đường
 * kích thước được dựng lại từ dữ liệu thô (JSON mặt bằng), rồi đo chồng lấp bằng phép tách trục (SAT) trên
 * các đa giác lồi. Dùng cho kiểm thử tự động (room-labels.test.ts) và phép đo trước/sau.
 */
import type { PlanFloor, Point } from '../src/api/types';
import { unitDir, wallQuad } from '../src/lib/plan';

export type Pt = Point;
export interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}
export interface View {
  zoom: number;
  tx: number;
  ty: number;
}

export type ObsKind = 'wall' | 'door' | 'stair' | 'dimLine' | 'control';
export interface Obstacle {
  kind: ObsKind;
  poly: Pt[];
}

export interface PlacedBox {
  id: string;
  kind: 'room' | 'dim';
  box: Box;
  /** Phòng của nhãn (để kiểm tra nhãn nằm trong phòng). */
  roomPoly?: Pt[];
  /** Nhãn của phòng đang chọn/trỏ: được phép nằm ngoài phòng nếu không còn chỗ. */
  priority?: boolean;
}

const SEG_HALF = 2;
const DIM_OFFSET = 380;
const DIM_EXT = 60;
const DIM_TICK = 40;

const toS = (p: Pt, v: View): Pt => [p[0] * v.zoom + v.tx, p[1] * v.zoom + v.ty];

function thick(a: Pt, b: Pt, h: number): Pt[] {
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

/** Mọi chướng ngại trên màn hình, dựng độc lập từ dữ liệu thô. */
export function screenObstacles(floor: PlanFloor, v: View): Obstacle[] {
  const out: Obstacle[] = [];
  for (const w of floor.walls) out.push({ kind: 'wall', poly: wallQuad(w).map((p) => toS(p, v)) });
  for (const o of floor.openings ?? []) {
    if (o.kind !== 'cua_di') continue; // cửa sổ nằm trọn trong tường, đã có ô tường
    const wall = floor.walls.find((w) => w.id === o.wall_id);
    if (!wall) continue;
    const dir = unitDir(wall.p1, wall.p2);
    const n: Pt = [-dir[1], dir[0]];
    const W = o.width_mm;
    const c = o.center_mm;
    const a: Pt = [c[0] - (dir[0] * W) / 2, c[1] - (dir[1] * W) / 2];
    // Cánh cửa quét quạt bán kính W quanh bản lề a, từ hướng tường đến hướng cánh (đúng nét vẽ).
    const fan: Pt[] = [a];
    for (let i = 0; i <= 12; i++) {
      const t = (i / 12) * (Math.PI / 2);
      fan.push([a[0] + (dir[0] * Math.cos(t) + n[0] * Math.sin(t)) * W, a[1] + (dir[1] * Math.cos(t) + n[1] * Math.sin(t)) * W]);
    }
    out.push({ kind: 'door', poly: fan.map((p) => toS(p, v)) });
  }
  for (const s of floor.stairs ?? []) out.push({ kind: 'stair', poly: s.polygon.map((p) => toS(p, v)) });
  for (const rs of floor.risers ?? []) {
    const [x, y] = rs.position_mm;
    const [w, h] = rs.size_mm;
    out.push({
      kind: 'stair',
      poly: [
        [x, y],
        [x + w, y],
        [x + w, y + h],
        [x, y + h],
      ].map((p) => toS(p as Pt, v)),
    });
  }
  for (const d of floor.dimensions ?? []) {
    const dir = unitDir(d.p1, d.p2);
    const n: Pt = [-dir[1], dir[0]];
    const a: Pt = [d.p1[0] + n[0] * DIM_OFFSET, d.p1[1] + n[1] * DIM_OFFSET];
    const b: Pt = [d.p2[0] + n[0] * DIM_OFFSET, d.p2[1] + n[1] * DIM_OFFSET];
    const segs: Array<[Pt, Pt]> = [
      [a, b],
      [
        [d.p1[0] + n[0] * DIM_EXT, d.p1[1] + n[1] * DIM_EXT],
        [a[0] + n[0] * DIM_EXT, a[1] + n[1] * DIM_EXT],
      ],
      [
        [d.p2[0] + n[0] * DIM_EXT, d.p2[1] + n[1] * DIM_EXT],
        [b[0] + n[0] * DIM_EXT, b[1] + n[1] * DIM_EXT],
      ],
    ];
    const tk: Pt = [dir[0] + n[0], dir[1] + n[1]];
    for (const e of [a, b]) {
      segs.push([
        [e[0] - tk[0] * DIM_TICK, e[1] - tk[1] * DIM_TICK],
        [e[0] + tk[0] * DIM_TICK, e[1] + tk[1] * DIM_TICK],
      ]);
    }
    for (const [p, q] of segs) out.push({ kind: 'dimLine', poly: thick(toS(p, v), toS(q, v), SEG_HALF) });
  }
  return out;
}

/** Vùng giao diện nằm trên khung vẽ: nút phóng to/thu nhỏ, mũi tên Bắc, chú giải (luôn tính, cho chắc). */
export function controlBoxes(w: number, h: number): Box[] {
  return [
    { x0: w - 52, y0: 8, x1: w - 8, y1: 156 },
    { x0: 0, y0: 0, x1: 70, y1: 80 },
    { x0: 0, y0: h - 76, x1: Math.min(w, 240), y1: h },
  ];
}

/** Tách trục cho đa giác lồi và hình chữ nhật trục. Chạm nhau (chỉ trùng cạnh) không tính là chồng. */
export function convexHitsBox(poly: Pt[], b: Box): boolean {
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const [x, y] of poly) {
    minX = Math.min(minX, x);
    maxX = Math.max(maxX, x);
    minY = Math.min(minY, y);
    maxY = Math.max(maxY, y);
  }
  if (maxX <= b.x0 || minX >= b.x1 || maxY <= b.y0 || minY >= b.y1) return false;
  const corners: Pt[] = [
    [b.x0, b.y0],
    [b.x1, b.y0],
    [b.x1, b.y1],
    [b.x0, b.y1],
  ];
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i];
    const q = poly[(i + 1) % poly.length];
    const nx = -(q[1] - p[1]);
    const ny = q[0] - p[0];
    let pmin = Infinity;
    let pmax = -Infinity;
    for (const [x, y] of poly) {
      const d = x * nx + y * ny;
      pmin = Math.min(pmin, d);
      pmax = Math.max(pmax, d);
    }
    let bmin = Infinity;
    let bmax = -Infinity;
    for (const [x, y] of corners) {
      const d = x * nx + y * ny;
      bmin = Math.min(bmin, d);
      bmax = Math.max(bmax, d);
    }
    if (pmax <= bmin || bmax <= pmin) return false;
  }
  return true;
}

export function boxesOverlap(a: Box, b: Box): boolean {
  return a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
}

export function pointInPoly(p: Pt, poly: Pt[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export interface Violations {
  wall: number;
  door: number;
  stair: number;
  dimLine: number;
  control: number;
  label: number;
  clipped: number;
  outsideRoom: number;
  nonConvex: number;
  details: string[];
}

export function emptyViolations(): Violations {
  return { wall: 0, door: 0, stair: 0, dimLine: 0, control: 0, label: 0, clipped: 0, outsideRoom: 0, nonConvex: 0, details: [] };
}

export function totalViolations(v: Violations): number {
  return v.wall + v.door + v.stair + v.dimLine + v.control + v.label + v.clipped + v.outsideRoom + v.nonConvex;
}

/** Kiểm tra các nhãn đã đặt so với mọi chướng ngại, biên khung nhìn, và phòng của nhãn. */
export function checkPlacement(obs: Obstacle[], w: number, h: number, placed: PlacedBox[]): Violations {
  const v = emptyViolations();
  const note = (msg: string) => {
    if (v.details.length < 12) v.details.push(msg);
  };
  // Đa giác phải lồi để SAT đúng.
  for (const o of obs) {
    let sign = 0;
    let ok = true;
    for (let i = 0; i < o.poly.length; i++) {
      const a = o.poly[i];
      const b = o.poly[(i + 1) % o.poly.length];
      const c = o.poly[(i + 2) % o.poly.length];
      const cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
      if (Math.abs(cr) < 1e-9) continue;
      if (sign === 0) sign = Math.sign(cr);
      else if (Math.sign(cr) !== sign) ok = false;
    }
    if (!ok) v.nonConvex++;
  }
  for (const p of placed) {
    const b = p.box;
    const tag = `${p.kind}:${p.id}`;
    if (b.x0 < 0 || b.y0 < 0 || b.x1 > w || b.y1 > h) {
      v.clipped++;
      note(`cắt: ${tag} [${b.x0.toFixed(0)},${b.y0.toFixed(0)},${b.x1.toFixed(0)},${b.y1.toFixed(0)}] trong ${w}x${h}`);
    }
    for (const o of obs) {
      if (!convexHitsBox(o.poly, b)) continue;
      if (o.kind === 'wall') v.wall++;
      else if (o.kind === 'door') v.door++;
      else if (o.kind === 'stair') v.stair++;
      else if (o.kind === 'dimLine') v.dimLine++;
      else v.control++;
      note(`chồng ${o.kind}: ${tag}`);
    }
    if (p.roomPoly && !p.priority) {
      const corners: Pt[] = [
        [b.x0, b.y0],
        [b.x1, b.y0],
        [b.x1, b.y1],
        [b.x0, b.y1],
      ];
      if (!corners.every((c) => pointInPoly(c, p.roomPoly!))) {
        v.outsideRoom++;
        note(`ra ngoài phòng: ${tag}`);
      }
    }
  }
  for (let i = 0; i < placed.length; i++) {
    for (let j = i + 1; j < placed.length; j++) {
      if (boxesOverlap(placed[i].box, placed[j].box)) {
        v.label++;
        note(`nhãn chồng: ${placed[i].kind}:${placed[i].id} / ${placed[j].kind}:${placed[j].id}`);
      }
    }
  }
  return v;
}

/** Đổi kết quả của layoutLabels thành khung trên màn hình. */
export function boxFromCenter(cxMm: number, cyMm: number, width: number, height: number, v: View): Box {
  const cx = cxMm * v.zoom + v.tx;
  const cy = cyMm * v.zoom + v.ty;
  return { x0: cx - width / 2, y0: cy - height / 2, x1: cx + width / 2, y1: cy + height / 2 };
}
