import { vi } from '../i18n/vi';

/**
 * Quy tắc nhập liệu khớp backend:
 * - mật khẩu: backend/app/auth/passwords.py (tối thiểu 10, tối đa 256 ký tự)
 * - tên đăng nhập: backend/app/services/users.py (3 đến 64 ký tự, chữ không dấu, số, . _ -)
 * - họ tên người dùng: 120 ký tự; tên dự án: 200 ký tự (api_models.py và db_models.py)
 */
export const PASSWORD_MIN = 10;
export const PASSWORD_MAX = 256;
export const USERNAME_MIN = 3;
export const USERNAME_MAX = 64;
export const FULL_NAME_MAX = 120;
export const PROJECT_NAME_MAX = 200;

const USERNAME_CHARS = /^[A-Za-z0-9._-]+$/;

/** Trả về thông báo tiếng Việt nếu mật khẩu chưa đạt, ngược lại null. */
export function passwordProblem(password: string): string | null {
  if (password.length < PASSWORD_MIN) return vi.admin.passwordTooShort;
  if (password.length > PASSWORD_MAX) return vi.admin.passwordTooLong;
  if (!password.trim()) return vi.admin.passwordBlank;
  return null;
}

/** Trả về thông báo tiếng Việt nếu tên đăng nhập chưa đạt, ngược lại null. */
export function usernameProblem(raw: string): string | null {
  const username = raw.trim();
  if (!username) return vi.admin.usernameRequired;
  if (username.length < USERNAME_MIN || username.length > USERNAME_MAX) return vi.admin.usernameLength;
  if (!USERNAME_CHARS.test(username)) return vi.admin.usernameFormat;
  return null;
}
