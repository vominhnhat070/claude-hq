export const ROLES = [
  'orchestrator',
  'prompter',
  'coder',
  'researcher',
  'qa',
  'writer',
  'designer',
  'data',
  'security',
] as const;

export type Role = (typeof ROLES)[number];

export type Zone = 'orchestrator' | 'prompt' | 'code' | 'research' | 'writing' | 'qa' | 'design' | 'data' | 'security' | 'wardrobe';

export interface RoleInfo {
  label: string;
  zone: Zone;
  outfit: string;
  /** ECC skills this role invokes by default; the wardrobe lets the user change them. */
  skills: string[];
}

export const ROLE_INFO: Record<Role, RoleInfo> = {
  orchestrator: {
    label: 'Orchestrator',
    zone: 'orchestrator',
    outfit: 'vest + conductor baton',
    skills: ['ecc:plan', 'ecc:plan-orchestrate', 'ecc:feature-dev'],
  },
  // Every task goes through this character first: it rewrites a short request into a detailed one, then hands it to the orchestrator.
  prompter: {
    label: 'Prompt Engineer',
    zone: 'prompt',
    outfit: 'purple beanie + lightbulb + notebook',
    skills: ['ecc:prompt-optimizer', 'ecc:intent-driven-development', 'ecc:plan-prd', 'ecc:product-capability', 'ecc:blueprint'],
  },
  coder: {
    label: 'Coder',
    zone: 'code',
    outfit: 'hoodie + glasses + laptop',
    skills: ['ecc:tdd-workflow', 'ecc:orch-add-feature', 'ecc:orch-fix-defect', 'ecc:build-fix'],
  },
  researcher: {
    label: 'Researcher',
    zone: 'research',
    outfit: 'lab coat + magnifier',
    skills: ['ecc:deep-research', 'ecc:search-first', 'ecc:documentation-lookup'],
  },
  qa: {
    label: 'QA / Reviewer',
    zone: 'qa',
    outfit: 'detective hat + checklist',
    skills: ['ecc:code-review', 'ecc:browser-qa', 'ecc:e2e-testing', 'ecc:verification-loop'],
  },
  writer: {
    label: 'Writer',
    zone: 'writing',
    outfit: 'sweater + beret + quill',
    skills: ['ecc:article-writing', 'ecc:content-engine'],
  },
  designer: {
    label: 'Designer',
    zone: 'design',
    outfit: 'apron + palette',
    // ui-ux-pro-max decides the look; scroll-craft builds scroll effects and layered heroes. "Sửa trực tiếp" in the preview uses both.
    skills: ['ui-ux-pro-max', 'scroll-craft', 'ecc:design-system'],
  },
  data: {
    label: 'Data Analyst',
    zone: 'data',
    outfit: 'suit + charts',
    skills: ['ecc:dashboard-builder', 'ecc:postgres-patterns'],
  },
  security: {
    label: 'Security',
    zone: 'security',
    outfit: 'protective gear + shield',
    skills: ['ecc:security-review', 'ecc:security-scan'],
  },
};
