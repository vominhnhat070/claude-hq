// Installs the skills that ship in ./skills into the user's Claude skills folder (~/.claude/skills),
// so Claude HQ's agents (Designer: ui-ux-pro-max + scroll-craft) find them right after download.
//   node scripts/install-skills.mjs          copy skills that are missing, never overwrite yours
//   node scripts/install-skills.mjs --force  overwrite with the versions in this repo
// Runs automatically after `npm install`. It never fails the install.
import { cpSync, existsSync, mkdirSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const force = process.argv.includes('--force');
const source = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'skills');
const target = process.env.CLAUDE_SKILLS_DIR ?? path.join(homedir(), '.claude', 'skills');

try {
  if (!existsSync(source)) process.exit(0);
  mkdirSync(target, { recursive: true });
  for (const name of readdirSync(source)) {
    const from = path.join(source, name);
    if (!statSync(from).isDirectory() || !existsSync(path.join(from, 'SKILL.md'))) continue;
    const to = path.join(target, name);
    if (existsSync(to) && !force) {
      console.log(`[skills] ${name}: already installed, kept (use --force to overwrite)`);
      continue;
    }
    cpSync(from, to, { recursive: true, force: true });
    console.log(`[skills] ${name}: installed to ${to}`);
  }
} catch (err) {
  console.warn(`[skills] could not install skills: ${err instanceof Error ? err.message : err}`);
}
