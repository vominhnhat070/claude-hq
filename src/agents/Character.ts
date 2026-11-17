import { Container, Graphics, Rectangle, Text } from 'pixi.js';
import type { AgentState } from '../../shared/agentMachine';
import { ROLE_INFO, type Role } from '../../shared/roles';
import { TILE, zoneColor, type Facing, type Pt } from '../scene/layout';
import { decodeText } from '../ui/format';

/** Colour of the light ring under an agent, by what it is doing. Idle agents have none. */
const AURA: Partial<Record<AgentState['status'], number>> = {
  thinking: 0xa78bfa,
  tool_call: 0xfb923c,
  waiting: 0xfacc15,
  error: 0xef4444,
  done: 0x4ade80,
  changing_outfit: 0xf472b6,
};

const ORANGE = 0xd97757;
const ORANGE_DARK = 0xb85c3e;
const INK = 0x1a1a1a;
const FONT = 'Work Sans, Segoe UI, Segoe UI Emoji, sans-serif';
/** Tiles per second when walking at full pace. */
const WALK_SPEED = 2.5;
/** The mascot is drawn about 68 px tall; this scales it to fit a 32 px tile. */
const BODY_SCALE = 0.6;
/** Seconds to sit down or stand up. */
const SIT_TIME = 0.6;

interface Particle { x: number; y: number; vx: number; vy: number; life: number; max: number; size: number; color: number; kind: 'smoke' | 'confetti' | 'sweat' | 'dust' }

/** The outfit seen from the front (and the sides). A separate layer, so a wardrobe visit only swaps this container. */
function outfitFront(role: Role): Container {
  const c = new Container();
  const g = new Graphics();
  c.addChild(g);
  switch (role) {
    case 'coder':
      g.roundRect(-26, -62, 52, 16, 8).fill(0x2f3647);
      g.roundRect(-24, -34, 48, 24, 6).fill(0x3b4256);
      g.roundRect(-9, -22, 18, 9, 3).fill(0x2f3647);
      g.circle(-9, -34, 6.5).stroke({ width: 2, color: 0x67e8f9 });
      g.circle(9, -34, 6.5).stroke({ width: 2, color: 0x67e8f9 });
      g.moveTo(-2.5, -34).lineTo(2.5, -34).stroke({ width: 2, color: 0x67e8f9 });
      break;
    case 'researcher':
      g.roundRect(-24, -36, 48, 26, 5).fill(0xe5e7eb);
      g.moveTo(0, -36).lineTo(0, -10).stroke({ width: 2, color: 0x9ca3af });
      g.circle(30, -26, 8).stroke({ width: 3, color: 0xfacc15 });
      g.moveTo(24, -20).lineTo(17, -12).stroke({ width: 3, color: 0xfacc15 });
      break;
    case 'qa':
      g.ellipse(0, -53, 30, 6).fill(0x7c5a3a);
      g.roundRect(-16, -68, 32, 17, 5).fill(0x8b6a47);
      g.rect(-16, -56, 32, 4).fill(0x3d2b1a);
      g.roundRect(-40, -34, 18, 24, 3).fill(0xf8fafc);
      g.moveTo(-36, -22).lineTo(-32, -17).lineTo(-26, -29).stroke({ width: 2.5, color: 0x16a34a });
      break;
    case 'writer':
      g.roundRect(-24, -34, 48, 24, 6).fill(0xa16207);
      for (const y of [-28, -21, -14]) g.rect(-24, y, 48, 2).fill(0xfde68a);
      g.ellipse(-4, -56, 22, 8).fill(0x7f1d1d);
      g.circle(-4, -63, 3).fill(0x7f1d1d);
      g.moveTo(26, -8).lineTo(40, -34).stroke({ width: 2, color: 0xe5e7eb });
      g.poly([40, -34, 48, -42, 44, -30]).fill(0xfde68a);
      break;
    case 'designer':
      g.roundRect(-19, -34, 38, 28, 4).fill(0xf5f5f4);
      g.rect(-8, -26, 16, 8).fill(0xd6d3d1);
      g.ellipse(-34, -22, 13, 10).fill(0x92400e);
      for (const [x, y, col] of [[-39, -25, 0xef4444], [-33, -28, 0xfacc15], [-30, -20, 0x3b82f6], [-38, -17, 0x22c55e]] as const) g.circle(x, y, 2.5).fill(col);
      break;
    case 'data':
      g.roundRect(-24, -34, 48, 26, 5).fill(0x1e3a8a);
      g.rect(-2, -34, 4, 26).fill(0xf8fafc);
      for (const [i, h] of [[0, 10], [1, 18], [2, 13]] as const) g.rect(26 + i * 6, -14 - h, 4, h).fill(0x38bdf8);
      break;
    case 'security':
      g.arc(0, -50, 24, Math.PI, 0).fill(0xfacc15);
      g.rect(-26, -51, 52, 5).fill(0xeab308);
      g.roundRect(-24, -34, 48, 24, 5).fill(0x1f2937);
      g.poly([-42, -38, -24, -38, -24, -22, -33, -12, -42, -22]).fill(0x2563eb).stroke({ width: 1.5, color: 0xe0f2fe });
      g.rect(-34, -34, 2, 12).fill(0xe0f2fe);
      break;
    case 'prompter':
      g.arc(0, -50, 24, Math.PI, 0).fill(0x7c3aed);
      g.rect(-26, -51, 52, 6).fill(0x6d28d9);
      g.circle(0, -75, 4).fill(0xede9fe);
      g.roundRect(-24, -34, 48, 24, 5).fill(0x4c1d95);
      g.circle(0, -23, 5).fill(0xfde047).stroke({ width: 1, color: 0xb45309 });
      g.rect(26, -32, 14, 18).fill(0xf5f3ff).stroke({ width: 1.2, color: 0x6d28d9 });
      for (const y of [-27, -23, -19]) g.rect(29, y, 8, 1.2).fill(0xa78bfa);
      break;
    case 'orchestrator':
      g.roundRect(-24, -34, 48, 26, 5).fill(0x111827);
      g.poly([0, -34, 5, -28, 0, -14, -5, -28]).fill(0xfb923c);
      g.moveTo(26, -22).lineTo(46, -52).stroke({ width: 3, color: 0xf8fafc });
      g.circle(46, -52, 3).fill(0xfb923c);
      break;
  }
  return c;
}

