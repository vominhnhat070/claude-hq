import { randomUUID } from 'node:crypto';
import { query } from '@anthropic-ai/claude-agent-sdk';
import type { AgentEvent } from '../shared/events';
import { StreamAdapter, buildPrompt, describeInput, summarizeInput, type SdkMessage } from './adapter';
import type { PermissionPrompt } from './hub';
import { DEFAULT_TIMEOUT_MS } from './permissions';
import { REFINE_TOOLS, composeRequest, extractBlock, refineRequest, type AttachedFile } from './refine';
import { UPLOAD_ROOT } from './uploads';

export interface RunnerHooks {
  emit(e: AgentEvent): void;
  /** Resolves true when the user clicks Allow on the web, false on Deny/timeout/interrupt. */
  askPermission(p: PermissionPrompt): Promise<boolean>;
  onInit(info: { skills: string[]; agents: string[] }): void;
  onSession(sessionId: string): void;
  /** The prompt agent finished: here is the detailed prompt the orchestrator will get. */
  onRefined?(original: string, optimized: string): void;
  /** A round of the prompt workspace finished: the prompt text, or null plus a message when no prompt came out. */
  onComposed?(text: string | null, error?: string): void;
}

/** What the prompt workspace sends for one round. */
export interface ComposeOptions {
  idea: string;
  /** The user's latest version of the prompt (empty on the first round). */
  current?: string;
  /** New comments and extra data from the user. */
  feedback?: string;
  /** Files and pictures the user attached; the prompt agent reads them. */
  files?: AttachedFile[];
  cwd: string;
}

export interface RunOptions {
  prompt: string;
  cwd: string;
  skill?: string;
  newSession?: boolean;
  /** Let the prompt agent rewrite the request first. On by default. */
  refine?: boolean;
  /** Short text shown in the office instead of `prompt` (used when `prompt` is a long wrapper). */
  label?: string;
  /** Approve every tool the agents use without asking (the user chose this for the run). */
  autoAllow?: boolean;
}

interface InitMessage extends SdkMessage {
  skills?: string[];
  agents?: string[];
  session_id?: string;
}

/**
 * Runs Claude Code through the Agent SDK. Every tool that writes files or runs
 * commands goes through `canUseTool`, which waits for the user's answer on the web.
 */
export class ClaudeRunner {
  sessionId: string | null = null;
  private abortCtl: AbortController | null = null;

  constructor(private readonly hooks: RunnerHooks) {}

  get running(): boolean {
    return this.abortCtl !== null;
  }

  interrupt(): void {
    this.abortCtl?.abort();
  }

  async run(opts: RunOptions): Promise<void> {
    if (this.abortCtl) throw new Error('busy');
    let prompt = buildPrompt(opts); // also validates the skill name before anything starts
    if (opts.newSession) this.sessionId = null;

    const ctl = new AbortController();
    this.abortCtl = ctl;
    const adapter = new StreamAdapter();
    const send = (events: AgentEvent[]) => events.forEach((e) => this.hooks.emit(e));

    try {
      if (opts.refine !== false) {
        // Every task passes the prompt agent first; the orchestrator gets the detailed version.
        send(adapter.beginRefine());
        const optimized = (await runRefine(refineRequest(opts.prompt), opts.cwd, ctl, adapter, send)) ?? opts.prompt;
        if (ctl.signal.aborted) throw new Error('Interrupted by the user');
        prompt = buildPrompt({ prompt: optimized, skill: opts.skill });
        this.hooks.onRefined?.(opts.prompt, optimized);
      }
      send(adapter.begin(opts.label ?? opts.prompt));

      const stream = query({
        prompt,
        options: {
          cwd: opts.cwd,
          // Files the user attached in the prompt workspace live here; reading them needs no extra question.
          additionalDirectories: [UPLOAD_ROOT],
          // Packaged app: use the claude.exe shipped next to the app (outside the asar archive).
          ...(process.env['HQ_CLAUDE_EXE'] ? { pathToClaudeCodeExecutable: process.env['HQ_CLAUDE_EXE'] } : {}),
          permissionMode: 'default',
          settingSources: ['user'],
          abortController: ctl,
          ...(this.sessionId ? { resume: this.sessionId } : {}),
          canUseTool: async (tool, input, options) => {
            // The user turned on "auto-approve" for this run: no question, no waiting.
            if (opts.autoAllow) return { behavior: 'allow', updatedInput: input };
            const agentId = adapter.agentFor(options.toolUseID);
            const prompt: PermissionPrompt = {
              requestId: randomUUID(),
              agentId,
              tool,
              summary: summarizeInput(input),
              detail: describeInput(input),
              timeoutMs: DEFAULT_TIMEOUT_MS,
            };
            send(adapter.permissionRequest(agentId, prompt.requestId, tool, prompt.summary));
            const allowed = await this.hooks.askPermission(prompt);
            send(adapter.permissionResolved(agentId));
            return allowed
              ? { behavior: 'allow', updatedInput: input }
              : { behavior: 'deny', message: 'Denied by the user in Claude HQ' };
          },
        },
      });

      for await (const raw of stream) {
        const m = raw as unknown as InitMessage;
        if (typeof m.session_id === 'string' && m.session_id !== this.sessionId) {
          this.sessionId = m.session_id;
          this.hooks.onSession(m.session_id);
        }
        if (m.type === 'system' && m.subtype === 'init') {
          this.hooks.onInit({ skills: m.skills ?? [], agents: m.agents ?? [] });
        }
        send(adapter.handle(m));
      }
      send(adapter.abort('Stream ended unexpectedly'));
    } catch (err) {
      send(adapter.abort(ctl.signal.aborted ? 'Interrupted by the user' : errorMessage(err)));
    } finally {
      this.abortCtl = null;
    }
  }

