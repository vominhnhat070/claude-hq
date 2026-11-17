import { Container, Graphics, Text } from 'pixi.js';
import type { Zone } from '../../shared/roles';
import { darken } from './color';
import {
  CAFE, CAFE_CHAIRS, DOORS, ENTRANCE, FURNITURE, LAMPS, MAP_H, MAP_W, PLANTS, ROOMS, SCENE_H, STREET_H, TILE, WALLS,
  type Room,
} from './layout';
import { buildFurniture, buildPlant, drawWallArt, SCREENS, type ScreenSpec } from './props';
import { bricks, chair, mulberry32, T } from './shapes';

const FONT = 'Outfit, Work Sans, Segoe UI, sans-serif';
const MAP_PX_W = MAP_W * T;
const MAP_PX_H = MAP_H * T;
const SCENE_PX_H = SCENE_H * T;

// The street in front of the glass wall, top to bottom: pavement with the planters (2 tiles), the curb, the road (3 tiles).
const SIDEWALK_H = 2 * T;
const ROAD_Y = MAP_PX_H + SIDEWALK_H;
const ROAD_H = (STREET_H - 2) * T;
/** Lane centres: the north lane runs west, the south lane east (traffic keeps right). */
const LANE_Y = [ROAD_Y + ROAD_H * 0.25, ROAD_Y + ROAD_H * 0.75] as const;
const STREET_LAMPS_X = [5, 18.5, 32, 46].map((x) => x * T);
/** One speed per lane, so cars in a lane never catch up with each other. */
const LANE_SPEED = [-62, 48] as const;
/** The loop a car drives before it comes back in at the other end: the street plus room to disappear. */
const TRAFFIC_LOOP = MAP_PX_W + 240;
const CARS: Array<{ lane: 0 | 1; at: number; len: number; color: number }> = [
  { lane: 0, at: 120, len: 46, color: 0xef4444 },
  { lane: 0, at: 560, len: 58, color: 0xf8fafc },
  { lane: 0, at: 1010, len: 46, color: 0x3b82f6 },
  { lane: 0, at: 1480, len: 46, color: 0xfacc15 },
  { lane: 1, at: 300, len: 46, color: 0x22c55e },
  { lane: 1, at: 760, len: 46, color: 0x1e293b },
  { lane: 1, at: 1190, len: 58, color: 0xf97316 },
  { lane: 1, at: 1640, len: 46, color: 0xa78bfa },
];

/** How far a pulled-out chair sits from the desk, in pixels. */
const CHAIR_PULL = 12;

/** The office seen from above: stone floors, brick walls, one room per job and a café on the left. */
export class Office extends Container {
  /** Characters and furniture share this layer so they sort by depth (their y position) together. */
  readonly actors = new Container();
  private street = new Graphics();
  private traffic = new Graphics();
  private streetGlow = new Graphics();
  private floor = new Graphics();
  private walls = new Graphics();
  private glow = new Graphics();
  private zoneG = new Graphics();
  private fxG = new Graphics();
  private steam = new Graphics();
  private robot = new Graphics();
  private health = new Graphics();
  private nightTint = new Graphics();
  private screens = new Map<Zone, { g: Graphics; specs: ScreenSpec[] }>();
  private chairs = new Map<Zone, Graphics>();
  /** The automatic glass door of the entrance; 0 = shut, 1 = fully open. */
  private entrance = new Graphics();
  private entranceK = -1;
  private neon: Text | null = null;
  private health_: 'ok' | 'alert' = 'ok';
  reducedMotion = false;
  /** Low-quality mode (slow computers): the small decorative animations are skipped. */
  private low = false;
  private night = 0;
  private zoneI = new Map<Zone, number>();
  private active = new Set<Zone>();
  private sweepT0 = -100;
  private sweepRequested = false;

  constructor() {
    super();
    this.glow.blendMode = 'add';
    this.fxG.blendMode = 'add';
    this.streetGlow.blendMode = 'add';
    this.actors.sortableChildren = true;
    this.drawStreet();
    this.drawFloor();
    this.drawWalls();
    this.drawNightTint();
    this.addChild(this.street, this.traffic, this.floor, this.walls, this.zoneG, this.glow, this.fxG, this.health, this.nightTint, this.actors, this.streetGlow);
    // Light and effects stay inside the building.
    const inside = new Graphics().rect(0, 0, MAP_PX_W, MAP_PX_H).fill(0xffffff);
    inside.renderable = false;
    this.addChild(inside);
    this.glow.mask = inside;
    this.fxG.mask = inside;
    // Cars and street light stay on the street: they come in and go out at its two ends.
    const outside = new Graphics().rect(0, MAP_PX_H, MAP_PX_W, SCENE_PX_H - MAP_PX_H).fill(0xffffff);
    // Kept visible (a hidden mask draws nothing in Pixi) but at the very back, where the street covers it.
    this.addChildAt(outside, 0);
    this.traffic.mask = outside;
    this.streetGlow.mask = outside;
    this.drawLamps();
    this.furnish();
  }

