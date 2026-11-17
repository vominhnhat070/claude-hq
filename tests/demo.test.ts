import { describe, it, expect, vi, afterEach } from 'vitest';
import { buildDemoScript, playDemo } from '../server/demo';
import { createWorld, reduceWorld, systemHealth } from '../shared/world';
import { parseEvent, type AgentEvent } from '../shared/events';

afterEach(() => vi.useRealTimers());

describe('demo script', () => {
  const script = buildDemoScript();

  it('is sorted by time and its events carry that time', () => {
    const times = script.map((s) => s.at);
    expect(times).toEqual([...times].sort((a, b) => a - b));
    for (const s of script) expect(s.event.ts).toBe(s.at);
  });

  it('only contains events that pass the schema', () => {
    for (const s of script) expect(parseEvent(s.event).ok, s.event.type).toBe(true);
  });

  it('is accepted by every rule of the world', () => {
    let world = createWorld();
    for (const s of script) {
      const r = reduceWorld(world, s.event);
      expect(r.accepted, `${s.event.type} @${s.at}: ${r.reason}`).toBe(true);
      world = r.world;
    }
  });

  it('shows six agents, an error with alert lighting and a handoff, and never changes anyone\'s role', () => {
    const kinds = new Set(script.map((s) => s.event.type));
    expect(kinds.has('role_changed')).toBe(false);
    for (const k of ['agent_error', 'handoff', 'tool_call', 'waiting', 'usage', 'skill_invoked', 'agent_done', 'permission_request']) {
      expect(kinds.has(k as AgentEvent['type']), k).toBe(true);
    }
    const agents = new Set(script.flatMap((s) => ('agentId' in s.event ? [s.event.agentId] : [])));
    expect(agents.size).toBeGreaterThanOrEqual(6);

    let world = createWorld();
    let sawAlert = false;
    for (const s of script) {
      world = reduceWorld(world, s.event).world;
      if (systemHealth(world) === 'alert') sawAlert = true;
    }
    expect(sawAlert).toBe(true);
    expect(systemHealth(world)).toBe('ok');
  });
});

describe('playDemo', () => {
  it('publishes events at their scheduled time, shifted to now, and can be cancelled', () => {
    vi.useFakeTimers();
    vi.setSystemTime(1_000_000);
    const seen: AgentEvent[] = [];
    const stop = playDemo((e) => seen.push(e), { speed: 1 });
    vi.advanceTimersByTime(0);
    expect(seen.length).toBeGreaterThan(0);
    expect(seen[0]!.ts).toBe(1_000_000);

    const before = seen.length;
    stop();
    vi.advanceTimersByTime(60_000);
    expect(seen.length).toBe(before);
  });

  it('plays faster with a higher speed and calls onEnd when finished', () => {
    vi.useFakeTimers();
    const seen: AgentEvent[] = [];
    let ended = false;
    const total = buildDemoScript().at(-1)!.at;
    playDemo((e) => seen.push(e), { speed: 10, onEnd: () => (ended = true) });
    vi.advanceTimersByTime(total / 10 + 50);
    expect(seen.length).toBe(buildDemoScript().length);
    expect(ended).toBe(true);
  });
});
