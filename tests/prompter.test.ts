import { describe, it, expect } from 'vitest';
import { MAIN_ID, PROMPT_ID, StreamAdapter } from '../server/adapter';
import { buildComposeScript, buildDemoScript } from '../server/demo';
import { Hub } from '../server/hub';
import { REFINE_SKILL, REFINE_TOOLS, composeRequest, demoCompose, demoOptimized, extractBlock, extractOptimized, refineRequest } from '../server/refine';
import { roleForSkill } from '../shared/roleMatch';
import { ROLE_INFO } from '../shared/roles';
import { createWorld, reduceWorld } from '../shared/world';

describe('prompt agent: skills', () => {
  it('owns the prompt-related ECC skills', () => {
    for (const s of ['ecc:prompt-optimizer', 'ecc:intent-driven-development', 'ecc:plan-prd', 'ecc:product-capability', 'ecc:blueprint']) {
      expect(roleForSkill(s), s).toBe('prompter');
    }
    expect(ROLE_INFO.prompter.zone).toBe('prompt');
  });

  it('does not take skills that only mention prompts, like the caching one', () => {
    expect(roleForSkill('ecc:prompt-caching-strategy')).not.toBe('prompter');
    expect(roleForSkill('ecc:plan')).toBe('orchestrator');
  });
});

describe('prompt agent: rewriting', () => {
  it('asks the ECC skill, with the draft inside, and forbids doing the task', () => {
    const req = refineRequest('làm trang chủ');
    expect(req).toContain(REFINE_SKILL);
    expect(req).toContain('làm trang chủ');
    expect(req).toMatch(/Do NOT do the task/);
  });

  it('only gets read-only tools', () => {
    expect(REFINE_TOOLS.has('Read')).toBe(true);
    for (const t of ['Write', 'Edit', 'Bash']) expect(REFINE_TOOLS.has(t), t).toBe(false);
  });

  it('takes the first fenced block of the answer', () => {
    const answer = 'Here you go:\n```\nLàm trang chủ cho quán cà phê, dùng React.\nTiêu chí: chạy tốt trên điện thoại.\n```\nDone.';
    expect(extractOptimized(answer, 'draft')).toBe('Làm trang chủ cho quán cà phê, dùng React.\nTiêu chí: chạy tốt trên điện thoại.');
  });

  it('falls back to the original prompt when there is no usable block, so a failed rewrite never blocks the task', () => {
    expect(extractOptimized('', 'draft')).toBe('draft');
    expect(extractOptimized('no fences here', 'draft')).toBe('draft');
    expect(extractOptimized('```\nhi\n```', 'draft')).toBe('draft');
  });

  it('cuts a runaway answer', () => {
    const long = `\`\`\`\n${'x'.repeat(20000)}\n\`\`\``;
    expect(extractOptimized(long, 'draft').length).toBeLessThan(8100);
  });

  it('has a demo version that contains the draft', () => {
    expect(demoOptimized('làm trang chủ')).toContain('làm trang chủ');
  });
});

describe('prompt agent: order of events (live)', () => {
  it('sits down first, then hands over to the orchestrator and is done', () => {
    const a = new StreamAdapter(() => 1000);
    const events = [...a.beginRefine(), ...a.begin('làm trang chủ')];
    const flow = events.map((e) => (e.type === 'handoff' ? `handoff:${e.fromAgentId}>${e.toAgentId}` : `${e.type}:${'agentId' in e ? e.agentId : ''}`));
    expect(flow).toEqual([
      `agent_started:${PROMPT_ID}`,
      `agent_started:${MAIN_ID}`,
      `handoff:${PROMPT_ID}>${MAIN_ID}`,
      `agent_done:${PROMPT_ID}`,
    ]);
    const first = events[0];
    expect(first?.type === 'agent_started' && first.role).toBe('prompter');
  });

  it('shows the optimizer skill on the prompt agent without making a new character', () => {
    const a = new StreamAdapter(() => 1000);
    a.beginRefine();
    const out = a.handle({
      type: 'assistant',
      message: { content: [{ type: 'tool_use', id: 't1', name: 'Skill', input: { skill: REFINE_SKILL } }] },
    });
    expect(out.some((e) => e.type === 'agent_started')).toBe(false);
    const skill = out.find((e) => e.type === 'skill_invoked');
    expect(skill && 'agentId' in skill && skill.agentId).toBe(PROMPT_ID);
  });

  it('is finished if the run is interrupted while it is rewriting', () => {
    const a = new StreamAdapter(() => 1000);
    a.beginRefine();
    const out = a.abort('Interrupted by the user');
    expect(out.some((e) => e.type === 'agent_done' && e.agentId === PROMPT_ID)).toBe(true);
  });

  it('without the prompt agent, the orchestrator starts alone as before', () => {
    const out = new StreamAdapter(() => 1000).begin('x');
    expect(out.map((e) => e.type)).toEqual(['agent_started']);
  });
});

