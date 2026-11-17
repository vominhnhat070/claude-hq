import { afterAll, describe, expect, it } from 'vitest';
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, utimesSync } from 'node:fs';
import path from 'node:path';
import { Readable } from 'node:stream';
import type http from 'node:http';

// The upload folder is read once when the module loads, so point it at a scratch folder first (on the same drive as the project).
const SCRATCH = path.join(process.cwd(), `.test-uploads-${process.pid}`);
process.env['HQ_UPLOAD_DIR'] = SCRATCH;

const { MAX_FILES, MAX_FILE_BYTES, attachProblem, formatSize, isImageName, safeFileName } = await import('../shared/attachments');
const { UploadError, attachmentBlock, removeOld, resolveAttachments, saveUpload } = await import('../server/uploads');
const { composeRequest, demoCompose, refineRequest } = await import('../server/refine');

afterAll(() => rmSync(SCRATCH, { recursive: true, force: true }));

/** A fake upload request: a stream of chunks with the headers the server reads. */
const upload = (chunks: Buffer[], headers: Record<string, string> = {}): http.IncomingMessage =>
  Object.assign(Readable.from(chunks), { headers }) as unknown as http.IncomingMessage;

describe('attachment rules', () => {
  it('allows at most 10 files of 50 MB each', () => {
    expect(MAX_FILES).toBe(10);
    expect(MAX_FILE_BYTES).toBe(50 * 1024 * 1024);
    expect(attachProblem('anh.png', MAX_FILE_BYTES)).toBeNull();
    expect(attachProblem('anh.png', MAX_FILE_BYTES + 1)).toMatch(/50 MB/);
  });

  it('refuses programs and empty files', () => {
    for (const n of ['setup.exe', 'run.BAT', 'x.ps1', 'lib.dll', 'a.lnk']) expect(attachProblem(n, 100), n).toMatch(/chương trình/);
    expect(attachProblem('trong.txt', 0)).toMatch(/rỗng/);
    for (const n of ['ghi-chu.txt', 'mau.pdf', 'script.js', 'du-lieu.csv']) expect(attachProblem(n, 100), n).toBeNull();
  });

  it('keeps only a safe file name', () => {
    expect(safeFileName('C:\\Users\\Admin\\ảnh chụp.png')).toBe('ảnh chụp.png');
    expect(safeFileName('../../etc/passwd')).toBe('passwd');
    expect(safeFileName('a<b>:c?.txt')).toBe('a_b__c_.txt');
    expect(safeFileName('...')).toBe('file');
    expect(safeFileName('x'.repeat(300)).length).toBe(120);
  });

  it('tells pictures from other files and formats sizes', () => {
    expect(isImageName('a.PNG')).toBe(true);
    expect(isImageName('a.pdf')).toBe(false);
    expect(formatSize(512)).toBe('512 B');
    expect(formatSize(2048)).toBe('2 KB');
    expect(formatSize(5 * 1024 * 1024)).toBe('5.0 MB');
  });
});