/** The same outfit seen from behind: only the hat, the hood and the coat show; the face things are hidden. */
function outfitBack(role: Role): Container {
  const c = new Container();
  const g = new Graphics();
  c.addChild(g);
  switch (role) {
    case 'coder':
      g.roundRect(-26, -62, 52, 30, 10).fill(0x2f3647);
      g.roundRect(-18, -34, 36, 22, 6).fill(0x3b4256);
      break;
    case 'researcher':
      g.roundRect(-24, -40, 48, 30, 5).fill(0xe5e7eb);
      g.moveTo(0, -40).lineTo(0, -10).stroke({ width: 2, color: 0x9ca3af });
      break;
    case 'qa':
      g.ellipse(0, -53, 30, 6).fill(0x7c5a3a);
      g.roundRect(-16, -68, 32, 17, 5).fill(0x8b6a47);
      g.rect(-16, -56, 32, 4).fill(0x3d2b1a);
      g.roundRect(-22, -36, 44, 24, 5).fill(0x6b5b45);
      break;
    case 'writer':
      g.roundRect(-24, -38, 48, 28, 6).fill(0xa16207);
      for (const y of [-30, -22, -14]) g.rect(-24, y, 48, 2).fill(0xfde68a);
      g.ellipse(-4, -56, 22, 8).fill(0x7f1d1d);
      g.circle(-4, -63, 3).fill(0x7f1d1d);
      break;
    case 'designer':
      g.roundRect(-22, -38, 44, 28, 4).fill(0xf5f5f4);
      g.moveTo(-12, -38).lineTo(0, -20).lineTo(12, -38).stroke({ width: 2, color: 0x92400e });
      break;
    case 'data':
      g.roundRect(-24, -38, 48, 28, 5).fill(0x1e3a8a);
      g.rect(-2, -38, 4, 28).fill(0xf8fafc);
      break;
    case 'security':
      g.arc(0, -50, 24, Math.PI, 0).fill(0xfacc15);
      g.rect(-26, -51, 52, 5).fill(0xeab308);
      g.roundRect(-24, -38, 48, 28, 5).fill(0x1f2937);
      g.rect(-10, -34, 20, 6).fill(0xfacc15);
      break;
    case 'prompter':
      g.arc(0, -50, 24, Math.PI, 0).fill(0x7c3aed);
      g.rect(-26, -51, 52, 6).fill(0x6d28d9);
      g.circle(0, -75, 4).fill(0xede9fe);
      g.roundRect(-24, -38, 48, 28, 5).fill(0x4c1d95);
      break;
    case 'orchestrator':
      g.roundRect(-24, -38, 48, 28, 5).fill(0x111827);
      g.poly([-24, -12, -10, -4, 0, -12, 10, -4, 24, -12]).fill(0x111827);
      break;
  }
  return c;
}

