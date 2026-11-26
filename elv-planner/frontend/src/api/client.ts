import { vi } from '../i18n/vi';

/**
 * Lớp gọi API duy nhất của ứng dụng.
 * - Cookie phiên là HttpOnly, trình duyệt tự gửi kèm.
 * - Mọi POST/PUT/PATCH/DELETE gửi header X-CSRF-Token lấy từ cookie "csrf_token".
 * - Lỗi trả về dạng {detail: "..."}; lỗi hiển thị cho người dùng luôn là tiếng Việt.
 * - 401 ở các API ngoài /api/auth/login: gọi handler để đưa người dùng về trang đăng nhập.
 */

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string | null;

  constructor(status: number, message: string, detail: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

let unauthorizedHandler: (() => void) | null = null;

/** AuthProvider gọi hàm này một lần khi khởi động để nhận tín hiệu 401. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

const UNSAFE_METHODS: ReadonlySet<Method> = new Set<Method>(['POST', 'PUT', 'PATCH', 'DELETE']);
const AUTH_PATHS_NO_REDIRECT = new Set<string>(['/api/auth/login']);

export function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const prefix = `${name}=`;
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

/**
 * Chuyển mã HTTP thành thông báo tiếng Việt. Backend luôn gửi `detail` tiếng Việt cho mọi lỗi
 * nghiệp vụ, rate limit, khóa đăng nhập và CSRF, nên ưu tiên `detail`; mã 5xx dùng thông báo chung.
 */
function messageFor(status: number, detail: string | null): string {
  if (status >= 500) return vi.errors.server;
  if (status === 400 || status === 422) return detail ?? vi.errors.badRequest;
  if (status === 401) return detail ?? vi.errors.unauthorized;
  if (status === 403) return detail ?? vi.errors.forbidden;
  if (status === 404) return detail ?? vi.errors.notFound;
  if (status === 409) return detail ?? vi.errors.conflict;
  if (status === 429) return detail ?? vi.errors.tooManyRequests;
  return detail ?? vi.common.unknownError;
}

function extractDetail(body: unknown): string | null {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    // Backend luôn trả detail là chuỗi tiếng Việt. Nếu gặp mảng (lỗi FastAPI gốc) thì bỏ qua,
    // không hiển thị nguyên văn tiếng Anh.
    if (typeof detail === 'string' && detail.trim() !== '') return detail;
  }
  return null;
}

export async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (UNSAFE_METHODS.has(method)) {
    const csrf = readCookie('csrf_token');
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }

  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers,
      credentials: 'same-origin',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, vi.errors.network);
  }

  // Đọc thân phản hồi một lần; có thể rỗng (ví dụ 204).
  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      if (response.ok) throw new ApiError(response.status, vi.errors.parse);
    }
  }

  if (!response.ok) {
    const detail = extractDetail(parsed);
    if (response.status === 401 && !AUTH_PATHS_NO_REDIRECT.has(path) && unauthorizedHandler) {
      unauthorizedHandler();
    }
    throw new ApiError(response.status, messageFor(response.status, detail), detail);
  }

  return parsed as T;
}

/**
 * Gọi API trả về tệp nhị phân (bước 5). POST gửi CSRF như các POST khác. Lỗi (409, 404...) có thân JSON
 * {detail} được đổi thành ApiError tiếng Việt, giống request(). Trả về blob và header Content-Disposition.
 */
export async function requestBlob(method: 'GET' | 'POST', path: string): Promise<{ blob: Blob; disposition: string | null }> {
  const headers: Record<string, string> = { Accept: '*/*' };
  if (method === 'POST') {
    const csrf = readCookie('csrf_token');
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }

  let response: Response;
  try {
    response = await fetch(path, { method, headers, credentials: 'same-origin', cache: 'no-store' });
  } catch {
    throw new ApiError(0, vi.errors.network);
  }

  if (!response.ok) {
    const text = await response.text();
    let parsed: unknown = null;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = null;
      }
    }
    const detail = extractDetail(parsed);
    if (response.status === 401 && unauthorizedHandler) unauthorizedHandler();
    throw new ApiError(response.status, messageFor(response.status, detail), detail);
  }

  const blob = await response.blob();
  return { blob, disposition: response.headers.get('Content-Disposition') };
}

/**
 * Tải tệp lên bằng XMLHttpRequest để có tiến trình (fetch chưa báo được tiến trình gửi).
 * Gửi cùng CSRF và cookie như request thường; lỗi trả về ApiError tiếng Việt.
 */
export function uploadFile<T>(
  path: string,
  file: File,
  onProgress?: (fraction: number) => void,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const form = new FormData();
    form.append('file', file, file.name);

    const xhr = new XMLHttpRequest();
    xhr.open('POST', path, true);
    xhr.setRequestHeader('Accept', 'application/json');
    const csrf = readCookie('csrf_token');
    if (csrf) xhr.setRequestHeader('X-CSRF-Token', csrf);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => reject(new ApiError(0, vi.errors.network));
    xhr.onabort = () => reject(new ApiError(0, vi.common.unknownError));
    xhr.onload = () => {
      let parsed: unknown = null;
      if (xhr.responseText) {
        try {
          parsed = JSON.parse(xhr.responseText);
        } catch {
          if (xhr.status >= 200 && xhr.status < 300) {
            reject(new ApiError(xhr.status, vi.errors.parse));
            return;
          }
        }
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed as T);
        return;
      }
      const detail = extractDetail(parsed);
      if (xhr.status === 401 && unauthorizedHandler) unauthorizedHandler();
      reject(new ApiError(xhr.status, messageFor(xhr.status, detail), detail));
    };
    xhr.send(form);
  });
}

export const api = {
  get: <T,>(path: string) => request<T>('GET', path),
  post: <T,>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T,>(path: string, body?: unknown) => request<T>('PUT', path, body ?? {}),
  patch: <T,>(path: string, body?: unknown) => request<T>('PATCH', path, body ?? {}),
  delete: <T,>(path: string) => request<T>('DELETE', path),
};

/** Chuyển lỗi bất kỳ thành câu tiếng Việt để hiển thị. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return vi.common.unknownError;
}