  /** Where the centre of the office is on screen units (pixels of the map). */
  static readonly width = MAP_PX_W;
  static readonly height = SCENE_PX_H;

  setHealth(h: 'ok' | 'alert'): void {
    this.health_ = h;
  }

  setLowQuality(low: boolean): void {
    this.low = low;
    if (low) {
      this.steam.clear();
      this.robot.clear();
    }
  }

  /** Day (0) to night (1): the room dims and the lamps glow stronger. */
  setNight(k: number): void {
    this.night = k;
    this.nightTint.alpha = k * 0.42;
  }

  /** Rooms where someone is working: their screens light up and their floor glows. */
  setActiveZones(zones: Set<Zone>): void {
    this.active = zones;
  }

  /** A band of light sweeps across the floor (used when a run starts). */
  sweep(): void {
    this.sweepRequested = true;
  }

  /** Pull a room's chair out (1) or push it in (0). */
  /** Opens or shuts the entrance door: the two glass panels slide back into the door posts. */
  setEntranceOpen(k: number): void {
    if (Math.abs(k - this.entranceK) < 0.004) return;
    this.entranceK = k;
    const g = this.entrance;
    g.clear();
    const x0 = ENTRANCE.x0 * T;
    const x1 = ENTRANCE.x1 * T;
    const y = ENTRANCE.y * T;
    const half = (x1 - x0) / 2;
    const w = half * (1 - 0.92 * k);
    // Floor strip and the dark blue beam above the door
    g.rect(x0, y + 24, x1 - x0, 6).fill({ color: 0x0f172a, alpha: 0.35 });
    g.rect(x0 - 5, y + 1, x1 - x0 + 10, 5).fill(0x1e3a5f).stroke({ width: 1, color: 0x0b1b33 });
    for (const [px, pw] of [[x0, w], [x1 - w, w]] as const) {
      if (pw < 2) continue;
      g.rect(px, y + 6, pw, 22).fill({ color: 0x67e8f9, alpha: 0.5 }).stroke({ width: 2, color: 0x1e3a5f });
      g.rect(px + 4, y + 9, Math.min(7, pw * 0.2), 14).fill({ color: 0xffffff, alpha: 0.28 });
    }
    // Yellow handle strips where the two panels meet
    if (k < 0.9) {
      g.rect(x0 + w - 2, y + 10, 2, 14).fill(0xfbbf24);
      g.rect(x1 - w, y + 10, 2, 14).fill(0xfbbf24);
    }
    // Dark blue door posts
    for (const px of [x0 - 6, x1 + 1]) g.rect(px, y, 6, 30).fill(0x1e3a5f).stroke({ width: 1, color: 0x0b1b33 });
  }

  setChairPull(zone: Zone, k: number): void {
    const c = this.chairs.get(zone);
    const room = ROOMS[zone];
    if (!c) return;
    c.position.set(room.seat.x * T, room.seat.y * T + CHAIR_PULL * k);
    c.zIndex = room.seat.y * T - 2 + CHAIR_PULL * k;
  }

  update(t: number): void {
    const dt = this.reducedMotion ? 0 : t;
    this.drawZoneGlow(t);
    this.drawSweep(t);
    this.drawScreens(dt);
    this.drawGlow(dt);
    this.drawHealth(t);
    this.drawTraffic(dt);
    if (!this.low) {
      this.drawSteam(dt);
      this.moveRobot(dt);
    }
    if (this.neon) this.neon.alpha = this.reducedMotion ? 1 : Math.sin(t * 37) * Math.sin(t * 5.1) > 0.93 ? 0.55 : 1;
  }

  // ---------------------------------------------------------------- floor and walls

