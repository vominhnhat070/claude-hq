import type { CableRun, CablingResult, Device } from '../api/types';
import { runTone } from './cabling';

/**
 * Hàm thuần cho bước 5 (tải xuống). Không phụ thuộc React, kiểm thử bằng tsx: npm run test:export.
 */

export type ExportFormat = 'dxf' | 'xlsx' | 'pdf';
export const EXPORT_FORMATS: ExportFormat[] = ['dxf', 'xlsx', 'pdf'];

/**
 * Lấy tên file từ Content-Disposition. Ưu tiên filename*=UTF-8''... (giải mã phần trăm, có dấu tiếng Việt),
 * dự phòng filename="...". Trả về null nếu không đọc được.
 */
export function parseDispositionFilename(header: string | null | undefined): string | null {
  if (!header) return null;
  const star = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(header);
  if (star) {
    const raw = star[1].trim().replace(/^"(.*)"$/, '$1');
    try {
      const decoded = decodeURIComponent(raw).trim();
      return decoded || null;
    } catch {
      return raw || null;
    }
  }
  const quoted = /filename\s*=\s*"([^"]+)"/i.exec(header);
  if (quoted) return quoted[1].trim() || null;
  const bare = /filename\s*=\s*([^;]+)/i.exec(header);
  if (bare) return bare[1].trim() || null;
  return null;
}

/** Kích thước file theo tiếng Việt: "512 B", "18 KB", "1,2 MB". */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${kb.toLocaleString('vi-VN', { maximumFractionDigits: kb < 10 ? 1 : 0 })} KB`;
  }
  const mb = kb / 1024;
  return `${mb.toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;
}

/**
 * Đoán bước cần quay lại từ thông báo 409 của máy chủ (tiếng Việt, DATA.md mục 13):
 * thiếu mặt bằng -> bước 1; thiếu thiết bị hoặc rack -> bước 3 (rack là thiết bị); thiếu tuyến -> bước 4.
 * Trả về null nếu không nhận ra, khi đó giao diện chỉ hiện nút về bước 4.
 */
export function stepForExportMessage(message: string | null | undefined): number | null {
  if (!message) return null;
  const m = message.toLowerCase();
  if (m.includes('mặt bằng')) return 1;
  if (m.includes('thiết bị') || m.includes('rack')) return 3;
  if (m.includes('tuyến')) return 4;
  return null;
}

export interface ExportStats {
  domeCount: number;
  bodyCount: number;
  apCount: number;
  runCount: number;
  totalM: number;
  longestM: number;
  longestRun: CableRun | null;
  /** Tuyến vượt 90 m (cảnh báo đỏ TIA-568). */
  overLimitRuns: CableRun[];
  binCount: number;
  assumedDevices: number;
  assumedBomItems: number;
  assumptionCount: number;
}

/** Số liệu tóm tắt trước khi tải, lấy từ kết quả tính cáp và danh sách thiết bị đã lưu. */
export function summarizeForExport(result: CablingResult, devices: Device[]): ExportStats {
  const runs = result.runs ?? [];
  const longestRun = runs.reduce<CableRun | null>((best, r) => (best === null || r.total_m > best.total_m ? r : best), null);
  return {
    domeCount: devices.filter((d) => d.type === 'camera_dome').length,
    bodyCount: devices.filter((d) => d.type === 'camera_body').length,
    apCount: result.summary.aps,
    runCount: runs.length,
    totalM: result.summary.total_cable_m,
    longestM: result.summary.longest_m,
    longestRun,
    overLimitRuns: runs.filter((r) => runTone(r.total_m) === 'error'),
    binCount: result.bins.length,
    assumedDevices: devices.filter((d) => d.assumed).length,
    assumedBomItems: result.bom.items.filter((it) => it.assumed).length,
    assumptionCount: result.assumptions.length,
  };
}

/** Thời gian chờ giữa các lần tải khi tải cả ba file, để trình duyệt không chặn file thứ hai và thứ ba. */
export const BULK_GAP_MS = 400;
