import type { Rect } from '../engine/path';

/** top, left and right colours of a box. */
export type Face = [number, number, number];

export const NAVY: Face = [0xe9e2fb, 0xcfc3f0, 0xb9aae6];
export const STEEL: Face = [0xddd2f7, 0xbcaee8, 0xa798dc];
export const WOOD: Face = [0xfde7d3, 0xf3c9a5, 0xe5b183];
const VIOLET: Face = [0xede9fe, 0xc4b5fd, 0xa78bfa];
const PINK: Face = [0xfce7f3, 0xf9a8d4, 0xf472b6];
const SKY: Face = [0xe0f2fe, 0xbae6fd, 0x93c5fd];
const ORANGE: Face = [0xffedd5, 0xfdba74, 0xfb923c];
const GREEN: Face = [0xdcfce7, 0x86efac, 0x4ade80];
const RED: Face = [0xfee2e2, 0xfca5a5, 0xf87171];
const CREAM: Face = [0xfff7ed, 0xfed7aa, 0xfdba74];

export interface Piece extends Rect {
  /** Height in screen pixels. */
  h: number;
  face: Face;
  edge?: number;
  /** Small things (lamps) do not stop anyone from walking past. Default true. */
  blocks?: boolean;
}

const p = (gx: number, gy: number, w: number, d: number, h: number, face: Face, edge?: number, blocks = true): Piece => ({ gx, gy, w, d, h, face, edge, blocks });

/** Every box in the office. The same list is drawn by the Office and used by the agents to walk around the furniture. */
export const PIECES: Piece[] = [
  // Code room
  p(1.3, 1.2, 2, 0.7, 18, NAVY),
  p(3.35, 1.25, 0.45, 0.45, 46, STEEL, 0x22d3ee),
  // Data room: server racks
  p(5.15, 1.15, 0.55, 0.55, 58, STEEL, 0x38bdf8),
  p(5.15, 1.9, 0.55, 0.55, 58, STEEL, 0x38bdf8),
  p(5.15, 2.65, 0.55, 0.55, 58, STEEL, 0x38bdf8),
  // Research library: long bookcase and a reading table
  p(8.2, 1.15, 2.6, 0.5, 52, VIOLET, 0xa78bfa),
  p(8.4, 3.0, 1.2, 0.5, 16, NAVY),
  // Wardrobe: clothes rack and a tall mirror
  p(0.25, 5.2, 0.35, 1.5, 42, PINK, 0xf472b6),
  p(1.55, 5.1, 0.12, 1.7, 58, SKY, 0xf9a8d4),
  // Orchestrator console
  p(5.1, 5.25, 1.8, 0.8, 22, ORANGE, 0xfb923c),
  // QA lab
  p(1.3, 8.3, 2, 0.7, 18, NAVY),
  p(3.45, 8.2, 0.15, 1.2, 52, GREEN, 0x4ade80),
  // Security gate
  p(5.15, 9.15, 0.3, 0.3, 74, RED, 0xf87171),
  p(6.45, 9.15, 0.3, 0.3, 74, RED, 0xf87171),
  // Design studio
  p(8.5, 8.35, 0.9, 0.15, 62, WOOD, 0xc084fc),
  p(9.45, 9.25, 1.2, 0.7, 18, NAVY),
  // Coffee corner next to the orchestrator
  p(8.4, 5.2, 0.7, 1.1, 34, STEEL, 0xfb923c),
  p(8.55, 5.35, 0.4, 0.35, 8, CREAM, 0xfb923c, false),
  // Lounge: a sofa with a low table, and a water cooler
  p(11.0, 4.9, 0.55, 2.3, 30, PINK, 0xf472b6),
  p(10.1, 5.0, 0.9, 2.1, 16, PINK, 0xf472b6),
  p(9.1, 5.5, 0.55, 0.9, 12, NAVY),
  p(3.3, 5.3, 0.4, 0.4, 44, SKY, 0x38bdf8),
  // Floor lamps (thin, so nobody has to walk around them)
  p(4.45, 1.4, 0.18, 0.18, 70, STEEL, 0xfbbf24, false),
  p(7.55, 1.4, 0.18, 0.18, 70, STEEL, 0xfbbf24, false),
  p(4.45, 10.2, 0.18, 0.18, 70, STEEL, 0xfbbf24, false),
  p(7.55, 10.2, 0.18, 0.18, 70, STEEL, 0xfbbf24, false),
];

export interface HoloSpec {
  gx: number;
  gy: number;
  z: number;
  w: number;
  color: number;
}

/** Floating screens above the desks. */
export const HOLOS: HoloSpec[] = [
  { gx: 2.3, gy: 1.55, z: 62, w: 1.6, color: 0x22d3ee },
  { gx: 6.1, gy: 2.0, z: 70, w: 1.3, color: 0x38bdf8 },
  { gx: 9.5, gy: 2.3, z: 56, w: 1.5, color: 0xa78bfa },
  { gx: 6.0, gy: 5.65, z: 84, w: 2.4, color: 0xfb923c },
  { gx: 2.3, gy: 8.65, z: 62, w: 1.5, color: 0x4ade80 },
  { gx: 5.95, gy: 9.55, z: 80, w: 1.1, color: 0xf87171 },
  { gx: 9.25, gy: 9.0, z: 66, w: 1.4, color: 0xc084fc },
];

/** Glowing plants; they sit in corners and between rooms, out of the way. */
export const PLANTS: Array<[number, number]> = [
  [0.5, 0.5], [11.5, 0.5], [0.5, 11.5], [11.5, 11.5], [4.4, 4.4], [7.6, 4.4], [0.6, 3.7], [11.45, 7.85],
];

/** Floor lamps with a pool of light. */
export const LAMPS: Array<[number, number]> = [[4.54, 1.49], [7.64, 1.49], [4.54, 10.29], [7.64, 10.29]];

/** What stops a walking agent. */
export const OBSTACLES: Rect[] = PIECES.filter((piece) => piece.blocks !== false).map(({ gx, gy, w, d }) => ({ gx, gy, w, d }));
