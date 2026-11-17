import { describe, it, expect } from 'vitest';
import { StreamAdapter, MAIN_ID, buildPrompt, describeInput, summarizeInput, type SdkMessage } from '../server/adapter';
import { createWorld, reduceWorld, systemHealth, type WorldState } from '../shared/world';
import type { AgentEvent } from '../shared/events';

let clock = 1000;
const make = () => {
  clock = 1000;
  return new StreamAdapter(() => clock++);
};

const assistant = (blocks: object[], parent: string | null = null): SdkMessage =>
  ({ type: 'assistant', parent_tool_use_id: parent, message: { content: blocks } }) as SdkMessage;
const use = (id: string, name: string, input: Record<string, unknown>) => ({ type: 'tool_use', id, name, input });
const result = (id: string, is_error = false, parent: string | null = null): SdkMessage =>
  ({ type: 'user', parent_tool_use_id: parent, message: { content: [{ type: 'tool_result', tool_use_id: id, is_error }] } }) as SdkMessage;
const success: SdkMessage = {
  type: 'result',
  subtype: 'success',
  is_error: false,
  result: 'OK',
  total_cost_usd: 0.25,
  usage: { input_tokens: 10, output_tokens: 5, cache_creation_input_tokens: 100, cache_read_input_tokens: 1000 },
};

const types = (events: AgentEvent[]) => events.map((e) => e.type);

describe('begin', () => {
  it('starts the orchestrator with the (truncated) prompt as task', () => {
    const [e] = make().begin('x'.repeat(300));
    expect(e).toMatchObject({ type: 'agent_started', agentId: MAIN_ID, role: 'orchestrator' });
    expect((e as Extract<AgentEvent, { type: 'agent_started' }>).task.length).toBe(120);
  });
});

describe('tool calls', () => {
  it('turns tool_use into tool_call with a short summary', () => {
    const a = make();
    a.begin('go');
    const out = a.handle(assistant([use('t1', 'Write', { file_path: 'C:\\p\\hello.txt', content: 'hi' })]));
    expect(out).toEqual([
      expect.objectContaining({ type: 'tool_call', agentId: MAIN_ID, tool: 'Write', summary: 'C:\\p\\hello.txt' }),
    ]);
  });

  it('plain text right after begin adds nothing, but thinking returns after a tool result', () => {
    const a = make();
    a.begin('go');
    expect(a.handle(assistant([{ type: 'text', text: 'hmm' }]))).toEqual([]);
    a.handle(assistant([use('t1', 'Read', { file_path: 'a' })]));
    expect(types(a.handle(result('t1')))).toEqual(['thinking']);
    expect(a.handle(assistant([{ type: 'thinking', thinking: '...' }]))).toEqual([]);
  });

  it('ignores messages it does not know and string content', () => {
    const a = make();
    a.begin('go');
    expect(a.handle({ type: 'system', subtype: 'init' })).toEqual([]);
    expect(a.handle({ type: 'rate_limit_event' })).toEqual([]);
    expect(a.handle({ type: 'assistant', message: { content: 'just a string' } })).toEqual([]);
  });

  it('ignores tool calls before begin()', () => {
    expect(make().handle(assistant([use('t1', 'Read', {})]))).toEqual([]);
  });
});

describe('skills', () => {
  it('a skill from another role starts that agent, hands off and records the skill', () => {
    const a = make();
    a.begin('go');
    const out = a.handle(assistant([use('s1', 'Skill', { skill: 'ecc:tdd-workflow', args: 'login' })]));
    expect(types(out)).toEqual(['agent_started', 'handoff', 'skill_invoked']);
    expect(out[0]).toMatchObject({ agentId: 'agent-coder', role: 'coder', parentId: MAIN_ID });
    expect(out[1]).toMatchObject({ fromAgentId: MAIN_ID, toAgentId: 'agent-coder' });
    expect(out[2]).toMatchObject({ agentId: 'agent-coder', skill: 'ecc:tdd-workflow', args: 'login' });
  });

  it('an orchestrator-role skill stays on the main agent', () => {
    const a = make();
    a.begin('go');
    const out = a.handle(assistant([use('s1', 'Skill', { skill: 'ecc:plan' })]));
    expect(types(out)).toEqual(['skill_invoked']);
    expect(out[0]).toMatchObject({ agentId: MAIN_ID });
  });

  it('later tool calls belong to the skill agent, and a repeated skill does not restart it', () => {
    const a = make();
    a.begin('go');
    a.handle(assistant([use('s1', 'Skill', { skill: 'ecc:tdd-workflow' })]));
    const tool = a.handle(assistant([use('t1', 'Write', { file_path: 'a.ts' })]));
    expect(tool[0]).toMatchObject({ type: 'tool_call', agentId: 'agent-coder' });
    const again = a.handle(assistant([use('s2', 'Skill', { skill: 'ecc:build-fix' })]));
    expect(types(again)).toEqual(['skill_invoked']);
  });
});

