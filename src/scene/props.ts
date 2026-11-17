import { Graphics } from 'pixi.js';
import type { Zone } from '../../shared/roles';
import { darken } from './color';
import { FURNITURE, type Piece, type Room } from './layout';
import { mulberry32, monitor, plant, shade, slab, T } from './shapes';

/** What a monitor shows while its room is busy. */
export type ScreenKind = 'code' | 'chart' | 'check' | 'camera' | 'color' | 'text' | 'tasks';

export interface ScreenSpec {
  /** Screen rectangle in pixels, relative to the desk's top-left corner. */
  x: number;
  y: number;
  w: number;
  h: number;
  kind: ScreenKind;
}

/** The monitors of each desk, filled in when the desks are drawn; Office animates their content. */
export const SCREENS: Partial<Record<Zone, ScreenSpec[]>> = {};

const WOOD_TOP = 0xe08a3c;
const WOOD_FRONT = 0xa4571f;

function addScreen(zone: Zone, r: { x: number; y: number; w: number; h: number }, kind: ScreenKind): void {
  (SCREENS[zone] ??= []).push({ ...r, kind });
}

function mug(g: Graphics, x: number, y: number, color = 0xf8fafc): void {
  g.ellipse(x + 1, y + 2, 6, 3).fill({ color: 0x000000, alpha: 0.2 });
  g.circle(x, y, 5).fill(color).stroke({ width: 1, color: darken(color, 0.4) });
  g.circle(x, y, 3.2).fill(0x5b3a1e);
  g.rect(x + 4, y - 2, 3, 4).stroke({ width: 1.2, color: darken(color, 0.3) });
}

function keyboard(g: Graphics, x: number, y: number, w = 30): void {
  g.rect(x, y, w, 10).fill(0xcbd5e1).stroke({ width: 1, color: 0x64748b });
  for (let r = 0; r < 2; r++) for (let k = 0; k < Math.floor(w / 5) - 1; k++) g.rect(x + 3 + k * 5, y + 2 + r * 4, 3, 2.5).fill(0x475569);
}

function paperStack(g: Graphics, x: number, y: number): void {
  for (let i = 0; i < 3; i++) g.rect(x + i, y - i * 1.5, 18, 14).fill(0xfafafa).stroke({ width: 1, color: 0x94a3b8 });
  for (let i = 0; i < 3; i++) g.rect(x + 4, y - 3 + 3 + i * 3.2, 11, 1).fill(0x94a3b8);
}

function lamp(g: Graphics, x: number, y: number): void {
  g.ellipse(x, y + 8, 7, 3).fill({ color: 0x000000, alpha: 0.2 });
  g.ellipse(x, y + 6, 6, 3).fill(0x374151);
  g.moveTo(x, y + 5).lineTo(x - 2, y - 4).lineTo(x + 6, y - 10).stroke({ width: 2, color: 0x4b5563 });
  g.poly([x + 2, y - 14, x + 12, y - 12, x + 9, y - 6, x + 1, y - 8]).fill(0xfbbf24).stroke({ width: 1, color: 0x92400e });
}