describe('prompt agent: demo', () => {
  it('starts with the prompt agent, which finishes right after the orchestrator takes over', () => {
    const script = buildDemoScript();
    const first = script[0]!.event;
    expect(first.type === 'agent_started' && first.agentId).toBe(PROMPT_ID);
    const orchStart = script.find((s) => s.event.type === 'agent_started' && s.event.agentId === MAIN_ID)!;
    const promptDone = script.find((s) => s.event.type === 'agent_done' && s.event.agentId === PROMPT_ID)!;
    expect(orchStart.at).toBeGreaterThan(0);
    expect(promptDone.at).toBeGreaterThan(orchStart.at);
  });

  it('can run without it', () => {
    const script = buildDemoScript(false);
    expect(script.some((s) => 'agentId' in s.event && s.event.agentId === PROMPT_ID)).toBe(false);
    expect(script[0]!.at).toBe(0);
  });
});

describe('prompt workspace', () => {
  it('extractBlock gives the first fenced block, or null when there is no usable one', () => {
    expect(extractBlock('ok\n```md\nLàm trang chủ cho quán cà phê.\n```')).toBe('Làm trang chủ cho quán cà phê.');
    expect(extractBlock('no block')).toBeNull();
    expect(extractBlock('```\nshort\n```')).toBeNull();
  });

  it('the first round is the same as an automatic rewrite', () => {
    expect(composeRequest('làm trang chủ')).toBe(refineRequest('làm trang chủ'));
    expect(composeRequest('làm trang chủ', '   ', 'ignored')).toBe(refineRequest('làm trang chủ'));
  });

  it('a later round carries the idea, the user\'s latest version and the new comments or data', () => {
    const req = composeRequest('làm trang chủ', 'Prompt đã sửa tay của tôi', 'thêm phần bảo mật; dữ liệu: C:/data/menu.csv');
    for (const part of ['làm trang chủ', 'Prompt đã sửa tay của tôi', 'thêm phần bảo mật; dữ liệu: C:/data/menu.csv']) expect(req).toContain(part);
    expect(req).toMatch(/Keep what is already in my current prompt/);
    expect(req).toMatch(/Do NOT do the task/);
    expect(composeRequest('x', 'current prompt text', '')).toContain('(none)');
  });

  it('demo rounds add the user\'s comment to the current prompt', () => {
    expect(demoCompose('làm trang chủ')).toBe(demoOptimized('làm trang chủ'));
    expect(demoCompose('x', 'Prompt A', 'thêm bảo mật')).toBe('Prompt A\n\n- Bổ sung theo ý bạn: thêm bảo mật');
    expect(demoCompose('x', 'Prompt A', '  ')).toBe('Prompt A');
  });

  it('a round ends with the prompt agent done (or failed) and never starts the orchestrator', () => {
    const ok = new StreamAdapter(() => 1000);
    const okEvents = [...ok.beginRefine(), ...ok.endRefine('Đã viết xong prompt')];
    expect(okEvents.map((e) => e.type)).toEqual(['agent_started', 'agent_done']);
    expect(okEvents.some((e) => 'agentId' in e && e.agentId === MAIN_ID)).toBe(false);

    const bad = new StreamAdapter(() => 1000);
    const badEvents = [...bad.beginRefine(), ...bad.endRefine(undefined, 'không viết được')];
    expect(badEvents.map((e) => e.type)).toEqual(['agent_started', 'agent_error']);
  });

  it('the demo round only involves the prompt agent and is accepted by the world, even after a full demo run', () => {
    const round = buildComposeScript();
    expect(round.every((s) => 'agentId' in s.event && s.event.agentId === PROMPT_ID)).toBe(true);
    let world = createWorld();
    for (const s of [...buildDemoScript(), ...round]) {
      const r = reduceWorld(world, s.event);
      expect(r.accepted, `${s.event.type}: ${r.reason}`).toBe(true);
      world = r.world;
    }
  });

  it('the hub keeps the latest round for a newly opened tab and forgets it on reset', () => {
    const hub = new Hub();
    hub.publish({ kind: 'composed', text: 'prompt v1' });
    hub.publish({ kind: 'composed', text: 'prompt v2' });
    const kinds = () => hub.snapshot().filter((m) => m.kind === 'composed');
    expect(kinds()).toEqual([{ kind: 'composed', text: 'prompt v2' }]);
    hub.publish({ kind: 'reset' });
    expect(kinds()).toEqual([]);
  });
});
