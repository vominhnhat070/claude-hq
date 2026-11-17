import { Container, Graphics } from 'pixi.js';
import type { Zone } from '../../shared/roles';
import { ROLE_INFO } from '../../shared/roles';
import type { OfficeStore } from '../data/officeStore';
import { buildGrid, findPath } from '../engine/path';
import { BREAK_SPOTS, MAP_H, MAP_W, OBSTACLES, OVERFLOW, ROOMS, WARDROBE_SPOT, ENTRANCE_DOOR, type BreakSpot, type Pt } from '../scene/layout';
import type { Office } from '../scene/Office';
import { Character } from './Character';
import { SPEECH_MS, casualTalk, congratsTalk, errorTalk, handoffTalk, helpTalk } from './chatter';

const WARDROBE_VISIT_MS = 1400;
/** An agent with nothing to do sits at its desk this long, then goes to the café. */
const IDLE_DELAY_MS = 5000;
/** After finishing a task an agent celebrates at its desk for a moment first. */
const DONE_LINGER_MS = 4000;
/** How long an agent stays at one café spot before picking another. */
const DWELL_MIN_MS = 9000;
const DWELL_EXTRA_MS = 7000;

type Sit = 'desk' | 'cafe' | null;

/** What one agent is up to right now, apart from what its state says. */
interface Brain {
  status: string;
  /** When the status last changed (milliseconds). */
  since: number;
  sit: Sit;
  spot: number | null;
  until: number;
}

const near = (ch: Character, p: Pt, eps = 0.15): boolean => Math.hypot(ch.gx - p.x, ch.gy - p.y) < eps;

/** Keeps one Character per agent and decides where it is: at its desk, in the café or at the entrance. */
export class AgentLayer {
  private chars = new Map<string, Character>();
  private brains = new Map<string, Brain>();
  private links = new Graphics();
  private arrivedAt = new Map<string, number>();
  /** Where each agent was last sent, so a new walk is planned only when the goal changes. */
  private goals = new Map<string, Pt>();
  /** Which cells have furniture or walls on them; agents walk around those. */
  private readonly blocked = buildGrid({ w: MAP_W, h: MAP_H }, OBSTACLES);
  private chairPull = new Map<Zone, number>();
  /** True while everybody is being called back to their desks before a new task starts. */
  private gathering = false;
  /** Which desk (room and place in the queue) each agent belongs to right now. */
  private slots = new Map<string, { zone: Zone; idx: number }>();
  /** Lines waiting for their moment: who says what, and when (milliseconds, same clock as performance.now). */
  private lines: Array<{ at: number; id: string; text: string; to?: string }> = [];
  /** How many events of the log have been looked at for something to say. */
  private seen = 0;
  private nextCasual = 0;
  private lastCongrats = 0;
  /** How far the entrance door is open (0 to 1). */
  private doorK = 0;

  constructor(
    private readonly parent: Container,
    private readonly store: OfficeStore,
    private readonly office: Office,
  ) {
    this.links.zIndex = 99998;
    parent.addChild(this.links);
  }