  private drawFloor(): void {
    const g = this.floor;
    const rand = mulberry32(3);
    g.rect(0, 0, MAP_PX_W, MAP_PX_H).fill(0x1a1612);
    for (let ty = 0; ty < MAP_H; ty++) {
      for (let tx = 0; tx < MAP_W; tx++) {
        const inCafe = tx >= CAFE.x0 && tx < CAFE.x0 + CAFE.w;
        const x = tx * T;
        const y = ty * T;
        if (inCafe) {
          // Wooden planks
          const k = rand();
          g.rect(x, y, T, T).fill(k < 0.5 ? 0x6f4526 : 0x7a4e2d);
          g.rect(x, y + T / 2, T, 1).fill({ color: 0x3b2410, alpha: 0.7 });
          g.rect(x, y, T, 1).fill({ color: 0x3b2410, alpha: 0.7 });
          g.rect(x + Math.floor(rand() * T), y, 1, T / 2).fill({ color: 0x3b2410, alpha: 0.5 });
        } else {
          const k = rand();
          g.rect(x, y, T, T).fill((tx + ty) % 2 === 0 ? 0x9b8f78 : 0x948871);
          g.rect(x, y, T, 1).fill({ color: 0x6b6150, alpha: 0.9 });
          g.rect(x, y, 1, T).fill({ color: 0x6b6150, alpha: 0.9 });
          if (k < 0.18) g.rect(x + 4 + Math.floor(rand() * 18), y + 4 + Math.floor(rand() * 18), 3, 2).fill({ color: 0x000000, alpha: 0.08 });
          if (k > 0.9) g.rect(x + 2, y + 2, T - 4, T - 4).fill({ color: 0xffffff, alpha: 0.04 });
        }
      }
    }
    // Command desk platform: the lower room of the last column, right of the entrance
    const [px, py, pw, ph] = [44.2 * T, 15.5 * T, 8.6 * T, 4.6 * T];
    g.rect(px, py, pw, ph).fill({ color: 0xea580c, alpha: 0.26 }).stroke({ width: 3, color: 0xc2410c, alpha: 0.7 });
    g.rect(px + 8, py + 8, pw - 16, ph - 16).stroke({ width: 1.5, color: 0xfdba74, alpha: 0.5 });
    // Prompt desk platform (violet, like the command desk's orange one): the upper room of the last column
    const [qx, qy, qw, qh] = [44.2 * T, 1.4 * T, 8.6 * T, 4.6 * T];
    g.rect(qx, qy, qw, qh).fill({ color: 0x8b5cf6, alpha: 0.22 }).stroke({ width: 3, color: 0x6d28d9, alpha: 0.65 });
    g.rect(qx + 8, qy + 8, qw - 16, qh - 16).stroke({ width: 1.5, color: 0xc4b5fd, alpha: 0.5 });
    // Door mats
    for (const d of DOORS) {
      if (d.axis === 'h') g.rect(d.from * T + 2, d.at * T + (d.at === 8 ? 3 : -2), (d.to - d.from) * T - 4, T - 2).fill({ color: 0x3b2f1f, alpha: 0.28 });
    }
    // The entrance rug, in front of the glass door
    g.rect(36.2 * T, 19.5 * T, 4.6 * T, 3.3 * T).fill({ color: 0x1f2937, alpha: 0.6 }).stroke({ width: 2, color: 0x0f172a, alpha: 0.85 });
    g.rect(36.5 * T, 19.8 * T, 4.0 * T, 2.7 * T).stroke({ width: 1.5, color: 0x93c5fd, alpha: 0.35 });
    // The café rug under the tables
    g.rect(1.6 * T, 5.6 * T, 5.6 * T, 5.3 * T).fill({ color: 0x7c2d12, alpha: 0.35 }).stroke({ width: 2, color: 0xfdba74, alpha: 0.4 });
    g.rect(1.4 * T, 14.4 * T, 3.2 * T, 3.6 * T).fill({ color: 0x1e3a8a, alpha: 0.3 }).stroke({ width: 2, color: 0x93c5fd, alpha: 0.35 });
  }

  private drawWalls(): void {
    const g = this.walls;
    const rand = mulberry32(9);
    const horizontal = WALLS.filter((w) => w.w > w.d);
    const vertical = WALLS.filter((w) => w.w <= w.d);
    for (const w of horizontal) {
      const x = w.gx * T;
      const y = w.gy * T;
      const len = w.w * T;
      g.rect(x, y + 28, len, 6).fill({ color: 0x000000, alpha: 0.28 });
      // The front wall of the building is glass, so you can see the street from inside.
      if (w.gy === MAP_H - 1) {
        this.glassWall(g, x, y, len);
        continue;
      }
      bricks(g, x, y + 5, len, 23, 0x7c4632, rand);
      g.rect(x, y, len, 5).fill(0xd8ad7e);
      g.rect(x, y, len, 1.5).fill({ color: 0xffffff, alpha: 0.4 });
      g.rect(x, y + 4, len, 1).fill({ color: 0x7c5a38, alpha: 0.9 });
    }
    for (const w of vertical) {
      const x = w.gx * T + 10;
      const y = w.gy * T;
      const h = w.d * T;
      g.rect(x + 12, y, 5, h).fill({ color: 0x000000, alpha: 0.24 });
      g.rect(x, y, 12, h).fill(0xc9a070);
      g.rect(x, y, 2, h).fill({ color: 0xffffff, alpha: 0.3 });
      g.rect(x + 10, y, 2, h).fill({ color: 0x000000, alpha: 0.22 });
      for (let k = 6; k < h; k += 10) g.rect(x + 3 + (k % 20 === 6 ? 0 : 3), y + k, 3, 2).fill({ color: 0x8a6238, alpha: 0.7 });
      g.rect(x - 1, y, 14, 3).fill(0xe3bd90);
    }
    // Door frames: two small posts on each side of every doorway.
    for (const d of DOORS) {
      if (d.axis === 'h') for (const px of [d.from * T - 4, d.to * T - 1]) g.rect(px, d.at * T + 2, 5, 26).fill(0x9b6a3c).stroke({ width: 1, color: 0x4a2c17 });
    }
    for (const r of Object.values(ROOMS)) drawWallArt(g, r);
  }

