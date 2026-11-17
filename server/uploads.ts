import { randomBytes } from 'node:crypto';
import { mkdirSync, readdirSync, rmSync, statSync } from 'node:fs';
import { open } from 'node:fs/promises';
import path from 'node:path';
import type http from 'node:http';
import { MAX_FILE_BYTES, MAX_FILES, attachProblem, isImageName, safeFileName } from '../shared/attachments';

/** Where uploaded files are kept: a folder next to the app (on the same drive), not the system temp folder. */
export const UPLOAD_ROOT = path.resolve(process.env['HQ_UPLOAD_DIR'] ?? path.join(process.cwd(), '.uploads'));

/** Uploads are removed after a day. */
const KEEP_MS = 24 * 60 * 60 * 1000;
const ID = /^[0-9a-f]{16}$/;

export interface Attachment {
  id: string;
  name: string;
  size: number;
  image: boolean;
  /** Absolute path the agents read the file from. */
  path: string;
}

/** Thrown for a request we refuse; the message is safe to show the user. */
export class UploadError extends Error {
  constructor(message: string, readonly status = 400) {
    super(message);
  }
}

/** Saves the body of an upload request as one file in its own folder. Stops reading as soon as the file is too big. */
export async function saveUpload(rawName: string, body: http.IncomingMessage): Promise<Attachment> {
  const name = safeFileName(rawName);
  const early = attachProblem(name, 1);
  if (early) throw new UploadError(early, 415);
  const declared = Number(body.headers['content-length'] ?? 0);
  if (declared > MAX_FILE_BYTES) throw new UploadError(attachProblem(name, declared) ?? 'File quá lớn', 413);

  removeOld();
  const id = randomBytes(8).toString('hex');
  const dir = path.join(UPLOAD_ROOT, id);
  const file = path.join(dir, name);
  mkdirSync(dir, { recursive: true });
  const handle = await open(file, 'w');
  let size = 0;
  try {
    for await (const chunk of body) {
      size += (chunk as Buffer).length;
      if (size > MAX_FILE_BYTES) throw new UploadError(attachProblem(name, size) ?? 'File quá lớn', 413);
      await handle.write(chunk as Buffer);
    }
  } catch (err) {
    await handle.close();
    rmSync(dir, { recursive: true, force: true });
    throw err;
  }
  await handle.close();
  if (size === 0) {
    rmSync(dir, { recursive: true, force: true });
    throw new UploadError(attachProblem(name, 0) ?? 'File rỗng');
  }
  return { id, name, size, image: isImageName(name), path: file };
}

/** Looks the files up by id. Null when there are too many, an id is malformed, or a file is gone (for example removed after a day). */
export function resolveAttachments(ids: readonly string[] | undefined): Attachment[] | null {
  const list = ids ?? [];
  if (list.length > MAX_FILES) return null;
  const out: Attachment[] = [];
  for (const id of new Set(list)) {
    if (!ID.test(id)) return null;
    try {
      const dir = path.join(UPLOAD_ROOT, id);
      const [name] = readdirSync(dir);
      if (!name) return null;
      const file = path.join(dir, name);
      out.push({ id, name, size: statSync(file).size, image: isImageName(name), path: file });
    } catch {
      return null;
    }
  }
  return out;
}

/** The text that tells an agent which files came with the request and where to read them. */
export function attachmentBlock(files: ReadonlyArray<Pick<Attachment, 'name' | 'path'>>): string {
  if (files.length === 0) return '';
  return [
    'ATTACHED FILES (the user added these; read each one with the Read tool before you answer. Pictures and PDFs can be read too):',
    ...files.map((f) => `- ${f.name}: ${f.path}`),
  ].join('\n');
}

/** Deletes upload folders older than a day. */
export function removeOld(now = Date.now()): void {
  try {
    for (const id of readdirSync(UPLOAD_ROOT)) {
      const dir = path.join(UPLOAD_ROOT, id);
      if (ID.test(id) && now - statSync(dir).mtimeMs > KEEP_MS) rmSync(dir, { recursive: true, force: true });
    }
  } catch {
    // No upload folder yet: nothing to remove.
  }
}
