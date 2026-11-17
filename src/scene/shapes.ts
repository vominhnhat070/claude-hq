import type { Graphics } from 'pixi.js';
import { darken, lighten } from './color';
import { TILE } from './layout';

/** Drawing helpers for the top-down office. All numbers are in pixels unless a name says tiles. */
export const T = TILE;

/** A repeatable random generator, so the decoration looks the same every time. */
export function mulberry32(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Something solid seen from above and a little from the front: a lit top, and a darker front face under it.
 * (x, y) is the top-left corner of the top surface; `lip` is the height of the front face.
 */
export function slab(g: Graphics, x: number, y: number, w: number, h: number, top: number, front: number, lip = 6): void {
  g.rect(x, y + h, w, lip).fill(front);
  g.rect(x, y + h + lip - 2, w, 2).fill({ color: 0x000000, alpha: 0.2 });
  g.rect(x, y, w, h).fill(top);
  g.rect(x, y, w, 2).fill({ color: 0xffffff, alpha: 0.32 });
  g.rect(x, y, 2, h).fill({ color: 0xffffff, alpha: 0.14 });
  g.rect(x + w - 2, y, 2, h).fill({ color: 0x000000, alpha: 0.12 });
  g.rect(x, y, w, h + lip).stroke({ width: 1, color: darken(front, 0.45), alpha: 0.85 });
}

/** A soft dark patch on the floor under and just behind something. */
export function shade(g: Graphics, x: number, y: number, w: number, h: number): void {
  g.rect(x + 3, y + 4, w, h).fill({ color: 0x000000, alpha: 0.16 });
  g.rect(x + 1, y + 2, w + 2, h + 2).fill({ color: 0x000000, alpha: 0.12 });
}

/** A monitor facing the viewer: dark frame, a stand and a dark screen. Returns the screen rectangle. */
export function monitor(g: Graphics, x: number, y: number, w = 34, h = 20): { x: number; y: number; w: number; h: number } {
  g.rect(x + w / 2 - 4, y + h, 8, 4).fill(0x111827);
  g.rect(x + w / 2 - 9, y + h + 3, 18, 3).fill(0x1f2937);
  g.rect(x, y, w, h).fill(0x1f2937).stroke({ width: 1, color: 0x0b0f19 });
  g.rect(x + 2, y + 2, w - 4, h - 4).fill(0x0b1220);
  g.rect(x, y, w, 1.5).fill({ color: 0xffffff, alpha: 0.2 });
  return { x: x + 2, y: y + 2, w: w - 4, h: h - 4 };
}

/** A round pot with leaves seen from above; (cx, cy) is the centre of the pot's base. */
export function plant(g: Graphics, cx: number, cy: number, scale = 1): void {
  const s = scale;
  g.ellipse(cx + 2, cy + 3, 10 * s, 5 * s).fill({ color: 0x000000, alpha: 0.2 });
  g.roundRect(cx - 7 * s, cy - 8 * s, 14 * s, 11 * s, 2).fill(0xa8552b).stroke({ width: 1, color: 0x5c2d14 });
  g.rect(cx - 7 * s, cy - 8 * s, 14 * s, 2).fill({ color: 0xffffff, alpha: 0.2 });
  const leaves: Array<[number, number, number, number]> = [
    [0, -22, 8, 0x2f9e44], [-9, -15, 7, 0x37b24d], [9, -15, 7, 0x2b8a3e], [-4, -28, 6, 0x51cf66], [5, -26, 6, 0x37b24d], [0, -16, 7, 0x40c057],
  ];
  for (const [dx, dy, r, c] of leaves) {
    g.ellipse(cx + dx * s, cy + dy * s, r * s, r * s * 0.85).fill(c).stroke({ width: 0.8, color: darken(c, 0.5), alpha: 0.7 });
    g.ellipse(cx + dx * s - 2 * s, cy + dy * s - 2 * s, r * s * 0.4, r * s * 0.3).fill({ color: lighten(c, 0.5), alpha: 0.7 });
  }
}

/** A chair seen from above: a seat cushion and a backrest on the south side. */
export function chair(g: Graphics, color = 0x2a303d): void {
  g.ellipse(0, 2, 13, 5).fill({ color: 0x000000, alpha: 0.22 });
  g.roundRect(-11, 0, 22, 9, 4).fill(darken(color, 0.25)).stroke({ width: 1, color: 0x0b0f19 });
  g.roundRect(-10, -9, 20, 12, 5).fill(color).stroke({ width: 1, color: 0x0b0f19 });
  g.rect(-8, -8, 16, 2).fill({ color: 0xffffff, alpha: 0.16 });
}

/** Little bricks on a rectangle of wall. */
export function bricks(g: Graphics, x: number, y: number, w: number, h: number, base: number, rand: () => number): void {
  g.rect(x, y, w, h).fill(base);
  const rowH = 7;
  for (let r = 0; r * rowH < h; r++) {
    const yy = y + r * rowH;
    g.rect(x, yy, w, 1).fill({ color: darken(base, 0.55), alpha: 0.7 });
    const off = r % 2 === 0 ? 0 : 8;
    for (let bx = x - off; bx < x + w; bx += 16) {
      if (bx > x) g.rect(bx, yy, 1, rowH).fill({ color: darken(base, 0.55), alpha: 0.7 });
      const tint = rand();
      if (tint < 0.3) g.rect(Math.max(x, bx + 1), yy + 1, Math.min(15, x + w - Math.max(x, bx + 1)), rowH - 1).fill({ color: tint < 0.15 ? 0xffffff : 0x000000, alpha: 0.07 });
    }
  }
}
