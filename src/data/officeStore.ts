import { transition } from '../../shared/agentMachine';
import { CODE_LIMITS, type CodeEntry } from '../../shared/codeFeed';
import type { AgentEvent } from '../../shared/events';
import { createWorld, reduceWorld, type WorldState } from '../../shared/world';
import type { HubStatus, PermissionPrompt, ServerMessage } from '../../server/hub';

type Listener = () => void;

/** Friendly names handed out in the order agents first appear. */
export const AUTO_NAMES = ['Minh', 'Khoa', 'Lan', 'Hà', 'Mai', 'Vy', 'Nam', 'Bảo', 'An', 'Bình', 'Chi', 'Dũng'];
export const MAX_NAME = 20;
const NAMES_KEY = 'hq-names';

/** Names the user gave, kept in this browser; storage can be blocked, so every access is guarded. */
function loadNames(): Record<string, string> {
  try {
    const raw = JSON.parse(localStorage.getItem(NAMES_KEY) ?? '{}') as unknown;
    if (!raw || typeof raw !== 'object') return {};
    return Object.fromEntries(Object.entries(raw).filter(([, v]) => typeof v === 'string').map(([k, v]) => [k, String(v).slice(0, MAX_NAME)]));
  } catch {
    return {};
  }
}

function saveNames(names: Record<string, string>): void {
  try {
    localStorage.setItem(NAMES_KEY, JSON.stringify(names));
  } catch {
    /* the names just are not remembered */
  }
}

/** Everything the screen shows, rebuilt from the messages the bridge sends. */
export class OfficeStore {
  /** Names typed by the user (by agent id) and the automatic ones. */
  private names: Record<string, string> = loadNames();
  private autoNames = new Map<string, string>();
  /** The real, current office. */
  private live: WorldState = createWorld();
  /** Agents made in the wardrobe. A task is given to one of these (same role, not busy) before a new agent is created. */
  private custom = new Set<string>();
  /** Bridge agent id -> wardrobe agent that is doing that work right now. */
  private alias = new Map<string, string>();
  events: AgentEvent[] = [];
  status: HubStatus | null = null;
  catalog: { skills: string[]; agents: string[] } = { skills: [], agents: [] };
  /** What the prompt agent made of the last request (null when it did not run). */
  refined: { original: string; optimized: string } | null = null;
  /** The prompt workspace's latest round. `n` goes up on every round, so the screen notices even an identical answer. */
  composed: { text: string; error?: string; n: number } | null = null;
  private composeCount = 0;
  prompts: PermissionPrompt[] = [];
  /** The live code screen: files written or edited and commands run, oldest first. */
  code: CodeEntry[] = [];
  /** The agent whose detail panel is open (picked by clicking it in the office or in the roster). */
  selectedId: string | null = null;
  /** Goes up on every change; React compares it to know when to redraw. */
  version = 0;
  private listeners = new Set<Listener>();

  get world(): WorldState {
    return this.live;
  }

  /**
   * The bridge names agents after their job (agent-coder, sub-123). If the user already made an idle agent
   * with that role in the wardrobe, the work goes to that agent instead: events are re-addressed to it.
   */
  private route(e: AgentEvent): AgentEvent {
    const busy = (s: string) => s === 'thinking' || s === 'tool_call' || s === 'waiting' || s === 'changing_outfit';
    if (e.type === 'agent_started' && !this.alias.has(e.agentId)) {
      const taken = new Set(this.alias.values());
      const mine = [...this.custom].map((id) => this.live.agents[id]).find((a) => a && a.role === e.role && !busy(a.status) && !taken.has(a.id));
      const existing = this.live.agents[e.agentId];
      if (mine && !(existing && busy(existing.status))) this.alias.set(e.agentId, mine.id);
    }
    if (this.alias.size === 0) return e;
    const out: Record<string, unknown> = { ...e };
    for (const k of ['agentId', 'fromAgentId', 'toAgentId', 'parentId']) {
      const v = out[k];
      if (typeof v === 'string') out[k] = this.alias.get(v) ?? v;
    }
    if ((e.type === 'agent_done' || e.type === 'agent_error') && this.alias.has(e.agentId)) this.alias.delete(e.agentId);
    return out as AgentEvent;
  }

