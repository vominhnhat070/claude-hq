// One command to start Claude HQ: the bridge (port 4317) and the web page (port 5173), both on this computer only.
//   npm start         demo mode (free, fake agents)
//   npm run start:live   real Claude Code (uses your account, asks before every write or command)
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
import path from 'node:path';

const live = process.argv.includes('--live');
const env = { ...process.env, HQ_TOKEN: process.env.HQ_TOKEN ?? 'dev' };

// The ui-ux-pro-max design skill needs Python. If it is installed in the usual Windows place, make sure it is found.
if (process.platform === 'win32' && process.env.LOCALAPPDATA) {
  const py = path.join(process.env.LOCALAPPDATA, 'Programs', 'Python', 'Python312');
  if (existsSync(py)) env.PATH = `${py};${env.PATH ?? env.Path ?? ''}`;
}

// Make sure the bundled design skills (ui-ux-pro-max, scroll-craft) are installed; keeps any copy the user already has.
spawnSync(process.execPath, [path.join(path.dirname(fileURLToPath(import.meta.url)), 'install-skills.mjs')], { stdio: 'inherit' });

// The commands are fixed text (nothing typed by a user is put into them), so one string is safe and avoids Node's shell warning.
const run = (name, command) => {
  const child = spawn(command, { env, stdio: 'inherit', shell: true });
  child.on('exit', (code) => {
    console.log(`\n[${name}] stopped (code ${code}). Stopping everything.`);
    stopAll();
  });
  return child;
};

const children = [
  run('bridge', `npx tsx server/index.ts${live ? ' --live' : ''}`),
  run('web', 'npx vite'),
];

let stopping = false;
function stopAll() {
  if (stopping) return;
  stopping = true;
  for (const c of children) {
    if (process.platform === 'win32') spawn('taskkill', ['/pid', String(c.pid), '/t', '/f'], { stdio: 'ignore' });
    else c.kill('SIGTERM');
  }
  setTimeout(() => process.exit(0), 500);
}
process.on('SIGINT', stopAll);
process.on('SIGTERM', stopAll);

console.log(`\nClaude HQ (${live ? 'LIVE: real Claude Code' : 'DEMO: fake agents'}) is starting.`);
console.log('Open  http://127.0.0.1:5173/?token=dev  in your browser. Press Ctrl+C here to stop.\n');
