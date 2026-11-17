import type { Zone } from '../../shared/roles';
import type { Rect } from '../engine/path';

/** The office seen from above: one tile is TILE pixels. Every position below is in tiles (x to the right, y downwards). */
export const TILE = 32;
export const MAP_W = 54;
export const MAP_H = 24;
/** The street in front of the building (south of the glass wall): planters, pavement and the road. Nobody walks here. */
export const STREET_H = 5;
/** Building plus street, in tiles. */
export const SCENE_H = MAP_H + STREET_H;

export interface Pt {
  x: number;
  y: number;
}

export interface Room {
  zone: Zone;
  label: string;
  color: number;
  /** Inside of the room, in tiles. */
  x0: number;
  y0: number;
  w: number;
  h: number;
  /** Where the agent's feet are when sitting at the desk, and where it stands before pulling out the chair. */
  seat: Pt;
  approach: Pt;
  /** True for rooms on the lower row (their door is on the north wall). */
  lower: boolean;
}

const TOP = { y0: 1, h: 7 };
const LOW = { y0: 15, h: 8 };
/** x start and width of the five room columns, left to right. The last one holds the prompt room (top) and the command room (bottom). */
const COLS: Array<[number, number]> = [[10, 8], [19, 7], [27, 7], [35, 8], [44, 9]];

function room(zone: Zone, label: string, color: number, col: number, lower: boolean): Room {
  const [x0, w] = COLS[col] as [number, number];
  const band = lower ? LOW : TOP;
  const cx = x0 + w / 2;
  // Top rooms: desk on rows 2-3, chair on row 4. Lower rooms: desk on rows 16-17, chair on row 18.
  const chairRow = lower ? 18 : 4;
  return {
    zone,
    label,
    color,
    x0,
    y0: band.y0,
    w,
    h: band.h,
    seat: { x: cx, y: chairRow + 0.55 },
    approach: { x: cx, y: chairRow + 1.9 },
    lower,
  };
}

export const ROOMS: Record<Zone, Room> = {
  code: room('code', 'CODE ROOM', 0x22d3ee, 0, false),
  data: room('data', 'DATA ROOM', 0x38bdf8, 1, false),
  research: room('research', 'RESEARCH LIBRARY', 0xa78bfa, 2, false),
  writing: room('writing', 'WRITING DESK', 0xfbbf24, 3, false),
  qa: room('qa', 'QA LAB', 0x4ade80, 0, true),
  security: room('security', 'SECURITY GATE', 0xf87171, 1, true),
  design: room('design', 'DESIGN STUDIO', 0xc084fc, 2, true),
  wardrobe: room('wardrobe', 'ENTRANCE', 0x38bdf8, 3, true),
  // The last column: the prompt room on top (every task passes here first) and, right of the entrance, the command room for the orchestrator.
  prompt: room('prompt', 'PROMPT ROOM', 0xa78bfa, 4, false),
  orchestrator: room('orchestrator', 'COMMAND ROOM', 0xfb923c, 4, true),
};

/** The entrance: a three-tile automatic glass door in the south wall, in the middle of the entrance room. */
export const ENTRANCE = { x0: 37, x1: 40, y: MAP_H - 1 };
/** Where new agents come in, in the doorway. */
export const ENTRANCE_DOOR: Pt = { x: (ENTRANCE.x0 + ENTRANCE.x1) / 2, y: ENTRANCE.y + 0.5 };
/** Where an agent changing outfit stands: just inside the entrance, so the door opens for it. */
export const WARDROBE_SPOT: Pt = { x: ENTRANCE_DOOR.x, y: 21.9 };

/** The corridor between the two rows of rooms. */
export const CORRIDOR = { x0: 10, y0: 9, w: 43, h: 5 };

/** The café on the left: where agents with nothing to do go to relax. */
export const CAFE = { x0: 1, y0: 1, w: 8, h: 22 };

export type Facing = 'up' | 'down' | 'left' | 'right';

export interface BreakSpot extends Pt {
  /** Sit (on a chair or sofa) or just stand. */
  sit: boolean;
  face: Facing;
}

/** Places in the café an idle agent can pick: at the coffee machine, the drinks, the tables and the sofas. */
export const BREAK_SPOTS: BreakSpot[] = [
  { x: 2.6, y: 3.7, sit: false, face: 'up' },
  { x: 4.1, y: 3.7, sit: false, face: 'up' },
  { x: 6.9, y: 3.7, sit: false, face: 'up' },
  { x: 8.1, y: 3.4, sit: false, face: 'up' },
  { x: 1.9, y: 7.5, sit: true, face: 'right' },
  { x: 5.1, y: 7.5, sit: true, face: 'left' },
  { x: 3.5, y: 5.7, sit: true, face: 'down' },
  { x: 3.5, y: 9.9, sit: true, face: 'up' },
  { x: 4.5, y: 12.1, sit: true, face: 'right' },
  { x: 8.2, y: 12.1, sit: true, face: 'left' },
  { x: 1.6, y: 16.4, sit: true, face: 'right' },
  { x: 5.0, y: 16.4, sit: true, face: 'left' },
  { x: 2.2, y: 21.7, sit: true, face: 'up' },
  { x: 7.0, y: 21.7, sit: true, face: 'up' },
];

