/**
 * Kiểm thử tự động cho nhãn mặt bằng (lib/roomLabels). Chạy: npm run test:labels
 *
 * Kịch bản: hai mẫu (nhà ở 1 tầng, showroom 2 tầng) ở màn hình 390px và 1280px (cộng khung thật của trang
 * là 358px và 1216px), khung vừa với bản vẽ, ba trạng thái (không chọn, đang chọn phòng lớn nhất và kích
 * thước dài nhất, đang trỏ phòng thứ hai), và một cảnh điện thoại phóng to 3 lần.
 * Đo: không nhãn nào chồng tường, cửa, cầu thang, đường kích thước, nút điều khiển hoặc nhãn khác; không
 * nhãn nào bị cắt bởi khung nhìn; nhãn phòng nằm trong phòng (trừ phòng đang chọn/trỏ khi hết chỗ).
 * Thoát với mã lỗi 1 nếu có vi phạm.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { PlanDoc, PlanFloor } from '../src/api/types';
import { vi } from '../src/i18n/vi';
import { fitView, floorBounds } from '../src/lib/planView';
import { buildLabelScene, layoutLabels, estimateTextWidth } from '../src/lib/roomLabels';
import { boxFromCenter, checkPlacement, controlBoxes, screenObstacles, totalViolations, type Obstacle, type PlacedBox, type Violations, type View } from './label-checks';

const SAMPLES = fileURLToPath(new URL('../../samples/', import.meta.url));
const SAMPLE_FILES: Array<{ name: string; file: string; floor: string }> = [
  { name: 'nhà ở 1 tầng', file: 'nha-o-1-tang.plan.json', floor: 'F1' },
  { name: 'showroom tầng 1', file: 'showroom-2-tang.plan.json', floor: 'F1' },
  { name: 'showroom tầng 2', file: 'showroom-2-tang.plan.json', floor: 'F2' },
];
/** Khung vẽ: 390px và 1280px là chiều rộng màn hình; 358, 1216 và 728 là khung thật (lề trang, hoặc có thanh bên ở máy tính). */
const CANVASES: Array<{ w: number; h: number; label: string }> = [
  { w: 390, h: 506, label: '390px (điện thoại)' },
  { w: 358, h: 506, label: '358px (khung điện thoại)' },
  { w: 1280, h: 528, label: '1280px (máy tính)' },
  { w: 1216, h: 528, label: '1216px (khung máy tính)' },
  { w: 728, h: 528, label: '728px (khung máy tính thực tế có thanh bên)' },
];

function loadFloor(file: string, floorId: string): PlanFloor {
  const doc = JSON.parse(readFileSync(SAMPLES + file, 'utf8')) as PlanDoc;
  const f = doc.floors.find((x) => x.id === floorId);
  if (!f) throw new Error(`Không thấy tầng ${floorId} trong ${file}`);
  return f;
}

export interface Scene {
  label: string;
  placed: PlacedBox[];
  roomsTotal: number;
  roomsShown: number;
  dimsTotal: number;
  dimsShown: number;
  hiddenRooms: string[];
  violations: Violations;
  priorityShown: boolean;
}

export interface Scenario {
  floor: PlanFloor;
  canvas: { w: number; h: number };
  view: View;
  selectedRoom: string | null;
  selectedDim: string | null;
  hovered: string | null;
  zoomLabel: string;
}

/** Chạy một cảnh và kiểm tra. */
export function runScene(s: Scenario, title: string): Scene {
  const scene = buildLabelScene(s.floor);
  const compact = s.canvas.w < 640;
  const layout = layoutLabels(scene, s.view, s.canvas.w, s.canvas.h, {
    selectedRoom: s.selectedRoom,
    selectedDim: s.selectedDim,
    hovered: s.hovered,
    legend: true,
    compact,
    reviewText: vi.review.needsReviewBadge,
    measure: estimateTextWidth,
  });
  const roomById = new Map(s.floor.rooms.map((r) => [r.id, r]));
  const placed: PlacedBox[] = [];
  for (const l of layout.rooms) {
    const r = roomById.get(l.id)!;
    const priority = l.id === s.selectedRoom || l.id === s.hovered;
    placed.push({
      id: l.id,
      kind: 'room',
      box: boxFromCenter(l.cx, l.cy, l.width, l.height, s.view),
      roomPoly: r.polygon.map((p) => [p[0] * s.view.zoom + s.view.tx, p[1] * s.view.zoom + s.view.ty]),
      priority,
    });
  }
  for (const l of layout.dims) {
    placed.push({ id: l.id, kind: 'dim', box: boxFromCenter(l.cx, l.cy, l.width, l.height, s.view) });
  }
  const obs = screenObstacles(s.floor, s.view);
  const controls: Obstacle[] = controlBoxes(s.canvas.w, s.canvas.h).map((b) => ({
    kind: 'control',
    poly: [
      [b.x0, b.y0],
      [b.x1, b.y0],
      [b.x1, b.y1],
      [b.x0, b.y1],
    ],
  }));
  const violations = checkPlacement(
    [...obs, ...controls],
    s.canvas.w,
    s.canvas.h,
    placed,
  );
  const priorityShown = [s.selectedRoom, s.hovered].filter((x): x is string => !!x).every((id) => layout.rooms.some((l) => l.id === id));
  return {
    label: title,
    placed,
    roomsTotal: s.floor.rooms.length,
    roomsShown: layout.rooms.length,
    dimsTotal: (s.floor.dimensions ?? []).length,
    dimsShown: layout.dims.length,
    hiddenRooms: layout.hiddenRooms.map((id) => roomById.get(id)?.name ?? id),
    violations,
    priorityShown,
  };
}

