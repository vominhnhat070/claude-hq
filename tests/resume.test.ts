import { describe, it, expect } from 'vitest';
import type { AgentEvent } from '../shared/events';
import { buildResumePrompt, interruptedRun, isResumePrompt } from '../shared/resume';

const started = (agentId: string, role: AgentEvent extends infer E ? (E extends { role: infer R } ? R : never) : never, ts = 1): AgentEvent => ({ type: 'agent_started', ts, agentId, role, task: 't' });

describe('interruptedRun', () => {
  it('is false when nothing ran yet', () => {
    expect(interruptedRun([])).toBe(false);
  });

  it('is true when the orchestrator hit an error (usage limit, crash, Stop)', () => {
    const events: AgentEvent[] = [started('o', 'orchestrator'), { type: 'agent_error', ts: 2, agentId: 'o', message: "You've hit your 5-hour limit" }];
    expect(interruptedRun(events)).toBe(true);
  });

  it('is false when the orchestrator finished', () => {
    const events: AgentEvent[] = [started('o', 'orchestrator'), { type: 'agent_done', ts: 2, agentId: 'o' }];
    expect(interruptedRun(events)).toBe(false);
  });

  it('only looks at the newest run', () => {
    const events: AgentEvent[] = [
      started('o', 'orchestrator'),
      { type: 'agent_error', ts: 2, agentId: 'o', message: 'old' },
      started('o', 'orchestrator', 3),
      { type: 'agent_done', ts: 4, agentId: 'o' },
    ];
    expect(interruptedRun(events)).toBe(false);
  });

  it('a failing team member alone is not an interrupted run', () => {
    const events: AgentEvent[] = [started('o', 'orchestrator'), started('s', 'coder'), { type: 'agent_error', ts: 3, agentId: 's', message: 'x' }, { type: 'agent_done', ts: 4, agentId: 'o' }];
    expect(interruptedRun(events)).toBe(false);
  });
});

describe('isResumePrompt', () => {
  it('recognises the continue request and nothing else', () => {
    expect(isResumePrompt(buildResumePrompt('Làm trang web'))).toBe(true);
    expect(isResumePrompt('Làm trang web quán cà phê')).toBe(false);
  });
});

describe('buildResumePrompt', () => {
  it('tells the team to continue from the files on disk and carries the original request', () => {
    const p = buildResumePrompt('Làm trang cà phê');
    expect(p).toContain('do not start over');
    expect(p).toContain('List the files already in the project folder');
    expect(p).toContain('finish with hq-qa');
    expect(p.endsWith('Làm trang cà phê')).toBe(true);
  });
});
