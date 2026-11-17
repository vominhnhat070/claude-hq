import { describe, it, expect } from 'vitest';
import { buildGrid, findPath } from '../src/engine/path';
import { BREAK_SPOTS, FURNITURE, MAP_H, MAP_W, OBSTACLES, OVERFLOW, ROOMS, WALLS, WARDROBE_SPOT } from '../src/scene/layout';

const grid = buildGrid({ w: MAP_W, h: MAP_H }, OBSTACLES);
const free = (x: number, y: number) => grid[Math.floor(y)]?.[Math.floor(x)] === false;

/** Cells reachable on foot from a start cell, moving up, down, left and right. */
function reachable(from: [number, number]): Set<string> {
  const seen = new Set<string>([from.join(',')]);
  const queue: Array<[number, number]> = [from];
  while (queue.length > 0) {
    const [x, y] = queue.pop() as [number, number];
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]] as const) {
      const nx = x + dx;
      const ny = y + dy;
      if (nx < 0 || ny < 0 || nx >= MAP_W || ny >= MAP_H || grid[ny]?.[nx] || seen.has(`${nx},${ny}`)) continue;
      seen.add(`${nx},${ny}`);
      queue.push([nx, ny]);
    }
  }
  return seen;
}

describe('office layout (seen from above)', () => {
  it('keeps every wall and piece of furniture on the map', () => {
    for (const r of [...WALLS, ...FURNITURE]) {
      expect(r.gx).toBeGreaterThanOrEqual(0);
      expect(r.gy).toBeGreaterThanOrEqual(0);
      expect(r.gx + r.w).toBeLessThanOrEqual(MAP_W);
      expect(r.gy + r.d).toBeLessThanOrEqual(MAP_H);
    }
  });

  it('puts every seat, approach and break spot on free floor', () => {
    for (const [zone, r] of Object.entries(ROOMS)) {
      expect(free(r.seat.x, r.seat.y), `${zone} seat`).toBe(true);
      expect(free(r.approach.x, r.approach.y), `${zone} approach`).toBe(true);
    }
    BREAK_SPOTS.forEach((s, i) => expect(free(s.x, s.y), `break spot ${i}`).toBe(true));
    expect(free(WARDROBE_SPOT.x, WARDROBE_SPOT.y)).toBe(true);
  });

  it('leaves no pocket of floor that cannot be reached from the corridor', () => {
    const seen = reachable([20, 11]);
    const freeCells = grid.flat().filter((cell) => !cell).length;
    expect(seen.size).toBe(freeCells);
  });

  it('lets an agent walk from the wardrobe to every desk, every café spot and the standing spots', () => {
    const start = WARDROBE_SPOT;
    const targets = [
      ...Object.values(ROOMS).map((r) => r.approach),
      ...Object.values(ROOMS).map((r) => r.seat),
      ...BREAK_SPOTS,
      ...Object.values(ROOMS).flatMap((r) => OVERFLOW.map((o) => ({ x: r.approach.x + o.x, y: r.approach.y + o.y }))).filter((p) => free(p.x, p.y)),
    ];
    for (const goal of targets) {
      const path = findPath(grid, start, goal);
      let prev = start;
      for (const point of path) {
        for (let i = 1; i <= 40; i++) {
          const x = prev.x + ((point.x - prev.x) * i) / 40;
          const y = prev.y + ((point.y - prev.y) * i) / 40;
          expect(grid[Math.floor(y)]?.[Math.floor(x)], `to ${goal.x},${goal.y} at ${x.toFixed(2)},${y.toFixed(2)}`).toBe(false);
        }
        prev = point;
      }
      expect(path[path.length - 1]).toBeDefined();
    }
  });

  it('keeps the middle of the corridor passable on both sides of the command desk', () => {
    expect(free(26, 9.5)).toBe(true);
    expect(free(26, 13.5)).toBe(true);
  });
});