/** Standing spots beside the desk, for a second or third agent with the same job. */
export const OVERFLOW: Pt[] = [{ x: -1.9, y: 0 }, { x: 1.9, y: 0 }, { x: -3.2, y: -0.6 }, { x: 3.2, y: -0.6 }];

export type Kind =
  | 'desk' | 'command' | 'shelf' | 'rack' | 'counter' | 'vending' | 'cooler' | 'table' | 'roundtable'
  | 'sofa' | 'easel' | 'clothes' | 'mirror' | 'booth' | 'bench' | 'cabinet';

export interface Piece extends Rect {
  kind: Kind;
  zone: Zone;
  /** Small things do not stop anyone from walking past. Default true. */
  blocks?: boolean;
}

const f = (kind: Kind, zone: Zone, gx: number, gy: number, w: number, d: number, blocks = true): Piece => ({ kind, zone, gx, gy, w, d, blocks });

/** The desk of a room: 4 tiles wide, centred in the room. */
function deskOf(zone: Zone): Piece {
  const r = ROOMS[zone];
  return f('desk', zone, r.x0 + r.w / 2 - 2, r.lower ? 16 : 2, 4, 2);
}

export const FURNITURE: Piece[] = [
  // Work desks, one per job
  deskOf('code'), deskOf('data'), deskOf('research'), deskOf('writing'),
  deskOf('qa'), deskOf('security'), deskOf('design'), deskOf('prompt'),
  // Command desk: the lower room of the last column, right of the entrance (6 wide, centred in its 9-wide room)
  f('command', 'orchestrator', 45.5, 16, 6, 2),
  // Prompt room: a bookcase of reference notes and a cabinet
  f('shelf', 'prompt', 44, 2.5, 1, 3), f('cabinet', 'prompt', 51.6, 1.2, 1.2, 1),
  // Command room: a bench by the wall and a cabinet in the corner
  f('bench', 'orchestrator', 44.2, 19.4, 1.3, 2.4), f('cabinet', 'orchestrator', 51.6, 21, 1.2, 1),
  // Code room: bookcase of manuals, a spare server
  f('shelf', 'code', 10, 2.5, 1, 3),
  f('rack', 'code', 16.4, 5.2, 1.2, 1.4),
  // Data room: a wall of server racks
  f('rack', 'data', 19, 1.2, 1.1, 1.3), f('rack', 'data', 19, 2.7, 1.1, 1.3), f('rack', 'data', 19, 4.2, 1.1, 1.3),
  // Research library: bookcases along the north wall and a reading bench
  f('shelf', 'research', 27, 1, 3.2, 0.9), f('shelf', 'research', 30.6, 1, 2.4, 0.9),
  f('bench', 'research', 31.6, 5.5, 1.4, 1.2),
  // Writing desk: bookcase and a cabinet of paper
  f('shelf', 'writing', 35, 2.5, 1, 3), f('cabinet', 'writing', 41, 1.2, 1.2, 1),
  // QA lab: test benches with devices
  f('bench', 'qa', 10.2, 19.2, 1.3, 2.6), f('cabinet', 'qa', 16.4, 21, 1.4, 1.1),
  // Security gate: key cabinet and a monitor stand
  f('cabinet', 'security', 19.2, 19.6, 1.2, 1.6), f('rack', 'security', 24, 20.5, 1.2, 1.4),
  // Design studio: easel and paint table
  f('easel', 'design', 27.4, 19.4, 1.5, 1.8), f('bench', 'design', 31.4, 20.4, 1.6, 1.2),
  // Entrance: a waiting bench and a cabinet at the sides, the rug and the door in the middle
  f('bench', 'wardrobe', 35.6, 17.4, 1.3, 2.4), f('cabinet', 'wardrobe', 41.6, 21.2, 1.2, 1),
  // Café: counter with coffee machine, vending machine, cooler, tables, sofas
  f('counter', 'orchestrator', 1, 1, 5, 1.5), f('vending', 'orchestrator', 6.3, 1, 1.3, 1.3), f('cooler', 'orchestrator', 7.9, 1, 0.8, 0.8),
  f('roundtable', 'orchestrator', 2.7, 6.5, 1.6, 2), f('table', 'orchestrator', 5.2, 11.1, 2.4, 1.5), f('roundtable', 'orchestrator', 2.7, 15.4, 1.6, 2),
  // Sofas are sat in, so they do not block
  f('sofa', 'orchestrator', 1, 21, 3.4, 1.3, false), f('sofa', 'orchestrator', 5.6, 21, 2.8, 1.3, false),
];