  apply(m: ServerMessage): void {
    switch (m.kind) {
      case 'agent': {
        const event = this.route(m.event);
        if (event.type === 'handoff') {
          this.greet(event.fromAgentId);
          this.greet(event.toAgentId);
        } else this.greet(event.agentId);
        this.events.push(event);
        this.live = reduceWorld(this.live, event).world;
        if (event.type === 'agent_registered') this.custom.add(event.agentId);
        break;
      }
      case 'status':
        this.status = m.status;
        break;
      case 'catalog':
        this.catalog = { skills: m.skills, agents: m.agents };
        break;
      case 'refined':
        this.refined = m.optimized ? { original: m.original, optimized: m.optimized } : null;
        break;
      case 'composed':
        this.composed = { text: m.text, ...(m.error ? { error: m.error } : {}), n: ++this.composeCount };
        break;
      case 'code': {
        const next = [...this.code, { ...m.entry, agentId: this.alias.get(m.entry.agentId) ?? m.entry.agentId }];
        this.code = next.length > CODE_LIMITS.entries ? next.slice(next.length - CODE_LIMITS.entries) : next;
        break;
      }
      case 'permission_prompt':
        this.prompts = [...this.prompts, { ...m.prompt, agentId: this.alias.get(m.prompt.agentId) ?? m.prompt.agentId }];
        break;
      case 'permission_resolved':
        this.prompts = this.prompts.filter((p) => p.requestId !== m.requestId);
        break;
      case 'reset':
        this.live = createWorld();
        this.events = [];
        this.autoNames.clear();
        this.refined = null;
        this.composed = null;
        this.prompts = [];
        this.code = [];
        this.selectedId = null;
        this.custom.clear();
        this.alias.clear();
        break;
    }
    this.emit();
  }

  /** Picks an agent; picking the same one again clears the choice. Unknown ids are ignored. */
  select(agentId: string | null): void {
    if (agentId !== null && !this.world.agents[agentId]) return;
    this.selectedId = agentId === this.selectedId ? null : agentId;
    this.emit();
  }

  /** Called by the screen when an agent has finished its wardrobe visit. */
  applyOutfit(agentId: string, ts: number): void {
    const agent = this.live.agents[agentId];
    if (!agent || agent.status !== 'changing_outfit') return;
    const r = transition(agent, { type: 'outfit_applied', ts, agentId });
    if (!r.accepted) return;
    this.live = { ...this.live, agents: { ...this.live.agents, [agentId]: r.state } };
    this.emit();
  }

  /** Removes an agent from the office (used when too many were made). Busy agents cannot be removed. */
  removeAgent(agentId: string): void {
    const a = this.live.agents[agentId];
    if (!a || a.status === 'thinking' || a.status === 'tool_call' || a.status === 'waiting' || a.status === 'changing_outfit') return;
    const { [agentId]: _gone, ...rest } = this.live.agents;
    this.live = { agents: rest, handoffs: this.live.handoffs.filter((h) => h.from !== agentId && h.to !== agentId) };
    this.custom.delete(agentId);
    for (const [k, v] of [...this.alias]) if (k === agentId || v === agentId) this.alias.delete(k);
    if (this.selectedId === agentId) this.selectedId = null;
    const { [agentId]: _name, ...names } = this.names;
    this.names = names;
    saveNames(this.names);
    this.emit();
  }

  totalCost(): number {
    return Object.values(this.world.agents).reduce((sum, a) => sum + a.costUsd, 0);
  }

  /** Every token used so far, input and output, across all agents. */
  totalTokens(): number {
    return Object.values(this.world.agents).reduce((sum, a) => sum + a.inputTokens + a.outputTokens, 0);
  }

  /** The name shown for an agent: the one the user typed, or a friendly one given when the agent first appeared. */
  nameOf(agentId: string): string {
    return this.names[agentId] ?? this.autoNames.get(agentId) ?? '';
  }

  /** Names an agent. An empty name goes back to the automatic one. The names are remembered in this browser. */
  setName(agentId: string, name: string): void {
    const clean = name.replace(/\s+/g, ' ').trim().slice(0, MAX_NAME);
    if (clean) this.names = { ...this.names, [agentId]: clean };
    else {
      const { [agentId]: _removed, ...rest } = this.names;
      this.names = rest;
    }
    saveNames(this.names);
    this.emit();
  }

  /** Gives a newly seen agent the next unused automatic name. */
  private greet(agentId: string): void {
    if (this.autoNames.has(agentId)) return;
    this.autoNames.set(agentId, AUTO_NAMES[this.autoNames.size % AUTO_NAMES.length] as string);
  }

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit(): void {
    this.version++;
    for (const fn of [...this.listeners]) fn();
  }
}
