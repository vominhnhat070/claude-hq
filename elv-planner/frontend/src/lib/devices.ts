import type { BuildingType, Device, DeviceType, PlanDoc, PlanFloor, PlanRoom, Point } from '../api/types';
import { dist, snapValue } from './plan';

/**
 * Thiết bị ở bước 3 (hàm thuần, không phụ thuộc React). Tách ra để kiểm thử bằng tsx.
 * Quy ước hướng (trùng backend/app/design/geometry.py): 0 = trục +y (Bắc), tăng theo chiều kim đồng hồ.
 * Đơn vị: mm. Trục y hướng xuống (giống màn hình).
 */

export const DEVICE_TYPES: DeviceType[] = ['camera_dome', 'camera_body', 'ap', 'rack'];
export const CAMERA_TYPES: DeviceType[] = ['camera_dome', 'camera_body'];

/** Thông số khi thêm thủ công, khớp backend/app/config/rules.json (dome 100°, thân 90°, AP bán kính 8 m). */
export const DEFAULT_SPEC = {
  camera_dome: { angle_deg: 100, range_mm: 6000 },
  camera_body: { angle_deg: 90, range_mm: 30000 },
  ap: { radius_mm: 8000 },
} as const;

const CODE_PREFIX: Record<DeviceType, string> = {
  camera_dome: 'CAM-D',
  camera_body: 'CAM-B',
  ap: 'AP-',
  rack: 'RACK-',
};

/** Lưới bắt điểm (mm), trùng lưới của mặt bằng. */
export const GRID_MM = 100;

/** Hai thiết bị cách nhau dưới ngưỡng này (mm) trên cùng tầng được coi là trùng vị trí khi ghép phương án. */
export const CLASH_MM = 300;

export function normalizeDeg(deg: number): number {
  return ((deg % 360) + 360) % 360;
}

/** Vector đơn vị theo hướng. Trùng backend: vector (sin, cos) trong hệ mm (y hướng xuống). */
export function headingVector(deg: number): Point {
  const r = (deg * Math.PI) / 180;
  return [Math.sin(r), Math.cos(r)];
}

/** Hướng từ gốc đến đích, độ, trong [0, 360). Trùng hàm heading ở backend. */
export function headingBetween(origin: Point, target: Point): number {
  const deg = (Math.atan2(target[0] - origin[0], target[1] - origin[1]) * 180) / Math.PI;
  return normalizeDeg(deg);
}

/**
 * Các điểm của quạt nhìn: đỉnh trước, rồi cung đi từ (hướng - góc/2) đến (hướng + góc/2).
 * Vẽ thành đa giác nét đứt. Không cắt theo tường: chỉ là vùng lý thuyết theo góc và tầm.
 */
export function sectorPoints(apex: Point, dirDeg: number, angleDeg: number, rangeMm: number, steps = 32): Point[] {
  const out: Point[] = [[apex[0], apex[1]]];
  const start = dirDeg - angleDeg / 2;
  for (let i = 0; i <= steps; i++) {
    const [dx, dy] = headingVector(start + (angleDeg * i) / steps);
    out.push([apex[0] + dx * rangeMm, apex[1] + dy * rangeMm]);
  }
  return out;
}

/** Điểm nằm trong đa giác (thuật toán tia). */
export function pointInPolygon(p: Point, poly: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    const crosses = yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi;
    if (crosses) inside = !inside;
  }
  return inside;
}

/** Phòng chứa điểm (null nếu điểm nằm ngoài mọi phòng). */
export function roomAt(floor: PlanFloor, p: Point): PlanRoom | null {
  return floor.rooms.find((r) => pointInPolygon(p, r.polygon)) ?? null;
}

/**
 * Chạm chọn: thiết bị gần điểm nhất trong bán kính (mm). Trả null nếu không có thiết bị nào đủ gần.
 * Chỉ xét các thiết bị đã lọc theo tầng ở nơi gọi.
 */
export function pickDeviceAt(p: Point, devices: Device[], radiusMm: number): Device | null {
  let best: Device | null = null;
  let bestD = Infinity;
  for (const d of devices) {
    const dd = dist(p, [d.x, d.y]);
    if (dd <= radiusMm && dd < bestD) {
      best = d;
      bestD = dd;
    }
  }
  return best;
}

/** Mã kế tiếp của loại, không trùng mã đang có. Ví dụ CAM-D03, AP-02. */
export function nextCode(devices: Device[], type: DeviceType): string {
  const prefix = CODE_PREFIX[type];
  const used = new Set(devices.map((d) => d.code));
  for (let n = 1; n < 10000; n++) {
    const code = `${prefix}${String(n).padStart(2, '0')}`;
    if (!used.has(code)) return code;
  }
  return `${prefix}${Date.now()}`;
}

/** Đặt hướng và giữ fov.dir_deg đồng bộ với hướng thiết bị. */
export function withDirection(d: Device, deg: number): Device {
  const dir = normalizeDeg(deg);
  return {
    ...d,
    direction_deg: dir,
    ...(d.fov ? { fov: { ...d.fov, dir_deg: dir } } : {}),
  };
}

