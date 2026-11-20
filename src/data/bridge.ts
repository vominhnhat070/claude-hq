import type { ServerMessage } from '../../server/hub';
import type { OfficeStore } from './officeStore';

export interface BridgeConfig {
  baseUrl: string;
  token: string;
}

const KINDS = ['agent', 'status', 'catalog', 'refined', 'composed', 'permission_prompt', 'permission_resolved', 'code', 'reset'] as const;

export function loadConfig(): BridgeConfig {
  const params = new URLSearchParams(location.search);
  let token = params.get('token') ?? '';
  try {
    if (token) localStorage.setItem('hq-token', token);
    else token = localStorage.getItem('hq-token') ?? '';
  } catch {
    // Storage may be blocked; the URL token still works for this tab.
  }
  return { baseUrl: params.get('bridge') ?? 'http://127.0.0.1:4317', token: token || 'dev' };
}

/** Opens the live stream. On every (re)connect the bridge resends everything, so we start clean. */
export function connectBridge(store: OfficeStore, cfg: BridgeConfig, onConnection: (ok: boolean) => void): () => void {
  const es = new EventSource(`${cfg.baseUrl}/events?token=${encodeURIComponent(cfg.token)}`);
  es.onopen = () => {
    store.apply({ kind: 'reset' });
    onConnection(true);
  };
  es.onerror = () => onConnection(false);
  for (const kind of KINDS) {
    es.addEventListener(kind, (ev) => {
      try {
        store.apply(JSON.parse((ev as MessageEvent<string>).data) as ServerMessage);
      } catch {
        // Ignore a malformed message instead of breaking the whole screen.
      }
    });
  }
  return () => es.close();
}

async function post(cfg: BridgeConfig, path: string, body: unknown): Promise<{ ok: boolean; error?: string }> {
  try {
    const res = await fetch(`${cfg.baseUrl}${path}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-hq-token': cfg.token },
      body: JSON.stringify(body),
    });
    if (res.ok) return { ok: true };
    const data = (await res.json().catch(() => ({}))) as { error?: string };
    return { ok: false, error: data.error ?? `HTTP ${res.status}` };
  } catch {
    return { ok: false, error: 'Cannot reach the bridge' };
  }
}

export const sendPrompt = (
  cfg: BridgeConfig,
  body: {
    prompt: string;
    skill?: string;
    cwd?: string;
    newSession?: boolean;
    refine?: boolean;
    autoAllow?: boolean;
    files?: string[];
    /** Direct edit: the element the user clicked in the preview. */
    repair?: { selector: string; html: string; file: string };
  },
) =>
  post(cfg, '/prompt', body);
/** One round of the prompt workspace. The answer comes back as a `composed` message on the event stream. `files` are ids from uploadFile. */
export const composePrompt = (cfg: BridgeConfig, body: { idea: string; current?: string; feedback?: string; cwd?: string; files?: string[] }) =>
  post(cfg, '/compose', body);

export type UploadResult = { ok: true; id: string; name: string; size: number } | { ok: false; error: string };

/** Sends one file to the bridge as the raw request body. The id it returns goes into `files` of a prompt or compose request. */
export async function uploadFile(cfg: BridgeConfig, file: File): Promise<UploadResult> {
  try {
    const res = await fetch(`${cfg.baseUrl}/upload?name=${encodeURIComponent(file.name)}`, {
      method: 'POST',
      headers: { 'content-type': 'application/octet-stream', 'x-hq-token': cfg.token },
      body: file,
    });
    const data = (await res.json().catch(() => ({}))) as { id?: string; name?: string; size?: number; error?: string };
    if (res.ok && data.id) return { ok: true, id: data.id, name: data.name ?? file.name, size: data.size ?? file.size };
    return { ok: false, error: data.error ?? `HTTP ${res.status}` };
  } catch {
    return { ok: false, error: 'Không gửi được tệp tới máy chủ' };
  }
}
export const answerPermission = (cfg: BridgeConfig, requestId: string, allow: boolean) =>
  post(cfg, '/permission', { requestId, allow });
export const interrupt = (cfg: BridgeConfig) => post(cfg, '/interrupt', {});
export const resetOffice = (cfg: BridgeConfig) => post(cfg, '/reset', {});
export const setMode = (cfg: BridgeConfig, mode: 'demo' | 'live') => post(cfg, '/mode', { mode });
