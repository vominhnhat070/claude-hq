import { describe, it, expect } from 'vitest';
import { decodeText, formatCountdown, riskOf, tickerLine } from '../src/ui/format';
import type { AgentEvent } from '../shared/events';

const labelOf = (id: string) => (id === 'a1' ? 'CODER' : id === 'a2' ? 'QA' : id);

describe('tickerLine', () => {
  it('describes each kind of event in a short line with a tone', () => {
    const base = { ts: 1, agentId: 'a1' };
    const cases: Array<[AgentEvent, string, string]> = [
      [{ type: 'agent_started', ...base, role: 'coder', task: 'Build login' }, 'Build login', 'info'],
      [{ type: 'skill_invoked', ...base, skill: 'ecc:tdd-workflow' }, 'tdd-workflow', 'info'],
      [{ type: 'tool_call', ...base, tool: 'Write', summary: 'index.html' }, 'Write · index.html', 'tool'],
      [{ type: 'tool_call', ...base, tool: 'Bash' }, 'Bash', 'tool'],
      [{ type: 'permission_request', ...base, requestId: 'r', tool: 'Bash', summary: 'x' }, 'approval', 'warn'],
      [{ type: 'agent_done', ...base }, 'done', 'ok'],
      [{ type: 'agent_error', ...base, message: 'boom' }, 'boom', 'error'],
      [{ type: 'usage', ...base, inputTokens: 1, outputTokens: 1, costUsd: 0.256 }, '$0.26', 'info'],
    ];
    for (const [e, text, tone] of cases) {
      const l = tickerLine(e, labelOf);
      expect(l.text, e.type).toContain(text);
      expect(l.tone, e.type).toBe(tone);
      expect(l.label, e.type).toBe('CODER');
    }
  });

  it('names both sides of a handoff', () => {
    const l = tickerLine({ type: 'handoff', ts: 1, fromAgentId: 'a1', toAgentId: 'a2' }, labelOf);
    expect(l.label).toBe('CODER');
    expect(l.text).toContain('QA');
  });

  it('keeps long text short', () => {
    const l = tickerLine({ type: 'agent_error', ts: 1, agentId: 'a1', message: 'x'.repeat(500) }, labelOf);
    expect(l.text.length).toBeLessThanOrEqual(70);
  });
});

describe('riskOf', () => {
  it('sorts tools into read, write, run and other', () => {
    expect(riskOf('Read').level).toBe('read');
    expect(riskOf('Grep').level).toBe('read');
    expect(riskOf('Write').level).toBe('write');
    expect(riskOf('Edit').level).toBe('write');
    expect(riskOf('Bash').level).toBe('run');
    expect(riskOf('PowerShell').level).toBe('run');
    expect(riskOf('WebFetch').level).toBe('other');
  });

  it('gives every level its own colour and a label', () => {
    const tools = ['Read', 'Write', 'Bash', 'X'];
    expect(new Set(tools.map((t) => riskOf(t).color)).size).toBe(4);
    for (const t of tools) expect(riskOf(t).label.length).toBeGreaterThan(0);
  });
});

describe('decodeText', () => {
  it('shows the final text at the end and keeps spaces and length while scrambling', () => {
    expect(decodeText('ACCESS REQUEST', 1)).toBe('ACCESS REQUEST');
    const mid = decodeText('ACCESS REQUEST', 0.4);
    expect(mid).toHaveLength('ACCESS REQUEST'.length);
    expect(mid[6]).toBe(' ');
    expect(mid.startsWith('ACCES')).toBe(true);
    expect(mid).not.toBe('ACCESS REQUEST');
  });

  it('is repeatable for the same inputs', () => {
    expect(decodeText('HELLO WORLD', 0.3, 5)).toBe(decodeText('HELLO WORLD', 0.3, 5));
  });

  it('handles empty text and out-of-range progress', () => {
    expect(decodeText('', 0.5)).toBe('');
    expect(decodeText('abc', 2)).toBe('abc');
    expect(decodeText('abc', -1)).toHaveLength(3);
  });
});

describe('formatCountdown', () => {
  it('formats minutes and seconds and never goes below zero', () => {
    expect(formatCountdown(300_000)).toBe('5:00');
    expect(formatCountdown(59_400)).toBe('1:00');
    expect(formatCountdown(61_000)).toBe('1:01');
    expect(formatCountdown(-5)).toBe('0:00');
  });
});
