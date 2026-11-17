import { ROLE_INFO, ROLES, type Role } from './roles';

const rule = (stems: string, role: Role): [RegExp, Role] => [new RegExp(`(^|[^a-z])(${stems})`), role];

/** Order matters: the first rule that matches wins. Stems only match at the start of a word. */
const RULES: Array<[RegExp, Role]> = [
  // `prompt-caching-strategy` is about API cost, not about writing prompts.
  rule('prompt(?!-cach)|intent|clarif', 'prompter'),
  rule('secur|vuln|owasp|pentest|hipaa|compliance', 'security'),
  rule('data|sql|postgres|mysql|redis|clickhouse|dashboard|analytic|prisma|jpa', 'data'),
  rule('design|ui(?![a-z])|css|a11y|accessib|figma|motion|liquid|brand|taste|slides|video|theme', 'designer'),
  rule('research|search|docs?|lookup|explor|scout|scholar|literature|market|osint|knowledge', 'researcher'),
  rule('writ|article|content|blog|social|seo|marketing|copy|crosspost|publish|email', 'writer'),
  rule('review|test|qa|e2e|verif|evaluat|audit|coverage|regression|validat|benchmark|canary|quality', 'qa'),
  rule('plan|architect|orchestr|council|chief|blueprint|team|prd|loop|epic|agentic|santa', 'orchestrator'),
];

function matchRole(name: string): Role {
  const bare = name.toLowerCase().replace(/^[^:]*:/, '');
  for (const [re, role] of RULES) if (re.test(bare)) return role;
  return 'coder';
}

/** Which character should run this skill? The default lists win, then keywords, then coder. */
export function roleForSkill(skill: string): Role {
  for (const role of ROLES) if (ROLE_INFO[role].skills.includes(skill)) return role;
  return matchRole(skill);
}

/** Which character plays this kind of sub agent (e.g. `ecc:code-reviewer`)? */
export function roleForAgentType(agentType: string): Role {
  return matchRole(agentType);
}
