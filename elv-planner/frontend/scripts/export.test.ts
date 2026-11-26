/* Kiểm thử hàm thuần của bước 5 (tải xuống): giải mã tên file, định dạng kích thước, chọn bước quay lại, tóm tắt số liệu. Chạy: npm run test:export */
import assert from 'node:assert/strict';
import type { CableRun, CablingResult, Device } from '../src/api/types';
import { formatFileSize, parseDispositionFilename, stepForExportMessage, summarizeForExport } from '../src/lib/exportFiles';

const tests: Array<[string, () => void]> = [];
const test = (name: string, fn: () => void) => tests.push([name, fn]);

/* ---------- Tên file từ Content-Disposition ---------- */

test('tên file: giải mã filename* UTF-8 có dấu tiếng Việt', () => {
  const name = 'ELV - Nhà ở 1 tầng - 20261120.dxf';
  const header = `attachment; filename="ELV - Nha o 1 tang - 20261120.dxf"; filename*=UTF-8''${encodeURIComponent(name)}`;
  assert.equal(parseDispositionFilename(header), name);
});

test('tên file: giải mã ký tự đặc biệt và dấu đ, ơ, ư', () => {
  const name = 'ELV - Showroom Đông Hưng Ơi - 20261120.xlsx';
  const header = `attachment; filename="x.xlsx"; filename*=UTF-8''${encodeURIComponent(name)}`;
  assert.equal(parseDispositionFilename(header), name);
});

test('tên file: dự phòng filename="..." khi thiếu filename*', () => {
  assert.equal(parseDispositionFilename('attachment; filename="report.pdf"'), 'report.pdf');
  assert.equal(parseDispositionFilename('attachment; filename=report.pdf'), 'report.pdf');
});

test('tên file: lỗi phần trăm không làm hỏng, trả về nguyên văn', () => {
  assert.equal(parseDispositionFilename("attachment; filename*=UTF-8''%E0%A4%A"), '%E0%A4%A');
});

test('tên file: null khi không có header hoặc không có tên', () => {
  assert.equal(parseDispositionFilename(null), null);
  assert.equal(parseDispositionFilename(''), null);
  assert.equal(parseDispositionFilename('inline'), null);
});

/* ---------- Kích thước file ---------- */

test('kích thước: byte, KB, MB theo định dạng tiếng Việt (dấu phẩy thập phân)', () => {
  assert.equal(formatFileSize(0), '0 B');
  assert.equal(formatFileSize(512), '512 B');
  assert.equal(formatFileSize(1536), `${(1.5).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} KB`);
  assert.equal(formatFileSize(18 * 1024), '18 KB');
  assert.equal(formatFileSize(1.5 * 1024 * 1024), '1,5 MB');
  assert.equal(formatFileSize(10 * 1024 * 1024), '10,0 MB');
});

test('kích thước: giá trị lạ trả về gạch ngang', () => {
  assert.equal(formatFileSize(-1), '—');
  assert.equal(formatFileSize(Number.NaN), '—');
});

/* ---------- Bước quay lại theo thông báo 409 ---------- */

test('bước quay lại: thiếu mặt bằng -> bước 1, thiếu thiết bị -> bước 3, thiếu rack -> bước 3, thiếu tuyến -> bước 4', () => {
  assert.equal(stepForExportMessage('Chưa có mặt bằng để xuất. Hãy nhập hoặc phân tích bản vẽ trước.'), 1);
  assert.equal(stepForExportMessage('Chưa có thiết bị để xuất. Hãy đề xuất và lưu thiết bị trước.'), 3);
  assert.equal(stepForExportMessage('Chưa có rack. Cáp cần điểm kết thúc ở rack.'), 3);
  assert.equal(stepForExportMessage('Chưa có tuyến để xuất.'), 4);
});

test('bước quay lại: thông báo lạ hoặc rỗng trả về null', () => {
  assert.equal(stepForExportMessage('Máy chủ đang bận.'), null);
  assert.equal(stepForExportMessage(''), null);
  assert.equal(stepForExportMessage(null), null);
});

/* ---------- Tóm tắt số liệu ---------- */

const run = (id: string, totalM: number): CableRun =>
  ({ id, code: `CAB-${id}`, total_m: totalM } as unknown as CableRun);

const dev = (id: string, type: Device['type'], assumed: boolean): Device =>
  ({ id, code: id, type, assumed } as unknown as Device);

test('tóm tắt: đếm dome, thân, tuyến vượt 90 m, thùng, giả định', () => {
  const result = {
    runs: [run('a', 40), run('b', 91), run('c', 85), run('d', 95.5)],
    bins: [{ id: 'T1' }, { id: 'T2' }],
    bom: { items: [{ code: 'X', assumed: true }, { code: 'Y', assumed: false }, { code: 'Z', assumed: true }] },
    assumptions: ['PoE 60 W', 'Hao hụt 10%'],
    summary: { cameras: 3, aps: 2, runs: 4, total_cable_m: 311.5, longest_m: 95.5, limit_m: 90 },
  } as unknown as CablingResult;
  const devices = [
    dev('CAM-D01', 'camera_dome', false),
    dev('CAM-D02', 'camera_dome', true),
    dev('CAM-B01', 'camera_body', false),
    dev('AP-01', 'ap', false),
  ];
  const s = summarizeForExport(result, devices);
  assert.equal(s.domeCount, 2);
  assert.equal(s.bodyCount, 1);
  assert.equal(s.apCount, 2);
  assert.equal(s.runCount, 4);
  assert.equal(s.totalM, 311.5);
  assert.equal(s.longestM, 95.5);
  assert.equal(s.longestRun?.id, 'd');
  assert.deepEqual(s.overLimitRuns.map((r) => r.id), ['b', 'd']);
  assert.equal(s.binCount, 2);
  assert.equal(s.assumedDevices, 1);
  assert.equal(s.assumedBomItems, 2);
  assert.equal(s.assumptionCount, 2);
});

test('tóm tắt: không có tuyến thì không có cảnh báo đỏ và tuyến dài nhất là null', () => {
  const result = {
    runs: [],
    bins: [],
    bom: { items: [] },
    assumptions: [],
    summary: { cameras: 0, aps: 0, runs: 0, total_cable_m: 0, longest_m: 0, limit_m: 90 },
  } as unknown as CablingResult;
  const s = summarizeForExport(result, []);
  assert.equal(s.longestRun, null);
  assert.equal(s.overLimitRuns.length, 0);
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
