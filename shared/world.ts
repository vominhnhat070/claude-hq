import { createAgent, transition, type AgentState } from './agentMachine';
import type { AgentEvent } from './events';

export interface Handoff {
  from: string;
  to: string;
  ts: number;
}

export interface WorldState {
  agents: Record<string, AgentState>;
  /** Active handoffs, drawn as glowing lines between two agents. */
  handoffs: Handoff[];
}

export interface WorldResult {
  world: WorldState;
  accepted: boolean;
  reason?: string;
}

export const createWorld = (): WorldState => ({ agents: {}, handoffs: [] });

export function systemHealth(world: WorldState): 'ok' | 'alert' {
  return Object.values(world.agents).some((a) => a.status === 'error') ? 'alert' : 'ok';
}

/** Pure reducer for the whole office: routes each event to the agent(s) it concerns. */
export function reduceWorld(world: WorldState, event: AgentEvent): WorldResult {
  const reject = (reason: string): WorldResult => ({ world, accepted: false, reason });

  if (event.type === 'handoff') return applyHandoff(world, event, reject);

  const existing = world.agents[event.agentId];
  if (event.type === 'agent_registered') {
    if (existing) return reject('already_exists');
    const agent = { ...createAgent(event.agentId, event.role), updatedAt: event.ts };
    return { world: { ...world, agents: { ...world.agents, [event.agentId]: agent } }, accepted: true };
  }
  if (!existing && event.type !== 'agent_started') return reject('unknown_agent');

  const base = existing ?? createAgent(event.agentId, (event as Extract<AgentEvent, { type: 'agent_started' }>).role);
  const r = transition(base, event);
  if (!r.accepted) return reject(r.reason ?? 'rejected');

  let next: WorldState = { ...world, agents: { ...world.agents, [event.agentId]: r.state } };
  if (event.type === 'agent_done' || event.type === 'agent_error') next = releaseSenders(next, event.agentId, event.ts);
  return { world: next, accepted: true };
}

function applyHandoff(
  world: WorldState,
  event: Extract<AgentEvent, { type: 'handoff' }>,
  reject: (reason: string) => WorldResult,
): WorldResult {
  const { fromAgentId: from, toAgentId: to, ts, note } = event;
  if (from === to) return reject('self_handoff');
  const sender = world.agents[from];
  const receiver = world.agents[to];
  if (!sender || !receiver) return reject('unknown_agent');

  const out = transition(sender, { type: 'handoff_out', ts, agentId: from, toAgentId: to });
  if (!out.accepted) return reject(out.reason ?? 'rejected');
  const inn = transition(receiver, { type: 'handoff_in', ts, agentId: to, fromAgentId: from, note });
  if (!inn.accepted) return reject(inn.reason ?? 'rejected');

  return {
    accepted: true,
    world: {
      agents: { ...world.agents, [from]: out.state, [to]: inn.state },
      handoffs: [...world.handoffs, { from, to, ts }],
    },
  };
}

/** When a receiver finishes or fails, its senders stop waiting and the link disappears. */
function releaseSenders(world: WorldState, receiverId: string, ts: number): WorldState {
  const links = world.handoffs.filter((h) => h.to === receiverId);
  if (links.length === 0) return world;

  const agents = { ...world.agents };
  for (const { from } of links) {
    const sender = agents[from];
    if (!sender) continue;
    const r = transition(sender, { type: 'handoff_resume', ts, agentId: from });
    if (r.accepted) agents[from] = r.state;
  }
  return { agents, handoffs: world.handoffs.filter((h) => h.to !== receiverId) };
}

/**
 * Rebuilds the office from an event log; `untilTs` stops at a moment in time (timeline replay).
 * In the live office the screen ends a wardrobe visit when the walk is over; a replay has no walk,
 * so the new outfit is applied at once.
 */
export function replay(events: AgentEvent[], untilTs = Infinity): WorldState {
  let world = createWorld();
  for (const e of events) {
    if (e.ts > untilTs) continue;
    world = reduceWorld(world, e).world;
    if (e.type === 'role_changed') {
      const a = world.agents[e.agentId];
      const r = a && transition(a, { type: 'outfit_applied', ts: e.ts, agentId: e.agentId });
      if (r?.accepted) world = { ...world, agents: { ...world.agents, [e.agentId]: r.state } };
    }
  }
  return world;
}
