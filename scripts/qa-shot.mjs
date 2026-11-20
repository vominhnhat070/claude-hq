// Takes a screenshot of a web page the way a phone or a desktop would show it, for the QA agent.
//   node scripts/qa-shot.mjs <url or file path> <out.png> [--phone | --desktop] [--reduced-motion]
// It opens headless Chrome, emulates the device through the DevTools protocol (so the page really lays out at the
// phone's width), takes the whole page as a few short pictures and prints one JSON line: the files, horizontal
// overflow, console errors.
// Exit code 0 when the picture was taken, 1 otherwise. Needs Node 22+ (global WebSocket) and Chrome or Edge.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const args = process.argv.slice(2);
const flags = new Set(args.filter((a) => a.startsWith('--')));
const [target, out] = args.filter((a) => !a.startsWith('--'));
if (!target || !out) {
  console.error('usage: node qa-shot.mjs <url or file> <out.png> [--phone|--desktop] [--reduced-motion]');
  process.exit(1);
}

const phone = !flags.has('--desktop');
const view = phone ? { width: 390, height: 844, deviceScaleFactor: 1, mobile: true } : { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false };
const url = /^[a-z]+:\/\//i.test(target) ? target : pathToFileURL(path.resolve(target)).href;

const BROWSERS = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);
const browser = BROWSERS.find((b) => existsSync(b));
if (!browser) {
  console.error('No Chrome or Edge found. Set CHROME_PATH to the browser program.');
  process.exit(1);
}

const profile = mkdtempSync(path.join(tmpdir(), 'hq-qa-shot-'));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(browser, [`--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const cleanup = () => {
  try {
    chrome.kill();
  } catch {}
  setTimeout(() => {
    try {
      rmSync(profile, { recursive: true, force: true });
    } catch {}
  }, 800);
};

async function main() {
  let targetInfo = null;
  for (let i = 0; i < 40 && !targetInfo; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' });
      if (res.ok) targetInfo = await res.json();
    } catch {
      await sleep(250);
    }
  }
  if (!targetInfo) throw new Error('Chrome did not start');

  const ws = new WebSocket(targetInfo.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error('cannot connect to Chrome'));
  });

  let nextId = 0;
  const waiting = new Map();
  const errors = [];
  let loaded = false;
  ws.onmessage = (ev) => {
    const m = JSON.parse(String(ev.data));
    if (m.id && waiting.has(m.id)) {
      const { resolve, reject } = waiting.get(m.id);
      waiting.delete(m.id);
      m.error ? reject(new Error(m.error.message)) : resolve(m.result);
    } else if (m.method === 'Page.loadEventFired') loaded = true;
    else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description?.split('\n')[0] ?? m.params.exceptionDetails?.text ?? 'exception');
    else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200));
    else if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push(`${m.params.entry.text} ${m.params.entry.url ?? ''}`.trim().slice(0, 200));
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = ++nextId;
      waiting.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Log.enable');
  await send('Emulation.setDeviceMetricsOverride', view);
  if (phone) await send('Emulation.setTouchEmulationEnabled', { enabled: true });
  if (flags.has('--reduced-motion')) await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await send('Page.navigate', { url });
  for (let i = 0; i < 80 && !loaded; i++) await sleep(250);
  await sleep(1500); // let scripts, fonts and entrance animations settle

  // Scroll down the whole page once so sections and pictures that only appear on scroll are shown, then back to the top.
  await send('Runtime.evaluate', {
    awaitPromise: true,
    expression: `(async () => { const step = Math.max(200, window.innerHeight * 0.7); const end = document.documentElement.scrollHeight; for (let y = 0; y < end; y += step) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 250)); } window.scrollTo(0, 0); await new Promise((r) => setTimeout(r, 600)); })()`,
  });

  const probe = await send('Runtime.evaluate', {
    returnByValue: true,
    expression: `JSON.stringify({ title: document.title, scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth, height: Math.ceil(document.documentElement.scrollHeight) })`,
  });
  const info = JSON.parse(probe.result.value);
  // A tall page is cut into short pictures (<out>-1.png, <out>-2.png ...), so each one can be read at full size.
  const segmentHeight = phone ? 1600 : 1300;
  const total = Math.min(info.height, segmentHeight * 6);
  const base = out.replace(/\.png$/i, '');
  const files = [];
  for (let y = 0, n = 1; y < total; y += segmentHeight, n++) {
    const h = Math.min(segmentHeight, total - y);
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y, width: view.width, height: h, scale: 1 } });
    const file = `${base}-${n}.png`;
    writeFileSync(file, Buffer.from(shot.data, 'base64'));
    files.push(path.resolve(file));
  }
  ws.close();

  console.log(
    JSON.stringify({
      files,
      cutOff: info.height > total,
      device: phone ? 'phone 390px' : 'desktop 1280px',
      title: info.title,
      pageHeight: info.height,
      horizontalOverflow: info.scrollWidth > info.clientWidth + 1,
      scrollWidth: info.scrollWidth,
      clientWidth: info.clientWidth,
      consoleErrors: [...new Set(errors)].slice(0, 10),
    }),
  );
}

main()
  .then(() => {
    cleanup();
    process.exit(0);
  })
  .catch((err) => {
    console.error(`qa-shot failed: ${err.message}`);
    cleanup();
    process.exit(1);
  });