  /** A piece of the glass front wall: dark blue frame above and below, tinted panes, slim posts every two tiles and a few light streaks. */
  private glassWall(g: Graphics, x: number, y: number, len: number): void {
    const frame = 0x1e3a5f;
    const edge = 0x0b1b33;
    g.rect(x, y + 5, len, 18).fill({ color: 0x7dd3fc, alpha: 0.5 });
    g.rect(x, y + 14, len, 9).fill({ color: 0xbae6fd, alpha: 0.22 });
    // Panes are two tiles wide and line up on both sides of the door
    const pane = 2 * T;
    for (let px = Math.ceil(x / pane) * pane; px < x + len; px += pane) {
      g.rect(px - 1.5, y + 5, 3, 18).fill(frame);
      g.poly([px + 10, y + 6, px + 17, y + 6, px + 7, y + 22, px + 0, y + 22]).fill({ color: 0xffffff, alpha: 0.3 });
      g.poly([px + 21, y + 6, px + 24, y + 6, px + 14, y + 22, px + 11, y + 22]).fill({ color: 0xffffff, alpha: 0.18 });
    }
    // Top beam, sill and the end caps
    g.rect(x, y, len, 5).fill(frame).stroke({ width: 1, color: edge });
    g.rect(x, y, len, 1.5).fill({ color: 0xffffff, alpha: 0.35 });
    g.rect(x, y + 23, len, 7).fill(frame).stroke({ width: 1, color: edge });
    g.rect(x, y + 24, len, 1.5).fill({ color: 0x93c5fd, alpha: 0.4 });
    g.rect(x, y + 5, 3, 18).fill(frame);
    g.rect(x + len - 3, y + 5, 3, 18).fill(frame);
  }