  update(dtMs: number, t: number, reduced: boolean): void {
    const { agents, handoffs } = this.store.world;
    const now = performance.now();

    for (const [id, c] of this.chars) {
      if (!agents[id]) {
        c.destroy({ children: true });
        this.chars.delete(id);
        this.arrivedAt.delete(id);
        this.goals.delete(id);
        this.brains.delete(id);
        this.slots.delete(id);
      }
    }

    const perZone = new Map<string, number>();
    const pendingOutfits: string[] = [];
    const takenSpots = new Set<number>();
    for (const b of this.brains.values()) if (b.spot !== null) takenSpots.add(b.spot);
    const deskSitters = new Map<Zone, Character>();

    for (const a of Object.values(agents).sort((x, y) => x.id.localeCompare(y.id))) {
      let ch = this.chars.get(a.id);
      if (!ch) {
        // A newly created agent comes in through the entrance door. After that it lives at its desk or in the café and walks from wherever it is.
        ch = new Character(a, ENTRANCE_DOOR.x, ENTRANCE_DOOR.y);
        this.chars.set(a.id, ch);
        this.parent.addChild(ch);
        const id = a.id;
        ch.on('pointertap', () => this.store.select(id));
      }
      let brain = this.brains.get(a.id);
      if (!brain) {
        brain = { status: a.status, since: now, sit: null, spot: null, until: 0 };
        this.brains.set(a.id, brain);
      }
      if (brain.status !== a.status) {
        brain.status = a.status;
        brain.since = now;
      }

      ch.setState(a);
      ch.name = this.store.nameOf(a.id);
      ch.selected = this.store.selectedId === a.id;

      const zone = ROLE_INFO[a.role].zone;
      const idx = perZone.get(zone) ?? 0;
      perZone.set(zone, idx + 1);
      this.slots.set(a.id, { zone, idx });
      // While everybody is called back, or a task is running, everybody counts as busy: nobody wanders off to the café.
      // The idle timers only start when the whole task is over.
      const taskActive = this.gathering || (this.store.status?.running ?? false);
      if (taskActive) brain.since = now;

      if (a.status === 'changing_outfit') {
        this.goWardrobe(a.id, ch, brain);
        if (ch.arrived && near(ch, WARDROBE_SPOT, 0.4)) {
          const since = this.arrivedAt.get(a.id) ?? now;
          this.arrivedAt.set(a.id, since);
          ch.flash = 1;
          if (now - since > WARDROBE_VISIT_MS) pendingOutfits.push(a.id);
        }
      } else {
        ch.flash = 0;
        this.arrivedAt.delete(a.id);
        const idleFor = now - brain.since;
        const resting = !taskActive && ((a.status === 'idle' && idleFor > IDLE_DELAY_MS) || (a.status === 'done' && idleFor > DONE_LINGER_MS + IDLE_DELAY_MS));
        if (resting) this.goCafe(a.id, ch, brain, now, takenSpots);
        else this.goDesk(a.id, ch, brain, zone, idx);
      }
      if (brain.sit === 'desk' && idx === 0) deskSitters.set(zone, ch);
    }

    // Chairs slide out as an agent gets up or sits down, and are pushed in again when it is away.
    for (const zone of Object.keys(ROOMS) as Zone[]) {
      if (zone === 'wardrobe') continue;
      const sitter = deskSitters.get(zone);
      const target = sitter ? 1 - sitter.sitK : 0;
      const cur = this.chairPull.get(zone) ?? 0;
      const next = cur + (target - cur) * Math.min(1, dtMs / 90);
      this.chairPull.set(zone, next);
      this.office.setChairPull(zone, next);
    }

    this.chat(now);

    // The entrance door opens when an agent comes close and shuts again when nobody is near.
    let visitor = false;
    for (const ch of this.chars.values()) if (Math.hypot(ch.gx - ENTRANCE_DOOR.x, ch.gy - ENTRANCE_DOOR.y) < 2.4) visitor = true;
    this.doorK += ((visitor ? 1 : 0) - this.doorK) * Math.min(1, dtMs / 130);
    this.office.setEntranceOpen(this.doorK);

    for (const ch of this.chars.values()) ch.update(dtMs, t, reduced);
    for (const id of pendingOutfits) {
      this.arrivedAt.delete(id);
      this.store.applyOutfit(id, Date.now());
    }
    this.drawLinks(handoffs, t);
  }

  private displayName(id: string): string {
    const a = this.store.world.agents[id];
    return this.store.nameOf(id) || (a ? ROLE_INFO[a.role].label : '');
  }

  private say(at: number, id: string, text: string, to?: string): void {
    if (this.chars.has(id)) this.lines.push({ at, id, text, ...(to ? { to } : {}) });
  }

  /** A coworker other than `id`, picked at random. */
  private otherThan(id: string, ok: (id: string) => boolean = () => true): string | null {
    const ids = [...this.chars.keys()].filter((x) => x !== id && ok(x));
    return ids.length ? (ids[Math.floor(Math.random() * ids.length)] as string) : null;
  }

