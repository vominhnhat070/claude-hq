/* Kiểm thử hàm thuần của bước 3 (hình quạt FOV, chạm chọn, ghép phương án, khối design). Chạy: npm run test:devices */
import assert from 'node:assert/strict';
import type { Device, PlanDoc, PlanFloor } from '../src/api/types';
import {
  buildDesign,
  filterSortDevices,
  headingBetween,
  headingVector,
  makeDevice,
  mergeWithLocked,
  nextCode,
  pickDeviceAt,
  planFingerprint,
  pointInPolygon,
  roomAt,
  sectorPoints,
  withDirection,
} from '../src/lib/devices';

const near = (a: number, b: number, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps, `kỳ vọng ${b}, được ${a}`);

const square = (x0: number, y0: number, s: number) => [
  [x0, y0],
  [x0 + s, y0],
  [x0 + s, y0 + s],
  [x0, y0 + s],
] as Array<[number, number]>;

function floor(id: string, rooms: PlanFloor['rooms'] = []): PlanFloor {
  return { id, name: `Tầng ${id}`, elevation_mm: 0, rooms, walls: [] };
}

function dev(over: Partial<Device> & { code: string; type: Device['type'] }): Device {
  return {
    id: over.code,
    floor_id: 'F1',
    room_id: null,
    room_name: null,
    x: 0,
    y: 0,
    direction_deg: 0,
    reason: 'thử',
    locked: false,
    assumed: true,
    ...over,
  };
}

const tests: Array<[string, () => void]> = [];
const test = (name: string, fn: () => void) => tests.push([name, fn]);

/* ---------- Hướng và hình quạt ---------- */

test('vector hướng: 0 là +y (Bắc), 90 là +x (theo chiều kim đồng hồ)', () => {
  const [x0, y0] = headingVector(0);
  near(x0, 0);
  near(y0, 1);
  const [x90, y90] = headingVector(90);
  near(x90, 1);
  near(y90, 0, 1e-9);
});

test('headingBetween khớp heading của backend (atan2(dx, dy))', () => {
  assert.equal(headingBetween([0, 0], [0, 10]), 0);
  assert.equal(headingBetween([0, 0], [10, 0]), 90);
  assert.equal(headingBetween([0, 0], [0, -10]), 180);
  assert.equal(headingBetween([0, 0], [-10, 0]), 270);
});

test('hình quạt: đỉnh đầu tiên, các điểm cung cách đỉnh đúng bằng tầm', () => {
  const pts = sectorPoints([1000, 2000], 0, 100, 6000, 32);
  assert.equal(pts.length, 32 + 2);
  assert.deepEqual(pts[0], [1000, 2000]);
  for (const p of pts.slice(1)) near(Math.hypot(p[0] - 1000, p[1] - 2000), 6000, 1e-6);
});

test('hình quạt: góc mở đúng angle_deg giữa hai mép', () => {
  const pts = sectorPoints([0, 0], 0, 100, 1000, 40);
  const first = pts[1];
  const last = pts[pts.length - 1];
  const a1 = Math.atan2(first[0], first[1]) * (180 / Math.PI);
  const a2 = Math.atan2(last[0], last[1]) * (180 / Math.PI);
  near(a2 - a1, 100, 1e-6);
});

test('hình quạt: tâm cung hướng đúng dir_deg (0 = +y, 90 = +x)', () => {
  const north = sectorPoints([0, 0], 0, 90, 1000, 10);
  const mid = north[1 + 5];
  near(mid[0], 0, 1e-6);
  near(mid[1], 1000, 1e-6);
  const east = sectorPoints([0, 0], 90, 90, 1000, 10);
  const midE = east[1 + 5];
  near(midE[0], 1000, 1e-6);
  near(midE[1], 0, 1e-6);
});

test('hình quạt: góc 0 hoặc tầm 0 không gây lỗi số', () => {
  const pts = sectorPoints([5, 5], 45, 0, 0, 4);
  for (const p of pts) {
    assert.ok(Number.isFinite(p[0]) && Number.isFinite(p[1]));
  }
});

/* ---------- Chạm chọn và phòng ---------- */

test('điểm trong đa giác và phòng chứa điểm', () => {
  const poly = square(0, 0, 1000);
  assert.equal(pointInPolygon([500, 500], poly), true);
  assert.equal(pointInPolygon([1500, 500], poly), false);
  const f = floor('F1', [
    { id: 'R1', name: 'Phòng khách', type: 'phong_khach', polygon: poly, area_m2: 1, confidence: 1, needs_confirmation: false },
  ]);
  assert.equal(roomAt(f, [100, 900])?.id, 'R1');
  assert.equal(roomAt(f, [-100, 900]), null);
});

