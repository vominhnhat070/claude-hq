import { describe, it, expect } from 'vitest';
import { roleForSkill, roleForAgentType } from '../shared/roleMatch';

describe('roleForSkill', () => {
  it('uses the default skill list of each role first', () => {
    expect(roleForSkill('ecc:tdd-workflow')).toBe('coder');
    expect(roleForSkill('ecc:frontend-design-direction')).toBe('designer');
    expect(roleForSkill('ecc:plan')).toBe('orchestrator');
    expect(roleForSkill('ecc:security-scan')).toBe('security');
  });

  it('guesses from keywords for skills outside the default lists', () => {
    expect(roleForSkill('ecc:security-bounty-hunter')).toBe('security');
    expect(roleForSkill('ecc:postgres-patterns')).toBe('data');
    expect(roleForSkill('ecc:accessibility')).toBe('designer');
    expect(roleForSkill('ecc:motion-patterns')).toBe('designer');
    expect(roleForSkill('ecc:market-research')).toBe('researcher');
    expect(roleForSkill('ecc:social-publisher')).toBe('writer');
    expect(roleForSkill('ecc:python-testing')).toBe('qa');
  });

  it('falls back to coder when nothing matches', () => {
    expect(roleForSkill('ecc:aside')).toBe('coder');
    expect(roleForSkill('something-unknown')).toBe('coder');
  });

  it('does not match short keywords inside longer words', () => {
    expect(roleForSkill('ecc:build-fix')).toBe('coder');
    expect(roleForSkill('ecc:quarkus-patterns')).toBe('coder');
  });
});

describe('roleForAgentType', () => {
  it.each([
    ['ecc:code-reviewer', 'qa'],
    ['ecc:security-reviewer', 'security'],
    ['ecc:planner', 'orchestrator'],
    ['ecc:architect', 'orchestrator'],
    ['ecc:docs-lookup', 'researcher'],
    ['ecc:e2e-runner', 'qa'],
    ['ecc:seo-specialist', 'writer'],
    ['ecc:database-reviewer', 'data'],
    ['designer', 'designer'],
    ['developer', 'coder'],
    ['Explore', 'researcher'],
    ['Plan', 'orchestrator'],
    ['general-purpose', 'coder'],
    ['ecc:build-error-resolver', 'coder'],
  ])('%s -> %s', (name, role) => {
    expect(roleForAgentType(name)).toBe(role);
  });
});