/** Đặt vị trí (mm). Không đổi tầng và phòng; phòng được tính lại ở nơi gọi nếu cần. */
export function withPosition(d: Device, x: number, y: number): Device {
  return { ...d, x, y };
}

/**
 * Đặt vị trí (mm) và tính lại phòng theo hình học, để room_id và room_name luôn khớp vị trí.
 * floor là tầng chứa điểm mới; nếu không có (tầng không tồn tại) giữ nguyên tầng cũ.
 */
export function relocated(d: Device, floor: PlanFloor | undefined, x: number, y: number): Device {
  const f = floor ?? null;
  const room = f ? roomAt(f, [x, y]) : null;
  return {
    ...d,
    floor_id: f ? f.id : d.floor_id,
    x: Math.round(x),
    y: Math.round(y),
    room_id: f ? room?.id ?? null : d.room_id,
    room_name: f ? room?.name ?? null : d.room_name,
  };
}

/** Đổi dome và thân: lấy thông số hình quạt mặc định của loại mới, giữ hướng hiện tại. */
export function asCameraType(d: Device, type: 'camera_dome' | 'camera_body'): Device {
  if (d.type === type) return d;
  const spec = type === 'camera_dome' ? DEFAULT_SPEC.camera_dome : DEFAULT_SPEC.camera_body;
  return { ...d, type, fov: { angle_deg: spec.angle_deg, range_mm: spec.range_mm, dir_deg: d.direction_deg } };
}

/** Thiết bị mới do người dùng đặt tại điểm chạm. */
export function makeDevice(devices: Device[], type: Exclude<DeviceType, 'rack'>, floor: PlanFloor, at: Point, room: PlanRoom | null): Device {
  const code = nextCode(devices, type);
  const base: Device = {
    id: code,
    code,
    type,
    floor_id: floor.id,
    room_id: room?.id ?? null,
    room_name: room?.name ?? null,
    x: Math.round(at[0]),
    y: Math.round(at[1]),
    direction_deg: 0,
    reason: 'Thêm thủ công: người dùng đặt vị trí. Chưa kiểm tra bằng đề xuất.',
    locked: false,
    assumed: false,
  };
  if (type === 'ap') return { ...base, coverage: { radius_mm: DEFAULT_SPEC.ap.radius_mm } };
  const spec = type === 'camera_dome' ? DEFAULT_SPEC.camera_dome : DEFAULT_SPEC.camera_body;
  return { ...base, fov: { angle_deg: spec.angle_deg, range_mm: spec.range_mm, dir_deg: 0 } };
}

/**
 * Ghép phương án mới với các thiết bị đã khóa. Thiết bị khóa được giữ nguyên.
 * Thiết bị đề xuất bị bỏ nếu nằm sát thiết bị khóa cùng tầng, hoặc là rack thứ hai.
 * Mã đề xuất trùng mã đang giữ thì đánh số lại.
 */
export function mergeWithLocked(locked: Device[], proposed: Device[]): Device[] {
  const out: Device[] = locked.map((d) => ({ ...d }));
  const hasLockedRack = locked.some((d) => d.type === 'rack');
  for (const p of proposed) {
    if (p.type === 'rack' && hasLockedRack) continue;
    const clash = locked.some((k) => k.floor_id === p.floor_id && dist([k.x, k.y], [p.x, p.y]) < CLASH_MM);
    if (clash) continue;
    const code = out.some((o) => o.code === p.code) ? nextCode(out, p.type) : p.code;
    out.push({ ...p, id: code, code });
  }
  return out;
}

export function countByType(devices: Device[]): Record<DeviceType, number> {
  const counts: Record<DeviceType, number> = { camera_dome: 0, camera_body: 0, ap: 0, rack: 0 };
  for (const d of devices) counts[d.type] += 1;
  return counts;
}

export function assumedCount(devices: Device[]): number {
  return devices.filter((d) => d.assumed).length;
}

export type SortKey = 'code' | 'type' | 'floor' | 'room';

/** Lọc theo loại và tầng (null = tất cả), rồi sắp xếp. Không sửa mảng gốc. */
export function filterSortDevices(
  devices: Device[],
  filter: { type: DeviceType | null; floorId: string | null },
  sort: { key: SortKey; dir: 'asc' | 'desc' },
  floors: PlanFloor[],
): Device[] {
  const floorOrder = new Map(floors.map((f, i) => [f.id, i]));
  const typeOrder = new Map(DEVICE_TYPES.map((t, i) => [t, i]));
  const rows = devices.filter(
    (d) => (filter.type === null || d.type === filter.type) && (filter.floorId === null || d.floor_id === filter.floorId),
  );
  const keyOf = (d: Device): string | number => {
    switch (sort.key) {
      case 'code':
        return d.code;
      case 'type':
        return typeOrder.get(d.type) ?? 99;
      case 'floor':
        return floorOrder.get(d.floor_id) ?? 99;
      case 'room':
        return d.room_name ?? '￿';
    }
  };
  const sign = sort.dir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const ka = keyOf(a);
    const kb = keyOf(b);
    const c = typeof ka === 'number' && typeof kb === 'number' ? ka - kb : String(ka).localeCompare(String(kb), 'vi', { numeric: true });
    return c !== 0 ? c * sign : a.code.localeCompare(b.code, 'vi', { numeric: true });
  });
}