test('chạm chọn: lấy thiết bị gần nhất trong bán kính, bỏ qua thiết bị xa', () => {
  const list = [dev({ code: 'A', type: 'ap', x: 0, y: 0 }), dev({ code: 'B', type: 'ap', x: 300, y: 0 })];
  assert.equal(pickDeviceAt([250, 0], list, 500)?.code, 'B');
  assert.equal(pickDeviceAt([100, 0], list, 500)?.code, 'A');
  assert.equal(pickDeviceAt([5000, 0], list, 500), null);
});

test('chạm chọn: đúng ở biên bán kính', () => {
  const list = [dev({ code: 'A', type: 'ap', x: 0, y: 0 })];
  assert.equal(pickDeviceAt([500, 0], list, 500)?.code, 'A');
  assert.equal(pickDeviceAt([501, 0], list, 500), null);
});

/* ---------- Mã, tạo mới, xoay ---------- */

test('mã kế tiếp không trùng mã đang có', () => {
  const list = [dev({ code: 'CAM-D01', type: 'camera_dome' }), dev({ code: 'CAM-D02', type: 'camera_dome' })];
  assert.equal(nextCode(list, 'camera_dome'), 'CAM-D03');
  assert.equal(nextCode([], 'ap'), 'AP-01');
});

test('thêm thủ công: dome có hình quạt 100° tầm 6 m; AP có vùng phủ', () => {
  const f = floor('F1');
  const d = makeDevice([], 'camera_dome', f, [1200.4, 3300.6], null);
  assert.equal(d.code, 'CAM-D01');
  assert.deepEqual([d.x, d.y], [1200, 3301]);
  assert.equal(d.fov?.angle_deg, 100);
  assert.equal(d.fov?.range_mm, 6000);
  assert.equal(d.assumed, false);
  const ap = makeDevice([], 'ap', f, [0, 0], null);
  assert.equal(ap.coverage?.radius_mm, 8000);
  assert.equal(ap.fov, undefined);
});

test('xoay: đổi direction_deg và đồng bộ fov.dir_deg, chuẩn hóa về [0, 360)', () => {
  const d = makeDevice([], 'camera_body', floor('F1'), [0, 0], null);
  const r = withDirection(d, -90);
  assert.equal(r.direction_deg, 270);
  assert.equal(r.fov?.dir_deg, 270);
  assert.equal(d.direction_deg, 0, 'đối tượng gốc không bị sửa');
});

/* ---------- Ghép phương án với thiết bị khóa ---------- */

test('ghép phương án: giữ thiết bị khóa, bỏ đề xuất sát thiết bị khóa, bỏ rack thứ hai', () => {
  const locked = [
    dev({ code: 'CAM-D01', type: 'camera_dome', x: 1000, y: 1000, locked: true }),
    dev({ code: 'RACK-01', type: 'rack', x: 0, y: 0, locked: true }),
  ];
  const proposed = [
    dev({ code: 'CAM-D01', type: 'camera_dome', x: 1100, y: 1000 }), // trùng mã và sát vị trí khóa: bỏ
    dev({ code: 'CAM-D02', type: 'camera_dome', x: 4000, y: 1000 }), // giữ
    dev({ code: 'RACK-01', type: 'rack', x: 9000, y: 9000 }), // rack thứ hai: bỏ
  ];
  const out = mergeWithLocked(locked, proposed);
  assert.deepEqual(out.map((d) => d.code), ['CAM-D01', 'RACK-01', 'CAM-D02']);
  assert.equal(out[0].locked, true);
});

test('ghép phương án: mã đề xuất trùng mã đang giữ (không sát) được đánh số lại', () => {
  const locked = [dev({ code: 'CAM-D01', type: 'camera_dome', x: 0, y: 0, locked: true })];
  const proposed = [dev({ code: 'CAM-D01', type: 'camera_dome', x: 5000, y: 0 })];
  const out = mergeWithLocked(locked, proposed);
  assert.deepEqual(out.map((d) => d.code), ['CAM-D01', 'CAM-D02']);
  assert.equal(out[1].id, 'CAM-D02');
});

/* ---------- Lọc và sắp xếp ---------- */

