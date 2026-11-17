import { describe, it, expect } from 'vitest';
import { gridToScreen, screenToGrid, depthOf, TILE_W, TILE_H } from '../src/engine/iso';
import { ZONES, GRID_SIZE, zoneCenter } from '../src/scene/zones';
import { ROLE_INFO, ROLES } from '../shared/roles';

describe('iso', () => {
  it('puts the grid origin at the screen origin and steps diagonally', () => {
    expect(gridToScreen(0, 0)).toEqual({ x: 0, y: 0 });
    expect(gridToScreen(1, 0)).toEqual({ x: TILE_W / 2, y: TILE_H / 2 });
    expect(gridToScreen(0, 1)).toEqual({ x: -TILE_W / 2, y: TILE_H / 2 });
  });

  it('screenToGrid is the inverse of gridToScreen', () => {
    for (const [gx, gy] of [[0, 0], [3, 7], [11.5, 2.25]] as const) {
      const p = gridToScreen(gx, gy);
      const g = screenToGrid(p.x, p.y);
      expect(g.x).toBeCloseTo(gx);
      expect(g.y).toBeCloseTo(gy);
    }
  });

  it('things further down-right are drawn in front', () => {
    expect(depthOf(5, 5)).toBeGreaterThan(depthOf(2, 3));
  });
});

describe('zones', () => {
  const rects = Object.entries(ZONES);

  it('has a zone for every zone name used by the roles, plus the wardrobe', () => {
    for (const r of ROLES) expect(ZONES[ROLE_INFO[r].zone], r).toBeDefined();
    expect(ZONES.wardrobe).toBeDefined();
  });

  it('stays inside the grid', () => {
    for (const [name, z] of rects) {
      expect(z.gx, name).toBeGreaterThanOrEqual(0);
      expect(z.gy, name).toBeGreaterThanOrEqual(0);
      expect(z.gx + z.w, name).toBeLessThanOrEqual(GRID_SIZE);
      expect(z.gy + z.h, name).toBeLessThanOrEqual(GRID_SIZE);
    }
  });

  it('never overlaps', () => {
    for (const [a, za] of rects) {
      for (const [b, zb] of rects) {
        if (a >= b) continue;
        const overlap = za.gx < zb.gx + zb.w && zb.gx < za.gx + za.w && za.gy < zb.gy + zb.h && zb.gy < za.gy + za.h;
        expect(overlap, `${a} / ${b}`).toBe(false);
      }
    }
  });

  it('zoneCenter is the middle of the rectangle', () => {
    const z = ZONES.code;
    expect(zoneCenter('code')).toEqual({ x: z.gx + z.w / 2, y: z.gy + z.h / 2 });
  });
});
