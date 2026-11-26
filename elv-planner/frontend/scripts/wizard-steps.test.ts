/* Kiểm thử hàm thuần của bước 3-4: hình quạt FOV, chạm chọn thiết bị và tuyến, tách tuyến theo tầng, ngưỡng 80/90 m, nhập mét. Chạy: npm run test:wizard */
import assert from 'node:assert/strict';
import type { CableRun, Device } from '../src/api/types';
import { pickDeviceAt, sectorPoints, headingVector } from '../src/lib/devices';
import {
  distanceToPolyline,
  distanceToSegment,
  floorPolylines,
  hitTestRun,
  metersInput,
  parseMeters,
  runTone,
  TIA_LIMIT_M,
  TIA_WARN_M,
} from '../src/lib/cabling';

const near = (a: number, b: number, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps, `kỳ vọng ${b}, được ${a}`);

const tests: Array<[string, () => void]> = [];
const test = (name: string, fn: () => void) => tests.push([name, fn]);

/* ---------- Hình quạt FOV (bước 3) ---------- */

test('FOV: đỉnh là tâm camera, cung đúng góc và đúng tầm', () => {
  const pts = sectorPoints([0, 0], 0, 90, 6000, 16);
  assert.deepEqual(pts[0], [0, 0]);
  // Điểm cuối của cung cách đỉnh đúng 6000 mm.
  for (const p of pts.slice(1)) near(Math.hypot(p[0], p[1]), 6000, 1e-6);
  // Cung 90 độ quanh hướng 0 (Bắc = +y): từ -45 đến +45 độ. Điểm đầu và cuối đối xứng.
  const first = pts[1];
  const last = pts[pts.length - 1];
  near(first[0], -last[0], 1e-6);
  near(first[1], last[1], 1e-6);
  near(Math.atan2(first[0], first[1]) * (180 / Math.PI), -45, 1e-6);
});

test('FOV: hướng quay theo độ, Bắc là +y, đông là +x', () => {
  const [dx, dy] = headingVector(90);
  near(dx, 1, 1e-9);
  near(dy, 0, 1e-9);
  const pts = sectorPoints([1000, 2000], 180, 60, 3000, 8);
  // Hướng 180 (nam): tâm cung nằm phía -y so với đỉnh.
  const mid = pts[1 + 4];
  assert.ok(mid[1] < 2000, 'tâm cung phải hướng về phía nam');
  near(Math.hypot(mid[0] - 1000, mid[1] - 2000), 3000, 1e-6);
});

/* ---------- Chạm chọn thiết bị (bước 3) ---------- */

const dev = (id: string, x: number, y: number): Device =>
  ({
    id,
    code: id,
    type: 'camera_dome',
    floor_id: 'F1',
    room_id: null,
    room_name: null,
    x,
    y,
    direction_deg: 0,
    reason: '',
    locked: false,
    assumed: true,
  }) as Device;

test('chạm thiết bị: chọn thiết bị gần nhất trong bán kính, không chọn xa hơn', () => {
  const list = [dev('A', 0, 0), dev('B', 500, 0)];
  assert.equal(pickDeviceAt([120, 0], list, 300)?.id, 'A');
  assert.equal(pickDeviceAt([430, 0], list, 300)?.id, 'B');
  assert.equal(pickDeviceAt([2000, 0], list, 300), null);
});

/* ---------- Tuyến và chạm chọn tuyến (bước 4) ---------- */

const run = (id: string, color: 'camera' | 'wifi', polyline: Array<[number, number]>, floors?: string[]): CableRun =>
  ({
    id,
    code: `CAT6-${id}`,
    device_id: id,
    device_code: id,
    device_type: 'camera_dome',
    floor_id: 'F1',
    color,
    polyline,
    polyline_floors: floors ?? polyline.map(() => 'F1'),
    total_m: 10,
    total_mm: 10000,
    horizontal_mm: 10000,
    vertical_mm: 0,
    slack_mm: 0,
    waste_pct: 10,
    tia_status: 'dat_chuan',
    tia: { status: 'ok', code: 'dat', message: '' },
    bin_id: null,
    bin: null,
    label_hits: [],
    crossings: 0,
    manual_fields: [],
  }) as unknown as CableRun;