/** Chairs: not obstacles (agents sit in them). Café chairs face the table. */
export const CAFE_CHAIRS: Array<Pt & { face: Facing }> = BREAK_SPOTS.filter((s) => s.sit && s.y < 20).map(({ x, y, face }) => ({ x, y, face }));

/** Plants and other small decoration that nobody has to walk around. */
export const PLANTS: Pt[] = [
  { x: 1.6, y: 22 }, { x: 8.4, y: 19 }, { x: 8.4, y: 8 }, { x: 10.6, y: 9.5 }, { x: 10.6, y: 13.4 }, { x: 42.4, y: 9.5 }, { x: 42.4, y: 13.4 },
  { x: 17.4, y: 9.6 }, { x: 17.4, y: 13.3 }, { x: 34.6, y: 9.6 }, { x: 34.6, y: 13.3 }, { x: 22.2, y: 9.5 }, { x: 29.8, y: 9.5 },
  { x: 10.6, y: 6.6 }, { x: 25.4, y: 6.6 }, { x: 33.4, y: 6.6 }, { x: 41.6, y: 6.6 }, { x: 25.4, y: 22 }, { x: 33.4, y: 22 }, { x: 17.4, y: 15.8 },
  // The last column and the corridor's new end
  { x: 52.4, y: 9.6 }, { x: 52.4, y: 13.3 }, { x: 43.6, y: 9.6 }, { x: 43.6, y: 13.3 }, { x: 52.4, y: 6.6 }, { x: 52.4, y: 15.8 },
];

/** Wall lamps (the orange squares on the walls); each also lights the floor below. */
export const LAMPS: Pt[] = [
  { x: 14, y: 0.5 }, { x: 22.5, y: 0.5 }, { x: 30.5, y: 0.5 }, { x: 39, y: 0.5 },
  { x: 14, y: 14.5 }, { x: 22.5, y: 14.5 }, { x: 30.5, y: 14.5 }, { x: 39, y: 14.5 },
  { x: 48, y: 0.5 }, { x: 48, y: 14.5 },
  { x: 1.7, y: 0.5 },
];

export interface Gap {
  /** Which wall row/column the door is cut into, and its start and end along it. */
  axis: 'h' | 'v';
  at: number;
  from: number;
  to: number;
}

/** Doors: each room has a two-tile opening on the corridor side; the café has a wide one. */
export const DOORS: Gap[] = [
  ...COLS.map(([x0, w]): Gap => ({ axis: 'h', at: 8, from: x0 + w - 3, to: x0 + w - 1 })),
  ...COLS.map(([x0, w]): Gap => ({ axis: 'h', at: 14, from: x0 + w - 3, to: x0 + w - 1 })),
  { axis: 'v', at: 9, from: 10, to: 13 },
  // The entrance: the glass door in the south wall (drawn and animated by the office)
  { axis: 'h', at: MAP_H - 1, from: ENTRANCE.x0, to: ENTRANCE.x1 },
];

/** Cuts a wall segment (a row or column of tiles) into pieces, leaving out the doors. */
function cut(axis: 'h' | 'v', at: number, from: number, to: number): Rect[] {
  const gaps = DOORS.filter((g) => g.axis === axis && g.at === at && g.to > from && g.from < to).sort((a, b) => a.from - b.from);
  const out: Rect[] = [];
  let pos = from;
  const push = (a: number, b: number) => {
    if (b <= a) return;
    out.push(axis === 'h' ? { gx: a, gy: at, w: b - a, d: 1 } : { gx: at, gy: a, w: 1, d: b - a });
  };
  for (const g of gaps) {
    push(pos, g.from);
    pos = g.to;
  }
  push(pos, to);
  return out;
}

/** All wall pieces, in tiles. */
export const WALLS: Rect[] = [
  ...cut('h', 0, 0, MAP_W),
  ...cut('h', MAP_H - 1, 0, MAP_W),
  ...cut('v', 0, 0, MAP_H),
  ...cut('v', MAP_W - 1, 0, MAP_H),
  // The café wall and the partitions between rooms
  ...cut('v', 9, 0, MAP_H),
  ...[18, 26, 34, 43].flatMap((x) => [...cut('v', x, 0, 9), ...cut('v', x, 14, MAP_H)]),
  // The two rows of walls that separate the rooms from the corridor
  ...cut('h', 8, 10, MAP_W - 1),
  ...cut('h', 14, 10, MAP_W - 1),
];

/** What stops a walking agent: walls and the furniture that blocks. */
export const OBSTACLES: Rect[] = [
  ...WALLS,
  ...FURNITURE.filter((p) => p.blocks !== false).map(({ gx, gy, w, d }) => ({ gx, gy, w, d })),
];

/** The room an agent is working in determines the colour of its name tag and the glow of its room. */
export function zoneColor(zone: Zone): number {
  return ROOMS[zone].color;
}