/** One work desk: wood top and front, with the tools of the job on it. */
function desk(g: Graphics, zone: Zone, w: number, h: number): void {
  const rand = mulberry32(zone.length * 17 + w);
  shade(g, 0, 0, w, h + 8);
  slab(g, 0, 0, w, h, WOOD_TOP, WOOD_FRONT, 8);
  for (let i = 0; i < 6; i++) g.rect(4 + rand() * (w - 20), 4 + rand() * (h - 8), 12 + rand() * 18, 1).fill({ color: 0x8a4519, alpha: 0.18 });

  switch (zone) {
    case 'code': {
      addScreen(zone, monitor(g, 12, 4), 'code');
      addScreen(zone, monitor(g, 54, 4), 'code');
      g.rect(40, 2, 6, 6).fill(0xfde047);
      g.rect(88, 3, 6, 6).fill(0xf9a8d4);
      keyboard(g, 44, 38);
      g.roundRect(80, 41, 5, 8, 2).fill(0xe2e8f0).stroke({ width: 1, color: 0x64748b });
      g.rect(98, 38, 26, 16).fill(0x4b5563).stroke({ width: 1, color: 0x111827 });
      g.rect(100, 20, 22, 17).fill(0x111827).stroke({ width: 1, color: 0x4b5563 });
      for (let i = 0; i < 3; i++) g.rect(103, 23 + i * 4, 10 + (i % 2) * 5, 1.5).fill(0x22d3ee);
      mug(g, 14, 44);
      g.circle(24, 50, 4).fill(0xfde047).stroke({ width: 1, color: 0xb45309 });
      break;
    }
    case 'data': {
      addScreen(zone, monitor(g, 12, 4), 'chart');
      addScreen(zone, monitor(g, 54, 4), 'chart');
      paperStack(g, 100, 10);
      g.rect(98, 34, 16, 22).fill(0x1f2937).stroke({ width: 1, color: 0x0b0f19 });
      g.rect(100, 36, 12, 5).fill(0x86efac);
      for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) g.rect(100 + c * 4, 44 + r * 4, 3, 3).fill(r === 2 && c === 2 ? 0xfb923c : 0x94a3b8);
      keyboard(g, 40, 38);
      g.rect(10, 38, 22, 14).fill(0xfafafa).stroke({ width: 1, color: 0x94a3b8 });
      for (const [i, bh] of [[0, 5], [1, 9], [2, 6], [3, 11]] as const) g.rect(13 + i * 5, 50 - bh, 3, bh).fill(0x38bdf8);
      break;
    }
    case 'research': {
      addScreen(zone, monitor(g, 50, 4), 'text');
      g.ellipse(24, 50, 6, 3).fill(0x78350f);
      g.circle(24, 36, 11).fill(0x38bdf8).stroke({ width: 1.2, color: 0x1e3a8a });
      g.ellipse(21, 33, 4, 3).fill(0x4ade80);
      g.ellipse(28, 40, 3, 2).fill(0x4ade80);
      g.ellipse(24, 36, 14, 4).stroke({ width: 1.4, color: 0xfbbf24 });
      g.circle(20, 31, 2.5).fill({ color: 0xffffff, alpha: 0.55 });
      g.rect(56, 36, 15, 16).fill(0xfff7ed).stroke({ width: 1, color: 0x92400e });
      g.rect(72, 36, 15, 16).fill(0xfef3c7).stroke({ width: 1, color: 0x92400e });
      for (let i = 0; i < 4; i++) {
        g.rect(59, 40 + i * 3, 9, 1).fill(0x94a3b8);
        g.rect(75, 40 + i * 3, 9, 1).fill(0x94a3b8);
      }
      [[96, 6, 0xa78bfa], [98, 14, 0xfb923c], [95, 22, 0x38bdf8]].forEach(([x, y, c]) => g.rect(x as number, y as number, 26, 8).fill(c as number).stroke({ width: 1, color: 0x1e1b4b, alpha: 0.7 }));
      g.circle(100, 44, 7).fill({ color: 0xbae6fd, alpha: 0.6 }).stroke({ width: 2, color: 0xfbbf24 });
      g.moveTo(105, 49).lineTo(112, 56).stroke({ width: 3, color: 0x92400e });
      lamp(g, 116, 40);
      break;
    }
    case 'writing': {
      addScreen(zone, { x: 56, y: 8, w: 18, h: 14 }, 'text');
      g.rect(36, 24, 56, 28).fill(0x374151).stroke({ width: 1, color: 0x111827 });
      g.rect(56, 6, 20, 20).fill(0xfafafa).stroke({ width: 1, color: 0x94a3b8 });
      for (let i = 0; i < 4; i++) g.rect(59, 10 + i * 3.4, 14 - (i % 2) * 4, 1).fill(0x64748b);
      for (let r = 0; r < 3; r++) for (let c = 0; c < 8; c++) g.rect(40 + c * 6, 30 + r * 6, 4, 4).fill(0xd1d5db).stroke({ width: 0.8, color: 0x6b7280 });
      paperStack(g, 100, 8);
      g.rect(12, 40, 8, 9).fill(0x111827).stroke({ width: 1, color: 0x4b5563 });
      g.moveTo(16, 40).lineTo(26, 24).stroke({ width: 1.6, color: 0xf8fafc });
      g.poly([26, 24, 32, 16, 30, 26]).fill(0xfde68a).stroke({ width: 0.8, color: 0x92400e });
      mug(g, 112, 46);
      break;
    }
    case 'qa': {
      addScreen(zone, monitor(g, 12, 4), 'check');
      g.rect(54, 12, 26, 34).fill(0xfafafa).stroke({ width: 1.2, color: 0x64748b });
      g.rect(62, 9, 10, 6).fill(0x64748b);
      for (let i = 0; i < 4; i++) {
        g.moveTo(58, 24 + i * 7).lineTo(60.5, 27 + i * 7).lineTo(65, 21 + i * 7).stroke({ width: 1.6, color: i < 3 ? 0x16a34a : 0xcbd5e1 });
        g.rect(68, 24 + i * 7, 9, 1.4).fill(0x94a3b8);
      }
      g.rect(94, 6, 24, 12).fill(0x92400e).stroke({ width: 1, color: 0x451a03 });
      [0x4ade80, 0xf472b6, 0x38bdf8].forEach((c, i) => {
        g.roundRect(97 + i * 7, 2, 4, 14, 2).fill(0xe0f2fe).stroke({ width: 0.8, color: 0x64748b });
        g.rect(98 + i * 7, 8, 2, 7).fill(c);
      });
      g.circle(104, 42, 8).fill({ color: 0xbae6fd, alpha: 0.7 }).stroke({ width: 1.4, color: 0x0e7490 });
      g.ellipse(104, 43, 3, 2.2).fill(0x15803d);
      g.moveTo(104, 43).lineTo(99, 40).moveTo(104, 43).lineTo(109, 40).stroke({ width: 0.8, color: 0x14532d });
      g.circle(18, 44, 5).fill(0xdc2626).stroke({ width: 1, color: 0x7f1d1d });
      g.rect(16, 36, 4, 6).fill(0x7f1d1d);
      keyboard(g, 22, 40, 26);
      break;
    }
    case 'security': {
      addScreen(zone, monitor(g, 12, 4), 'camera');
      addScreen(zone, monitor(g, 54, 4), 'camera');
      g.rect(100, 30, 9, 20).fill(0x111827).stroke({ width: 1, color: 0x4b5563 });
      g.rect(102, 33, 5, 4).fill(0x86efac);
      g.moveTo(104, 30).lineTo(104, 22).stroke({ width: 1.6, color: 0x4b5563 });
      g.poly([18, 36, 30, 36, 30, 46, 24, 52, 18, 46]).fill(0xef4444).stroke({ width: 1.2, color: 0xfecaca });
      g.moveTo(21, 43).lineTo(24, 46).lineTo(28, 39).stroke({ width: 1.8, color: 0xffffff });
      g.rect(98, 8, 18, 12).fill(0x3b82f6).stroke({ width: 1, color: 0x1e3a8a });
      g.rect(100, 11, 6, 3).fill(0xfde047);
      keyboard(g, 44, 38);
      break;
    }
    case 'design': {
      addScreen(zone, monitor(g, 12, 4), 'color');
      g.rect(52, 24, 38, 26).fill(0x1e293b).stroke({ width: 1, color: 0x0b0f19 });
      g.rect(55, 27, 32, 20).fill(0xfff7ed);
      g.moveTo(58, 42).quadraticCurveTo(66, 28, 74, 40).quadraticCurveTo(80, 46, 84, 32).stroke({ width: 2, color: 0xec4899 });
      g.moveTo(58, 34).quadraticCurveTo(68, 44, 78, 34).stroke({ width: 2, color: 0x22d3ee });
      g.moveTo(92, 40).lineTo(104, 22).stroke({ width: 2, color: 0xe2e8f0 });
      g.ellipse(108, 14, 15, 9).fill(0xfde7d3).stroke({ width: 1, color: 0xc2410c });
      g.ellipse(114, 17, 3, 2).fill(0x9a3412);
      [0xec4899, 0x22d3ee, 0xfbbf24, 0x4ade80, 0x7c3aed].forEach((c, i) => g.circle(99 + i * 5.5, 11 + Math.abs(i - 2) * 1.6, 2.4).fill(c));
      [0xec4899, 0x22d3ee, 0xfbbf24].forEach((c, i) => {
        g.circle(104 + i * 8, 44, 4).fill(0xf8fafc).stroke({ width: 1, color: 0x64748b });
        g.circle(104 + i * 8, 44, 2.6).fill(c);
      });
      g.circle(20, 44, 6).fill(0xa78bfa).stroke({ width: 1, color: 0x4c1d95 });
      [[-2, -8, 0xef4444], [1, -9, 0x22d3ee], [3, -7, 0xfbbf24]].forEach(([dx, dy, c]) => g.moveTo(20, 44).lineTo(20 + (dx as number), 44 + (dy as number)).stroke({ width: 1.6, color: c as number }));
      break;
    }
    case 'prompt': {
      // Two screens (the draft and the finished prompt), sticky notes, a notebook and a glowing idea bulb.
      addScreen(zone, monitor(g, 12, 4), 'text');
      addScreen(zone, monitor(g, 54, 4), 'tasks');
      [[96, 6, 0xfde047], [106, 10, 0xf9a8d4], [98, 18, 0x86efac]].forEach(([x, y, c]) => g.rect(x as number, y as number, 10, 10).fill(c as number).stroke({ width: 0.8, color: 0x78350f, alpha: 0.6 }));
      g.rect(100, 36, 18, 16).fill(0x6d28d9).stroke({ width: 1, color: 0x2e1065 });
      g.rect(102, 38, 14, 12).fill(0xf5f3ff);
      for (let i = 0; i < 3; i++) g.rect(104, 41 + i * 3.4, 10, 1).fill(0xa78bfa);
      g.circle(24, 42, 7).fill({ color: 0xfde047, alpha: 0.35 });
      g.circle(24, 42, 4.4).fill(0xfde68a).stroke({ width: 1, color: 0xb45309 });
      g.rect(22, 46, 4, 4).fill(0x6b7280);
      keyboard(g, 44, 38);
      break;
    }
    default:
      break;
  }
}

