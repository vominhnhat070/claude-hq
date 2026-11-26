import type { CableRun, Point } from '../api/types';

/** Giới hạn TIA-568 (m) trên tổng sau hao hụt. Trên 90 m là đỏ; từ 80 m là vàng (DATA.md mục 12). */
export const TIA_LIMIT_M = 90;
export const TIA_WARN_M = 80;

export type RunTone = 'ok' | 'warn' | 'error';

/** Màu cảnh báo của một tuyến theo tổng (m). Đúng ngưỡng của backend: trên 90 là đỏ, từ 80 đến 90 là vàng. */
export function runTone(totalM: number): RunTone {
  if (totalM > TIA_LIMIT_M) return 'error';
  if (totalM >= TIA_WARN_M) return 'warn';
  return 'ok';
}

/**
 * Tách đường đi của tuyến thành các đoạn liên tục nằm trên một tầng.
 * Điểm đổi tầng (cầu thang, trục đứng) làm đứt đoạn, nên mỗi đoạn có ít nhất 2 điểm.
 */
export function floorPolylines(run: Pick<CableRun, 'polyline' | 'polyline_floors'>, floorId: string): Point[][] {
  const out: Point[][] = [];
  let cur: Point[] = [];
  run.polyline.forEach((p, i) => {
    if (run.polyline_floors[i] === floorId) {
      cur.push(p);
    } else {
      if (cur.length >= 2) out.push(cur);
      cur = [];
    }
  });
  if (cur.length >= 2) out.push(cur);
  return out;
}

/** Khoảng cách từ điểm tới đoạn thẳng AB (mm). */
export function distanceToSegment(p: Point, a: Point, b: Point): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy;
  if (len2 === 0) return Math.hypot(p[0] - a[0], p[1] - a[1]);
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

/** Khoảng cách từ điểm tới đường gấp khúc (mm). Đường rỗng cho Infinity. */
export function distanceToPolyline(p: Point, pts: Point[]): number {
  let best = Infinity;
  for (let i = 0; i + 1 < pts.length; i++) {
    best = Math.min(best, distanceToSegment(p, pts[i], pts[i + 1]));
  }
  return best;
}

/**
 * Chạm chọn tuyến trên một tầng: tuyến gần nhất trong bán kính (mm), hoặc null.
 * Chỉ xét các tuyến có đoạn trên tầng đang xem.
 */
export function hitTestRun(p: Point, runs: CableRun[], floorId: string, radiusMm: number): CableRun | null {
  let best: CableRun | null = null;
  let bestD = radiusMm;
  for (const run of runs) {
    for (const seg of floorPolylines(run, floorId)) {
      const d = distanceToPolyline(p, seg);
      if (d <= bestD) {
        bestD = d;
        best = run;
      }
    }
  }
  return best;
}

/** Đổi số mét người dùng gõ (dấu phẩy hoặc chấm) sang mm. Null nếu không hợp lệ hoặc ngoài 0 đến 1000 m. */
export function parseMeters(text: string): number | null {
  const t = text.trim().replace(',', '.');
  if (t === '' || !/^\d+(\.\d+)?$/.test(t)) return null;
  const m = Number(t);
  if (!Number.isFinite(m) || m < 0 || m > 1000) return null;
  return Math.round(m * 1000);
}

/** Số mm sang chuỗi mét để hiển thị trong ô nhập (một chữ số thập phân khi cần, không có đơn vị). */
export function metersInput(mm: number): string {
  const m = mm / 1000;
  return Number.isInteger(m * 10) ? m.toFixed(1) : m.toFixed(2);
}