/** Dấu vân tay của mặt bằng: dùng để biết phương án đã lưu có còn khớp mặt bằng hiện tại không. */
export function planFingerprint(plan: Pick<PlanDoc, 'floors'>): string {
  const text = JSON.stringify(plan.floors);
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return `${h.toString(16).padStart(8, '0')}-${text.length}`;
}

/** Làm tròn lưới bắt điểm (mm). Dùng khi kéo có bật bắt lưới. */
export function snapMm(p: Point, step: number): Point {
  return [snapValue(p[0], step), snapValue(p[1], step)];
}

/** Chỉ giữ các trường mà design.schema.json cho phép trong devices[] (tránh 422 vì trường lạ). */
function sanitizeDevice(d: Device): Record<string, unknown> {
  const out: Record<string, unknown> = {
    id: d.id,
    code: d.code,
    type: d.type,
    floor_id: d.floor_id,
    room_id: d.room_id ?? null,
    room_name: d.room_name ?? null,
    x: d.x,
    y: d.y,
    direction_deg: normalizeDeg(d.direction_deg),
    reason: d.reason,
    locked: d.locked,
    assumed: d.assumed,
  };
  if (d.fov) out.fov = { angle_deg: d.fov.angle_deg, range_mm: d.fov.range_mm, dir_deg: normalizeDeg(d.fov.dir_deg) };
  if (d.coverage) out.coverage = { radius_mm: d.coverage.radius_mm };
  if (d.assumed_fields && d.assumed_fields.length > 0) out.assumed_fields = d.assumed_fields;
  return out;
}

type Assumable = { value: unknown; assumed: boolean };

function isAssumable(v: unknown): v is Assumable {
  return typeof v === 'object' && v !== null && 'value' in v && typeof (v as Assumable).assumed === 'boolean';
}

/**
 * Biểu mẫu cho khối design. Giữ giá trị đã lưu của dự án nếu hợp lệ; trường thiếu được điền mặc định
 * và đánh dấu assumed = true, đúng quy ước của design.schema.json.
 */
export function formInputsForDesign(
  saved: Record<string, unknown> | null,
  plan: Pick<PlanDoc, 'project'>,
  buildingType: BuildingType | null,
  devices: Device[],
): Record<string, unknown> {
  const rack = devices.find((d) => d.type === 'rack') ?? null;
  const ceiling = Math.min(10000, Math.max(2000, Number(plan.project.ceiling_height_mm) || 2800));
  const defaults: Record<string, Assumable> = {
    building_type: { value: buildingType ?? 'khac', assumed: true },
    security_level: { value: 'trung_binh', assumed: true },
    outdoor_observe_areas: { value: [], assumed: true },
    wifi_users: { value: 0, assumed: true },
    ceiling_height_mm: { value: ceiling, assumed: true },
    rack_location: {
      value: rack ? { floor_id: rack.floor_id, room_id: rack.room_id, position_mm: [rack.x, rack.y] } : null,
      assumed: true,
    },
    retention_days: { value: 30, assumed: true },
  };
  const out: Record<string, unknown> = {};
  for (const key of Object.keys(defaults)) {
    const kept = saved && isAssumable(saved[key]) ? saved[key] : null;
    out[key] = kept ?? defaults[key];
  }
  return out;
}

/**
 * Khối design đầy đủ để PUT /api/projects/{id}. Giữ cable_runs và bins cũ nếu còn trỏ tới thiết bị hiện có;
 * tuyến cáp do bước 4 tính, nên ở bước này thường là mảng rỗng.
 */
export function buildDesign(args: {
  plan: Pick<PlanDoc, 'project'>;
  devices: Device[];
  buildingType: BuildingType | null;
  previous: Record<string, unknown> | null;
}): Record<string, unknown> {
  const { plan, devices, buildingType, previous } = args;
  const ids = new Set(devices.map((d) => d.id));
  const prevRuns = Array.isArray(previous?.cable_runs) ? (previous!.cable_runs as Array<Record<string, unknown>>) : [];
  const cable_runs = prevRuns.filter((r) => typeof r.device_id === 'string' && ids.has(r.device_id));
  const bins = Array.isArray(previous?.bins) ? (previous!.bins as Array<Record<string, unknown>>) : [];
  return {
    schema_version: '1.0',
    plan_ref: plan.project.id,
    form_inputs: formInputsForDesign(
      (previous?.form_inputs as Record<string, unknown> | undefined) ?? null,
      plan,
      buildingType,
      devices,
    ),
    devices: devices.map(sanitizeDevice),
    cable_runs,
    bins: cable_runs.length > 0 ? bins : [],
  };
}

/** Đọc danh sách thiết bị đã lưu trong khối design (nếu có). */
export function savedDevices(design: Record<string, unknown> | null): Device[] | null {
  if (!design || !Array.isArray(design.devices)) return null;
  return (design.devices as Device[]).map((d) => ({ ...d }));
}
