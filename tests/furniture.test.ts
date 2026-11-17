import { describe, it, expect } from 'vitest';
import { buildGrid, findPath } from '../src/engine/path';
import { HOLOS, OBSTACLES, PIECES } from '../src/scene/furniture';
import { GRID_SIZE, SLOTS, ZONES, zoneCenter } from '../src/scene/zones';
import type { Zone } from '../shared/roles';

const grid = buildGrid(GRID_SIZE, OBSTACLES);

/** Cells reachable on foot from a start cell, moving up, down, left and right. */
function reachable(from: [number, number]): Set<string> {
  const seen = new Set<string>([from.join(',')]);
  const queue: Array<[number, number]> = [from];
  while (queue.length > 0) {
    const [x, y] = queue.pop() as [number, number];
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]] as const) {
      const nx = x + dx;
      const ny = y + dy;
      if (nx < 0 || ny < 0 || nx >= GRID_SIZE || ny >= GRID_SIZE || grid[ny]?.[nx] || seen.has(`${nx},${ny}`)) continue;
      seen.add(`${nx},${ny}`);
      queue.push([nx, ny]);
    }
  }
  return seen;
}

describe('office furniture', () => {
  it('stays on the floor', () => {
    for (const piece of PIECES) {
      expect(piece.gx, 'gx').toBeGreaterThanOrEqual(0);
      expect(piece.gy, 'gy').toBeGreaterThanOrEqual(0);
      expect(piece.gx + piece.w, 'right edge').toBeLessThanOrEqual(GRID_SIZE);
      expect(piece.gy + piece.d, 'back edge').toBeLessThanOrEqual(GRID_SIZE);
    }
    for (const h of HOLOS) {
      expect(h.gx).toBeGreaterThan(0);
      expect(h.gx).toBeLessThan(GRID_SIZE);
    }
  });

  it('leaves most of the floor free to walk on', () => {
    const free = grid.flat().filter((cell) => !cell).length;
    expect(free).toBeGreaterThan(GRID_SIZE * GRID_SIZE * 0.7);
  });

  it('leaves no pocket of floor that cannot be reached from the wardrobe door', () => {
    const start: [number, number] = [2, 6];
    expect(grid[6]?.[2]).toBe(false);
    const seen = reachable(start);
    const free = grid.flat().filter((cell) => !cell).length;
    expect(seen.size).toBe(free);
  });

  it('plans every walk from the wardrobe door to every standing spot without crossing furniture', () => {
    const start = { x: 1.0, y: 6.3 };
    for (const zone of Object.keys(ZONES) as Zone[]) {
      const c = zoneCenter(zone);
      for (const [dx, dy] of SLOTS) {
        const path = findPath(grid, start, { x: c.x + dx, y: c.y + dy });
        expect(path.length, `${zone} ${dx},${dy}`).toBeGreaterThan(0);
        let prev = start;
        for (const point of path) {
          for (let i = 1; i <= 60; i++) {
            const x = prev.x + ((point.x - prev.x) * i) / 60;
            const y = prev.y + ((point.y - prev.y) * i) / 60;
            expect(grid[Math.floor(y)]?.[Math.floor(x)], `${zone} ${dx},${dy} at ${x.toFixed(2)},${y.toFixed(2)}`).toBe(false);
          }
          prev = point;
        }
      }
    }
  });

  it('lets an agent reach every room', () => {
    const seen = reachable([2, 6]);
    for (const zone of Object.keys(ZONES) as Zone[]) {
      const c = zoneCenter(zone);
      // The centre may hold a desk; some free cell within two cells of it must be reachable.
      let ok = false;
      for (let dy = -2; dy <= 2; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          if (seen.has(`${Math.floor(c.x) + dx},${Math.floor(c.y) + dy}`)) ok = true;
        }
      }
      expect(ok, zone).toBe(true);
    }
  });
});