/** The command desk in the middle of the corridor: three screens, a glowing orb and a row of buttons. */
function command(g: Graphics, w: number, h: number): void {
  shade(g, 0, 0, w, h + 8);
  slab(g, 0, 0, w, h, 0xd97706, 0x92400e, 8);
  g.rect(0, 0, w, 3).fill({ color: 0xfdba74, alpha: 0.7 });
  addScreen('orchestrator', monitor(g, 18, 4, 36, 22), 'tasks');
  addScreen('orchestrator', monitor(g, 78, 2, 40, 26), 'chart');
  addScreen('orchestrator', monitor(g, 142, 4, 36, 22), 'code');
  for (let i = 0; i < 8; i++) g.circle(34 + i * 17, 46, 3).fill([0xfb923c, 0x4ade80, 0x38bdf8, 0xf472b6, 0xfbbf24, 0xa78bfa, 0xef4444, 0x22d3ee][i % 8] as number);
  g.circle(98, 38, 6).fill({ color: 0xfb923c, alpha: 0.35 });
  g.circle(98, 38, 3.4).fill(0xfdba74);
  g.rect(170, 36, 9, 14).fill(0x374151).stroke({ width: 1, color: 0x111827 });
  g.moveTo(174, 36).lineTo(182, 20).stroke({ width: 2, color: 0xf8fafc });
  g.circle(182, 20, 2.4).fill(0xfb923c);
}