  /** The pavement with its planters and street lamps, the curb, the road with its markings and the zebra crossing in front of the door. */
  private drawStreet(): void {
    const g = this.street;
    const rand = mulberry32(5);
    const y0 = MAP_PX_H;
    // Pavement: paving slabs
    for (let ty = 0; ty < 2; ty++) {
      for (let tx = 0; tx < MAP_W; tx++) {
        g.rect(tx * T, y0 + ty * T, T, T).fill((tx + ty) % 2 === 0 ? 0xb9b3a7 : 0xaea898);
        g.rect(tx * T, y0 + ty * T, T, 1).fill({ color: 0x7d7767, alpha: 0.8 });
        g.rect(tx * T, y0 + ty * T, 1, T).fill({ color: 0x7d7767, alpha: 0.8 });
        if (rand() < 0.14) g.rect(tx * T + 6 + Math.floor(rand() * 16), y0 + ty * T + 6 + Math.floor(rand() * 16), 3, 2).fill({ color: 0x000000, alpha: 0.07 });
      }
    }
    // A darker path from the door to the curb
    g.rect(ENTRANCE.x0 * T - 6, y0, (ENTRANCE.x1 - ENTRANCE.x0) * T + 12, SIDEWALK_H).fill({ color: 0x64748b, alpha: 0.35 });
    // Curb
    g.rect(0, ROAD_Y - 6, MAP_PX_W, 6).fill(0xd6d1c4);
    g.rect(0, ROAD_Y - 6, MAP_PX_W, 1.5).fill({ color: 0xffffff, alpha: 0.6 });
    g.rect(0, ROAD_Y - 1, MAP_PX_W, 1).fill({ color: 0x57534e, alpha: 0.7 });
    // Road
    g.rect(0, ROAD_Y, MAP_PX_W, ROAD_H).fill(0x3b3f48);
    for (let i = 0; i < 160; i++) g.rect(rand() * MAP_PX_W, ROAD_Y + 3 + rand() * (ROAD_H - 6), 2 + rand() * 4, 1).fill({ color: rand() < 0.5 ? 0x000000 : 0xffffff, alpha: 0.07 });
    const mid = ROAD_Y + ROAD_H / 2;
    for (let dx = 8; dx < MAP_PX_W; dx += 56) g.rect(dx, mid - 1.5, 30, 3).fill({ color: 0xf1f5f9, alpha: 0.85 });
    g.rect(0, SCENE_PX_H - 4, MAP_PX_W, 4).fill(0xd6d1c4);
    g.rect(0, ROAD_Y + 3, MAP_PX_W, 1.5).fill({ color: 0xf1f5f9, alpha: 0.35 });
    // Zebra crossing in front of the door
    for (let zx = ENTRANCE.x0 * T - 4; zx < ENTRANCE.x1 * T + 4; zx += 16) g.rect(zx, ROAD_Y + 6, 9, ROAD_H - 12).fill({ color: 0xf8fafc, alpha: 0.8 });

    // Planters against the wall, except in front of the door
    const noGo = [(ENTRANCE.x0 - 1.3) * T, (ENTRANCE.x1 + 1.3) * T] as const;
    for (let i = 0; i < 16; i++) {
      const px = (1.3 + i * 3.3) * T;
      const pw = 2.2 * T;
      if (px + pw > noGo[0] && px < noGo[1]) continue;
      const py = y0 + 8;
      g.rect(px + 3, py + 4, pw, 20).fill({ color: 0x000000, alpha: 0.25 });
      g.rect(px, py + 4, pw, 18).fill(0xa8a29e).stroke({ width: 1.2, color: 0x57534e });
      g.rect(px, py + 4, pw, 4).fill(0xd6d3d1);
      for (const bx of [px + 14, px + pw / 2, px + pw - 14]) {
        g.circle(bx, py + 4, 11).fill(0x166534).stroke({ width: 1, color: 0x14532d });
        g.circle(bx - 3, py + 1, 6).fill(0x22c55e);
        if (rand() < 0.7) g.circle(bx + 3 + rand() * 3, py - 2 + rand() * 4, 1.8).fill([0xf472b6, 0xfde047, 0xffffff, 0xfb923c][Math.floor(rand() * 4)] ?? 0xffffff);
      }
    }

    // Street lamps by the curb
    for (const lx of STREET_LAMPS_X) {
      const ly = ROAD_Y - 10;
      g.ellipse(lx + 3, ly + 4, 8, 3).fill({ color: 0x000000, alpha: 0.28 });
      g.rect(lx - 2, ly - 18, 4, 20).fill(0x334155);
      g.rect(lx - 8, ly - 24, 16, 7).fill(0xffb347).stroke({ width: 1.5, color: 0x7c2d12 });
      g.rect(lx - 5, ly - 22, 10, 3).fill(0xfff1c4);
    }
  }

  /** Cars drive along the road, one lane each way; at night their lights and the street lamps glow. */
  private drawTraffic(t: number): void {
    const g = this.traffic;
    const glow = this.streetGlow;
    g.clear();
    glow.clear();
    for (const lx of STREET_LAMPS_X) {
      glow.ellipse(lx, ROAD_Y + 6, 90, 46).fill({ color: 0xffc46b, alpha: 0.015 + this.night * 0.18 });
      glow.circle(lx, ROAD_Y - 28, 14).fill({ color: 0xffc46b, alpha: 0.2 + this.night * 0.2 });
    }
    for (const c of CARS) {
      const dir = LANE_SPEED[c.lane] > 0 ? 1 : -1;
      const raw = (c.at + LANE_SPEED[c.lane] * t) % TRAFFIC_LOOP;
      const x = (raw < 0 ? raw + TRAFFIC_LOOP : raw) - 120;
      const y = LANE_Y[c.lane];
      const h = c.len / 2;
      g.ellipse(x + 2, y + 5, h, 11).fill({ color: 0x000000, alpha: 0.3 });
      g.roundRect(x - h, y - 11, c.len, 22, 7).fill(c.color).stroke({ width: 1.4, color: darken(c.color, 0.5) });
      // Roof, windscreen and rear window
      g.roundRect(x - h * 0.4, y - 8, c.len * 0.4, 16, 3).fill({ color: 0xffffff, alpha: 0.22 });
      g.rect(x + dir * h * 0.42 - 3, y - 8, 6, 16).fill({ color: 0x1e293b, alpha: 0.85 });
      g.rect(x - dir * h * 0.62 - 2.5, y - 7, 5, 14).fill({ color: 0x1e293b, alpha: 0.8 });
      // Lights: yellow in front, red behind
      for (const sy of [-8, 5]) {
        g.rect(x + dir * (h - 3) - 1.5, y + sy, 3, 3).fill(0xfef08a);
        g.rect(x - dir * (h - 1) - 1.5, y + sy, 3, 3).fill(0xdc2626);
      }
      if (this.night > 0.15) glow.ellipse(x + dir * (h + 26), y, 34, 15).fill({ color: 0xfff1c4, alpha: this.night * 0.28 });
    }
  }