describe('uploads on the bridge', () => {
  it('saves a file under its own id with a clean name, and finds it again', async () => {
    const a = await saveUpload('thư mục/ảnh mẫu.png', upload([Buffer.from('abc'), Buffer.from('def')]));
    expect(a.id).toMatch(/^[0-9a-f]{16}$/);
    expect(a.name).toBe('ảnh mẫu.png');
    expect(a.size).toBe(6);
    expect(a.image).toBe(true);
    expect(readFileSync(a.path, 'utf8')).toBe('abcdef');
    expect(a.path.startsWith(SCRATCH)).toBe(true);

    const found = resolveAttachments([a.id, a.id]);
    expect(found).toHaveLength(1);
    expect(found?.[0]?.name).toBe('ảnh mẫu.png');
    expect(found?.[0]?.path).toBe(a.path);
  });

  it('refuses a program before reading anything', async () => {
    await expect(saveUpload('virus.exe', upload([Buffer.from('x')]))).rejects.toMatchObject({ status: 415 });
  });

  it('refuses an empty upload and leaves nothing behind', async () => {
    const before = readdirSync(SCRATCH).length;
    await expect(saveUpload('trong.txt', upload([]))).rejects.toBeInstanceOf(UploadError);
    expect(readdirSync(SCRATCH).length).toBe(before);
  });

  it('stops a file over 50 MB while reading and removes the part it saved', async () => {
    const before = readdirSync(SCRATCH).length;
    const half = Buffer.alloc(30 * 1024 * 1024);
    await expect(saveUpload('lon.bin', upload([half, half]))).rejects.toMatchObject({ status: 413 });
    expect(readdirSync(SCRATCH).length).toBe(before);
  });

  it('refuses at once when the request already says it is too big', async () => {
    await expect(saveUpload('lon.bin', upload([Buffer.from('x')], { 'content-length': String(MAX_FILE_BYTES + 1) }))).rejects.toMatchObject({ status: 413 });
  });

  it('does not accept ids that are malformed, unknown, or too many', () => {
    expect(resolveAttachments(['../..'])).toBeNull();
    expect(resolveAttachments(['0123456789abcdef'])).toBeNull();
    expect(resolveAttachments(Array.from({ length: MAX_FILES + 1 }, (_, i) => i.toString(16).padStart(16, '0')))).toBeNull();
    expect(resolveAttachments(undefined)).toEqual([]);
  });

  it('removes uploads older than a day and keeps newer ones', async () => {
    const fresh = await saveUpload('moi.txt', upload([Buffer.from('1')]));
    const old = await saveUpload('cu.txt', upload([Buffer.from('2')]));
    const twoDaysAgo = new Date(Date.now() - 2 * 24 * 60 * 60 * 1000);
    utimesSync(path.dirname(old.path), twoDaysAgo, twoDaysAgo);
    removeOld();
    expect(existsSync(fresh.path)).toBe(true);
    expect(existsSync(old.path)).toBe(false);
  });

  it('copes with a missing upload folder (nothing to remove before the first upload)', () => {
    rmSync(SCRATCH, { recursive: true, force: true });
    expect(() => removeOld()).not.toThrow();
    mkdirSync(SCRATCH, { recursive: true });
  });
});

describe('attachments in what the agents are asked', () => {
  const files = [{ name: 'mau.png', path: 'D:/hq/.uploads/aaaa/mau.png' }, { name: 'du-lieu.csv', path: 'D:/hq/.uploads/bbbb/du-lieu.csv' }];

  it('lists each file with its path for the agent to read', () => {
    const block = attachmentBlock(files);
    expect(block).toMatch(/Read tool/);
    for (const f of files) expect(block).toContain(`- ${f.name}: ${f.path}`);
    expect(attachmentBlock([])).toBe('');
  });

  it('adds the files to the prompt agent\'s request, and changes nothing without files', () => {
    expect(composeRequest('làm trang chủ', undefined, undefined, [])).toBe(refineRequest('làm trang chủ'));
    const first = composeRequest('làm trang chủ', undefined, undefined, files);
    expect(first.startsWith(refineRequest('làm trang chủ'))).toBe(true);
    expect(first).toContain('mau.png');
    expect(first).toMatch(/Name each file inside the prompt/);
    const later = composeRequest('x', 'prompt hiện tại', 'thêm bảo mật', files);
    expect(later).toContain('prompt hiện tại');
    expect(later).toContain('du-lieu.csv');
  });

  it('demo rounds name the attached files once, and keep the line up to date', () => {
    const r1 = demoCompose('làm trang chủ', undefined, undefined, ['mau.png']);
    expect(r1).toContain('Tệp đính kèm cần dùng: mau.png');
    const r2 = demoCompose('x', r1, 'thêm bảo mật', ['mau.png', 'du-lieu.csv']);
    expect(r2.match(/Tệp đính kèm cần dùng:/g)).toHaveLength(1);
    expect(r2).toContain('mau.png, du-lieu.csv');
    expect(r2).toContain('Bổ sung theo ý bạn: thêm bảo mật');
    expect(demoCompose('x', r2, undefined, [])).not.toContain('Tệp đính kèm');
  });
});
