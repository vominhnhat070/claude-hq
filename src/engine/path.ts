export interface Rect {
  /** Top-left corner of the footprint, in grid cells. */
  gx: number;
  gy: number;
  /** Width along gx and depth along gy, in cells. */
  w: number;
  d: number;
}

export interface Pt {
  x: number;
  y: number;
}

const EPS = 1e-6;
const SAMPLE = 0.05;
/** Furniture must cover at least this much of a cell (in both directions) to block it. */
const MIN_OVERLAP = 0.2;

/** blocked[y][x] is true when furniture stands on that cell. A piece only blocks cells it overlaps with real area. */
export function buildGrid(size: number | { w: number; h: number }, rects: Rect[]): boolean[][] {
  const W = typeof size === 'number' ? size : size.w;
  const H = typeof size === 'number' ? size : size.h;
  const blocked = Array.from({ length: H }, () => Array.from({ length: W }, () => false));
  for (const r of rects) {
    const x0 = Math.max(0, Math.floor(r.gx + EPS));
    const x1 = Math.min(W - 1, Math.ceil(r.gx + r.w - EPS) - 1);
    const y0 = Math.max(0, Math.floor(r.gy + EPS));
    const y1 = Math.min(H - 1, Math.ceil(r.gy + r.d - EPS) - 1);
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        // A sliver of a few centimetres on the edge of a cell does not block it.
        const overlapX = Math.min(x + 1, r.gx + r.w) - Math.max(x, r.gx);
        const overlapY = Math.min(y + 1, r.gy + r.d) - Math.max(y, r.gy);
        if (overlapX >= MIN_OVERLAP && overlapY >= MIN_OVERLAP) (blocked[y] as boolean[])[x] = true;
      }
    }
  }
  return blocked;
}

const widthOf = (blocked: boolean[][]) => blocked[0]?.length ?? 0;
const cellX = (blocked: boolean[][], v: number) => Math.min(widthOf(blocked) - 1, Math.max(0, Math.floor(v)));
const cellY = (blocked: boolean[][], v: number) => Math.min(blocked.length - 1, Math.max(0, Math.floor(v)));

/** True when the straight segment crosses no blocked cell (the cell the walk starts in never counts). */
function clear(blocked: boolean[][], a: Pt, b: Pt): boolean {
  const sx = cellX(blocked, a.x);
  const sy = cellY(blocked, a.y);
  const steps = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / SAMPLE));
  let px = sx;
  let py = sy;
  for (let i = 0; i <= steps; i++) {
    const x = cellX(blocked, a.x + ((b.x - a.x) * i) / steps);
    const y = cellY(blocked, a.y + ((b.y - a.y) * i) / steps);
    if ((x !== sx || y !== sy) && blocked[y]?.[x]) return false;
    // Moving diagonally between two cells: like the search, never slip through a corner of furniture.
    if (x !== px && y !== py && (blocked[py]?.[x] || blocked[y]?.[px])) return false;
    px = x;
    py = y;
  }
  return true;
}

/** The free cell whose centre is nearest to p (ties: smaller y, then smaller x). */
function nearestFree(blocked: boolean[][], p: Pt): Pt | null {
  let best: Pt | null = null;
  let bestD = Infinity;
  blocked.forEach((row, y) =>
    row.forEach((b, x) => {
      if (b) return;
      const d = Math.hypot(x + 0.5 - p.x, y + 0.5 - p.y);
      if (d < bestD - EPS) {
        bestD = d;
        best = { x: x + 0.5, y: y + 0.5 };
      }
    }),
  );
  return best;
}

const DIRS: Array<[number, number]> = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];

