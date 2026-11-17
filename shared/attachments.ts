/** Rules for the files and pictures a user attaches in the prompt workspace. Shared by the web page (to refuse early) and the bridge (to enforce). */
export const MAX_FILES = 10;
export const MAX_FILE_BYTES = 50 * 1024 * 1024;

/** Programs and scripts that run by themselves. They are never accepted, even though the agent only reads files. */
const BLOCKED = new Set([
  'exe', 'dll', 'bat', 'cmd', 'com', 'msi', 'scr', 'pif', 'lnk', 'vbs', 'vbe', 'wsf', 'ps1', 'sys', 'reg', 'jar', 'apk',
]);

const IMAGE = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp']);

export function extOf(name: string): string {
  const i = name.lastIndexOf('.');
  return i < 0 ? '' : name.slice(i + 1).toLowerCase();
}

export function isImageName(name: string): boolean {
  return IMAGE.has(extOf(name));
}

/** Why a file cannot be attached, or null when it can. */
export function attachProblem(name: string, size: number): string | null {
  if (BLOCKED.has(extOf(name))) return `Không đính kèm file chương trình (.${extOf(name)}): ${name}`;
  if (size <= 0) return `File rỗng: ${name}`;
  if (size > MAX_FILE_BYTES) return `File quá lớn (tối đa ${MAX_FILE_BYTES / 1024 / 1024} MB): ${name}`;
  return null;
}

/** A file name that is safe to store: no folders, no odd characters, never empty, not too long. */
export function safeFileName(name: string): string {
  const base = name.split(/[\\/]/).pop() ?? '';
  const clean = base.replace(/[^\p{L}\p{N}._ -]/gu, '_').replace(/^[.\s]+/, '').trim().slice(0, 120);
  return clean || 'file';
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
