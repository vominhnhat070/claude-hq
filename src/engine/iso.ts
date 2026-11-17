export const TILE_W = 128;
export const TILE_H = 64;

export interface Point {
  x: number;
  y: number;
}

/** Grid cell (gx, gy) -> screen position of that cell's top corner. */
export function gridToScreen(gx: number, gy: number): Point {
  return { x: ((gx - gy) * TILE_W) / 2, y: ((gx + gy) * TILE_H) / 2 };
}

export function screenToGrid(x: number, y: number): Point {
  const a = x / (TILE_W / 2);
  const b = y / (TILE_H / 2);
  return { x: (a + b) / 2, y: (b - a) / 2 };
}

/** Bigger = nearer to the viewer = drawn later. */
export const depthOf = (gx: number, gy: number): number => gx + gy;