/** A Claude mascot seen from above and a little from the front. It walks, sits at its desk and shows what it is doing. */
export class Character extends Container {
  /** Position in tiles (where the feet are). */
  gx: number;
  gy: number;
  moving = false;
  state: AgentState;
  /** Set by the layer while the character is inside the wardrobe flash. */
  flash = 0;
  /** True while this agent's detail panel is open: draws a purple ring under it. */
  selected = false;
  facing: Facing = 'down';
  /** The agent's name, shown under it. */
  name = '';
  /** What the agent holds in its hand (a coffee cup in the café). */
  holding: 'cup' | null = null;
  /** 0 = standing, 1 = fully seated. */
  sitK = 0;
  private sitting = false;
  private seatFrom: Pt = { x: 0, y: 0 };
  private seatTo: Pt = { x: 0, y: 0 };

  private shadow = new Graphics();
  private body = new Container();
  private legs = new Graphics();
  private mascot = new Graphics();
  private armL = new Graphics();
  private armR = new Graphics();
  private eyes = new Graphics();
  private front = new Container();
  private back = new Container();
  private fx = new Graphics();
  private bubble = new Container();
  private bubbleBg = new Graphics();
  private bubbleText = new Text({ text: '', style: { fontFamily: FONT, fontSize: 12, fill: 0x0f172a, fontWeight: '600' } });
  private nameTag = new Container();
  private nameText = new Text({ text: '', style: { fontFamily: 'Outfit, Work Sans, sans-serif', fontSize: 10, fontWeight: '600', letterSpacing: 0.6, fill: 0xf8fafc } });
  private nameBg = new Graphics();
  private lastName = '';
  private aura = new Graphics();
  private decodeStart = 0;
  private calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  private particles: Particle[] = [];
  private lastEyes = '';
  private lastBubble = '';
  /** What the agent is saying to a coworker right now; it replaces the status bubble until it runs out. */
  private speech: { text: string; until: number } | null = null;
  /** When the agent last finished a task: the "xong" bubble shows once, for a moment, and then goes away. */
  private doneAt = 0;
  private jump = 0;
  private smokeTimer = 0;
  private speed = 0;
  private stride = 0;
  private stepTimer = 0;
  private path: Pt[] = [];

  constructor(state: AgentState, gx: number, gy: number) {
    super();
    this.state = state;
    this.gx = gx;
    this.gy = gy;

    this.shadow.ellipse(0, 1, 14, 5).fill({ color: 0x000000, alpha: 0.3 });
    // Four little legs under the block of a body.
    this.mascot.roundRect(-22, -52, 44, 40, 9).fill(ORANGE);
    this.mascot.roundRect(-22, -22, 44, 10, 5).fill(ORANGE_DARK);
    this.mascot.rect(-22, -52, 44, 5).fill({ color: 0xffffff, alpha: 0.18 });
    this.armL.roundRect(-29, -34, 9, 14, 4).fill(ORANGE);
    this.armR.roundRect(20, -34, 9, 14, 4).fill(ORANGE);
    this.body.addChild(this.legs, this.armL, this.armR, this.mascot, this.front, this.back, this.eyes);
    this.body.scale.set(BODY_SCALE);

    this.bubble.addChild(this.bubbleBg, this.bubbleText);
    this.bubble.visible = false;
    this.nameText.anchor.set(0.5);
    this.nameTag.addChild(this.nameBg, this.nameText);
    this.nameTag.position.set(0, 12);
    this.addChild(this.aura, this.shadow, this.body, this.fx, this.nameTag, this.bubble);
    this.applyRole(state.role);
    this.drawLegs(0, 0);
    this.drawEyes('normal');
    this.syncPosition();
    // Clickable (the agent cards offer the same choice for keyboard users). A fixed box keeps it easy to hit.
    this.eventMode = 'static';
    this.cursor = 'pointer';
    this.hitArea = new Rectangle(-18, -46, 36, 58);
  }