test('lọc theo loại và tầng, sắp xếp theo mã giảm dần', () => {
  const floors = [floor('F1'), floor('F2')];
  const list = [
    dev({ code: 'CAM-D01', type: 'camera_dome', floor_id: 'F1' }),
    dev({ code: 'AP-01', type: 'ap', floor_id: 'F2' }),
    dev({ code: 'CAM-B01', type: 'camera_body', floor_id: 'F2' }),
  ];
  const cams = filterSortDevices(list, { type: null, floorId: 'F2' }, { key: 'code', dir: 'desc' }, floors);
  assert.deepEqual(cams.map((d) => d.code), ['CAM-B01', 'AP-01']);
  const byType = filterSortDevices(list, { type: 'camera_dome', floorId: null }, { key: 'code', dir: 'asc' }, floors);
  assert.deepEqual(byType.map((d) => d.code), ['CAM-D01']);
  assert.equal(list[0].code, 'CAM-D01', 'mảng gốc không bị sắp xếp lại');
});

test('sắp xếp theo tầng theo thứ tự tầng của mặt bằng', () => {
  const floors = [floor('F2'), floor('F1')];
  const list = [dev({ code: 'A', type: 'ap', floor_id: 'F1' }), dev({ code: 'B', type: 'ap', floor_id: 'F2' })];
  const out = filterSortDevices(list, { type: null, floorId: null }, { key: 'floor', dir: 'asc' }, floors);
  assert.deepEqual(out.map((d) => d.code), ['B', 'A']);
});

/* ---------- Dấu vân tay mặt bằng ---------- */

test('dấu vân tay: giống nhau khi không đổi, khác khi đổi một tường', () => {
  const plan = {
    floors: [{ id: 'F1', name: 'T1', elevation_mm: 0, rooms: [], walls: [{ id: 'W1', p1: [0, 0], p2: [1000, 0], thickness_mm: 200, material: 'gach', confidence: 1, needs_confirmation: false }] }],
  } as unknown as Pick<PlanDoc, 'floors'>;
  const a = planFingerprint(plan);
  assert.equal(a, planFingerprint(JSON.parse(JSON.stringify(plan))));
  const moved = JSON.parse(JSON.stringify(plan));
  moved.floors[0].walls[0].p2 = [1100, 0];
  assert.notEqual(a, planFingerprint(moved));
});

/* ---------- Khối design gửi lên máy chủ ---------- */

test('khối design: đúng khung schema, thiết bị có trường lạ bị bỏ, mục thiếu được điền giả định', () => {
  const plan = { project: { id: 'P-1', ceiling_height_mm: 2800 } } as unknown as Pick<PlanDoc, 'project'>;
  const d = { ...dev({ code: 'CAM-D01', type: 'camera_dome', x: 10, y: 20, floor_id: 'F1' }), kind: 'cu', fov: { angle_deg: 100, range_mm: 6000, dir_deg: 0 } } as Device;
  const design = buildDesign({ plan, devices: [d], buildingType: 'nha_o', previous: null });
  assert.equal(design.schema_version, '1.0');
  assert.equal(design.plan_ref, 'P-1');
  const devices = design.devices as Array<Record<string, unknown>>;
  assert.equal('kind' in devices[0], false);
  assert.deepEqual(design.cable_runs, []);
  assert.deepEqual(design.bins, []);
  const form = design.form_inputs as Record<string, { value: unknown; assumed: boolean }>;
  assert.equal(Object.keys(form).length, 7);
  assert.equal(form.building_type.value, 'nha_o');
  assert.equal(form.building_type.assumed, true);
  assert.equal(form.ceiling_height_mm.value, 2800);
});

test('khối design: giữ tuyến cáp cũ chỉ khi thiết bị của tuyến còn tồn tại', () => {
  const plan = { project: { id: 'P-1', ceiling_height_mm: 2800 } } as unknown as Pick<PlanDoc, 'project'>;
  const list = [dev({ code: 'CAM-D01', type: 'camera_dome', floor_id: 'F1' })];
  const previous = {
    cable_runs: [
      { id: 'C1', device_id: 'CAM-D01' },
      { id: 'C2', device_id: 'CAM-D09' },
    ],
    bins: [{ id: 'B1' }],
  };
  const design = buildDesign({ plan, devices: list, buildingType: null, previous });
  assert.deepEqual((design.cable_runs as Array<{ id: string }>).map((r) => r.id), ['C1']);
  assert.deepEqual((design.bins as Array<{ id: string }>).map((b) => b.id), ['B1']);
});

let failed = 0;
for (const [name, fn] of tests) {
  try {
    fn();
    console.log(`ok   ${name}`);
  } catch (err) {
    failed += 1;
    console.log(`FAIL ${name}\n     ${(err as Error).message}`);
  }
}
console.log(`\n${tests.length - failed}/${tests.length} kiểm thử đạt`);
if (failed > 0) process.exitCode = 1;
