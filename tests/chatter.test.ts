import { describe, it, expect } from 'vitest';
import { casualTalk, congratsTalk, doneTalk, errorTalk, handoffTalk, helpTalk } from '../src/agents/chatter';

const seeds = [0, 0.13, 0.5, 0.77, 0.999];
const all = (): string[] =>
  seeds.flatMap((s) => {
    const r = () => s;
    return [...handoffTalk('Lan', r), doneTalk(r), congratsTalk('Lan', r), errorTalk(r), helpTalk('Lan', r), ...casualTalk(r)];
  });

describe('chatter', () => {
  it('always gives short, finished sentences that fit in a speech bubble', () => {
    for (const line of all()) {
      expect(line.length, line).toBeGreaterThan(3);
      expect(line.length, line).toBeLessThanOrEqual(40);
      expect(line, line).not.toMatch(/undefined|\{|\$/);
    }
  });

  it('addresses the coworker by name', () => {
    const [ask] = handoffTalk('Lan', () => 0);
    expect(ask).toContain('Lan');
    expect(helpTalk('Minh', () => 0)).toContain('Minh');
  });

  it('small talk comes as a line and an answer', () => {
    const [a, b] = casualTalk(() => 0.4);
    expect(a).not.toBe(b);
  });
});