  /** Walk along these waypoints (from the layer's pathfinding), replacing any walk in progress. Waypoints are in tiles. */
  followPath(points: Pt[]): void {
    this.path = points.map((p) => ({ x: p.x, y: p.y }));
    this.moving = this.path.length > 0;
  }

  /** True when the walk is over and the agent is on its feet. */
  get arrived(): boolean {
    return !this.moving && this.sitK === 0 && !this.sitting;
  }

  get seated(): boolean {
    return this.sitting && this.sitK >= 0.999;
  }

  /** Sit down: slide from `from` to `to` (the chair) while lowering the body, and face the given way. */
  sitDown(from: Pt, to: Pt, face: Facing): void {
    this.path = [];
    this.moving = false;
    this.seatFrom = { x: from.x, y: from.y };
    this.seatTo = { x: to.x, y: to.y };
    this.facing = face;
    this.sitting = true;
  }

  /** Skip: appear seated at the chair at once, with no walk. */
  snapSeat(from: Pt, to: Pt, face: Facing): void {
    this.path = [];
    this.moving = false;
    this.seatFrom = { x: from.x, y: from.y };
    this.seatTo = { x: to.x, y: to.y };
    this.facing = face;
    this.sitting = true;
    this.sitK = 1;
    this.gx = to.x;
    this.gy = to.y;
    this.speed = 0;
    this.syncPosition();
  }

  /** Skip: appear standing at this spot at once, with no walk. */
  snapTo(p: Pt, face: Facing): void {
    this.path = [];
    this.moving = false;
    this.sitting = false;
    this.sitK = 0;
    this.gx = p.x;
    this.gy = p.y;
    this.facing = face;
    this.speed = 0;
    this.syncPosition();
  }

  /** Stand up and step back to where the sit began. */
  standUp(): void {
    this.sitting = false;
  }

  get isSitting(): boolean {
    return this.sitting || this.sitK > 0;
  }

  /** True from the moment the agent starts sitting down until it starts standing up. */
  get wantsSeat(): boolean {
    return this.sitting;
  }

  setState(next: AgentState): void {
    const prev = this.state;
    this.state = next;
    if (prev.role !== next.role) this.applyRole(next.role);
    if (prev.status !== next.status) {
      if (next.status === 'done') {
        this.doneAt = performance.now();
        this.jump = 1.2;
        this.burst();
      }
      if (next.status === 'error') this.smokeTimer = 0;
    }
  }

  update(dtMs: number, t: number, reduced: boolean): void {
    const dt = dtMs / 1000;
    this.stepAlong(dt);
    this.syncPosition();

    const s = this.state.status;
    const walking = this.speed > 0.15;
    const phase = t * 3 + this.state.id.length;
    // Walking: legs swing, the body bobs and sways a little. Sitting: lowered, arms forward on the keyboard.
    let bob = Math.sin(phase) * 0.8;
    let sway = 0;
    let armL = Math.sin(phase) * 1.2;
    let armR = -armL;
    let swing = 0;
    if (walking) {
      this.stride += dt * this.speed * 4.2;
      swing = Math.sin(this.stride);
      bob = -Math.abs(Math.sin(this.stride)) * 4;
      sway = Math.sin(this.stride) * 0.07;
      armL = swing * 5;
      armR = -swing * 5;
    }
    const sit = this.sitK;
    if (sit > 0) {
      armL = armR = -14 * sit;
      if (s === 'tool_call') {
        armL += Math.sin(t * 26) * 3 * sit;
        armR += Math.cos(t * 26) * 3 * sit;
      } else if (s === 'thinking') {
        armR += Math.sin(t * 2.5) * 2 * sit;
      }
    } else if (this.holding === 'cup') {
      armR = -10 + Math.sin(t * 1.4) * 2.5;
    }
    let shake = 0;
    if (s === 'error') shake = Math.sin(t * 40) * 1.2;
    if (this.jump > 0) {
      this.jump -= dt;
      bob = -Math.abs(Math.sin(t * 9)) * 16;
      armL = armR = -8;
    }
    if (reduced) {
      bob = 0;
      shake = 0;
      sway = 0;
    }
    this.body.position.set(shake, bob + sit * 6);
    this.body.rotation = sway;
    this.armL.y = armL;
    this.armR.y = armR;
    this.drawLegs(swing, sit);
    this.shadow.scale.set(1 - Math.min(0.3, Math.abs(bob) / 30));

    this.syncFacing();
    this.syncEyes(s);
    this.syncBubble(t);
    this.syncName();
    this.drawAura(t, s, reduced);
    this.runParticles(dt, reduced, walking);
    this.mascot.alpha = this.flash > 0 ? 0.55 + Math.sin(t * 30) * 0.4 : 1;
  }