function shelf(g: Graphics, w: number, h: number, rand: () => number): void {
  const horizontal = w >= h;
  shade(g, 0, 0, w, h);
  slab(g, 0, 0, w, h, 0x7c4a2a, 0x4a2c17, 5);
  const palette = [0xf472b6, 0xa78bfa, 0x38bdf8, 0xfbbf24, 0x4ade80, 0xfb7185, 0x2dd4bf, 0xf97316];
  if (horizontal) {
    for (let x = 3; x < w - 6; x += 5) g.rect(x, 3 + rand() * 4, 4, h - 6 - rand() * 3).fill(palette[Math.floor(rand() * palette.length)] as number);
  } else {
    for (let y = 3; y < h - 6; y += 5) g.rect(3 + rand() * 4, y, w - 6 - rand() * 3, 4).fill(palette[Math.floor(rand() * palette.length)] as number);
  }
}

function rack(g: Graphics, w: number, h: number): void {
  shade(g, 0, 0, w, h);
  slab(g, 0, 0, w, h, 0x475569, 0x1e293b, 7);
  for (let i = 0; i < 4; i++) {
    g.rect(3, 4 + i * ((h - 8) / 4), w - 6, (h - 8) / 4 - 2).fill(0x334155).stroke({ width: 0.8, color: 0x0f172a });
    g.rect(w - 9, 6 + i * ((h - 8) / 4), 3, 2).fill(i % 2 ? 0x4ade80 : 0x38bdf8);
    g.rect(w - 14, 6 + i * ((h - 8) / 4), 3, 2).fill(i % 3 ? 0xfb923c : 0x4ade80);
  }
}

