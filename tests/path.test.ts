import { describe, it, expect } from 'vitest';
import { buildGrid, findPath, type Rect } from '../src/engine/path';

const SIZE = 12;
const wall = (gx: number, gy: number, w: number, d: number): Rect => ({ gx, gy, w, d });

/** Every waypoint must be on a free cell and consecutive waypoints must not cut through a blocked cell. */
function walkable(blocked: boolean[][], from: { x: number; y: number }, path: { x: number; y: number }[]): boolean {
  let prev = from;
  for (const p of path) {
    const steps = 40;
    for (let i = 0; i <= steps; i++) {
      const x = prev.x + ((p.x - prev.x) * i) / steps;
      const y = prev.y + ((p.y - prev.y) * i) / steps;
      const cx = Math.min(SIZE - 1, Math.floor(x));
      const cy = Math.min(SIZE - 1, Math.floor(y));
      if (blocked[cy]?.[cx]) return false;
    }
    prev = p;
  }
  return true;
}

describe('buildGrid', () => {
  it('blocks every cell a piece of furniture overlaps', () => {
    const g = buildGrid(SIZE, [wall(2.2, 3.1, 1.5, 0.6)]);
    expect(g[3]?.[2]).toBe(true);
    expect(g[3]?.[3]).toBe(true);
    expect(g[3]?.[4]).toBe(false);
    expect(g[2]?.[2]).toBe(false);
    expect(g[4]?.[2]).toBe(false);
  });

  it('ignores a piece that only touches the edge of a cell, and clips pieces that leave the floor', () => {
    const g = buildGrid(SIZE, [wall(1, 1, 1, 1), wall(11.5, 11.5, 3, 3)]);
    expect(g[1]?.[1]).toBe(true);
    expect(g[1]?.[2]).toBe(false);
    expect(g[2]?.[1]).toBe(false);
    expect(g[11]?.[11]).toBe(true);
  });
});

describe('a wide, low floor', () => {
  it('has the requested number of columns and rows and finds a way round a wall', () => {
    const g = buildGrid({ w: 30, h: 8 }, [wall(10, 0, 1, 6)]);
    expect(g.length).toBe(8);
    expect(g[0]?.length).toBe(30);
    const path = findPath(g, { x: 2.5, y: 2.5 }, { x: 25.5, y: 2.5 });
    expect(path[path.length - 1]).toEqual({ x: 25.5, y: 2.5 });
    expect(path.length).toBeGreaterThan(1);
  });
});

describe('findPath', () => {
  const open = buildGrid(SIZE, []);

  it('goes straight when nothing is in the way', () => {
    expect(findPath(open, { x: 1.5, y: 1.5 }, { x: 9.5, y: 6.5 })).toEqual([{ x: 9.5, y: 6.5 }]);
  });

  it('is empty when the agent is already there', () => {
    expect(findPath(open, { x: 3.5, y: 3.5 }, { x: 3.5, y: 3.5 })).toEqual([]);
  });

  it('walks around a wall instead of through it', () => {
    const blocked = buildGrid(SIZE, [wall(5, 0, 1, 9)]);
    const from = { x: 2.5, y: 4.5 };
    const to = { x: 8.5, y: 4.5 };
    const path = findPath(blocked, from, to);
    expect(path.length).toBeGreaterThan(1);
    expect(path[path.length - 1]).toEqual(to);
    expect(walkable(blocked, from, path)).toBe(true);
  });

  it('does not squeeze diagonally between two pieces that touch at a corner', () => {
    const blocked = buildGrid(SIZE, [wall(5, 4, 1, 1), wall(6, 5, 1, 1)]);
    const from = { x: 5.5, y: 5.5 };
    const to = { x: 6.5, y: 4.5 };
    const path = findPath(blocked, from, to);
    expect(walkable(blocked, from, path)).toBe(true);
  });

  it('ends on the nearest free spot when the goal is inside furniture', () => {
    const blocked = buildGrid(SIZE, [wall(6, 6, 2, 2)]);
    const path = findPath(blocked, { x: 1.5, y: 1.5 }, { x: 6.5, y: 6.5 });
    const end = path[path.length - 1];
    expect(end).toBeDefined();
    const cell = blocked[Math.floor(end?.y ?? 0)]?.[Math.floor(end?.x ?? 0)];
    expect(cell).toBe(false);
    expect(Math.hypot((end?.x ?? 0) - 6.5, (end?.y ?? 0) - 6.5)).toBeLessThan(2.2);
  });

  it('can leave a spot that is inside furniture', () => {
    const blocked = buildGrid(SIZE, [wall(2, 2, 2, 2)]);
    const from = { x: 2.5, y: 2.5 };
    const to = { x: 9.5, y: 9.5 };
    const path = findPath(blocked, from, to);
    expect(path[path.length - 1]).toEqual(to);
  });

  it('falls back to a straight line when the goal cannot be reached', () => {
    const blocked = buildGrid(SIZE, [wall(0, 5, 12, 1)]);
    const path = findPath(blocked, { x: 2.5, y: 2.5 }, { x: 2.5, y: 9.5 });
    expect(path).toEqual([{ x: 2.5, y: 9.5 }]);
  });

  it('keeps targets inside the floor and returns the same path every time', () => {
    const blocked = buildGrid(SIZE, [wall(5, 0, 1, 9)]);
    const a = findPath(blocked, { x: 2.5, y: 4.5 }, { x: 99, y: -5 });
    const b = findPath(blocked, { x: 2.5, y: 4.5 }, { x: 99, y: -5 });
    expect(a).toEqual(b);
    for (const p of a) {
      expect(p.x).toBeGreaterThanOrEqual(0);
      expect(p.x).toBeLessThanOrEqual(SIZE);
      expect(p.y).toBeGreaterThanOrEqual(0);
      expect(p.y).toBeLessThanOrEqual(SIZE);
    }
  });

  it('drops waypoints that lie on a straight line', () => {
    const blocked = buildGrid(SIZE, [wall(5, 0, 1, 9)]);
    const path = findPath(blocked, { x: 2.5, y: 4.5 }, { x: 8.5, y: 4.5 });
    expect(path.length).toBeLessThanOrEqual(4);
  });
});
