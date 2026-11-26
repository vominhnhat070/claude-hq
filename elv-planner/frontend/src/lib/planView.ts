import type { PlanFloor, Point } from '../api/types';
import { bboxOf, wallQuad } from './plan';

/**
 * Khung nhìn của mặt bằng (hàm thuần, không phụ thuộc React). Tách ra để kiểm thử được bằng node.
 */

export interface PlanView {
  zoom: number; // px trên mỗi mm
  tx: number;
  ty: number;
}

export interface PlanFloorBounds {
  width: number;
  height: number;
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Chừa lề phải để nút phóng to/thu nhỏ (góc trên phải) không che nét vẽ. */
export const CONTROLS_RESERVE_PX = 56;

/** Khung nhìn vừa với bản vẽ. Tâm vùng dùng được nằm lệch sang trái một nửa lề điều khiển. */
export function fitView(bb: { minX: number; minY: number; maxX: number; maxY: number }, w: number, h: number, pad = 28): PlanView {
  const bw = Math.max(bb.maxX - bb.minX, 1000);
  const bh = Math.max(bb.maxY - bb.minY, 1000);
  const usableW = Math.max(1, w - pad - pad - CONTROLS_RESERVE_PX);
  const usableH = Math.max(1, h - pad * 2);
  const zoom = clamp(Math.min(usableW / bw, usableH / bh), 0.002, 0.6);
  const cx = (bb.minX + bb.maxX) / 2;
  const cy = (bb.minY + bb.maxY) / 2;
  const centerX = pad + usableW / 2;
  return { zoom, tx: centerX - cx * zoom, ty: h / 2 - cy * zoom };
}

/**
 * Khung bao của nội dung tầng (tường, phòng). Không tính ảnh nền: ảnh nền đặt ở gốc tọa độ và có thể rất
 * xa mặt bằng, nên nếu tính cả ảnh thì mặt bằng bị co thành một vạch. Chỉ khi tầng trống mới dùng ảnh nền.
 */
export function floorBounds(floor: PlanFloor, bg: PlanFloorBounds | null) {
  const pts: Point[] = [];
  for (const w of floor.walls) pts.push(...wallQuad(w));
  for (const r of floor.rooms) pts.push(...r.polygon);
  if (pts.length === 0 && bg) {
    pts.push([0, 0], [bg.width, bg.height]);
  }
  return bboxOf(pts);
}
