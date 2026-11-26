import type {
  PlanDoc,
  PlanFloor,
  PlanOpening,
  PlanRoom,
  PlanWall,
  Point,
  RoomType,
} from '../api/types';

/**
 * Hình học và thao tác trên mặt bằng. Mọi hàm đều trả về đối tượng mới, không sửa đối tượng cũ,
 * để lịch sử hoàn tác và so sánh thay đổi hoạt động đúng.
 * Đơn vị: mm. Trục y hướng xuống (giống màn hình).
 */

/** Sai số khi so sánh hai điểm (mm). */
const EPS = 0.5;

export function pointsEqual(a: Point, b: Point, eps = EPS): boolean {
  return Math.abs(a[0] - b[0]) <= eps && Math.abs(a[1] - b[1]) <= eps;
}

export function dist(a: Point, b: Point): number {
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

export function snapValue(value: number, step: number): number {
  return Math.round(value / step) * step;
}

export function snapPoint(p: Point, step: number): Point {
  return [snapValue(p[0], step), snapValue(p[1], step)];
}

/** Diện tích đa giác, m². */
export function polygonAreaM2(poly: Point[]): number {
  let twice = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    twice += x1 * y2 - x2 * y1;
  }
  return Math.round((Math.abs(twice) / 2 / 1e6) * 100) / 100;
}

export function bboxOf(points: Point[]): { minX: number; minY: number; maxX: number; maxY: number } | null {
  if (points.length === 0) return null;
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const [x, y] of points) {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  }
  return { minX, minY, maxX, maxY };
}

function pointInPolygon(p: Point, poly: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    const crosses = yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi;
    if (crosses) inside = !inside;
  }
  return inside;
}

/** Điểm đặt nhãn phòng: trọng tâm nếu nằm trong phòng, không thì trung bình các đỉnh. */
export function labelPointOf(poly: Point[]): Point {
  let cx = 0;
  let cy = 0;
  let a = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    const f = x1 * y2 - x2 * y1;
    cx += (x1 + x2) * f;
    cy += (y1 + y2) * f;
    a += f;
  }
  if (Math.abs(a) > 1e-6) {
    const c: Point = [cx / (3 * a), cy / (3 * a)];
    if (pointInPolygon(c, poly)) return c;
  }
  const n = poly.length || 1;
  const avg: Point = [poly.reduce((s, p) => s + p[0], 0) / n, poly.reduce((s, p) => s + p[1], 0) / n];
  return avg;
}

export function wallLength(w: PlanWall): number {
  return dist(w.p1, w.p2);
}

/** Vectơ đơn vị của tường (từ p1 đến p2). */
export function unitDir(p1: Point, p2: Point): Point {
  const len = dist(p1, p2) || 1;
  return [(p2[0] - p1[0]) / len, (p2[1] - p1[1]) / len];
}

/** Bốn góc của tường khi vẽ. Kéo dài nửa độ dày ở hai đầu để các góc khép kín. */
export function wallQuad(w: PlanWall): Point[] {
  const dir = unitDir(w.p1, w.p2);
  const half = w.thickness_mm / 2;
  const n: Point = [-dir[1] * half, dir[0] * half];
  const p1: Point = [w.p1[0] - dir[0] * half, w.p1[1] - dir[1] * half];
  const p2: Point = [w.p2[0] + dir[0] * half, w.p2[1] + dir[1] * half];
  return [
    [p1[0] + n[0], p1[1] + n[1]],
    [p2[0] + n[0], p2[1] + n[1]],
    [p2[0] - n[0], p2[1] - n[1]],
    [p1[0] - n[0], p1[1] - n[1]],
  ];
}

/** Có cần người dùng xem lại không: cờ needs_confirmation, hoặc độ tin cậy thấp. */
export const LOW_CONFIDENCE = 0.7;
export function needsReview(el: { needs_confirmation?: boolean; confidence?: number }): boolean {
  if (el.needs_confirmation === true) return true;
  return typeof el.confidence === 'number' && el.confidence < LOW_CONFIDENCE;
}

export function hasAssumed(el: { assumed_fields?: string[] }): boolean {
  return Array.isArray(el.assumed_fields) && el.assumed_fields.length > 0;
}

/* ------------------------------------------------------------------ */
/* Thao tác trên một tầng                                              */
/* ------------------------------------------------------------------ */