  /** The glowing wall lamps (the orange squares), and the neon sign over the café counter. */
  private drawLamps(): void {
    const g = this.walls;
    for (const l of LAMPS) {
      const x = l.x * T;
      const y = l.y * T;
      g.rect(x - 7, y - 7, 14, 14).fill(0xffb347).stroke({ width: 1.5, color: 0x7c2d12 });
      g.rect(x - 4, y - 4, 8, 8).fill(0xfff1c4);
    }
    const sign = new Text({ text: 'Claude Café', style: { fontFamily: FONT, fontSize: 17, fontWeight: '700', fill: 0xfb7185, letterSpacing: 1, stroke: { color: 0xec4899, width: 3, alpha: 0.35 } } });
    sign.anchor.set(0.5);
    sign.position.set(4.7 * T, 0.5 * T + 1);
    sign.rotation = -0.03;
    this.neon = sign;
    this.addChild(sign);
    const cup = new Graphics();
    cup.roundRect(0, 0, 9, 8, 2).fill(0xf8fafc);
    cup.rect(9, 2, 3, 4).stroke({ width: 1.2, color: 0xf8fafc });
    cup.position.set(7.7 * T, 0.5 * T - 5);
    this.addChild(cup);
    // Room labels sit on the floor next to each room's wall so they never hide an agent.
    for (const r of Object.values(ROOMS)) {
      const label = new Text({ text: r.label, style: { fontFamily: FONT, fontSize: 10, fontWeight: '700', letterSpacing: 1.4, fill: 0x0f172a } });
      const pill = new Graphics();
      const lx = r.x0 * T + 8;
      const ly = (r.y0 + r.h - 0.75) * T;
      pill.roundRect(lx - 6, ly - 8, label.width + 12, 16, 8).fill({ color: 0xffffff, alpha: 0.92 }).stroke({ width: 1.5, color: r.color });
      label.position.set(lx, ly - label.height / 2);
      pill.zIndex = ly - 1;
      label.zIndex = ly;
      this.actors.addChild(pill, label);
    }
  }

  private drawNightTint(): void {
    const g = this.nightTint;
    g.blendMode = 'multiply';
    g.rect(0, 0, MAP_PX_W, SCENE_PX_H).fill(0x4a4f9a);
    g.alpha = 0;
  }

  // ---------------------------------------------------------------- furniture and animated bits

  private furnish(): void {
    // Above the agents that are inside the room, below one standing in the doorway.
    this.entrance.zIndex = ENTRANCE.y * T + 10;
    this.actors.addChild(this.entrance);
    this.setEntranceOpen(0);
    for (const g of buildFurniture()) this.actors.addChild(g);
    for (const p of PLANTS) this.actors.addChild(buildPlant(p.x, p.y));

    // Chairs, one per desk
    for (const r of Object.values(ROOMS)) {
      if (r.zone === 'wardrobe') continue;
      const c = new Graphics();
      chair(c, r.zone === 'orchestrator' ? 0x7c2d12 : r.zone === 'prompt' ? 0x4c1d95 : 0x2a303d);
      this.chairs.set(r.zone, c);
      this.actors.addChild(c);
      this.setChairPull(r.zone, 0);
    }
    for (const c of CAFE_CHAIRS) {
      const g = new Graphics();
      g.ellipse(1, 3, 10, 4).fill({ color: 0x000000, alpha: 0.2 });
      g.circle(0, 0, 9).fill(0x3b2410).stroke({ width: 1, color: 0x1c1208 });
      g.circle(0, -1, 7).fill(0xb45309);
      const dx = c.face === 'left' ? 7 : c.face === 'right' ? -7 : 0;
      const dy = c.face === 'up' ? 7 : c.face === 'down' ? -7 : 0;
      g.circle(dx, dy, 3).fill(0x3b2410);
      g.position.set(c.x * T, c.y * T);
      g.zIndex = c.y * T - 4;
      this.actors.addChild(g);
    }

    // Monitor screens: one overlay per desk, redrawn while the room is busy.
    for (const r of Object.values(ROOMS)) {
      const specs = SCREENS[r.zone];
      const desk = FURNITURE.find((p) => (p.kind === 'desk' || p.kind === 'command') && p.zone === r.zone);
      if (!specs || !desk) continue;
      const g = new Graphics();
      g.position.set(desk.gx * T, desk.gy * T);
      g.zIndex = (desk.gy + desk.d) * T + 9;
      this.actors.addChild(g);
      this.screens.set(r.zone, { g, specs });
    }

    this.steam.zIndex = 4 * T;
    this.robot.zIndex = 99000;
    this.actors.addChild(this.steam, this.robot);
  }