test('khoảng cách tới đoạn: điểm chiếu nằm trong đoạn và hai đầu mút', () => {
  near(distanceToSegment([5, 3], [0, 0], [10, 0]), 3);
  near(distanceToSegment([-4, 3], [0, 0], [10, 0]), 5); // ngoài đầu mút: tính tới đầu mút
  near(distanceToSegment([1, 1], [2, 2], [2, 2]), Math.SQRT2); // đoạn suy biến
  near(distanceToPolyline([15, 0], [[0, 0], [10, 0], [10, 10]]), 5);
  assert.equal(distanceToPolyline([0, 0], []), Infinity);
});

test('tách tuyến theo tầng: đổi tầng làm đứt đoạn, đoạn lẻ một điểm bị bỏ', () => {
  const r = run('X', 'camera', [[0, 0], [100, 0], [100, 100], [100, 200], [300, 200]], ['F1', 'F1', 'F1', 'F2', 'F2']);
  const f1 = floorPolylines(r, 'F1');
  assert.equal(f1.length, 1);
  assert.deepEqual(f1[0], [[0, 0], [100, 0], [100, 100]]);
  const f2 = floorPolylines(r, 'F2');
  assert.deepEqual(f2, [[[100, 200], [300, 200]]]);
  assert.deepEqual(floorPolylines(run('Y', 'wifi', [[0, 0], [5, 5]], ['F1', 'F2']), 'F1'), []);
});

test('chạm tuyến: chọn tuyến gần nhất trong bán kính trên đúng tầng', () => {
  const a = run('A', 'camera', [[0, 0], [1000, 0]]);
  const b = run('B', 'wifi', [[0, 500], [1000, 500]]);
  assert.equal(hitTestRun([500, 20], [a, b], 'F1', 60)?.id, 'A');
  assert.equal(hitTestRun([500, 470], [a, b], 'F1', 60)?.id, 'B');
  assert.equal(hitTestRun([500, 250], [a, b], 'F1', 60), null, 'ngoài bán kính thì không chọn');
  assert.equal(hitTestRun([500, 20], [a, b], 'F2', 60), null, 'khác tầng thì không chọn');
});

test('chạm tuyến: tuyến không có đoạn trên tầng đang xem không bao giờ được chọn', () => {
  const up = run('UP', 'camera', [[0, 0], [1000, 0]], ['F2', 'F2']);
  assert.equal(hitTestRun([500, 0], [up], 'F1', 100), null);
});

/* ---------- Ngưỡng TIA 80 và 90 m (bước 4) ---------- */

test('ngưỡng: trên 90 m là đỏ, từ 80 đến 90 m là vàng, dưới 80 m là ổn', () => {
  assert.equal(TIA_LIMIT_M, 90);
  assert.equal(TIA_WARN_M, 80);
  assert.equal(runTone(79.9), 'ok');
  assert.equal(runTone(80), 'warn');
  assert.equal(runTone(90), 'warn', '90 m đúng vẫn đạt, chỉ vàng');
  assert.equal(runTone(90.1), 'error');
  assert.equal(runTone(196), 'error');
});

/* ---------- Nhập mét (bước 4) ---------- */

test('nhập mét: chấp nhận dấu phẩy và dấu chấm, đổi ra mm làm tròn', () => {
  assert.equal(parseMeters('12,5'), 12500);
  assert.equal(parseMeters('12.5'), 12500);
  assert.equal(parseMeters(' 3 '), 3000);
  assert.equal(parseMeters('0.0005'), 1, 'làm tròn tới mm');
  assert.equal(parseMeters('1000'), 1000000);
});

test('nhập mét: từ chối rỗng, chữ, âm, và trên 1000 m', () => {
  assert.equal(parseMeters(''), null);
  assert.equal(parseMeters('abc'), null);
  assert.equal(parseMeters('-1'), null);
  assert.equal(parseMeters('1000.1'), null);
  assert.equal(parseMeters('1e3'), null);
});

test('hiển thị mét: một chữ số khi tròn, hai chữ số khi cần', () => {
  assert.equal(metersInput(12500), '12.5');
  assert.equal(metersInput(19250), '19.25');
  assert.equal(metersInput(3000), '3.0');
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
