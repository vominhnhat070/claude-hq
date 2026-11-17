// Claude HQ desktop shell: starts the bridge inside this process, then shows the page in a window.
// Everything stays on this computer (127.0.0.1). Sign-in uses the user's own Claude Pro/Max account via the bundled claude.exe.
const { app, BrowserWindow, Menu, dialog, shell } = require('electron');
const { execFile, spawn } = require('node:child_process');
const { randomBytes } = require('node:crypto');
const http = require('node:http');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const PORT = 4317;
const TOKEN = randomBytes(16).toString('hex');
const root = path.join(__dirname, '..');

function claudeExe() {
  const rel = ['node_modules', '@anthropic-ai', 'claude-agent-sdk-win32-x64', 'claude.exe'];
  return app.isPackaged
    ? path.join(process.resourcesPath, 'app.asar.unpacked', ...rel)
    : path.join(root, ...rel);
}

function run(args) {
  return new Promise((resolve) => {
    execFile(claudeExe(), args, { timeout: 20_000, windowsHide: true }, (err, stdout) => resolve({ err, stdout: String(stdout || '') }));
  });
}

async function isLoggedIn() {
  const { stdout } = await run(['auth', 'status']);
  try {
    return JSON.parse(stdout).loggedIn === true;
  } catch {
    return false;
  }
}

/** Opens the browser sign-in page (Claude Pro / Max account) and resolves when it finishes. */
function login() {
  return new Promise((resolve) => {
    const child = spawn(claudeExe(), ['auth', 'login'], { windowsHide: true, stdio: 'ignore' });
    child.on('error', () => resolve(false));
    child.on('exit', async () => resolve(await isLoggedIn()));
  });
}

async function ensureLoggedIn(win) {
  if (await isLoggedIn()) return true;
  const { response } = await dialog.showMessageBox(win, {
    type: 'info',
    title: 'Đăng nhập Claude',
    message: 'Bạn chưa đăng nhập Claude.',
    detail: 'Chế độ LIVE cần tài khoản Claude Pro hoặc Max. Bấm "Đăng nhập" để mở trình duyệt. Chế độ DEMO vẫn dùng được mà không cần đăng nhập.',
    buttons: ['Đăng nhập', 'Để sau'],
    defaultId: 0,
    cancelId: 1,
  });
  if (response !== 0) return false;
  const ok = await login();
  await dialog.showMessageBox(win, {
    type: ok ? 'info' : 'warning',
    title: 'Đăng nhập Claude',
    message: ok ? 'Đăng nhập thành công.' : 'Chưa đăng nhập được. Bạn có thể thử lại trong menu Tài khoản.',
  });
  return ok;
}

function waitForServer() {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const tick = () => {
      http.get({ host: '127.0.0.1', port: PORT, path: '/health' }, (res) => {
        res.resume();
        resolve();
      }).on('error', () => {
        if (Date.now() - started > 20_000) reject(new Error('Máy chủ nội bộ không khởi động được (cổng 4317 có thể đang bị chương trình khác dùng).'));
        else setTimeout(tick, 200);
      });
    };
    tick();
  });
}

async function startBridge() {
  Object.assign(process.env, {
    HQ_TOKEN: TOKEN,
    HQ_PORT: String(PORT),
    HQ_EMBEDDED: '1',
    HQ_ORIGINS: `http://127.0.0.1:${PORT},http://localhost:${PORT}`,
    HQ_STATIC_DIR: path.join(root, 'dist'),
    HQ_CLAUDE_EXE: claudeExe(),
    HQ_PROJECT_DIR: app.getPath('documents'),
    // Files attached in the prompt workspace: a fixed folder of the app, not whatever folder the exe was started from.
    HQ_UPLOAD_DIR: path.join(app.getPath('userData'), 'uploads'),
  });
  await import(pathToFileURL(path.join(__dirname, 'server.mjs')).href);
  await waitForServer();
}

let win = null;

function buildMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {
      label: 'Tài khoản',
      submenu: [
        {
          label: 'Đăng nhập Claude…',
          click: async () => {
            const ok = await login();
            dialog.showMessageBox(win, { type: ok ? 'info' : 'warning', message: ok ? 'Đăng nhập thành công.' : 'Chưa đăng nhập được.' });
          },
        },
        {
          label: 'Kiểm tra đăng nhập',
          click: async () => {
            const ok = await isLoggedIn();
            dialog.showMessageBox(win, { type: 'info', message: ok ? 'Đã đăng nhập Claude.' : 'Chưa đăng nhập Claude.' });
          },
        },
      ],
    },
    { label: 'Xem', submenu: [{ role: 'reload' }, { role: 'togglefullscreen' }, { role: 'zoomIn' }, { role: 'zoomOut' }, { role: 'resetZoom' }] },
    { label: 'Thoát', submenu: [{ role: 'quit', label: 'Thoát Claude HQ' }] },
  ]));
}

async function createWindow() {
  win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1000,
    minHeight: 640,
    backgroundColor: '#14161c',
    title: 'Claude HQ',
    show: false,
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  // Keep the window on our own page; send real web links to the normal browser.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (e, url) => {
    if (!url.startsWith(`http://127.0.0.1:${PORT}/`)) e.preventDefault();
  });
  win.once('ready-to-show', () => win.show());
  await win.loadURL(`http://127.0.0.1:${PORT}/?token=${TOKEN}`);
  void ensureLoggedIn(win);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });
  app.whenReady().then(async () => {
    buildMenu();
    try {
      await startBridge();
      await createWindow();
    } catch (err) {
      dialog.showErrorBox('Claude HQ không mở được', String(err && err.message ? err.message : err));
      app.quit();
    }
  });
  app.on('window-all-closed', () => app.quit());
}