  /** Moves along the path with a gentle start and stop, or slides into / out of a chair. */
  private stepAlong(dt: number): void {
    if (this.sitting || this.sitK > 0) {
      const target = this.sitting ? 1 : 0;
      this.sitK += Math.sign(target - this.sitK) * Math.min(Math.abs(target - this.sitK), dt / SIT_TIME);
      const e = this.sitK * this.sitK * (3 - 2 * this.sitK);
      this.gx = this.seatFrom.x + (this.seatTo.x - this.seatFrom.x) * e;
      this.gy = this.seatFrom.y + (this.seatTo.y - this.seatFrom.y) * e;
      this.speed = 0;
      return;
    }
    const next = this.path[0];
    if (!next) {
      this.speed += (0 - this.speed) * Math.min(1, dt * 10);
      this.moving = false;
      return;
    }
    const dx = next.x - this.gx;
    const dy = next.y - this.gy;
    const dist = Math.hypot(dx, dy);
    const last = this.path.length === 1;
    // Slow down when about to stop, speed up when starting.
    const target = WALK_SPEED * (last ? Math.min(1, 0.35 + dist / 0.9) : 1);
    this.speed += (target - this.speed) * Math.min(1, dt * 7);
    const step = Math.min(dist, this.speed * dt);
    if (dist > 1e-6) {
      this.gx += (dx / dist) * step;
      this.gy += (dy / dist) * step;
      if (Math.abs(dx) > Math.abs(dy) * 1.2) this.facing = dx > 0 ? 'right' : 'left';
      else if (Math.abs(dy) > Math.abs(dx) * 1.2) this.facing = dy > 0 ? 'down' : 'up';
    }
    if (dist - step <= 0.03) this.path.shift();
    this.moving = this.path.length > 0;
    if (!this.moving) this.speed = 0;
  }

  private syncPosition(): void {
    this.position.set(this.gx * TILE, this.gy * TILE);
    this.zIndex = this.gy * TILE + 1;
  }

  private applyRole(role: Role): void {
    this.front.removeChildren().forEach((c) => c.destroy());
    this.back.removeChildren().forEach((c) => c.destroy());
    this.front.addChild(outfitFront(role));
    this.back.addChild(outfitBack(role));
    this.lastName = '';
  }

  /** Four little legs; they alternate when walking and tuck away when sitting. */
  private drawLegs(swing: number, sit: number): void {
    const g = this.legs;
    g.clear();
    const lift = (i: number) => (i % 2 === 0 ? swing : -swing) * 3;
    const side = this.facing === 'left' || this.facing === 'right';
    for (const [i, x] of [-17, -8, 5, 14].entries()) {
      const dx = side ? (i % 2 === 0 ? swing : -swing) * 3 : 0;
      g.rect(x + dx, -12 + lift(i) * (side ? 0.3 : 1) * (1 - sit), 5, 12 - sit * 8).fill(ORANGE_DARK);
    }
  }

  private syncFacing(): void {
    const side = this.facing === 'left' || this.facing === 'right';
    const up = this.facing === 'up';
    this.front.visible = !up;
    this.back.visible = up;
    this.body.scale.x = (side ? 0.88 : 1) * BODY_SCALE;
  }

