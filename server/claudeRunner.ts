import { randomUUID } from 'node:crypto';
import { query } from '@anthropic-ai/claude-agent-sdk';
import { codeEntryFrom, type CodeEntry } from '../shared/codeFeed';
import { agentNameOf, buildRosterPrompt, missingAgents } from '../shared/roster';
import type { AgentEvent } from '../shared/events';
import { StreamAdapter, buildPrompt, describeInput, summarizeInput, type SdkMessage } from './adapter';
import type { PermissionPrompt } from './hub';
import { DEFAULT_TIMEOUT_MS } from './permissions';
import { REFINE_TOOLS, composeRequest, extractBlock, refineRequest, type AttachedFile } from './refine';
import { DELEGATE_MESSAGE, ORCHESTRATOR_BRIEF, TEAM_AGENTS, blockedDownload, downloadDeniedMessage, finishWarning, isQaHandoff, mustDelegate } from './team';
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
  /** An agent wrote or edited a file, or ran a command: the live code screen shows it. */
  onCode?(entry: CodeEntry): void;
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
  /** The Orchestrator must hand file work to its team and may not write files itself. */
  delegate?: boolean;
  /** Team members this request needs (e.g. hq-designer). Any that never worked get one follow-up round. */
  required?: string[];
}

/** What the team did during the run so far. */
interface PassTrack {
  wrote: boolean;
  qa: boolean;
  /** The conversation ended with an error (usage limit, crash): no follow-up round is started. */
  failed: boolean;
  /** Why it failed (the text Claude Code gave), shown to the user. */
  failMessage: string;
  /** Team members (hq-…) that received a hand-over. */
  delegated: Set<string>;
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
      const track: PassTrack = { wrote: false, qa: false, failed: false, failMessage: '', delegated: new Set() };
      await this.pass(prompt, opts, adapter, ctl, send, track);

      // Team check: the request needed certain team members. If some never worked, give them one follow-up round.
      const required = opts.required ?? [];
      let missing = missingAgents(required, track.delegated);
      if (missing.length > 0 && !track.failed && !ctl.signal.aborted) {
        this.note('info', `Đội hình còn thiếu: ${missing.join(', ')}. Đang giao bổ sung một lượt.`);
        send(adapter.begin(`Bổ sung đội hình: ${missing.join(', ')}`));
        await this.pass(buildPrompt({ prompt: buildRosterPrompt(opts.prompt, missing) }), opts, adapter, ctl, send, track);
        missing = missingAgents(required, track.delegated);
      }
      if (required.length > 0 && !track.failed && !ctl.signal.aborted) {
        this.note(missing.length > 0 ? 'warn' : 'info', missing.length > 0 ? `Vẫn chưa có: ${missing.join(', ')}.` : `Đội hình đủ: ${required.join(', ')}.`);
      }

      // The run was cut short (usage limit, crash): show the error even if the Orchestrator was already marked done.
      if (track.failed) {
        send(adapter.failRun(track.failMessage));
        this.note('warn', `Lượt chạy bị dừng giữa chừng: ${track.failMessage.slice(0, 200)}. Bấm "▶ Làm tiếp" để tiếp tục từ các file đã có.`);
      }

      // A "build it" run that wrote nothing, or wrote files nobody checked, is not a finished product: say so on the code screen.
      const warning = finishWarning({ delegate: opts.delegate === true, wrote: track.wrote, qa: track.qa, aborted: ctl.signal.aborted || track.failed });
      if (warning) this.note('warn', warning);
      send(adapter.abort('Stream ended unexpectedly'));
    } catch (err) {
      const msg = ctl.signal.aborted ? 'Interrupted by the user' : errorMessage(err);
      send(adapter.abort(msg));
      send(adapter.failRun(msg));
    } finally {
      this.abortCtl = null;
    }
  }

  /** A line from HQ itself on the live code screen. */
  private note(kind: 'info' | 'warn', text: string): void {
    this.hooks.onCode?.({ id: `hq-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, ts: Date.now(), agentId: 'agent-orchestrator', kind, tool: 'HQ', text });
  }

  /** One conversation with Claude Code: the stream is followed until its result, and what the team did is added to `track`. */
  private async pass(
    prompt: string,
    opts: RunOptions,
    adapter: StreamAdapter,
    ctl: AbortController,
    send: (events: AgentEvent[]) => void,
    track: PassTrack,
  ): Promise<void> {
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
          // The Orchestrator leads a real team: it is told to delegate, and the team members exist under HQ's role names.
          agents: TEAM_AGENTS,
          systemPrompt: { type: 'preset', preset: 'claude_code', append: ORCHESTRATOR_BRIEF },
          abortController: ctl,
          ...(this.sessionId ? { resume: this.sessionId } : {}),
          canUseTool: async (tool, input, options) => {
            // Agents may run without asking, so downloads are limited to the free-licence picture sites and this computer.
            const badHost = blockedDownload(tool, input);
            if (badHost) return { behavior: 'deny', message: downloadDeniedMessage(badHost) };
            // The Orchestrator leads, the team writes: refuse its own file writes so the work really goes to the team.
            if (opts.delegate && mustDelegate(tool, Boolean(options.agentID) || adapter.hasSubAgents())) {
              return { behavior: 'deny', message: DELEGATE_MESSAGE };
            }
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
        if (m.type === 'result' && (m.is_error === true || (m.subtype !== undefined && m.subtype !== 'success'))) {
          track.failed = true;
          track.failMessage = (typeof m.result === 'string' && m.result) || m.subtype || 'Claude Code failed';
        }
        send(adapter.handle(m));
        this.showCode(m, adapter, track);
      }
  }

  /** Sends every file write, edit and command in this stream message to the live code screen. */
  private showCode(m: SdkMessage, adapter: StreamAdapter, track: PassTrack): void {
    if (m.type !== 'assistant' || !Array.isArray(m.message?.content)) return;
    for (const b of m.message.content) {
      if (b.type !== 'tool_use') continue;
      const entry = codeEntryFrom(b, adapter.agentFor(b.id), Date.now());
      if (!entry) continue;
      if (entry.kind === 'write' || entry.kind === 'edit') track.wrote = true;
      if (isQaHandoff(entry)) track.qa = true;
      if (entry.kind === 'delegate') {
        const who = agentNameOf(entry.text);
        if (who) track.delegated.add(who);
      }
      this.hooks.onCode?.(entry);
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
