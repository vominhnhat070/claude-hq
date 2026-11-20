import { CODE_LIMITS, type CodeEntry } from '../shared/codeFeed';
import type { AgentEvent } from '../shared/events';

export interface PermissionPrompt {
  requestId: string;
  agentId: string;
  tool: string;
  summary: string;
  /** The complete command or file change, shown in the approval dialog. */
  detail?: string;
  /** Milliseconds until the question is denied automatically (drives the countdown). */
  timeoutMs?: number;
}

export interface HubStatus {
  mode: 'demo' | 'live';
  running: boolean;
  sessionId: string | null;
  cwd: string;
}

export type ServerMessage =
  | { kind: 'agent'; event: AgentEvent }
  | { kind: 'permission_prompt'; prompt: PermissionPrompt }
  | { kind: 'permission_resolved'; requestId: string; allowed: boolean }
  | { kind: 'status'; status: HubStatus }
  | { kind: 'catalog'; skills: string[]; agents: string[] }
  /** The prompt agent's result: the short request and the detailed prompt the orchestrator got. Empty `optimized` clears it. */
  | { kind: 'refined'; original: string; optimized: string }
  /** The prompt workspace's latest round: the prompt text, or an error message when the prompt agent could not write one. */
  | { kind: 'composed'; text: string; error?: string }
  /** A line of the live code screen (a file written or edited, or a command run). */
  | { kind: 'code'; entry: CodeEntry }
  /** A fresh start: tabs must forget the old office. */
  | { kind: 'reset' };

type Listener = (m: ServerMessage) => void;

/** The meeting point: runner/demo publish, every open browser tab subscribes. */
export class Hub {
  private events: AgentEvent[] = [];
  private status: ServerMessage | null = null;
  private catalog: ServerMessage | null = null;
  private refined: ServerMessage | null = null;
  private composed: ServerMessage | null = null;
  private prompts = new Map<string, ServerMessage>();
  private code: CodeEntry[] = [];
  private listeners = new Set<Listener>();

  constructor(private readonly cap = 5000) {}

  publish(m: ServerMessage): void {
    switch (m.kind) {
      case 'agent':
        this.events.push(m.event);
        if (this.events.length > this.cap) this.events.splice(0, this.events.length - this.cap);
        break;
      case 'status':
        this.status = m;
        break;
      case 'catalog':
        this.catalog = m;
        break;
      case 'refined':
        this.refined = m.optimized ? m : null;
        break;
      case 'composed':
        this.composed = m;
        break;
      case 'code':
        this.code.push(m.entry);
        if (this.code.length > CODE_LIMITS.entries) this.code.splice(0, this.code.length - CODE_LIMITS.entries);
        break;
      case 'permission_prompt':
        this.prompts.set(m.prompt.requestId, m);
        break;
      case 'permission_resolved':
        this.prompts.delete(m.requestId);
        break;
      case 'reset':
        this.events = [];
        this.code = [];
        this.refined = null;
        this.composed = null;
        this.prompts.clear();
        break;
    }
    for (const fn of [...this.listeners]) {
      try {
        fn(m);
      } catch {
        // A broken client must not stop the others.
      }
    }
  }

  /** Everything a newly opened tab needs to catch up. */
  snapshot(): ServerMessage[] {
    return [
      ...(this.catalog ? [this.catalog] : []),
      ...(this.status ? [this.status] : []),
      ...this.events.map((event): ServerMessage => ({ kind: 'agent', event })),
      ...this.code.map((entry): ServerMessage => ({ kind: 'code', entry })),
      ...(this.refined ? [this.refined] : []),
      ...(this.composed ? [this.composed] : []),
      ...this.prompts.values(),
    ];
  }

  subscribe(fn: Listener): () => void {
    for (const m of this.snapshot()) fn(m);
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  clearEvents(): void {
    this.events = [];
  }
}