  /**
   * One round of the prompt workspace: only the prompt agent works, and only to write or improve a prompt.
   * The orchestrator never starts, nothing is written, and the result goes back to the web page, not to Claude Code's session.
   */
  async compose(o: ComposeOptions): Promise<void> {
    if (this.abortCtl) throw new Error('busy');
    const ctl = new AbortController();
    this.abortCtl = ctl;
    const adapter = new StreamAdapter();
    const send = (events: AgentEvent[]) => events.forEach((e) => this.hooks.emit(e));
    try {
      send(adapter.beginRefine());
      const text = await runRefine(composeRequest(o.idea, o.current, o.feedback, o.files), o.cwd, ctl, adapter, send);
      if (ctl.signal.aborted) throw new Error('Interrupted by the user');
      if (text) {
        send(adapter.endRefine('Đã viết xong prompt'));
        this.hooks.onComposed?.(text);
      } else {
        const msg = 'Agent Prompt chưa viết được prompt. Hãy thử lại hoặc bổ sung thêm ý.';
        send(adapter.endRefine(undefined, msg));
        this.hooks.onComposed?.(null, msg);
      }
    } catch (err) {
      const msg = ctl.signal.aborted ? 'Đã dừng.' : errorMessage(err);
      send(adapter.abort(msg));
      this.hooks.onComposed?.(null, msg);
    } finally {
      this.abortCtl = null;
    }
  }
}

/**
 * Asks the ECC prompt-optimizer and returns the prompt it wrote (null if it produced none).
 * Its stream is shown on the prompt agent's desk like any other agent's work.
 */
async function runRefine(
  request: string,
  cwd: string,
  ctl: AbortController,
  adapter: StreamAdapter,
  send: (events: AgentEvent[]) => void,
): Promise<string | null> {
  let answer = '';
  try {
    const stream = query({
      prompt: request,
      options: {
        cwd,
        additionalDirectories: [UPLOAD_ROOT],
        ...(process.env['HQ_CLAUDE_EXE'] ? { pathToClaudeCodeExecutable: process.env['HQ_CLAUDE_EXE'] } : {}),
        permissionMode: 'default',
        settingSources: ['user'],
        abortController: ctl,
        maxTurns: 8,
        // Read-only: the prompt agent may look at the project and run the skill, nothing else, and never asks the user.
        canUseTool: async (tool, input) =>
          REFINE_TOOLS.has(tool)
            ? { behavior: 'allow', updatedInput: input }
            : { behavior: 'deny', message: 'The prompt agent only reads the project and rewrites the prompt.' },
      },
    });
    for await (const raw of stream) {
      const m = raw as unknown as SdkMessage;
      if (m.type === 'result') {
        if (m.is_error !== true && typeof m.result === 'string') answer = m.result;
      } else if (m.type === 'assistant' || m.type === 'user') {
        send(adapter.handle(m));
      }
    }
  } catch (err) {
    if (ctl.signal.aborted) throw err;
    // A failed rewrite must never block the task: the original prompt is used instead.
    console.error('prompt agent failed:', errorMessage(err));
  }
  return extractBlock(answer);
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message.slice(0, 300) : 'Claude Code failed';
}