function piece(p: Piece, rand: () => number): Graphics {
  const g = new Graphics();
  const w = p.w * T;
  const h = p.d * T;
  switch (p.kind) {
    case 'desk':
      desk(g, p.zone, w, h);
      break;
    case 'command':
      command(g, w, h);
      break;
    case 'shelf':
      shelf(g, w, h, rand);
      break;
    case 'rack':
      rack(g, w, h);
      break;
    case 'counter': {
      shade(g, 0, 0, w, h);
      slab(g, 0, 0, w, h, 0x9a6b43, 0x5c3a21, 8);
      // Coffee machine, cups and a till
      g.rect(10, 4, 34, 22).fill(0x374151).stroke({ width: 1, color: 0x111827 });
      g.rect(14, 8, 12, 8).fill(0xef4444);
      g.rect(30, 8, 10, 14).fill(0x1f2937);
      g.circle(36, 28, 3).fill(0xf8fafc);
      [0, 1, 2].forEach((i) => g.circle(58 + i * 9, 18, 4).fill(0xf8fafc).stroke({ width: 1, color: 0x94a3b8 }));
      g.rect(112, 6, 28, 20).fill(0x1f2937).stroke({ width: 1, color: 0x0b0f19 });
      g.rect(115, 9, 14, 6).fill(0x86efac);
      break;
    }
    case 'vending': {
      shade(g, 0, 0, w, h);
      slab(g, 0, 0, w, h, 0x1e40af, 0x1e3a8a, 8);
      for (let r = 0; r < 3; r++) for (let c = 0; c < 4; c++) g.rect(4 + c * 9, 5 + r * 10, 7, 8).fill([0xef4444, 0xfbbf24, 0x4ade80, 0xf472b6][(r + c) % 4] as number);
      break;
    }
    case 'cooler': {
      shade(g, 0, 0, w, h);
      g.rect(0, 6, w, h - 6).fill(0xe2e8f0).stroke({ width: 1, color: 0x64748b });
      g.circle(w / 2, 6, 9).fill({ color: 0x38bdf8, alpha: 0.85 }).stroke({ width: 1, color: 0x0369a1 });
      g.circle(w / 2 - 2, 3, 3).fill({ color: 0xffffff, alpha: 0.6 });
      break;
    }
    case 'roundtable': {
      g.ellipse(w / 2 + 3, h / 2 + 8, w / 2, h / 2 - 4).fill({ color: 0x000000, alpha: 0.2 });
      g.ellipse(w / 2, h / 2 + 4, w / 2, h / 2 - 4).fill(0x7c3f12);
      g.ellipse(w / 2, h / 2 - 2, w / 2 - 1, h / 2 - 5).fill(0xe07b2d).stroke({ width: 1.2, color: 0x7c3f12 });
      g.ellipse(w / 2 - 6, h / 2 - 8, 8, 3).fill({ color: 0xffffff, alpha: 0.2 });
      g.rect(w / 2 - 4, h / 2 - 8, 9, 6).fill(0xfafafa).stroke({ width: 0.8, color: 0x94a3b8 });
      break;
    }
    case 'table': {
      shade(g, 0, 0, w, h);
      slab(g, 0, 0, w, h, 0xe07b2d, 0x8a4519, 7);
      plant(g, w / 2, h / 2 + 2, 0.55);
      break;
    }
    case 'sofa': {
      g.rect(0, 0, w, h).fill(0xc2410c).stroke({ width: 1, color: 0x7c2d12 });
      g.rect(2, 2, w - 4, h - 12).fill(0xea580c);
      for (let x = 4; x < w - 8; x += 22) g.roundRect(x, 4, 20, h - 16, 4).fill(0xfb923c).stroke({ width: 0.8, color: 0x9a3412 });
      g.rect(0, h - 10, w, 10).fill(0x9a3412);
      g.rect(0, 0, 5, h).fill(0xb45309);
      g.rect(w - 5, 0, 5, h).fill(0xb45309);
      break;
    }
    case 'easel': {
      shade(g, 0, 0, w, h);
      g.moveTo(8, h).lineTo(w / 2, 4).lineTo(w - 8, h).stroke({ width: 3, color: 0x7c4a2a });
      g.rect(6, 8, w - 12, h - 22).fill(0xfff7ed).stroke({ width: 2, color: 0xc2410c });
      g.rect(10, 12, w - 20, 12).fill(0xfb7185);
      g.rect(10, 24, w - 20, 10).fill(0x7c3aed);
      g.circle(w - 18, 18, 5).fill(0xfde047);
      g.poly([10, 34, 20, 26, 28, 34]).fill(0x4c1d95);
      break;
    }
    case 'clothes': {
      shade(g, 0, 0, w, h);
      g.rect(0, 2, w, 3).fill(0xcbd5e1).stroke({ width: 1, color: 0x64748b });
      const colors = [0xf472b6, 0x38bdf8, 0xfbbf24, 0x4ade80, 0xa78bfa, 0xfb923c, 0xef4444, 0x2dd4bf];
      for (let x = 6, i = 0; x < w - 10; x += 12, i++) {
        g.poly([x, 6, x + 10, 6, x + 12, 14, x + 9, 14, x + 9, 24, x + 1, 24, x + 1, 14, x - 2, 14]).fill(colors[i % colors.length] as number).stroke({ width: 0.8, color: 0x1e1b4b, alpha: 0.6 });
      }
      break;
    }
    case 'mirror': {
      g.rect(0, 0, w, h).fill(0xe0f2fe).stroke({ width: 2, color: 0xc084fc });
      g.poly([2, 2, 8, 2, 2, 28]).fill({ color: 0xffffff, alpha: 0.7 });
      break;
    }
    case 'booth': {
      shade(g, 0, 0, w, h);
      g.rect(0, 0, w, h).fill(0xbe185d).stroke({ width: 1, color: 0x500724 });
      for (let x = 4; x < w - 2; x += 8) g.rect(x, 0, 3, h).fill({ color: 0xf9a8d4, alpha: 0.5 });
      g.rect(0, 0, w, 4).fill(0xe5e7eb);
      break;
    }
    case 'bench': {
      shade(g, 0, 0, w, h);
      slab(g, 0, 0, w, h, 0xd6a46a, 0x8a5a2b, 6);
      if (p.zone === 'qa') {
        [[6, 6, 0x38bdf8], [6, 28, 0x4ade80], [6, 50, 0xf472b6]].forEach(([x, y, c]) => g.roundRect(x as number, y as number, 10, 16, 2).fill(0x111827).stroke({ width: 1, color: c as number }));
      } else if (p.zone === 'design') {
        [0xec4899, 0x22d3ee, 0xfbbf24, 0x4ade80].forEach((c, i) => g.circle(10 + i * 11, 14, 4).fill(c).stroke({ width: 1, color: 0x1e1b4b, alpha: 0.6 }));
        g.rect(8, 24, 34, 6).fill(0xe2e8f0);
      } else {
        g.rect(6, 6, w - 12, h - 12).fill(0x7c3aed).stroke({ width: 1, color: 0x4c1d95 });
        g.rect(10, 10, w - 20, 5).fill({ color: 0xffffff, alpha: 0.2 });
      }
      break;
    }
    case 'cabinet': {
      shade(g, 0, 0, w, h);
      slab(g, 0, 0, w, h, 0x94a3b8, 0x475569, 7);
      for (let i = 0; i < 2; i++) g.rect(4, 4 + i * ((h - 6) / 2), w - 8, (h - 6) / 2 - 3).fill(0x64748b).stroke({ width: 0.8, color: 0x1e293b });
      break;
    }
  }
  return g;
}