describe('subagents', () => {
  it('spawns a sub agent from its type, attributes its tools, and finishes it on tool_result', () => {
    const a = make();
    a.begin('go');
    const spawn = a.handle(assistant([use('g1', 'Agent', { subagent_type: 'ecc:code-reviewer', description: 'Review login' })]));
    expect(types(spawn)).toEqual(['agent_started', 'handoff']);
    expect(spawn[0]).toMatchObject({ agentId: 'sub-g1', role: 'qa', task: 'Review login' });

    const inner = a.handle(assistant([use('t1', 'Grep', { pattern: 'TODO' })], 'g1'));
    expect(inner[0]).toMatchObject({ type: 'tool_call', agentId: 'sub-g1', tool: 'Grep' });

    expect(a.handle(result('g1'))).toEqual([expect.objectContaining({ type: 'agent_done', agentId: 'sub-g1' })]);
  });

  it('a failed sub agent becomes agent_error', () => {
    const a = make();
    a.begin('go');
    a.handle(assistant([use('g1', 'Task', { subagent_type: 'developer' })]));
    expect(a.handle(result('g1', true))[0]).toMatchObject({ type: 'agent_error', agentId: 'sub-g1' });
  });
});

describe('result', () => {
  it('reports usage on the main agent and finishes every running agent, main last', () => {
    const a = make();
    a.begin('go');
    a.handle(assistant([use('s1', 'Skill', { skill: 'ecc:tdd-workflow' })]));
    const out = a.handle(success);
    expect(out[0]).toMatchObject({ type: 'usage', agentId: MAIN_ID, inputTokens: 1110, outputTokens: 5, costUsd: 0.25 });
    expect(out.slice(1).map((e) => [e.type, 'agentId' in e ? e.agentId : ''])).toEqual([
      ['agent_done', 'agent-coder'],
      ['agent_done', MAIN_ID],
    ]);
  });

  it('an error result turns the main agent into agent_error', () => {
    const a = make();
    a.begin('go');
    const out = a.handle({ type: 'result', subtype: 'error_max_turns', is_error: true });
    expect(out.at(-1)).toMatchObject({ type: 'agent_error', agentId: MAIN_ID });
  });

  it('abort() closes a run with an error and a new run can start afterwards', () => {
    const a = make();
    a.begin('one');
    expect(a.abort('interrupted').at(-1)).toMatchObject({ type: 'agent_error', message: 'interrupted' });
    expect(types(a.begin('two'))).toEqual(['agent_started']);
  });
});

describe('permissions', () => {
  it('asks on behalf of the agent that owns the tool call, then goes back to thinking', () => {
    const a = make();
    a.begin('go');
    a.handle(assistant([use('s1', 'Skill', { skill: 'ecc:tdd-workflow' })]));
    a.handle(assistant([use('t1', 'Write', { file_path: 'a.ts' })]));
    const agent = a.agentFor('t1');
    expect(agent).toBe('agent-coder');
    expect(a.permissionRequest(agent, 'r1', 'Write', 'a.ts')).toEqual([
      expect.objectContaining({ type: 'permission_request', agentId: 'agent-coder', requestId: 'r1' }),
    ]);
    expect(types(a.permissionResolved(agent))).toEqual(['thinking']);
  });
});

describe('timestamps', () => {
  it('never go backwards, even if the clock does', () => {
    let t = 5000;
    const a = new StreamAdapter(() => t);
    const first = a.begin('go');
    t = 100;
    const next = a.handle(assistant([use('t1', 'Read', { file_path: 'a' })]));
    expect(next[0]!.ts).toBeGreaterThanOrEqual(first[0]!.ts);
  });
});