  private drawEyes(kind: 'normal' | 'blink' | 'error' | 'happy'): void {
    this.lastEyes = `${kind}-${this.facing}`;
    const e = this.eyes;
    e.clear();
    if (this.facing === 'up') return; // seen from behind: no face
    const xs = this.facing === 'left' ? [-17, -5] : this.facing === 'right' ? [5, 17] : [-9.5, 9.5];
    if (kind === 'normal') {
      for (const x of xs) e.rect(x - 2.5, -42, 5, 10).fill(INK);
    } else if (kind === 'blink') {
      for (const x of xs) e.rect(x - 2.5, -37, 5, 2).fill(INK);
    } else if (kind === 'error') {
      for (const x of xs) {
        e.moveTo(x - 4, -42).lineTo(x + 4, -33).stroke({ width: 2.5, color: INK });
        e.moveTo(x + 4, -42).lineTo(x - 4, -33).stroke({ width: 2.5, color: INK });
      }
    } else {
      for (const x of xs) e.arc(x, -34, 5, Math.PI, 0).stroke({ width: 2.5, color: INK });
    }
  }

  private syncEyes(status: string): void {
    const blink = status === 'idle' && Math.floor(performance.now() / 120) % 28 === 0;
    const kind = status === 'error' ? 'error' : status === 'done' ? 'happy' : blink ? 'blink' : 'normal';
    if (`${kind}-${this.facing}` !== this.lastEyes) this.drawEyes(kind);
  }

  /** Say something to a coworker: a speech bubble over the head for a few seconds. */
  say(text: string, ms: number): void {
    this.speech = { text, until: performance.now() + ms };
  }

  get speaking(): boolean {
    return this.speech !== null && performance.now() < this.speech.until;
  }

  /** Turn to look at someone (only when standing still; a seated agent keeps facing its screen). */
  faceToward(x: number, y: number): void {
    if (this.moving || this.isSitting) return;
    const dx = x - this.gx;
    const dy = y - this.gy;
    this.facing = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : dy > 0 ? 'down' : 'up';
  }

  private bubbleLabel(t: number): string {
    if (this.speech) {
      if (performance.now() < this.speech.until) return `💬 ${this.speech.text}`;
      this.speech = null;
    }
    const s = this.state;
    switch (s.status) {
      case 'thinking':
        return s.currentSkill ? `✨ ${s.currentSkill.replace(/^ecc:/, '')}` : '.'.repeat(1 + (Math.floor(t * 2.5) % 3));
      case 'tool_call':
        return `⌨ ${s.currentTool ?? 'tool'}`;
      case 'waiting':
        return s.waitReason === 'permission' ? '✋ cần duyệt' : s.waitReason === 'handoff' ? '📤 chờ bàn giao' : '☕';
      case 'error':
        return '💥 lỗi';
      case 'done':
        return performance.now() - this.doneAt < 3000 ? '🎉 xong!' : '';
      case 'changing_outfit':
        return '👕';
      default:
        return this.holding === 'cup' ? '☕' : '';
    }
  }

  private syncBubble(t: number): void {
    const label = this.bubbleLabel(t);
    this.bubble.visible = label !== '';
    if (!label) return;
    if (label === this.lastBubble) {
      this.decodeFrame(label);
      return;
    }
    this.lastBubble = label;
    this.bubbleText.text = label;
    const w = Math.max(30, this.bubbleText.width + 14);
    this.bubbleBg.clear();
    this.bubbleBg.roundRect(-w / 2, -22, w, 22, 7).fill({ color: 0xffffff, alpha: 0.97 }).stroke({ width: 1.5, color: label.startsWith('💬') ? 0x0ea5e9 : 0x7c3aed, alpha: 0.9 });
    this.bubbleBg.poly([-4, 0, 4, 0, 0, 6]).fill({ color: 0xffffff, alpha: 0.97 });
    this.bubbleText.anchor.set(0.5);
    this.bubbleText.position.set(0, -11);
    this.bubble.position.set(0, -50);
    this.decodeStart = label.length > 3 && !this.calm && !label.startsWith('💬') ? performance.now() : 0;
  }

  /** New bubble text appears as scrambled characters that settle in about a third of a second. */
  private decodeFrame(label: string): void {
    if (!this.decodeStart) return;
    const p = (performance.now() - this.decodeStart) / 380;
    this.bubbleText.text = decodeText(label, p, this.state.id.length);
    if (p >= 1) this.decodeStart = 0;
  }