/** Every piece of furniture as its own layer, placed on the map and sorted by its bottom edge. */
export function buildFurniture(): Graphics[] {
  const rand = mulberry32(21);
  return FURNITURE.map((p) => {
    const g = piece(p, rand);
    g.position.set(p.gx * T, p.gy * T);
    const lip = p.kind === 'desk' || p.kind === 'command' ? 8 : 0;
    g.zIndex = (p.gy + p.d) * T + lip;
    return g;
  });
}

/** A potted plant as its own sorted layer. */
export function buildPlant(x: number, y: number): Graphics {
  const g = new Graphics();
  plant(g, 0, 0);
  g.position.set(x * T, y * T);
  g.zIndex = y * T;
  return g;
}

/** What is hung on the wall of a room: a board, a poster or a row of screens that tells what the room is for. */
export function drawWallArt(g: Graphics, room: Room): void {
  const y = room.lower ? 14 * T + 7 : 7;
  const x = room.x0 * T + 14;
  const frame = (fx: number, fw: number, fh: number, fill: number, edge = 0x1f2937) => g.rect(fx, y, fw, fh).fill(fill).stroke({ width: 1.6, color: edge });
  switch (room.zone) {
    case 'code':
      frame(x, 80, 18, 0xf8fafc);
      for (let i = 0; i < 3; i++) g.rect(x + 5, y + 4 + i * 4, 18 + (i % 2) * 16, 1.6).fill(i === 1 ? 0xf472b6 : 0x22d3ee);
      g.rect(x + 100, y, 36, 18).fill(0x111827).stroke({ width: 1.4, color: 0x22d3ee });
      g.moveTo(x + 106, y + 9).lineTo(x + 112, y + 5).lineTo(x + 112, y + 13).lineTo(x + 106, y + 9).stroke({ width: 1.2, color: 0x4ade80 });
      break;
    case 'data':
      frame(x, 110, 18, 0x0f172a, 0x38bdf8);
      for (const [i, bh] of [[0, 6], [1, 11], [2, 8], [3, 14], [4, 10], [5, 15], [6, 9]] as const) g.rect(x + 6 + i * 14, y + 16 - bh, 9, bh).fill(i % 2 ? 0x38bdf8 : 0xfb923c);
      break;
    case 'research':
      frame(x + 60, 60, 18, 0xdbeafe, 0x92400e);
      g.ellipse(x + 76, y + 9, 6, 5).fill(0x4ade80);
      g.ellipse(x + 100, y + 10, 8, 4).fill(0x4ade80);
      g.circle(x + 6, y + 9, 9).fill(0xfdf4ff).stroke({ width: 1.6, color: 0x92400e });
      g.moveTo(x + 6, y + 9).lineTo(x + 6, y + 3).moveTo(x + 6, y + 9).lineTo(x + 11, y + 11).stroke({ width: 1.2, color: 0x1e1b4b });
      break;
    case 'writing':
      frame(x, 60, 18, 0xc08457, 0x78350f);
      [[4, 3, 0xfde047], [20, 6, 0xf9a8d4], [36, 3, 0x86efac], [46, 7, 0xbae6fd]].forEach(([dx, dy, c]) => g.rect(x + (dx as number), y + (dy as number), 9, 8).fill(c as number));
      break;
    case 'qa':
      frame(x, 70, 18, 0xf8fafc);
      for (let i = 0; i < 3; i++) {
        g.moveTo(x + 5, y + 4 + i * 5).lineTo(x + 7, y + 7 + i * 5).lineTo(x + 11, y + 2 + i * 5).stroke({ width: 1.4, color: 0x16a34a });
        g.rect(x + 16, y + 4 + i * 5, 40, 1.4).fill(0x94a3b8);
      }
      break;
    case 'security':
      for (let i = 0; i < 4; i++) {
        g.rect(x + i * 24, y, 20, 18).fill(0x0b1220).stroke({ width: 1.4, color: 0x475569 });
        g.rect(x + i * 24 + 3, y + 3, 14, 12).fill({ color: 0x15803d, alpha: 0.5 });
        g.circle(x + i * 24 + 14, y + 6, 1.6).fill(0xef4444);
      }
      break;
    case 'design':
      [0xec4899, 0x22d3ee, 0xfbbf24, 0x4ade80, 0x7c3aed, 0xef4444].forEach((c, i) => g.rect(x + i * 14, y, 12, 18).fill(c).stroke({ width: 1, color: 0x1e1b4b, alpha: 0.6 }));
      frame(x + 96, 34, 18, 0xfff7ed, 0xc2410c);
      g.circle(x + 113, y + 9, 5).fill(0xfb7185);
      break;
    case 'prompt':
      // A board of sticky notes and an idea bulb
      frame(x, 90, 18, 0xf5f3ff, 0x6d28d9);
      [[6, 3, 0xfde047], [24, 6, 0xf9a8d4], [42, 3, 0x86efac], [60, 6, 0xbae6fd]].forEach(([dx, dy, c]) => g.rect(x + (dx as number), y + (dy as number), 10, 9).fill(c as number));
      g.circle(x + 112, y + 9, 8).fill({ color: 0xfde047, alpha: 0.8 }).stroke({ width: 1.6, color: 0xb45309 });
      break;
    case 'wardrobe':
      // Glass panels, like the ones beside the entrance door
      for (let i = 0; i < 3; i++) {
        g.rect(x + 8 + i * 38, y + 2, 26, 15).fill({ color: 0x38bdf8, alpha: 0.55 }).stroke({ width: 2, color: 0x1e3a5f });
        g.rect(x + 12 + i * 38, y + 5, 6, 9).fill({ color: 0xffffff, alpha: 0.25 });
      }
      break;
    default:
      break;
  }
}