describe('end to end with the world reducer', () => {
  it('a realistic run is accepted by every rule and ends calm', () => {
    const a = make();
    const all: AgentEvent[] = [...a.begin('Build a login page')];
    const feed = (m: SdkMessage) => all.push(...a.handle(m));
    feed(assistant([{ type: 'text', text: 'plan' }, use('s0', 'Skill', { skill: 'ecc:plan' })]));
    feed(result('s0'));
    feed(assistant([use('s1', 'Skill', { skill: 'ecc:tdd-workflow', args: 'login' })]));
    feed(result('s1'));
    feed(assistant([use('t1', 'Write', { file_path: 'login.ts' })]));
    all.push(...a.permissionRequest(a.agentFor('t1'), 'r1', 'Write', 'login.ts'));
    all.push(...a.permissionResolved(a.agentFor('t1')));
    feed(result('t1'));
    feed(assistant([use('g1', 'Agent', { subagent_type: 'ecc:code-reviewer', description: 'Review' })]));
    feed(assistant([use('t2', 'Grep', { pattern: 'x' })], 'g1'));
    feed(result('t2', false, 'g1'));
    feed(result('g1'));
    feed(assistant([use('g2', 'Agent', { subagent_type: 'ecc:security-reviewer' })]));
    feed(result('g2', true));
    feed(success);

    let world: WorldState = createWorld();
    for (const e of all) {
      const r = reduceWorld(world, e);
      expect(r.accepted, `${e.type}: ${r.reason}`).toBe(true);
      world = r.world;
    }
    expect(world.handoffs).toEqual([]);
    // The failed security sub agent keeps the office lights red until it is restarted.
    expect(systemHealth(world)).toBe('alert');
    expect(world.agents[MAIN_ID]?.status).toBe('done');
    expect(world.agents['agent-coder']?.status).toBe('done');
    expect(world.agents['sub-g2']?.status).toBe('error');
  });
});

describe('summarizeInput', () => {
  it('prefers file_path, then command, and truncates long text', () => {
    expect(summarizeInput({ command: 'npm test', file_path: 'a' })).toBe('a');
    expect(summarizeInput({ command: 'npm test' })).toBe('npm test');
    expect(summarizeInput({ command: 'x'.repeat(200) }).length).toBe(100);
    expect(summarizeInput(null)).toBe('');
  });
});

describe('describeInput', () => {
  it('shows the whole shell command so the user can judge it', () => {
    const cmd = `cd ~/.claude/skills/x && python scripts/search.py "${'a'.repeat(300)}" --design-system`;
    expect(describeInput({ command: cmd })).toBe(cmd);
  });

  it('shows the file path and the start of what will be written', () => {
    const out = describeInput({ file_path: 'C:\\p\\index.html', content: '<html>' + 'x'.repeat(2000) });
    expect(out.startsWith('C:\\p\\index.html')).toBe(true);
    expect(out).toContain('<html>');
    expect(out.length).toBeLessThan(700);
    expect(out.endsWith('…')).toBe(true);
  });

  it('shows old and new text for an edit', () => {
    const out = describeInput({ file_path: 'a.ts', old_string: 'foo', new_string: 'bar' });
    expect(out).toContain('foo');
    expect(out).toContain('bar');
  });

  it('falls back to readable JSON, capped in length, and survives odd input', () => {
    expect(describeInput({ url: 'https://example.com' })).toContain('https://example.com');
    expect(describeInput({ big: 'y'.repeat(5000) }).length).toBeLessThanOrEqual(1501);
    expect(describeInput(null)).toBe('');
  });
});

describe('buildPrompt', () => {
  it('returns the prompt as is without a skill', () => {
    expect(buildPrompt({ prompt: 'make a page' })).toBe('make a page');
  });

  it('asks for the chosen skill', () => {
    expect(buildPrompt({ prompt: 'make a page', skill: 'ecc:design-system' })).toContain('ecc:design-system');
  });

  it('rejects a skill name with odd characters', () => {
    expect(() => buildPrompt({ prompt: 'x', skill: 'a b; rm -rf /' })).toThrow();
  });
});