  /** Looks at what just happened (a handoff, a finish, a failure) and who is resting, and lets coworkers talk about it. */
  private chat(now: number): void {
    const events = this.store.events;
    if (events.length < this.seen) {
      // The office was reset: forget everything that was about to be said.
      this.seen = 0;
      this.lines = [];
    }
    for (; this.seen < events.length; this.seen++) {
      const e = events[this.seen] as (typeof events)[number];
      if (Date.now() - e.ts > 5000) continue; // old news (the page was just opened)
      if (e.type === 'handoff') {
        const [ask, answer] = handoffTalk(this.displayName(e.toAgentId));
        this.say(now, e.fromAgentId, ask, e.toAgentId);
        this.say(now + 1700, e.toAgentId, answer, e.fromAgentId);
      } else if (e.type === 'agent_done') {
        const friend = this.otherThan(e.agentId);
        if (friend && now - this.lastCongrats > 4000 && Math.random() < 0.6) {
          this.lastCongrats = now;
          this.say(now + 2000, friend, congratsTalk(this.displayName(e.agentId)), e.agentId);
        }
      } else if (e.type === 'agent_error') {
        this.say(now + 200, e.agentId, errorTalk());
        const friend = this.otherThan(e.agentId);
        if (friend) this.say(now + 1900, friend, helpTalk(this.displayName(e.agentId)), e.agentId);
      }
    }

    // Over coffee: two agents resting in the café chat now and then.
    const busy = this.gathering || (this.store.status?.running ?? false);
    if (!busy && now > this.nextCasual) {
      const resting = [...this.chars.keys()].filter((id) => {
        const b = this.brains.get(id);
        const ch = this.chars.get(id);
        if (!b || !ch || b.spot === null) return false;
        return b.sit === 'cafe' || (ch.arrived && near(ch, BREAK_SPOTS[b.spot] as BreakSpot, 0.4));
      });
      if (resting.length >= 2) {
        const a = resting[Math.floor(Math.random() * resting.length)] as string;
        const b = this.otherThan(a, (x) => resting.includes(x)) as string;
        const [first, second] = casualTalk();
        this.say(now, a, first, b);
        this.say(now + 1900, b, second, a);
        this.nextCasual = now + 9000 + Math.random() * 7000;
      } else this.nextCasual = now + 3000;
    }

    // Say what is due.
    this.lines = this.lines.filter((l) => {
      if (l.at > now) return true;
      const ch = this.chars.get(l.id);
      const other = l.to ? this.chars.get(l.to) : undefined;
      if (ch) {
        ch.say(l.text, SPEECH_MS);
        if (other) ch.faceToward(other.gx, other.gy);
      }
      return false;
    });
  }

  /** Where an agent waits for its desk: the desk itself for the first one, a spot nearby for the rest. */
  private standFor(zone: Zone, idx: number): Pt {
    const room = ROOMS[zone];
    if (idx === 0) return room.approach;
    const o = OVERFLOW[(idx - 1) % OVERFLOW.length];
    return { x: room.approach.x + (o?.x ?? 0), y: room.approach.y + (o?.y ?? 0) };
  }

  /** Call everybody back to their desks (used right before a new task starts). */
  startGather(): void {
    this.gathering = true;
  }

  endGather(): void {
    this.gathering = false;
  }

  /** True when every agent (except those in the wardrobe) is at its desk, seated or waiting in line. */
  isGathered(): boolean {
    for (const [id, ch] of this.chars) {
      const slot = this.slots.get(id);
      const brain = this.brains.get(id);
      if (!slot || !brain || ch.state.status === 'changing_outfit') continue;
      if (slot.idx === 0) {
        if (!(brain.sit === 'desk' && ch.seated)) return false;
      } else if (!(ch.arrived && near(ch, this.standFor(slot.zone, slot.idx), 0.4))) return false;
    }
    return true;
  }

  /** Skip: put every agent at its desk right now, with no walking. */
  snapToDesks(): void {
    for (const [id, ch] of this.chars) {
      const slot = this.slots.get(id);
      const brain = this.brains.get(id);
      if (!slot || !brain || ch.state.status === 'changing_outfit') continue;
      const stand = this.standFor(slot.zone, slot.idx);
      brain.spot = null;
      ch.holding = null;
      this.goals.set(id, { x: stand.x, y: stand.y });
      if (slot.idx === 0) {
        ch.snapSeat(stand, ROOMS[slot.zone].seat, 'up');
        brain.sit = 'desk';
      } else {
        ch.snapTo(stand, 'up');
        brain.sit = null;
      }
    }
  }