  /** What each monitor shows: busy rooms show moving content, quiet rooms a dim standby screen. */
  private drawScreens(t: number): void {
    for (const [zone, { g, specs }] of this.screens) {
      g.clear();
      const on = this.active.has(zone);
      specs.forEach((s, i) => {
        if (!on) {
          g.rect(s.x, s.y, s.w, s.h).fill({ color: 0x1e3a8a, alpha: 0.28 });
          g.rect(s.x + s.w / 2 - 2, s.y + s.h / 2 - 1, 4, 2).fill({ color: 0x60a5fa, alpha: 0.5 });
          return;
        }
        const ph = t * 2 + i * 1.7;
        g.rect(s.x, s.y, s.w, s.h).fill({ color: 0x0b1f4d, alpha: 0.95 });
        this.screenContent(g, s, ph);
        g.rect(s.x - 3, s.y - 3, s.w + 6, s.h + 6).fill({ color: 0x3b82f6, alpha: 0.1 });
      });
    }
  }

  private screenContent(g: Graphics, s: ScreenSpec, ph: number): void {
    const { x, y, w, h } = s;
    switch (s.kind) {
      case 'code':
        for (let i = 0; i < 5; i++) {
          const len = (0.35 + 0.5 * Math.abs(Math.sin(i * 2.1 + Math.floor(ph) * 0.9))) * (w - 6);
          g.rect(x + 3 + (i % 2) * 3, y + 2 + i * ((h - 4) / 5), len, 1.8).fill(i % 3 === 0 ? 0xf472b6 : i % 3 === 1 ? 0x22d3ee : 0x86efac);
        }
        break;
      case 'chart':
        for (let i = 0; i < 5; i++) {
          const bh = 3 + (Math.sin(ph + i * 1.1) * 0.5 + 0.5) * (h - 7);
          g.rect(x + 3 + i * ((w - 6) / 5), y + h - 2 - bh, (w - 6) / 5 - 1.5, bh).fill(i % 2 ? 0x38bdf8 : 0xfb923c);
        }
        break;
      case 'check':
        for (let i = 0; i < 3; i++) {
          const done = Math.floor(ph) % 4 > i;
          g.rect(x + 3, y + 2 + i * 5, 4, 4).fill(done ? 0x4ade80 : 0x334155);
          g.rect(x + 10, y + 3.5 + i * 5, w - 14, 1.5).fill(0xcbd5e1);
        }
        break;
      case 'camera':
        for (let i = 0; i < 4; i++) {
          const cx = x + 2 + (i % 2) * (w / 2 - 1);
          const cy = y + 2 + Math.floor(i / 2) * (h / 2 - 1);
          g.rect(cx, cy, w / 2 - 3, h / 2 - 3).fill({ color: 0x15803d, alpha: 0.35 + 0.2 * Math.sin(ph * 3 + i) });
        }
        g.circle(x + w - 4, y + 3, 1.4).fill({ color: 0xef4444, alpha: Math.sin(ph * 4) > 0 ? 1 : 0.2 });
        break;
      case 'color':
        [0xec4899, 0x22d3ee, 0xfbbf24, 0x4ade80].forEach((c, i) => g.rect(x + 3 + i * ((w - 6) / 4), y + 3 + Math.sin(ph + i) * 2, (w - 6) / 4 - 1, h - 8).fill(c));
        break;
      case 'tasks':
        for (let i = 0; i < 4; i++) {
          g.rect(x + 3, y + 2 + i * ((h - 3) / 4), 3, 3).fill(i < Math.floor(ph) % 5 ? 0x4ade80 : 0xfb923c);
          g.rect(x + 9, y + 3 + i * ((h - 3) / 4), w - 14 - (i % 2) * 5, 1.5).fill(0xe2e8f0);
        }
        break;
      case 'text':
        for (let i = 0; i < 4; i++) g.rect(x + 3, y + 2 + i * ((h - 3) / 4), (w - 6) * (0.5 + 0.4 * Math.abs(Math.sin(i * 1.7 + Math.floor(ph)))), 1.4).fill(0xe2e8f0);
        break;
    }
  }

