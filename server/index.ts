import http from 'node:http';
import { createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import { createReadStream, statSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { z } from 'zod';
import { MAX_FILES } from '../shared/attachments';
import { Hub, type HubStatus, type ServerMessage } from './hub';
import { PermissionBroker } from './permissions';
import { isResumePrompt } from '../shared/resume';
import { requiredAgents } from '../shared/roster';
import { ClaudeRunner } from './claudeRunner';
import { buildComposeScript, playDemo, playScript } from './demo';
import { demoCompose, demoOptimized } from './refine';
import { injectPicker, mimeFor, resolvePreviewPath } from './preview';
import { DEFAULT_REPAIR_SKILL, REPAIR_LIMITS, buildRepairPrompt } from '../shared/repair';
import { UploadError, attachmentBlock, resolveAttachments, saveUpload } from './uploads';

const PORT = Number(process.env['HQ_PORT'] ?? 4317);
const HOST = '127.0.0.1'; // never reachable from other machines
/** Starts as the command line says; the page can switch it (POST /mode) while nothing is running. */
let mode: HubStatus['mode'] = process.argv.includes('--live') ? 'live' : 'demo';
const TOKEN = process.env['HQ_TOKEN'] ?? randomBytes(16).toString('hex');
const ORIGINS = new Set(
  (process.env['HQ_ORIGINS'] ?? 'http://localhost:5173,http://127.0.0.1:5173').split(',').map((s) => s.trim()),
);
const HOSTS = new Set([`127.0.0.1:${PORT}`, `localhost:${PORT}`]);

const hub = new Hub();
const broker = new PermissionBroker();
let cwd = path.resolve(process.env['HQ_PROJECT_DIR'] ?? process.cwd());
let stopDemo: (() => void) | null = null;

const status = (): HubStatus => ({ mode, running: runner.running || stopDemo !== null, sessionId: runner.sessionId, cwd });
const publishStatus = () => hub.publish({ kind: 'status', status: status() });

const runner = new ClaudeRunner({
  emit: (event) => hub.publish({ kind: 'agent', event }),
  askPermission: async (prompt) => {
    hub.publish({ kind: 'permission_prompt', prompt });
    const allowed = await broker.ask(prompt.requestId);
    hub.publish({ kind: 'permission_resolved', requestId: prompt.requestId, allowed });
    return allowed;
  },
  onInit: ({ skills, agents }) => hub.publish({ kind: 'catalog', skills, agents }),
  onRefined: (original, optimized) => hub.publish({ kind: 'refined', original, optimized }),
  onComposed: (text, error) => hub.publish({ kind: 'composed', text: text ?? '', ...(error ? { error } : {}) }),
  onSession: publishStatus,
  onCode: (entry) => hub.publish({ kind: 'code', entry }),
});

const DEMO_ASK_MS = 30_000;

/** In demo mode the approval dialog is real, but nothing is run whatever the answer is. */
function askDemoPermission(requestId: string, agentId: string): void {
  hub.publish({
    kind: 'permission_prompt',
    prompt: { requestId, agentId, tool: 'Bash', summary: 'npm test', detail: 'npm test -- --run\n\n(Demo: lệnh này không thật sự chạy)', timeoutMs: DEMO_ASK_MS },
  });
  void broker.ask(requestId, DEMO_ASK_MS).then((allowed) => hub.publish({ kind: 'permission_resolved', requestId, allowed }));
}

const PromptBody = z.object({
  prompt: z.string().min(1).max(20_000),
  cwd: z.string().max(500).optional(),
  skill: z.string().regex(/^[a-z0-9:_-]+$/i).max(100).optional(),
  newSession: z.boolean().optional(),
  /** false = skip the prompt agent and send the request to the orchestrator as typed. */
  refine: z.boolean().optional(),
  /** true = every tool the agents use is approved without asking. */
  autoAllow: z.boolean().optional(),
  /** Ids of files uploaded with POST /upload; they travel with the request. */
  files: z.array(z.string().regex(/^[0-9a-f]{16}$/)).max(MAX_FILES).optional(),
  /** "Direct edit": the element the user clicked in the preview. The Repair agent changes its look or effect. */
  repair: z
    .object({
      selector: z.string().max(REPAIR_LIMITS.selector),
      html: z.string().max(REPAIR_LIMITS.html),
      file: z.string().max(REPAIR_LIMITS.file),
    })
    .optional(),
});
/** One round of the prompt workspace: the user's idea, their latest version of the prompt, and new comments or data. */
const ComposeBody = z.object({
  idea: z.string().min(1).max(20_000),
  current: z.string().max(20_000).optional(),
  feedback: z.string().max(20_000).optional(),
  cwd: z.string().max(500).optional(),
  files: z.array(z.string().regex(/^[0-9a-f]{16}$/)).max(MAX_FILES).optional(),
});
const GONE = 'Không tìm thấy tệp đính kèm (có thể đã quá 1 ngày). Hãy đính kèm lại.';
const PermissionBody = z.object({ requestId: z.string().min(1), allow: z.boolean() });
const ModeBody = z.object({ mode: z.enum(['demo', 'live']) });

const sha = (s: string) => createHash('sha256').update(s).digest();
const tokenOk = (given: string | null) => given !== null && timingSafeEqual(sha(given), sha(TOKEN));

function send(res: http.ServerResponse, code: number, body: unknown): void {
  res.writeHead(code, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
}

async function readJson(req: http.IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const c of req) {
    size += (c as Buffer).length;
    if (size > 64 * 1024) throw new Error('body too large');
    chunks.push(c as Buffer);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}');
}

function resolveCwd(requested?: string): string | null {
  const dir = requested ? path.resolve(requested) : cwd;
  if (requested && !path.isAbsolute(requested)) return null;
  try {
    return statSync(dir).isDirectory() ? dir : null;
  } catch {
    return null;
  }
}

function startRun(body: z.infer<typeof PromptBody>, res: http.ServerResponse): void {
  if (runner.running || stopDemo) return send(res, 409, { error: 'A run is already in progress' });
  const files = resolveAttachments(body.files);
  if (!files) return send(res, 400, { error: GONE });
  // The files go to the orchestrator together with the prompt.
  const withFiles = files.length > 0 ? `${body.prompt}\n\n${attachmentBlock(files)}` : body.prompt;
  const repair = body.repair;
  const prompt = repair ? buildRepairPrompt(withFiles, repair) : withFiles;

  // The previous run's rewritten prompt is no longer current.
  hub.publish({ kind: 'refined', original: '', optimized: '' });
  // A direct edit is already precise (it names the element), so the prompt agent does not rewrite it.
  const refine = repair ? false : body.refine !== false;

  if (mode === 'demo') {
    // No reset: agents from the last demo run stay in the office (resting in the café) and walk back to their desks for this one.
    if (refine) setTimeout(() => hub.publish({ kind: 'refined', original: body.prompt, optimized: demoOptimized(body.prompt) }), 6000);
    stopDemo = playDemo((event) => {
      hub.publish({ kind: 'agent', event });
      if (event.type === 'permission_request') askDemoPermission(event.requestId, event.agentId);
    }, {
      refine,
      onEnd: () => {
        stopDemo = null;
        publishStatus();
      },
    });
    publishStatus();
    return send(res, 202, { started: 'demo' });
  }

  const dir = resolveCwd(body.cwd);
  if (!dir) return send(res, 400, { error: 'cwd must be an existing absolute folder' });
  cwd = dir;
  if (body.newSession) hub.publish({ kind: 'reset' });

  runner
    .run({
      prompt,
      label: repair ? `Sửa: ${body.prompt}`.slice(0, 200) : undefined,
      cwd: dir,
      skill: body.skill ?? (repair ? DEFAULT_REPAIR_SKILL : undefined),
      newSession: body.newSession,
      refine,
      autoAllow: body.autoAllow === true,
      // A direct edit is one small, precise change made by the Designer itself; every other task is led by the Orchestrator.
      delegate: !repair,
      // The team this request needs, judged from what the user typed; whoever never works gets one follow-up round.
      // (A "continue" request only needs QA again: the others already worked in the stopped run.)
      required: repair ? [] : isResumePrompt(body.prompt) ? ['hq-qa'] : requiredAgents(body.prompt),
    })
    .catch((err) => console.error('run failed:', err instanceof Error ? err.message : err))
    .finally(() => {
      broker.cancelAll();
      publishStatus();
    });
  publishStatus();
  send(res, 202, { started: 'live' });
}

/** The prompt workspace: only the prompt agent works. Nothing is run, and the orchestrator does not start. */
function startCompose(body: z.infer<typeof ComposeBody>, res: http.ServerResponse): void {
  if (runner.running || stopDemo) return send(res, 409, { error: 'A run is already in progress' });
  const files = resolveAttachments(body.files);
  if (!files) return send(res, 400, { error: GONE });

  if (mode === 'demo') {
    stopDemo = playScript(buildComposeScript(), (event) => hub.publish({ kind: 'agent', event }), {
      onEnd: () => {
        stopDemo = null;
        hub.publish({ kind: 'composed', text: demoCompose(body.idea, body.current, body.feedback, files.map((f) => f.name)) });
        publishStatus();
      },
    });
    publishStatus();
    return send(res, 202, { started: 'demo' });
  }

  const dir = resolveCwd(body.cwd);
  if (!dir) return send(res, 400, { error: 'cwd must be an existing absolute folder' });
  cwd = dir;
  runner
    .compose({ idea: body.idea, current: body.current, feedback: body.feedback, files, cwd: dir })
    .catch((err) => console.error('compose failed:', err instanceof Error ? err.message : err))
    .finally(publishStatus);
  publishStatus();
  send(res, 202, { started: 'live' });
}

function openStream(req: http.IncomingMessage, res: http.ServerResponse, origin: string | undefined): void {
  res.writeHead(200, {
    'content-type': 'text/event-stream',
    'cache-control': 'no-cache',
    connection: 'keep-alive',
    ...(origin ? { 'access-control-allow-origin': origin } : {}),
  });
  res.write('retry: 3000\n\n');
  const write = (m: ServerMessage) => res.write(`event: ${m.kind}\ndata: ${JSON.stringify(m)}\n\n`);
  const off = hub.subscribe(write);
  const beat = setInterval(() => res.write(': ping\n\n'), 15_000);
  req.on('close', () => {
    clearInterval(beat);
    off();
  });
}

/**
 * Serves the project's web files for the Preview tab at /p/<token>/<path>.
 * The token is in the path because an iframe cannot send headers. The CSP sandbox gives
 * the previewed page an opaque origin, so its scripts cannot reach this server's API.
 */
function servePreview(url: URL, res: http.ServerResponse): void {
  const [, , rawToken = '', ...rest] = url.pathname.split('/');
  let token: string;
  try {
    token = decodeURIComponent(rawToken);
  } catch {
    return send(res, 400, { error: 'bad path' });
  }
  if (!tokenOk(token)) return send(res, 401, { error: 'missing or wrong token' });

  let file = resolvePreviewPath(cwd, rest.join('/'));
  try {
    if (file && statSync(file).isDirectory()) file = path.join(file, 'index.html');
  } catch {
    file = null;
  }
  const type = file ? mimeFor(file) : null;
  if (!file || !type) return send(res, 404, { error: 'not found' });

  const headers = {
    'content-type': type,
    'cache-control': 'no-store',
    'x-content-type-options': 'nosniff',
    'content-security-policy': 'sandbox allow-scripts allow-forms allow-popups',
    'access-control-allow-origin': '*',
  };
  // HTML pages get the small "pick an element" script for direct edit; every other file streams as is.
  if (type.startsWith('text/html')) {
    readFile(file, 'utf8').then(
      (html) => {
        res.writeHead(200, headers);
        res.end(injectPicker(html));
      },
      () => send(res, 404, { error: 'not found' }),
    );
    return;
  }

  const stream = createReadStream(file);
  stream.on('error', () => {
    if (!res.headersSent) send(res, 404, { error: 'not found' });
    else res.destroy();
  });
  stream.on('open', () => {
    res.writeHead(200, headers);
    stream.pipe(res);
  });
}

/** Packaged app only: the built web page lives here and is served from the same address as the API. */
const STATIC_DIR = process.env['HQ_STATIC_DIR'] ? path.resolve(process.env['HQ_STATIC_DIR']) : null;
const STATIC_TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.ico': 'image/x-icon',
  '.json': 'application/json', '.woff2': 'font/woff2', '.woff': 'font/woff', '.webp': 'image/webp',
};

function serveStatic(url: URL, res: http.ServerResponse): boolean {
  if (!STATIC_DIR) return false;
  let rel: string;
  try {
    rel = decodeURIComponent(url.pathname);
  } catch {
    return false;
  }
  let file = path.resolve(STATIC_DIR, '.' + (rel === '/' ? '/index.html' : rel));
  if (file !== STATIC_DIR && !file.startsWith(STATIC_DIR + path.sep)) return false;
  try {
    if (!statSync(file).isFile()) file = path.join(STATIC_DIR, 'index.html');
  } catch {
    file = path.join(STATIC_DIR, 'index.html');
  }
  const type = STATIC_TYPES[path.extname(file).toLowerCase()];
  if (!type) return false;
  const stream = createReadStream(file);
  stream.on('error', () => res.destroy());
  stream.on('open', () => {
    res.writeHead(200, { 'content-type': type, 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' });
    stream.pipe(res);
  });
  return true;
}

const server = http.createServer(async (req, res) => {
  try {
    if (!HOSTS.has(req.headers.host ?? '')) return send(res, 403, { error: 'bad host' });
    const origin = req.headers.origin;
    if (origin && !ORIGINS.has(origin)) return send(res, 403, { error: 'origin not allowed' });
    if (origin) {
      res.setHeader('access-control-allow-origin', origin);
      res.setHeader('access-control-allow-headers', 'content-type,x-hq-token');
      res.setHeader('access-control-allow-methods', 'GET,POST,OPTIONS');
    }
    if (req.method === 'OPTIONS') return void res.writeHead(204).end();

    const url = new URL(req.url ?? '/', `http://${req.headers.host}`);
    if (req.method === 'GET' && url.pathname === '/health') return send(res, 200, { ok: true, mode });

    if (req.method === 'GET' && url.pathname.startsWith('/p/')) return servePreview(url, res);

    const apiPaths = ['/events', '/prompt', '/compose', '/permission', '/mode', '/interrupt', '/reset'];
    if (req.method === 'GET' && !apiPaths.includes(url.pathname) && serveStatic(url, res)) return;

    const given = (req.headers['x-hq-token'] as string | undefined) ?? url.searchParams.get('token');
    if (!tokenOk(given ?? null)) return send(res, 401, { error: 'missing or wrong token' });

    if (req.method === 'GET' && url.pathname === '/events') return openStream(req, res, origin);

    if (req.method === 'POST' && url.pathname === '/prompt') {
      const body = PromptBody.safeParse(await readJson(req));
      if (!body.success) return send(res, 400, { error: 'invalid body' });
      return startRun(body.data, res);
    }

    // One file per request, sent as the raw body (not JSON), so a 50 MB picture is not inflated by encoding.
    if (req.method === 'POST' && url.pathname === '/upload') {
      try {
        const a = await saveUpload(url.searchParams.get('name') ?? 'file', req);
        return send(res, 200, { id: a.id, name: a.name, size: a.size, image: a.image });
      } catch (err) {
        if (err instanceof UploadError) return send(res, err.status, { error: err.message });
        throw err;
      }
    }

    if (req.method === 'POST' && url.pathname === '/compose') {
      const body = ComposeBody.safeParse(await readJson(req));
      if (!body.success) return send(res, 400, { error: 'invalid body' });
      return startCompose(body.data, res);
    }

    if (req.method === 'POST' && url.pathname === '/permission') {
      const body = PermissionBody.safeParse(await readJson(req));
      if (!body.success) return send(res, 400, { error: 'invalid body' });
      return broker.resolve(body.data.requestId, body.data.allow) ? send(res, 200, { ok: true }) : send(res, 404, { error: 'unknown request' });
    }

    if (req.method === 'POST' && url.pathname === '/mode') {
      const body = ModeBody.safeParse(await readJson(req));
      if (!body.success) return send(res, 400, { error: 'invalid body' });
      if (runner.running || stopDemo) return send(res, 409, { error: 'Wait until the current run has finished' });
      mode = body.data.mode;
      hub.publish({ kind: 'reset' });
      publishStatus();
      return send(res, 200, { mode });
    }

    if (req.method === 'POST' && url.pathname === '/reset') {
      if (runner.running || stopDemo) return send(res, 409, { error: 'Wait until the current run has finished' });
      runner.sessionId = null; // the next task starts a new conversation with Claude
      hub.publish({ kind: 'reset' });
      publishStatus();
      return send(res, 200, { ok: true });
    }

    if (req.method === 'POST' && url.pathname === '/interrupt') {
      runner.interrupt();
      broker.cancelAll();
      stopDemo?.();
      stopDemo = null;
      publishStatus();
      return send(res, 200, { ok: true });
    }

    send(res, 404, { error: 'not found' });
  } catch (err) {
    console.error('request failed:', err instanceof Error ? err.message : err);
    if (!res.headersSent) send(res, 500, { error: 'server error' });
  }
});

server.on('error', (err: NodeJS.ErrnoException) => {
  console.error(err.code === 'EADDRINUSE' ? `Port ${PORT} is already in use (is Claude HQ already open?)` : `Server error: ${err.message}`);
  if (process.env['HQ_EMBEDDED'] !== '1') process.exit(1);
});

server.listen(PORT, HOST, () => {
  publishStatus();
  console.log(`Claude HQ bridge (${mode}) on http://${HOST}:${PORT}`);
  console.log(`Project folder: ${cwd}`);
  console.log(`Token: ${TOKEN}`);
});
