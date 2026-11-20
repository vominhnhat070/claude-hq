import type { AgentEvent } from '../shared/events';
import { roleForAgentType, roleForSkill } from '../shared/roleMatch';
import type { Role } from '../shared/roles';

export const MAIN_ID = 'agent-orchestrator';
/** The prompt agent: every task passes through it first, before the orchestrator. */
export const PROMPT_ID = 'agent-prompter';

export interface SdkBlock {
  type: string;
  id?: string;
  name?: string;
  input?: Record<string, unknown>;
  tool_use_id?: string;
  is_error?: boolean;
}

/** The parts of a Claude Code stream message the adapter reads. Anything else is ignored. */
export interface SdkMessage {
  type: string;
  subtype?: string;
  parent_tool_use_id?: string | null;
  message?: { content?: SdkBlock[] | string };
  is_error?: boolean;
  result?: string;
  total_cost_usd?: number;
  usage?: {
    input_tokens?: number;
    output_tokens?: number;
    cache_creation_input_tokens?: number;
    cache_read_input_tokens?: number;
  };
}

const SUMMARY_KEYS = ['file_path', 'command', 'pattern', 'url', 'query', 'description', 'skill', 'prompt'];

/** One short line describing a tool call, shown in speech bubbles and approval dialogs. */
export function summarizeInput(input: unknown): string {
  if (!input || typeof input !== 'object') return '';
  const o = input as Record<string, unknown>;
  for (const k of SUMMARY_KEYS) {
    const v = o[k];
    if (typeof v === 'string' && v) return v.length > 100 ? `${v.slice(0, 97)}...` : v;
  }
  return '';
}

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n)}…` : s);

/** The full text of a tool call for the approval dialog: the user must see what they allow. */
export function describeInput(input: unknown): string {
  if (!input || typeof input !== 'object') return '';
  const o = input as Record<string, unknown>;
  if (typeof o['command'] === 'string') return clip(o['command'], 2000);
  if (typeof o['file_path'] === 'string') {
    const parts = [o['file_path']];
    if (typeof o['content'] === 'string') parts.push(clip(o['content'], 400));
    if (typeof o['old_string'] === 'string') parts.push(`- ${clip(o['old_string'], 250)}`);
    if (typeof o['new_string'] === 'string') parts.push(`+ ${clip(o['new_string'], 250)}`);
    return parts.join('\n---\n');
  }
  try {
    return clip(JSON.stringify(input, null, 2), 1500);
  } catch {
    return '';
  }
}

/** When the user picks an agent/skill on the web, ask Claude Code to use that skill. */
export function buildPrompt({ prompt, skill }: { prompt: string; skill?: string }): string {
  if (!skill) return prompt;
  if (!/^[a-z0-9:_-]+$/i.test(skill)) throw new Error('invalid skill name');
  return `Use the ${skill} skill for this request.\n\n${prompt}`;
}

type Kind = 'thinking' | 'tool' | 'skill' | 'permission';

const str = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined);

/**
 * Turns the Claude Code stream into office events. The main session is the
 * orchestrator; each skill is played by one character per role; each sub agent
 * is a character of its own.
 */
export class StreamAdapter {
  private running = new Set<string>();
  private active = MAIN_ID;
  private subs = new Map<string, string>(); // sub-agent tool_use id -> agent id
  private owner = new Map<string, string>(); // other tool_use id -> agent id
  private lastKind = new Map<string, Kind>();
  private lastTs = 0;
  /** The Orchestrator has already been shown as failed in this run. */
  private mainFailed = false;

  constructor(private readonly now: () => number = Date.now) {}

  private ts(): number {
    this.lastTs = Math.max(this.lastTs, this.now());
    return this.lastTs;
  }

  /** Step one: the prompt agent sits down and starts rewriting the request. */
  beginRefine(): AgentEvent[] {
    this.running.clear();
    this.subs.clear();
    this.owner.clear();
    this.lastKind.clear();
    this.active = PROMPT_ID;
    const out: AgentEvent[] = [];
    this.start(out, PROMPT_ID, 'prompter', 'Viết lại yêu cầu cho rõ ràng');
    return out;
  }

  /** The prompt workspace round is over: the prompt agent is done (or failed). The orchestrator never starts. */
  endRefine(result?: string, error?: string): AgentEvent[] {
    const out: AgentEvent[] = [];
    this.end(out, PROMPT_ID, error, result);
    return out;
  }

  /** Step two: the orchestrator starts. If the prompt agent was working, it hands the prompt over and is done. */
  begin(prompt: string): AgentEvent[] {
    const prompter = this.running.has(PROMPT_ID);
    this.running.clear();
    this.subs.clear();
    this.owner.clear();
    this.lastKind.clear();
    this.active = MAIN_ID;
    this.mainFailed = false;
    const out: AgentEvent[] = [];
    if (prompter) this.running.add(PROMPT_ID);
    this.start(out, MAIN_ID, 'orchestrator', prompt.slice(0, 120));
    if (prompter) {
      this.handoff(out, PROMPT_ID, MAIN_ID, 'Prompt đã được viết lại');
      this.end(out, PROMPT_ID, undefined, 'Đã viết lại prompt');
    }
    return out;
  }

  /** True while at least one sub agent (a team member) is working. The Orchestrator waits for them, so it is not acting then. */
  hasSubAgents(): boolean {
    return this.subs.size > 0;
  }

  /** Which character owns this tool call (falls back to whoever is active). */
  agentFor(toolUseId?: string): string {
    return (toolUseId && this.owner.get(toolUseId)) || this.active;
  }

  handle(msg: SdkMessage): AgentEvent[] {
    const out: AgentEvent[] = [];
    const content = msg.message?.content;
    const blocks = Array.isArray(content) ? content : [];

    if (msg.type === 'assistant') {
      const agent = (msg.parent_tool_use_id && this.subs.get(msg.parent_tool_use_id)) || this.active;
      for (const b of blocks) {
        if (b.type === 'text' || b.type === 'thinking') this.think(out, agent);
        else if (b.type === 'tool_use') this.toolUse(out, b, agent);
      }
    } else if (msg.type === 'user') {
      for (const b of blocks) if (b.type === 'tool_result' && b.tool_use_id) this.toolResult(out, b);
    } else if (msg.type === 'result') {
      this.finish(out, msg);
    }
    return out;
  }

  /**
   * The run ended with an error, but the Orchestrator may already have been marked done by an earlier result message
   * (Claude Code sends one each time a background job finishes). Without this the error would vanish and the screen would
   * look as if the run had succeeded. Does nothing when the Orchestrator already shows this error.
   */
  failRun(message: string): AgentEvent[] {
    const out: AgentEvent[] = [];
    if (this.mainFailed) return out;
    if (!this.running.has(MAIN_ID)) this.start(out, MAIN_ID, 'orchestrator', 'Lượt chạy bị dừng giữa chừng');
    this.end(out, MAIN_ID, message);
    return out;
  }

  /** Ends the run early (interrupt or crash). */
  abort(message: string): AgentEvent[] {
    const out: AgentEvent[] = [];
    this.close(out, message);
    return out;
  }

  permissionRequest(agentId: string, requestId: string, tool: string, summary: string): AgentEvent[] {
    if (!this.running.has(agentId)) return [];
    this.lastKind.set(agentId, 'permission');
    return [{ type: 'permission_request', ts: this.ts(), agentId, requestId, tool, summary }];
  }

  permissionResolved(agentId: string): AgentEvent[] {
    const out: AgentEvent[] = [];
    this.think(out, agentId);
    return out;
  }

  private start(out: AgentEvent[], id: string, role: Role, task: string, parentId?: string): void {
    out.push({ type: 'agent_started', ts: this.ts(), agentId: id, role, task, ...(parentId ? { parentId } : {}) });
    this.running.add(id);
    this.lastKind.set(id, 'thinking');
  }

  private end(out: AgentEvent[], id: string, error?: string, result?: string): void {
    if (!this.running.has(id)) return;
    if (id === MAIN_ID && error !== undefined) this.mainFailed = true;
    this.running.delete(id);
    this.lastKind.delete(id);
    out.push(
      error === undefined
        ? { type: 'agent_done', ts: this.ts(), agentId: id, ...(result ? { result: result.slice(0, 200) } : {}) }
        : { type: 'agent_error', ts: this.ts(), agentId: id, message: error },
    );
  }

  private think(out: AgentEvent[], agent: string): void {
    if (!this.running.has(agent) || this.lastKind.get(agent) === 'thinking') return;
    this.lastKind.set(agent, 'thinking');
    out.push({ type: 'thinking', ts: this.ts(), agentId: agent });
  }

  private handoff(out: AgentEvent[], from: string, to: string, note: string): void {
    if (from !== to) out.push({ type: 'handoff', ts: this.ts(), fromAgentId: from, toAgentId: to, note });
  }

  private toolUse(out: AgentEvent[], b: SdkBlock, agent: string): void {
    const id = b.id ?? '';
    const input = b.input ?? {};
    if (!id || !this.running.has(agent)) return;

    if (b.name === 'Skill') return this.skill(out, id, agent, input);
    if (b.name === 'Agent' || b.name === 'Task') return this.spawn(out, id, agent, input);

    this.owner.set(id, agent);
    this.lastKind.set(agent, 'tool');
    const summary = summarizeInput(input);
    out.push({ type: 'tool_call', ts: this.ts(), agentId: agent, tool: b.name ?? 'unknown', ...(summary ? { summary } : {}) });
  }

  private skill(out: AgentEvent[], toolId: string, agent: string, input: Record<string, unknown>): void {
    const skill = str(input['skill']) ?? 'unknown';
    const args = str(input['args']);
    const role = roleForSkill(skill);
    const id = role === 'orchestrator' ? MAIN_ID : `agent-${role}`;

    if (!this.running.has(id)) this.start(out, id, role, `Skill ${skill}`, agent);
    this.handoff(out, agent, id, skill);
    out.push({ type: 'skill_invoked', ts: this.ts(), agentId: id, skill, ...(args ? { args } : {}) });
    this.active = id;
    this.owner.set(toolId, id);
    this.lastKind.set(id, 'skill');
  }

  private spawn(out: AgentEvent[], toolId: string, agent: string, input: Record<string, unknown>): void {
    const type = str(input['subagent_type']) ?? 'general-purpose';
    const desc = str(input['description']) ?? type;
    const id = `sub-${toolId}`;
    this.start(out, id, roleForAgentType(type), desc, agent);
    this.handoff(out, agent, id, desc);
    this.subs.set(toolId, id);
  }

  private toolResult(out: AgentEvent[], b: SdkBlock): void {
    const id = b.tool_use_id ?? '';
    const sub = this.subs.get(id);
    if (sub) {
      this.subs.delete(id);
      this.end(out, sub, b.is_error ? 'Sub agent failed' : undefined);
      return;
    }
    const owner = this.owner.get(id);
    if (owner) this.think(out, owner);
  }

  private finish(out: AgentEvent[], msg: SdkMessage): void {
    const u = msg.usage;
    if (u || msg.total_cost_usd !== undefined) {
      out.push({
        type: 'usage',
        ts: this.ts(),
        agentId: MAIN_ID,
        inputTokens: (u?.input_tokens ?? 0) + (u?.cache_creation_input_tokens ?? 0) + (u?.cache_read_input_tokens ?? 0),
        outputTokens: u?.output_tokens ?? 0,
        costUsd: msg.total_cost_usd ?? 0,
      });
    }
    const failed = msg.is_error === true || (msg.subtype !== undefined && msg.subtype !== 'success');
    this.close(out, failed ? (msg.result ?? msg.subtype ?? 'Claude Code failed') : undefined, msg.result);
  }

  /** Finishes everyone still running; the main agent goes last so it resumes before it ends. */
  private close(out: AgentEvent[], error?: string, result?: string): void {
    for (const id of [...this.running]) if (id !== MAIN_ID) this.end(out, id);
    this.end(out, MAIN_ID, error, result);
  }
}