/**
 * Đổi một điểm ở mọi nơi nó xuất hiện trên tầng (đầu tường, đỉnh phòng, đầu kích thước, đỉnh cầu thang).
 * Nhờ vậy các tường nối nhau vẫn nối nhau khi kéo.
 */
export function movePointInFloor(floor: PlanFloor, from: Point, to: Point): PlanFloor {
  const target: Point = [to[0], to[1]];
  const moved = (p: Point): Point => (pointsEqual(p, from) ? target : p);

  const walls = floor.walls.map((w) => {
    const p1 = moved(w.p1);
    const p2 = moved(w.p2);
    return p1 === w.p1 && p2 === w.p2 ? w : { ...w, p1, p2 };
  });

  const rooms = floor.rooms.map((r) => {
    if (!r.polygon.some((p) => pointsEqual(p, from))) return r;
    const polygon = r.polygon.map(moved);
    return { ...r, polygon, area_m2: polygonAreaM2(polygon) };
  });

  const dimensions = floor.dimensions?.map((d) => {
    const p1 = moved(d.p1);
    const p2 = moved(d.p2);
    if (p1 === d.p1 && p2 === d.p2) return d;
    const oldLen = dist(d.p1, d.p2);
    // Chỉ cập nhật số đo nếu số đo cũ khớp với độ dài hình học (tức là số đo do bản vẽ suy ra).
    const keepsValue = Math.abs(oldLen - d.value_mm) > 1;
    return { ...d, p1, p2, value_mm: keepsValue ? d.value_mm : Math.round(dist(p1, p2)) };
  });

  const stairs = floor.stairs?.map((s) => {
    if (!s.polygon.some((p) => pointsEqual(p, from))) return s;
    return { ...s, polygon: s.polygon.map(moved) };
  });

  return { ...floor, walls, rooms, dimensions: dimensions ?? floor.dimensions, stairs: stairs ?? floor.stairs };
}

export function updateFloor(plan: PlanDoc, index: number, floor: PlanFloor): PlanDoc {
  return { ...plan, floors: plan.floors.map((f, i) => (i === index ? floor : f)) };
}

/** Đặt đầu cuối của tường (kéo từng đầu hoặc nhập tọa độ). */
export function setWallPoint(floor: PlanFloor, wallId: string, end: 0 | 1, to: Point): PlanFloor {
  const wall = floor.walls.find((w) => w.id === wallId);
  if (!wall) return floor;
  const from = end === 0 ? wall.p1 : wall.p2;
  return movePointInFloor(floor, from, to);
}

/** Đổi độ dài tường, giữ đầu p1 và giữ hướng. */
export function setWallLength(floor: PlanFloor, wallId: string, lengthMm: number): PlanFloor {
  const wall = floor.walls.find((w) => w.id === wallId);
  if (!wall || lengthMm <= 0) return floor;
  const dir = unitDir(wall.p1, wall.p2);
  const newP2: Point = [wall.p1[0] + dir[0] * lengthMm, wall.p1[1] + dir[1] * lengthMm];
  return movePointInFloor(floor, wall.p2, newP2);
}

/** Dịch cả tường (và các lỗ mở trên tường). Đầu nối với tường khác đi theo. */
export function moveWall(floor: PlanFloor, wallId: string, delta: Point): PlanFloor {
  const wall = floor.walls.find((w) => w.id === wallId);
  if (!wall) return floor;
  const o1 = wall.p1;
  const o2 = wall.p2;
  let next = movePointInFloor(floor, o1, [o1[0] + delta[0], o1[1] + delta[1]]);
  next = movePointInFloor(next, o2, [o2[0] + delta[0], o2[1] + delta[1]]);
  const openings = next.openings?.map((o) =>
    o.wall_id === wallId
      ? { ...o, center_mm: [o.center_mm[0] + delta[0], o.center_mm[1] + delta[1]] as Point }
      : o,
  );
  return { ...next, openings: openings ?? next.openings };
}

/** Đặt tâm lỗ mở trên tường theo khoảng cách (mm) tính từ p1 của tường. */
export function openingCenterAt(wall: PlanWall, distanceMm: number, width: number): Point {
  const len = wallLength(wall);
  const clamped = Math.min(Math.max(distanceMm, width / 2), Math.max(width / 2, len - width / 2));
  const dir = unitDir(wall.p1, wall.p2);
  return [wall.p1[0] + dir[0] * clamped, wall.p1[1] + dir[1] * clamped];
}