  /** Working (or about to): walk to the desk, pull the chair out and sit down facing the screen. */
  private goDesk(id: string, ch: Character, brain: Brain, zone: Zone, idx: number): void {
    const room = ROOMS[zone];
    if (brain.sit === 'cafe' || (brain.sit === 'desk' && idx > 0)) {
      this.leaveSeat(ch, brain);
      return;
    }
    this.releaseSpot(ch, brain);
    if (brain.sit === 'desk') {
      if (!ch.wantsSeat) ch.sitDown(room.approach, room.seat, 'up');
      return;
    }
    if (ch.isSitting) return; // still standing up from somewhere else
    const stand = this.standFor(zone, idx);
    this.walkTo(id, ch, stand);
    if (ch.arrived && near(ch, stand, 0.4)) {
      if (idx === 0) {
        brain.sit = 'desk';
        ch.sitDown(near(ch, room.approach, 0.4) ? { x: ch.gx, y: ch.gy } : room.approach, room.seat, 'up');
      } else ch.facing = 'up';
    }
  }

  /** Nothing to do: go to the café, pick a spot (coffee machine, a table, a sofa) and relax there. */
  private goCafe(id: string, ch: Character, brain: Brain, now: number, taken: Set<number>): void {
    if (brain.sit === 'desk') {
      this.leaveSeat(ch, brain);
      return;
    }
    if (ch.isSitting && brain.sit === null) return; // still standing up
    if (brain.spot === null || now > brain.until) {
      const old = brain.spot;
      if (old !== null) taken.delete(old);
      if (brain.sit === 'cafe') {
        this.leaveSeat(ch, brain);
        brain.spot = null;
        return;
      }
      const free = BREAK_SPOTS.map((_, i) => i).filter((i) => !taken.has(i) && i !== old);
      const pick = free[Math.floor(Math.random() * free.length)] ?? old ?? 0;
      brain.spot = pick;
      brain.until = now + DWELL_MIN_MS + Math.random() * DWELL_EXTRA_MS;
      taken.add(pick);
      ch.holding = null;
    }
    const spot = BREAK_SPOTS[brain.spot] as BreakSpot;
    if (brain.sit === 'cafe') return;
    this.walkTo(id, ch, spot);
    if (ch.arrived && near(ch, spot, 0.3)) {
      if (spot.sit) {
        brain.sit = 'cafe';
        ch.sitDown({ x: ch.gx, y: ch.gy }, spot, spot.face);
      } else {
        ch.facing = spot.face;
        ch.holding = 'cup';
      }
    }
  }

  private goWardrobe(id: string, ch: Character, brain: Brain): void {
    if (brain.sit) {
      this.leaveSeat(ch, brain);
      return;
    }
    this.releaseSpot(ch, brain);
    if (ch.isSitting) return;
    this.walkTo(id, ch, WARDROBE_SPOT);
  }

  private leaveSeat(ch: Character, brain: Brain): void {
    ch.standUp();
    ch.holding = null;
    // The seat is considered left once the character is on its feet again.
    if (ch.sitK <= 0) brain.sit = null;
  }

  private releaseSpot(ch: Character, brain: Brain): void {
    if (brain.spot !== null) brain.spot = null;
    ch.holding = null;
  }

  /** Plans a walk around the furniture, but only when the goal is new. */
  private walkTo(id: string, ch: Character, goal: Pt): void {
    const last = this.goals.get(id);
    if (last && last.x === goal.x && last.y === goal.y) return;
    this.goals.set(id, { x: goal.x, y: goal.y });
    ch.followPath(findPath(this.blocked, { x: ch.gx, y: ch.gy }, goal));
  }

  private drawLinks(handoffs: { from: string; to: string }[], t: number): void {
    const g = this.links;
    g.clear();
    for (const h of handoffs) {
      const a = this.chars.get(h.from);
      const b = this.chars.get(h.to);
      if (!a || !b) continue;
      const [x1, y1, x2, y2] = [a.x, a.y - 26, b.x, b.y - 26];
      for (const [width, alpha] of [[8, 0.08], [4, 0.2], [2, 0.95]] as const) g.moveTo(x1, y1).lineTo(x2, y2).stroke({ width, color: 0xec4899, alpha });
      // A stream of glowing data packets runs from sender to receiver.
      for (let i = 0; i < 7; i++) {
        const k = (((t * 0.8 - i * 0.09) % 1) + 1) % 1;
        const x = x1 + (x2 - x1) * k;
        const y = y1 + (y2 - y1) * k;
        const a2 = 1 - i / 8;
        g.circle(x, y, 7 - i * 0.6).fill({ color: 0xec4899, alpha: 0.2 * a2 });
        g.rect(x - 2.5, y - 2.5, 5, 5).fill({ color: 0x7c3aed, alpha: a2 });
      }
    }
  }
}
