import { describe, it, expect, vi, afterEach } from 'vitest';
import { PermissionBroker } from '../server/permissions';

afterEach(() => vi.useRealTimers());

describe('PermissionBroker', () => {
  it('waits until the request is resolved', async () => {
    const b = new PermissionBroker();
    const p = b.ask('r1');
    expect(b.has('r1')).toBe(true);
    expect(b.resolve('r1', true)).toBe(true);
    await expect(p).resolves.toBe(true);
    expect(b.has('r1')).toBe(false);
  });

  it('carries a denial', async () => {
    const b = new PermissionBroker();
    const p = b.ask('r1');
    b.resolve('r1', false);
    await expect(p).resolves.toBe(false);
  });

  it('refuses unknown or already answered ids', () => {
    const b = new PermissionBroker();
    expect(b.resolve('nope', true)).toBe(false);
    b.ask('r1');
    expect(b.resolve('r1', true)).toBe(true);
    expect(b.resolve('r1', true)).toBe(false);
  });

  it('denies automatically after the timeout', async () => {
    vi.useFakeTimers();
    const b = new PermissionBroker();
    const p = b.ask('r1', 1000);
    vi.advanceTimersByTime(1000);
    await expect(p).resolves.toBe(false);
    expect(b.has('r1')).toBe(false);
  });

  it('cancelAll denies everything that is waiting', async () => {
    const b = new PermissionBroker();
    const ps = [b.ask('a'), b.ask('b')];
    b.cancelAll();
    await expect(Promise.all(ps)).resolves.toEqual([false, false]);
  });
});