/** Khoảng cách dọc tường của một điểm (đã chiếu lên đường tâm). */
export function projectAlongWall(wall: PlanWall, p: Point): number {
  const dir = unitDir(wall.p1, wall.p2);
  return (p[0] - wall.p1[0]) * dir[0] + (p[1] - wall.p1[1]) * dir[1];
}

export function setOpening(floor: PlanFloor, openingId: string, patch: Partial<PlanOpening>): PlanFloor {
  return {
    ...floor,
    openings: floor.openings?.map((o) => (o.id === openingId ? { ...o, ...patch } : o)),
  };
}

export function deleteWall(floor: PlanFloor, wallId: string): PlanFloor {
  return {
    ...floor,
    walls: floor.walls.filter((w) => w.id !== wallId),
    openings: floor.openings?.filter((o) => o.wall_id !== wallId),
  };
}

export function deleteOpening(floor: PlanFloor, openingId: string): PlanFloor {
  return { ...floor, openings: floor.openings?.filter((o) => o.id !== openingId) };
}

export function deleteDimension(floor: PlanFloor, dimId: string): PlanFloor {
  return { ...floor, dimensions: floor.dimensions?.filter((d) => d.id !== dimId) };
}

export function setRoom(floor: PlanFloor, roomId: string, patch: Partial<Pick<PlanRoom, 'name' | 'type'>>): PlanFloor {
  return { ...floor, rooms: floor.rooms.map((r) => (r.id === roomId ? { ...r, ...patch } : r)) };
}

/** Đặt số đo kích thước: kéo đầu p2 theo hướng hiện tại. */
export function setDimensionValue(floor: PlanFloor, dimId: string, valueMm: number): PlanFloor {
  const dim = floor.dimensions?.find((d) => d.id === dimId);
  if (!dim || valueMm <= 0) return floor;
  const dir = unitDir(dim.p1, dim.p2);
  const newP2: Point = [dim.p1[0] + dir[0] * valueMm, dim.p1[1] + dir[1] * valueMm];
  const moved = movePointInFloor(floor, dim.p2, newP2);
  return {
    ...moved,
    dimensions: moved.dimensions?.map((d) => (d.id === dimId ? { ...d, value_mm: valueMm, read: false } : d)),
  };
}

/** Xác nhận: bỏ cờ cần xác nhận và đặt độ tin cậy về mức đầy đủ. */
export function confirmElement(floor: PlanFloor, kind: 'room' | 'wall' | 'opening' | 'dimension', id: string): PlanFloor {
  const fix = <T extends { id: string; confidence: number; needs_confirmation?: boolean }>(list: T[]) =>
    list.map((x) => (x.id === id ? { ...x, confidence: 1, ...(x.needs_confirmation !== undefined ? { needs_confirmation: false } : {}) } : x));
  switch (kind) {
    case 'room':
      return { ...floor, rooms: fix(floor.rooms) };
    case 'wall':
      return { ...floor, walls: fix(floor.walls) };
    case 'opening':
      return { ...floor, openings: floor.openings && fix(floor.openings) };
    case 'dimension':
      return { ...floor, dimensions: floor.dimensions && fix(floor.dimensions) };
  }
}

/** Thêm tường mới. Id dạng U-xxxx để không trùng với id từ bản vẽ. */
export function addWall(floor: PlanFloor, p1: Point, p2: Point, thicknessMm: number, material: PlanWall['material']): { floor: PlanFloor; id: string } {
  const id = newId('U-W');
  const wall: PlanWall = {
    id,
    p1,
    p2,
    thickness_mm: thicknessMm,
    material,
    confidence: 1,
    needs_confirmation: false,
  };
  return { floor: { ...floor, walls: [...floor.walls, wall] }, id };
}

export function addOpening(floor: PlanFloor, wallId: string, kind: PlanOpening['kind'] = 'cua_di'): { floor: PlanFloor; id: string } | null {
  const wall = floor.walls.find((w) => w.id === wallId);
  if (!wall) return null;
  const width = kind === 'cua_di' ? 900 : 1200;
  const id = newId('U-O');
  const opening: PlanOpening = {
    id,
    kind,
    wall_id: wallId,
    center_mm: openingCenterAt(wall, wallLength(wall) / 2, width),
    width_mm: width,
    role: 'phu',
    confidence: 1,
  };
  return { floor: { ...floor, openings: [...(floor.openings ?? []), opening] }, id };
}