/** A* over the cells (8 directions, never cutting a corner of furniture). Returns cell indexes from start to goal, or null. */
function search(blocked: boolean[][], start: [number, number], goal: [number, number]): Array<[number, number]> | null {
  const W = widthOf(blocked);
  const H = blocked.length;
  const idx = (x: number, y: number) => y * W + x;
  const g = new Map<number, number>([[idx(...start), 0]]);
  const from = new Map<number, number>();
  const open: Array<{ x: number; y: number; f: number; h: number; k: number }> = [];
  const heur = (x: number, y: number) => {
    const dx = Math.abs(x - goal[0]);
    const dy = Math.abs(y - goal[1]);
    return Math.max(dx, dy) + (Math.SQRT2 - 1) * Math.min(dx, dy);
  };
  open.push({ x: start[0], y: start[1], f: heur(...start), h: heur(...start), k: idx(...start) });
  const closed = new Set<number>();

  while (open.length > 0) {
    let bi = 0;
    for (let i = 1; i < open.length; i++) {
      const a = open[i] as (typeof open)[number];
      const b = open[bi] as (typeof open)[number];
      if (a.f < b.f - EPS || (Math.abs(a.f - b.f) <= EPS && (a.h < b.h - EPS || (Math.abs(a.h - b.h) <= EPS && a.k < b.k)))) bi = i;
    }
    const cur = open.splice(bi, 1)[0] as (typeof open)[number];
    const ck = idx(cur.x, cur.y);
    if (closed.has(ck)) continue;
    closed.add(ck);
    if (cur.x === goal[0] && cur.y === goal[1]) {
      const cells: Array<[number, number]> = [[cur.x, cur.y]];
      let k = ck;
      while (from.has(k)) {
        k = from.get(k) as number;
        cells.unshift([k % W, Math.floor(k / W)]);
      }
      return cells;
    }
    for (const [dx, dy] of DIRS) {
      const nx = cur.x + dx;
      const ny = cur.y + dy;
      if (nx < 0 || ny < 0 || nx >= W || ny >= H || blocked[ny]?.[nx]) continue;
      if (dx !== 0 && dy !== 0 && (blocked[cur.y]?.[nx] || blocked[ny]?.[cur.x])) continue;
      const nk = idx(nx, ny);
      const cost = (g.get(ck) as number) + (dx !== 0 && dy !== 0 ? Math.SQRT2 : 1);
      if (cost < (g.get(nk) ?? Infinity) - EPS) {
        g.set(nk, cost);
        from.set(nk, ck);
        open.push({ x: nx, y: ny, f: cost + heur(nx, ny), h: heur(nx, ny), k: nk });
      }
    }
  }
  return null;
}

/**
 * Waypoints (not including the start) for walking from one point to another around furniture.
 * The last waypoint is the goal itself, or the nearest free spot when the goal is inside furniture.
 * If there is no way round, the agent just walks straight so it never gets stuck.
 */
export function findPath(blocked: boolean[][], from: Pt, to: Pt): Pt[] {
  const W = widthOf(blocked);
  const H = blocked.length;
  const clampPt = (p: Pt): Pt => ({ x: Math.min(W - 1e-3, Math.max(0, p.x)), y: Math.min(H - 1e-3, Math.max(0, p.y)) });
  const start = clampPt(from);
  let goal = clampPt(to);
  if (blocked[cellY(blocked, goal.y)]?.[cellX(blocked, goal.x)]) goal = nearestFree(blocked, goal) ?? goal;
  if (Math.hypot(goal.x - start.x, goal.y - start.y) < 0.04) return [];
  if (clear(blocked, start, goal)) return [goal];

  const cells = search(blocked, [cellX(blocked, start.x), cellY(blocked, start.y)], [cellX(blocked, goal.x), cellY(blocked, goal.y)]);
  if (!cells) return [goal];

  const points: Pt[] = cells.slice(1, -1).map(([x, y]) => ({ x: x + 0.5, y: y + 0.5 }));
  points.push(goal);
  // String pulling: from where we stand, skip ahead to the furthest waypoint we can see.
  const out: Pt[] = [];
  let here = start;
  let i = 0;
  while (i < points.length) {
    let j = points.length - 1;
    while (j > i && !clear(blocked, here, points[j] as Pt)) j--;
    here = points[j] as Pt;
    out.push(here);
    i = j + 1;
  }
  return out;
}
