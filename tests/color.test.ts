import { describe, it, expect } from 'vitest';
import { darken, lighten, mix } from '../src/scene/color';

describe('colour helpers', () => {
  it('returns the ends of the blend unchanged', () => {
    expect(mix(0x112233, 0xffffff, 0)).toBe(0x112233);
    expect(mix(0x112233, 0xffffff, 1)).toBe(0xffffff);
  });

  it('blends each channel halfway', () => {
    expect(mix(0x000000, 0xfefefe, 0.5)).toBe(0x7f7f7f);
  });

  it('clamps k outside 0..1', () => {
    expect(mix(0x102030, 0xffffff, -3)).toBe(0x102030);
    expect(mix(0x102030, 0xffffff, 9)).toBe(0xffffff);
  });

  it('lighten raises and darken lowers the brightness', () => {
    const sum = (c: number) => (c >> 16) + ((c >> 8) & 0xff) + (c & 0xff);
    expect(sum(lighten(0x808080, 0.4))).toBeGreaterThan(sum(0x808080));
    expect(sum(darken(0x808080, 0.4))).toBeLessThan(sum(0x808080));
  });
});