  /** Busy rooms glow in their own colour, with lit corner brackets. */
  private drawZoneGlow(t: number): void {
    const g = this.zoneG;
    g.clear();
    for (const r of Object.values(ROOMS)) {
      if (r.zone === 'wardrobe' && !this.active.has('wardrobe')) continue;
      const prev = this.zoneI.get(r.zone) ?? 0;
      const cur = prev + ((this.active.has(r.zone) ? 1 : 0) - prev) * 0.12;
      this.zoneI.set(r.zone, cur);
      if (cur < 0.02) continue;
      const pulse = this.reducedMotion ? 1 : 0.7 + Math.sin(t * 4 + r.x0) * 0.3;
      // A soft round glow in the room's colour instead of a square.
      const cx = (r.x0 + r.w / 2) * T;
      const cy = (r.y0 + r.h / 2) * T;
      for (const [k, a] of [[1, 0.05], [0.75, 0.06], [0.5, 0.07]] as const) g.ellipse(cx, cy, r.w * T * 0.5 * k, r.h * T * 0.5 * k).fill({ color: r.color, alpha: a * cur * pulse });
    }
  }

  private drawSweep(t: number): void {
    const g = this.fxG;
    g.clear();
    if (this.reducedMotion) return;
    if (this.sweepRequested || t - this.sweepT0 > 16) {
      this.sweepT0 = t;
      this.sweepRequested = false;
    }
    const s = (t - this.sweepT0) / 2.6;
    if (s < 0 || s > 1) return;
    const x = -60 + s * (MAP_PX_W + 120);
    g.rect(x - 50, 0, 50, MAP_PX_H).fill({ color: 0xfbbf24, alpha: 0.07 * (1 - s * 0.5) });
    g.rect(x - 3, 0, 3, MAP_PX_H).fill({ color: 0xfff1c4, alpha: 0.3 * (1 - s * 0.5) });
  }

  /** Warm pools of light under the wall lamps; stronger at night. */
  private drawGlow(t: number): void {
    const g = this.glow;
    g.clear();
    const k = 0.1 + this.night * 0.22;
    for (const [i, l] of LAMPS.entries()) {
      const flick = this.reducedMotion ? 1 : 0.94 + Math.sin(t * 3 + i * 2) * 0.06;
      const cx = l.x * T;
      const cy = (l.y + 2.8) * T;
      for (const [rx, a] of [[150, 0.5], [104, 0.8], [64, 1]] as const) g.ellipse(cx, cy, rx, rx * 0.72).fill({ color: 0xffc46b, alpha: k * a * 0.45 * flick });
      g.circle(l.x * T, l.y * T, 16).fill({ color: 0xffc46b, alpha: 0.25 * flick });
    }
  }

  private drawHealth(t: number): void {
    const g = this.health;
    g.clear();
    if (this.health_ !== 'alert') return;
    const pulse = this.reducedMotion ? 0.5 : 0.35 + Math.sin(t * 6) * 0.2;
    g.rect(0, 0, MAP_PX_W, MAP_PX_H).fill({ color: 0xdc2626, alpha: 0.12 * pulse });
  }

  /** Steam curls up from the coffee machine. */
  private drawSteam(t: number): void {
    const g = this.steam;
    g.clear();
    const bx = 1 * T + 36;
    const by = 1 * T + 26;
    for (let i = 0; i < 4; i++) {
      const k = this.reducedMotion ? 0.4 : (t * 0.5 + i * 0.25) % 1;
      g.ellipse(bx + Math.sin(k * 6 + i) * 4, by - 4 - k * 18, 2 + k * 3, 2 + k * 2.5).fill({ color: 0xffffff, alpha: (1 - k) * 0.4 });
    }
  }

  /** A small cleaning robot patrols the corridor. */
  private moveRobot(t: number): void {
    const loop = [[11, 9.55], [41.5, 9.55], [41.5, 13.4], [11, 13.4]] as const;
    const lens = loop.map((a, i) => {
      const b = loop[(i + 1) % loop.length] as readonly [number, number];
      return Math.hypot(b[0] - a[0], b[1] - a[1]);
    });
    const total = lens.reduce((s, l) => s + l, 0);
    let d = (t * 0.9) % total;
    let i = 0;
    while (d > (lens[i] ?? 0)) d -= lens[i++] ?? 0;
    const a = loop[i % loop.length] as readonly [number, number];
    const b = loop[(i + 1) % loop.length] as readonly [number, number];
    const k = d / (lens[i] ?? 1);
    const x = (a[0] + (b[0] - a[0]) * k) * T;
    const y = (a[1] + (b[1] - a[1]) * k) * T;
    const g = this.robot;
    g.clear();
    g.ellipse(x + 2, y + 4, 11, 5).fill({ color: 0x000000, alpha: 0.28 });
    g.circle(x, y, 10).fill(0xcbd5e1).stroke({ width: 1.4, color: darken(0xcbd5e1, 0.5) });
    g.circle(x, y, 6).fill(0xf1f5f9);
    g.circle(x + 3, y - 2, 1.8).fill(0x4ade80);
    g.zIndex = y;
  }
}