function scenarios(floor: PlanFloor, canvas: { w: number; h: number }): Scenario[] {
  const bb = floorBounds(floor, null);
  if (!bb) throw new Error('Tầng trống');
  const fit = fitView(bb, canvas.w, canvas.h);
  const rooms = [...floor.rooms].sort((a, b) => b.area_m2 - a.area_m2);
  const dims = [...(floor.dimensions ?? [])].sort((a, b) => Math.hypot(b.p2[0] - b.p1[0], b.p2[1] - b.p1[1]) - Math.hypot(a.p2[0] - a.p1[0], a.p2[1] - a.p1[1]));
  const cx = (bb.minX + bb.maxX) / 2;
  const cy = (bb.minY + bb.maxY) / 2;
  const zoomed: View = { zoom: fit.zoom * 3, tx: canvas.w / 2 - cx * fit.zoom * 3, ty: canvas.h / 2 - cy * fit.zoom * 3 };
  const base = { floor, canvas, selectedRoom: null, selectedDim: null, hovered: null };
  const out: Scenario[] = [
    { ...base, view: fit, zoomLabel: 'vừa khung' },
    { ...base, view: fit, zoomLabel: 'vừa khung, đang chọn phòng lớn nhất và kích thước dài nhất', selectedRoom: rooms[0]?.id ?? null, selectedDim: dims[0]?.id ?? null },
    { ...base, view: fit, zoomLabel: 'vừa khung, đang trỏ phòng thứ hai', hovered: rooms[1]?.id ?? null },
  ];
  if (canvas.w < 640) out.push({ ...base, view: zoomed, zoomLabel: 'phóng to 3 lần (điện thoại)' });
  return out;
}

function fmtViolations(v: Violations): string {
  return `tường ${v.wall}, cửa ${v.door}, cầu thang ${v.stair}, kích thước ${v.dimLine}, điều khiển ${v.control}, nhãn chồng ${v.label}, bị cắt ${v.clipped}, ra ngoài phòng ${v.outsideRoom}, ô không lồi ${v.nonConvex}`;
}

function main(): number {
  let failures = 0;
  let scenesRun = 0;
  for (const sample of SAMPLE_FILES) {
    const floor = loadFloor(sample.file, sample.floor);
    for (const canvas of CANVASES) {
      for (const sc of scenarios(floor, canvas)) {
        const sel = sc.selectedRoom ? ` [chọn ${floor.rooms.find((r) => r.id === sc.selectedRoom)?.name}]` : '';
        const title = `${sample.name} | ${canvas.label} | ${sc.zoomLabel}${sel}`;
        const res = runScene(sc, title);
        scenesRun++;
        const total = totalViolations(res.violations);
        const ok = total === 0 && res.priorityShown;
        if (!ok) failures++;
        console.log(`${ok ? 'OK  ' : 'LOI '} ${title}`);
        console.log(`     nhãn phòng ${res.roomsShown}/${res.roomsTotal}, nhãn kích thước ${res.dimsShown}/${res.dimsTotal}, ẩn: ${res.hiddenRooms.length ? res.hiddenRooms.join(', ') : 'không'}`);
        console.log(`     vi phạm: ${total === 0 ? '0' : fmtViolations(res.violations)}${res.priorityShown ? '' : ' | nhãn đang chọn/trỏ bị ẩn'}`);
        for (const d of res.violations.details) console.log(`       - ${d}`);
      }
    }
  }
  console.log(`\nĐã chạy ${scenesRun} cảnh, ${failures === 0 ? 'tất cả đạt' : `${failures} cảnh lỗi`}.`);
  return failures === 0 ? 0 : 1;
}

process.exitCode = main();