  /** The name plate under the agent, in the colour of the agent's room. */
  private syncName(): void {
    const label = this.name || ROLE_INFO[this.state.role].label;
    const key = `${label}|${this.state.role}`;
    if (key === this.lastName) return;
    this.lastName = key;
    this.nameText.text = label.toUpperCase();
    const color = zoneColor(ROLE_INFO[this.state.role].zone);
    const w = this.nameText.width + 12;
    this.nameBg.clear();
    this.nameBg.roundRect(-w / 2, -7, w, 14, 7).fill({ color: 0x0b0d12, alpha: 0.82 }).stroke({ width: 1.2, color, alpha: 0.95 });
  }

  /** A ring under the agent, coloured by its state, and a purple ring when selected. */
  private drawAura(t: number, status: string, reduced: boolean): void {
    const g = this.aura;
    g.clear();
    if (this.selected) {
      g.ellipse(0, 1, 22, 9).fill({ color: 0x7c3aed, alpha: 0.18 });
      g.ellipse(0, 1, 22, 9).stroke({ width: 2.5, color: 0xa78bfa, alpha: 0.95 });
    }
    const color = AURA[status as AgentState['status']];
    if (color === undefined) return;
    const pulse = reduced ? 1 : 0.7 + Math.sin(t * (status === 'error' ? 14 : 4) + this.gx) * 0.3;
    for (const [rx, ry, a] of [[26, 10, 0.12], [20, 8, 0.3], [15, 6, 0.6]] as const) {
      g.ellipse(0, 1, rx, ry).stroke({ width: 2, color, alpha: a * pulse });
    }
    g.ellipse(0, 1, 15, 6).fill({ color, alpha: 0.12 * pulse });
  }

  private burst(): void {
    const colors = [0xfb923c, 0x22d3ee, 0xc084fc, 0x4ade80, 0xfacc15, 0xf472b6];
    for (let i = 0; i < 32; i++) {
      this.particles.push({
        x: (Math.random() - 0.5) * 14, y: -34, vx: (Math.random() - 0.5) * 150, vy: -80 - Math.random() * 120,
        life: 0, max: 1.1 + Math.random() * 0.7, size: 2 + Math.random() * 2.5, color: colors[i % colors.length] ?? 0xfb923c, kind: 'confetti',
      });
    }
  }

  private runParticles(dt: number, reduced: boolean, walking: boolean): void {
    if (this.state.status === 'error' && !reduced) {
      this.smokeTimer -= dt;
      if (this.smokeTimer <= 0) {
        this.smokeTimer = 0.18;
        this.particles.push({ x: (Math.random() - 0.5) * 10, y: -32, vx: (Math.random() - 0.5) * 8, vy: -24 - Math.random() * 12, life: 0, max: 1.3, size: 3 + Math.random() * 3, color: 0x6b7280, kind: 'smoke' });
        if (Math.random() < 0.3) this.particles.push({ x: 10, y: -30, vx: 6, vy: 26, life: 0, max: 0.7, size: 2, color: 0x67e8f9, kind: 'sweat' });
      }
    }
    // A little puff of dust at each footstep.
    if (walking && !reduced) {
      this.stepTimer -= dt;
      if (this.stepTimer <= 0) {
        this.stepTimer = 0.22;
        this.particles.push({ x: (Math.random() - 0.5) * 12, y: 2, vx: (Math.random() - 0.5) * 8, vy: -4, life: 0, max: 0.45, size: 2.2, color: 0xd6cdb8, kind: 'dust' });
      }
    }
    this.fx.clear();
    this.particles = this.particles.filter((p) => (p.life += dt) < p.max);
    for (const p of this.particles) {
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      if (p.kind === 'confetti') p.vy += 300 * dt;
      const k = 1 - p.life / p.max;
      if (p.kind === 'smoke') this.fx.circle(p.x, p.y, p.size * (1.6 - k)).fill({ color: p.color, alpha: 0.55 * k });
      else if (p.kind === 'sweat') this.fx.ellipse(p.x, p.y, p.size * 0.7, p.size).fill({ color: p.color, alpha: k });
      else if (p.kind === 'dust') this.fx.circle(p.x, p.y, p.size * (1.7 - k)).fill({ color: p.color, alpha: 0.5 * k });
      else this.fx.rect(p.x, p.y, p.size, p.size * 0.6).fill({ color: p.color, alpha: Math.min(1, k * 1.6) });
    }
  }
}
