import { describe, it, expect } from 'vitest';
import path from 'node:path';
import { mimeFor, resolvePreviewPath } from '../server/preview';

const root = path.resolve('C:/work/site');

describe('resolvePreviewPath', () => {
  it('maps normal paths inside the project folder', () => {
    expect(resolvePreviewPath(root, '')).toBe(root);
    expect(resolvePreviewPath(root, 'index.html')).toBe(path.join(root, 'index.html'));
    expect(resolvePreviewPath(root, 'css/main.css')).toBe(path.join(root, 'css', 'main.css'));
    expect(resolvePreviewPath(root, 'caf%C3%A9/a.png')).toBe(path.join(root, 'café', 'a.png'));
  });

  it('rejects any way of climbing out of the folder', () => {
    for (const p of ['../secret.txt', '%2e%2e/secret.txt', 'a/../../b', 'a\\..\\b', '..%2fsecret', 'a/%2E%2E/b']) {
      expect(resolvePreviewPath(root, p), p).toBeNull();
    }
  });

  it('rejects hidden files and dependency folders', () => {
    for (const p of ['.env', '.git/config', 'a/.secret', 'node_modules/x.js']) {
      expect(resolvePreviewPath(root, p), p).toBeNull();
    }
  });

  it('rejects drive letters, null bytes and broken encoding', () => {
    for (const p of ['C:/Windows/win.ini', 'C:', 'a%00b.html', '%E0%A4%A']) {
      expect(resolvePreviewPath(root, p), p).toBeNull();
    }
  });

  it('treats a leading slash as relative to the project, never the system root', () => {
    const r = resolvePreviewPath(root, '/etc/passwd');
    expect(r).toBe(path.join(root, 'etc', 'passwd'));
  });
});

describe('mimeFor', () => {
  it('serves only web files', () => {
    expect(mimeFor('a/index.html')).toContain('text/html');
    expect(mimeFor('x.CSS')).toContain('text/css');
    expect(mimeFor('x.js')).toContain('javascript');
    expect(mimeFor('logo.PNG')).toBe('image/png');
    expect(mimeFor('font.woff2')).toBe('font/woff2');
  });

  it('refuses everything else', () => {
    for (const f of ['script.py', '.env', 'notes.md', 'server.ts', 'data.csv', 'noext']) expect(mimeFor(f), f).toBeNull();
  });
});
