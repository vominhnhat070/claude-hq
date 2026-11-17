/** Blends two 0xRRGGBB colours: k = 0 gives a, k = 1 gives b. */
export function mix(a: number, b: number, k: number): number {
  const t = Math.min(1, Math.max(0, k));
  const ch = (shift: number): number => {
    const x = (a >> shift) & 0xff;
    const y = (b >> shift) & 0xff;
    return Math.round(x + (y - x) * t);
  };
  return (ch(16) << 16) | (ch(8) << 8) | ch(0);
}

export const darken = (c: number, k: number): number => mix(c, 0x1e1b4b, k);
export const lighten = (c: number, k: number): number => mix(c, 0xffffff, k);
