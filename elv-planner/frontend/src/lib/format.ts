import { vi } from '../i18n/vi';

/** Ghép class có điều kiện, không cần thư viện ngoài. */
export function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}

const dateTimeFormatter = new Intl.DateTimeFormat('vi-VN', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return dateTimeFormatter.format(date);
}

/** Nhãn loại công trình; mã lạ thì hiển thị nguyên mã thay vì để trống. */
export function buildingTypeLabel(code: string | null): string {
  if (!code) return vi.newProject.buildingTypeNone;
  return vi.projects.buildingTypes[code] ?? code;
}

/** Chủ dự án: backend trả họ tên (chuỗi). Rỗng thì hiện gạch ngang. */
export function ownerName(owner: string | null | undefined): string {
  return owner?.trim() || '—';
}

/** Bỏ dấu tiếng Việt và chuyển về chữ thường để tìm kiếm không phân biệt dấu. */
export function normalizeSearch(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()
    .trim();
}