let idCounter = 0;
function newId(prefix: string): string {
  idCounter += 1;
  return `${prefix}${Date.now().toString(36)}${idCounter.toString(36)}`.slice(0, 60);
}

/* ------------------------------------------------------------------ */
/* Toàn mặt bằng                                                       */
/* ------------------------------------------------------------------ */

/** Tìm phần tử theo id trên mọi tầng. */
export function locateElement(plan: PlanDoc, id: string): { floorIndex: number; kind: 'room' | 'wall' | 'opening' | 'dimension' | 'floor' } | null {
  for (let fi = 0; fi < plan.floors.length; fi++) {
    const f = plan.floors[fi];
    if (f.id === id) return { floorIndex: fi, kind: 'floor' };
    if (f.rooms.some((r) => r.id === id)) return { floorIndex: fi, kind: 'room' };
    if (f.walls.some((w) => w.id === id)) return { floorIndex: fi, kind: 'wall' };
    if (f.openings?.some((o) => o.id === id)) return { floorIndex: fi, kind: 'opening' };
    if (f.dimensions?.some((d) => d.id === id)) return { floorIndex: fi, kind: 'dimension' };
  }
  return null;
}

/**
 * Đổi tỉ lệ toàn bộ mặt bằng (dùng khi hiệu chỉnh bằng số đo đã biết).
 * Chỉ đổi tọa độ và kích thước mặt bằng, không đổi cao trần, hướng Bắc, độ dày tường.
 */
export function scalePlan(plan: PlanDoc, factor: number): PlanDoc {
  if (!Number.isFinite(factor) || factor <= 0) return plan;
  const s = (n: number) => Math.round(n * factor * 10) / 10;
  const sp = (p: Point): Point => [s(p[0]), s(p[1])];
  const floors = plan.floors.map((f) => {
    const rooms = f.rooms.map((r) => {
      const polygon = r.polygon.map(sp);
      return { ...r, polygon, area_m2: polygonAreaM2(polygon) };
    });
    const walls = f.walls.map((w) => ({ ...w, p1: sp(w.p1), p2: sp(w.p2) }));
    const openings = f.openings?.map((o) => ({ ...o, center_mm: sp(o.center_mm), width_mm: s(o.width_mm) }));
    const dimensions = f.dimensions?.map((d) => ({ ...d, p1: sp(d.p1), p2: sp(d.p2), value_mm: Math.round(d.value_mm * factor) }));
    const stairs = f.stairs?.map((st) => ({ ...st, polygon: st.polygon.map(sp) }));
    const risers = f.risers?.map((rs) => ({ ...rs, position_mm: sp(rs.position_mm), size_mm: sp(rs.size_mm) }));
    const rack_candidates = f.rack_candidates?.map((rc) => ({ ...rc, position_mm: sp(rc.position_mm) }));
    return { ...f, rooms, walls, openings, dimensions, stairs, risers, rack_candidates };
  });
  return { ...plan, floors };
}

/** Đếm phần tử cần xem lại trên một tầng (phòng, tường, lỗ mở, kích thước). */
export function reviewCount(floor: PlanFloor): number {
  return (
    floor.rooms.filter(needsReview).length +
    floor.walls.filter(needsReview).length +
    (floor.openings ?? []).filter(needsReview).length +
    (floor.dimensions ?? []).filter(needsReview).length
  );
}

/* ------------------------------------------------------------------ */
/* Nhãn loại phòng, mã khớp backend/app/config/rules.json (room_types)  */
/* ------------------------------------------------------------------ */

export const ROOM_TYPE_ORDER: RoomType[] = [
  'phong_ngu', 'wc', 'phong_thay_do', 'phong_khach', 'bep', 'hanh_lang',
  'kho', 'van_phong', 'phong_hop', 'thu_ngan', 'trung_bay', 'ngoai_troi',
  'ky_thuat', 'cau_thang', 'cong_san', 'khac',
];

/** Kiểm tra nhanh một chuỗi có phải mã loại phòng hợp lệ không. */
export function isRoomType(code: string): code is RoomType {
  return (ROOM_TYPE_ORDER as string[]).includes(code);
}
