// ============================================================================
// DEV ONLY - máy chủ giả lập API để xem giao diện khi backend chưa chạy.
// Không dùng trong production. Dữ liệu chỉ nằm trong bộ nhớ và mất khi tắt.
// Mật khẩu lấy từ biến môi trường MOCK_PASSWORD (mặc định là chuỗi dùng để thử giao diện).
// Chạy:  npm run mock   (cổng 8000, Vite proxy /api về đây)
// ============================================================================
import http from 'node:http';
import { randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { deflateSync } from 'node:zlib';

const PORT = Number(process.env.MOCK_PORT || 8000);
const MOCK_PASSWORD = process.env.MOCK_PASSWORD || 'mock-only-password';
const DELAY_MS = Number(process.env.MOCK_DELAY_MS || 180);

const sessions = new Map(); // token -> userId
const csrfTokens = new Map(); // sessionToken -> csrf
let nextUserId = 3;
let nextProjectId = 5;

const users = [
  { id: 1, username: 'admin.demo', full_name: 'Quản trị viên (demo)', role: 'admin', is_active: true, password: MOCK_PASSWORD },
  { id: 2, username: 'ky.su.demo', full_name: 'Kỹ sư (demo)', role: 'user', is_active: true, password: MOCK_PASSWORD },
  { id: 3, username: 'ky.su.khoa', full_name: 'Kỹ sư khóa (demo)', role: 'user', is_active: false, password: MOCK_PASSWORD },
];
nextUserId = 4;

const projects = [
  { id: 1, name: 'Nhà phố mẫu, 3 tầng (dữ liệu giả)', building_type: 'nha_pho', floors: 3, updated_at: '2026-11-18T09:30:00+07:00', owner_id: 2 },
  { id: 2, name: 'Showroom mẫu (dữ liệu giả)', building_type: 'showroom', floors: 1, updated_at: '2026-11-15T16:05:00+07:00', owner_id: 1 },
  { id: 3, name: 'Văn phòng mẫu, tầng 5 (dữ liệu giả)', building_type: 'van_phong', floors: 0, updated_at: '2026-11-10T08:00:00+07:00', owner_id: 2 },
  { id: 4, name: 'Căn hộ mẫu tên rất dài để kiểm tra việc xuống dòng trên điện thoại (dữ liệu giả)', building_type: null, floors: 1, updated_at: '2026-11-01T11:20:00+07:00', owner_id: 1 },
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function publicUser(u) {
  return { id: u.id, username: u.username, full_name: u.full_name, role: u.role, is_active: u.is_active };
}

/** Backend trả chủ dự án là họ tên (chuỗi). */
function ownerOf(p) {
  const u = users.find((x) => x.id === p.owner_id);
  return u ? u.full_name : null;
}

function projectView(p) {
  return { id: p.id, name: p.name, building_type: p.building_type, floors: p.floors, updated_at: p.updated_at, owner: ownerOf(p) };
}

function parseCookies(header) {
  const out = {};
  for (const part of (header || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

function send(res, status, body, extraHeaders = {}) {
  const headers = { 'Content-Type': 'application/json; charset=utf-8', ...extraHeaders };
  if (body === undefined) {
    res.writeHead(status, extraHeaders);
    res.end();
    return;
  }
  res.writeHead(status, headers);
  res.end(JSON.stringify(body));
}

function fail(res, status, detail) {
  send(res, status, { detail });
}

async function readBody(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const text = Buffer.concat(chunks).toString('utf8');
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

// ---- Bản vẽ: tải lên, phân tích, xem trước, kiểm tra (theo HỢP ĐỒNG API) ----
const SAMPLE_DIR = new URL('../../samples/', import.meta.url);
const samplePlans = {
  'sample-nha-o-1-tang': JSON.parse(readFileSync(new URL('nha-o-1-tang.plan.json', SAMPLE_DIR), 'utf8')),
  'sample-showroom-2-tang': JSON.parse(readFileSync(new URL('showroom-2-tang.plan.json', SAMPLE_DIR), 'utf8')),
};
const MAX_UPLOAD = 25 * 1024 * 1024;
const MOCK_MM_PER_PX = 40;
const uploads = new Map(); // file_id -> {projectId, name, kind, size}
let nextUploadId = 1;
const AI_DAILY_LIMIT = 20;

const aiLeft = (u) => Math.max(0, AI_DAILY_LIMIT - (u.aiUsed || 0));
const deepCopy = (x) => JSON.parse(JSON.stringify(x));
const distOf = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

function kindOf(name) {
  const ext = name.split('.').pop().toLowerCase();
  if (ext === 'dxf') return 'dxf';
  if (ext === 'dwg') return 'dwg';
  if (ext === 'pdf') return 'pdf';
  if (['jpg', 'jpeg', 'png'].includes(ext)) return 'image';
  return null;
}

function warningsFor(plan) {
  const out = [];
  for (const f of plan.floors) {
    for (const r of f.rooms) {
      if (r.needs_confirmation) out.push({ code: 'PHONG_CAN_XAC_NHAN', message: `${r.name} cần xác nhận lại đường bao.`, severity: 'warning', ref: r.id });
    }
    for (const w of f.walls) {
      if (w.needs_confirmation) out.push({ code: 'TUONG_CAN_XAC_NHAN', message: `Tường ${w.id} cần xác nhận lại vị trí.`, severity: 'warning', ref: w.id });
    }
  }
  out.push({ code: 'SO_DO_SUY_RA', message: 'Một số kích thước được suy ra từ hình, chưa đọc trực tiếp từ bản vẽ.', severity: 'info' });
  return out;
}

// --- Vẽ PNG thuần (không cần thư viện ngoài) ---
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
function crc32(buf) {
  let c = 0xffffffff;
  for (const b of buf) c = CRC_TABLE[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const td = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(td));
  return Buffer.concat([len, td, crc]);
}
function pngEncode(w, h, rgb) {
  const stride = w * 3;
  const raw = Buffer.alloc((stride + 1) * h);
  for (let y = 0; y < h; y++) {
    raw[y * (stride + 1)] = 0;
    rgb.copy(raw, y * (stride + 1) + 1, y * stride, (y + 1) * stride);
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    pngChunk('IHDR', ihdr),
    pngChunk('IDAT', deflateSync(raw)),
    pngChunk('IEND', Buffer.alloc(0)),
  ]);
}

function segDist(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const L2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}
function inPoly(p, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** Dựng ảnh xem trước tầng 1 của mặt bằng: tường đậm, phòng nhạt, nền trắng. Gốc (0,0) ở góc trên trái. */
function rasterize(plan) {
  const f = plan.floors[0];
  const pts = [];
  for (const w of f.walls) pts.push(w.p1, w.p2);
  for (const r of f.rooms) pts.push(...r.polygon);
  const maxX = Math.max(...pts.map((p) => p[0])) + 500;
  const maxY = Math.max(...pts.map((p) => p[1])) + 500;
  const W = Math.ceil(maxX / MOCK_MM_PER_PX);
  const H = Math.ceil(maxY / MOCK_MM_PER_PX);
  const rgb = Buffer.alloc(W * H * 3, 255);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const p = [(x + 0.5) * MOCK_MM_PER_PX, (y + 0.5) * MOCK_MM_PER_PX];
      let color = null;
      for (const w of f.walls) {
        if (segDist(p, w.p1, w.p2) <= w.thickness_mm / 2) {
          color = [55, 65, 81];
          break;
        }
      }
      if (!color) {
        for (const r of f.rooms) {
          if (inPoly(p, r.polygon)) {
            color = [230, 236, 250];
            break;
          }
        }
      }
      if (color) {
        const i = (y * W + x) * 3;
        rgb[i] = color[0];
        rgb[i + 1] = color[1];
        rgb[i + 2] = color[2];
      }
    }
  }
  return pngEncode(W, H, rgb);
}

async function readRaw(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return Buffer.concat(chunks);
}

function parseMultipart(buf, boundary) {
  const sep = Buffer.from(`--${boundary}`);
  const parts = [];
  let start = buf.indexOf(sep);
  while (start !== -1) {
    const next = buf.indexOf(sep, start + sep.length);
    if (next === -1) break;
    let part = buf.subarray(start + sep.length, next);
    if (part[0] === 13 && part[1] === 10) part = part.subarray(2);
    if (part[part.length - 2] === 13 && part[part.length - 1] === 10) part = part.subarray(0, part.length - 2);
    const headerEnd = part.indexOf('\r\n\r\n');
    if (headerEnd !== -1) {
      parts.push({ headers: part.subarray(0, headerEnd).toString('utf8'), body: part.subarray(headerEnd + 4) });
    }
    start = next;
  }
  return parts;
}

/** Cảnh báo lưu trên máy chủ có id (w1, w2, ...) và trạng thái xác nhận, như backend. */
function withIds(list) {
  return list.map((w, i) => ({ ...w, id: `w${i + 1}`, confirmed: false }));
}

/** Lưu phân tích gần nhất vào dự án (như cột analysis_json) rồi trả về cho giao diện. */
function replyAnalysis(res, project, user, fileId, fileName, result) {
  const warnings = withIds(result.warnings);
  project.analysis = {
    file_id: fileId,
    file_name: fileName,
    source: result.source,
    mm_per_px: result.scale.mm_per_px,
    scale_assumed: result.scale.assumed,
    warnings,
    analyzed_at: new Date().toISOString(),
  };
  send(res, 200, { ...result, warnings, ai_calls_remaining_today: aiLeft(user) });
}

function detailView(p) {
  return {
    ...projectView(p),
    status: 'draft',
    current_version: null,
    plan: p.plan ?? null,
    design: null,
    analysis: p.analysis ?? null,
    form_inputs: p.form_inputs ?? null,
    created_at: p.updated_at,
  };
}

const FORM_KEYS = ['building_type', 'security_level', 'outdoor_observe_areas', 'wifi_users', 'ceiling_height_mm', 'rack_location', 'retention_days'];

/** Xử lý các đường dẫn bản vẽ. Trả về true nếu đã trả lời. */
async function handlePlanRoutes(req, res, path, method, currentUser) {
  if (path === '/api/plan/validate' && method === 'POST') {
    const body = await readBody(req);
    const plan = body?.plan;
    const errors = [];
    const warnings = [];
    if (!plan || plan.schema_version !== '1.0' || !Array.isArray(plan.floors)) {
      errors.push({ code: 'CAU_TRUC', message: 'Mặt bằng thiếu schema_version hoặc danh sách tầng.' });
    } else {
      for (const f of plan.floors) {
        const wallIds = new Set(f.walls.map((w) => w.id));
        for (const w of f.walls) {
          if (distOf(w.p1, w.p2) < 1) errors.push({ code: 'TUONG_RONG', message: `Tường ${w.id} có độ dài bằng 0.`, ref: w.id });
          if (w.thickness_mm < 50 || w.thickness_mm > 600) errors.push({ code: 'DO_DAY_TUONG', message: `Tường ${w.id} có độ dày ngoài khoảng 50 đến 600 mm.`, ref: w.id });
        }
        for (const o of f.openings ?? []) {
          if (!wallIds.has(o.wall_id)) errors.push({ code: 'CUA_KHONG_CO_TUONG', message: `Cửa ${o.id} không nằm trên tường nào.`, ref: o.id });
        }
        for (const r of f.rooms) {
          if (r.polygon.length < 3) errors.push({ code: 'PHONG_THIEU_DINH', message: `Phòng ${r.name} có ít hơn 3 đỉnh.`, ref: r.id });
          if (r.needs_confirmation) warnings.push({ code: 'CAN_XAC_NHAN', message: `${r.name} cần xác nhận.`, ref: r.id });
        }
      }
    }
    send(res, 200, { errors, warnings });
    return true;
  }

  const pm = path.match(/^\/api\/projects\/(\d+)\/(upload|analyze|files\/([^/]+)\/preview)$/);
  if (!pm) return false;
  const pid = Number(pm[1]);
  const project = projects.find((x) => x.id === pid);
  if (!project || !(currentUser.role === 'admin' || project.owner_id === currentUser.id)) {
    fail(res, 404, 'Không tìm thấy dự án.');
    return true;
  }

  if (pm[2] === 'upload' && method === 'POST') {
    const raw = await readRaw(req);
    if (raw.length > MAX_UPLOAD + 4096) {
      fail(res, 413, 'Tệp lớn hơn 25 MB. Hãy xuất lại bản vẽ với dung lượng nhỏ hơn.');
      return true;
    }
    const boundary = ((req.headers['content-type'] || '').match(/boundary=(.+)$/) || [])[1];
    const part = boundary
      ? parseMultipart(raw, boundary.replace(/"/g, '')).find((pt) => /name="file"/.test(pt.headers) && /filename="/.test(pt.headers))
      : null;
    if (!part) {
      fail(res, 422, 'Thiếu tệp tải lên.');
      return true;
    }
    const name = (/filename="([^"]+)"/.exec(part.headers) || [])[1] || 'ban-ve';
    const kind = kindOf(name);
    if (!kind) {
      fail(res, 422, 'Định dạng tệp chưa được hỗ trợ. Chọn tệp DXF, DWG, PDF, JPG hoặc PNG.');
      return true;
    }
    const fileId = `f${nextUploadId++}`;
    uploads.set(fileId, { projectId: pid, name, kind, size: part.body.length });
    send(res, 201, { file_id: fileId, kind, name, size: part.body.length });
    return true;
  }

  if (pm[2] === 'analyze' && method === 'POST') {
    const body = await readBody(req);
    if (!body || typeof body.file_id !== 'string') {
      fail(res, 422, 'Thiếu mã tệp cần phân tích.');
      return true;
    }
    // Giống máy chủ thật: bản vẽ mẫu (danh sách trắng) không cần tải lên và luôn là mô phỏng.
    if (samplePlans[body.file_id]) {
      const plan = deepCopy(samplePlans[body.file_id]);
      const name = body.file_id === 'sample-nha-o-1-tang' ? 'Nhà ở 1 tầng (mẫu)' : 'Showroom 2 tầng (mẫu)';
      replyAnalysis(res, project, currentUser, body.file_id, name, {
        plan,
        warnings: warningsFor(plan),
        source: 'mock',
        scale: { mm_per_px: MOCK_MM_PER_PX, samples: 12, spread: 0.6, assumed: false },
      });
      return true;
    }
    const up = uploads.get(body.file_id);
    if (!up || up.projectId !== pid) {
      fail(res, 404, 'Không tìm thấy tệp. Tải bản vẽ lên lại rồi thử.');
      return true;
    }
    if (up.kind === 'dwg') {
      fail(res, 422, 'Chưa đọc được tệp DWG: máy chủ chưa cài công cụ chuyển đổi DWG. Xuất bản vẽ sang DXF (AutoCAD: Lưu thành > DXF) rồi tải lại, hoặc nhờ quản trị viên cài công cụ đọc DWG.');
      return true;
    }
    if (up.kind === 'pdf' || up.kind === 'image') {
      if (aiLeft(currentUser) <= 0) {
        fail(res, 429, 'Hết lượt phân tích AI hôm nay. Thử lại vào ngày mai, hoặc dùng tệp DXF.');
        return true;
      }
      currentUser.aiUsed = (currentUser.aiUsed || 0) + 1;
      const plan = deepCopy(samplePlans['sample-nha-o-1-tang']);
      const warnings = [{ code: 'AI_UOC_LUONG', message: 'Kích thước đọc bằng AI chỉ là ước lượng, cần kiểm tra lại.', severity: 'warning' }, ...warningsFor(plan)];
      replyAnalysis(res, project, currentUser, body.file_id, up.name, {
        plan,
        warnings,
        source: 'ai',
        scale: { mm_per_px: MOCK_MM_PER_PX, samples: 4, spread: 0.9, assumed: true },
      });
      return true;
    }
    const plan = deepCopy(samplePlans['sample-nha-o-1-tang']);
    replyAnalysis(res, project, currentUser, body.file_id, up.name, {
      plan,
      warnings: warningsFor(plan),
      source: 'dxf',
      scale: { mm_per_px: MOCK_MM_PER_PX, samples: 40, spread: 0.1, assumed: false },
    });
    return true;
  }

  if (pm[2].startsWith('files/') && method === 'GET') {
    const fid = decodeURIComponent(pm[3]);
    const src = samplePlans[fid] ?? (uploads.get(fid) ? samplePlans['sample-nha-o-1-tang'] : null);
    if (!src) {
      fail(res, 404, 'Không tìm thấy tệp.');
      return true;
    }
    res.writeHead(200, { 'Content-Type': 'image/png', 'Cache-Control': 'no-store' });
    res.end(rasterize(src));
    return true;
  }

  return false;
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const path = url.pathname;
  const method = req.method;
  if (!path.startsWith('/api/')) return fail(res, 404, 'Không tìm thấy');

  await sleep(DELAY_MS);

  const cookies = parseCookies(req.headers.cookie);
  const sessionToken = cookies.elv_session;
  const currentUser = sessionToken && sessions.has(sessionToken) ? users.find((u) => u.id === sessions.get(sessionToken)) : null;

  // CSRF: mọi thao tác thay đổi dữ liệu phải gửi X-CSRF-Token khớp với cookie csrf_token.
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && path !== '/api/auth/login') {
    const header = req.headers['x-csrf-token'];
    if (!cookies.csrf_token || header !== cookies.csrf_token) {
      return fail(res, 403, 'Phiên làm việc không hợp lệ. Tải lại trang rồi thử lại.');
    }
  }

  // ---- Auth ----
  if (path === '/api/auth/login' && method === 'POST') {
    const body = await readBody(req);
    if (!body || typeof body.username !== 'string' || typeof body.password !== 'string') {
      return fail(res, 422, 'Thiếu tên đăng nhập hoặc mật khẩu.');
    }
    const u = users.find((x) => x.username === body.username);
    if (!u || u.password !== body.password) return fail(res, 401, 'Sai tên đăng nhập hoặc mật khẩu.');
    if (!u.is_active) return fail(res, 403, 'Tài khoản đã bị khóa. Liên hệ quản trị viên.');
    const token = randomBytes(24).toString('hex');
    const csrf = randomBytes(16).toString('hex');
    sessions.set(token, u.id);
    csrfTokens.set(token, csrf);
    return send(res, 200, { user: meView(u) }, {
      'Content-Type': 'application/json; charset=utf-8',
      'Set-Cookie': [
        `elv_session=${token}; HttpOnly; SameSite=Strict; Path=/`,
        `csrf_token=${csrf}; SameSite=Strict; Path=/`,
      ],
    });
  }

  if (path === '/api/auth/logout' && method === 'POST') {
    if (sessionToken) {
      sessions.delete(sessionToken);
      csrfTokens.delete(sessionToken);
    }
    return send(res, 200, { ok: true }, {
      'Set-Cookie': [
        'elv_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0',
        'csrf_token=; SameSite=Strict; Path=/; Max-Age=0',
      ],
    });
  }

  if (path === '/api/auth/me' && method === 'GET') {
    if (!currentUser) return fail(res, 401, 'Chưa đăng nhập.');
    return send(res, 200, meView(currentUser));
  }

  // Từ đây trở đi cần đăng nhập.
  if (!currentUser) return fail(res, 401, 'Phiên đăng nhập đã hết.');

  // ---- Projects ----
  if (path === '/api/projects' && method === 'GET') {
    const visible = currentUser.role === 'admin' ? projects : projects.filter((p) => p.owner_id === currentUser.id);
    return send(res, 200, visible.map(projectView));
  }

  if (path === '/api/projects' && method === 'POST') {
    const body = await readBody(req);
    if (!body || typeof body.name !== 'string' || !body.name.trim()) return fail(res, 422, 'Tên dự án không được để trống.');
    const p = { id: nextProjectId++, name: body.name.trim(), building_type: body.building_type ?? null, floors: null, updated_at: new Date().toISOString(), owner_id: currentUser.id };
    projects.push(p);
    return send(res, 201, projectView(p));
  }

  if (await handlePlanRoutes(req, res, path, method, currentUser)) return;

  const projectMatch = path.match(/^\/api\/projects\/(\d+)(\/duplicate|\/versions)?$/);
  if (projectMatch) {
    const id = Number(projectMatch[1]);
    const sub = projectMatch[2];
    const p = projects.find((x) => x.id === id);
    const allowed = p && (currentUser.role === 'admin' || p.owner_id === currentUser.id);
    if (!p || !allowed) return fail(res, 404, 'Không tìm thấy dự án.');

    if (!sub && method === 'GET') return send(res, 200, detailView(p));
    if (!sub && method === 'PUT') {
      const body = await readBody(req);
      if (!body) return fail(res, 422, 'Dữ liệu gửi lên không đọc được.');
      if (body.analysis !== undefined) {
        if (!body.analysis || typeof body.analysis !== 'object') return fail(res, 422, 'Thiếu nội dung cập nhật phân tích.');
        if (!p.analysis) return fail(res, 422, 'Chưa có kết quả phân tích để cập nhật. Hãy phân tích bản vẽ trước.');
        if (Array.isArray(body.analysis.confirmed_ids)) {
          const known = new Set(p.analysis.warnings.map((w) => w.id));
          if (!body.analysis.confirmed_ids.every((id) => known.has(id))) {
            return fail(res, 422, 'Có cảnh báo không thuộc lần phân tích này. Tải lại trang rồi thử lại.');
          }
          const wanted = new Set(body.analysis.confirmed_ids);
          p.analysis.warnings = p.analysis.warnings.map((w) => ({ ...w, confirmed: wanted.has(w.id) }));
        }
        if (typeof body.analysis.mm_per_px === 'number' && body.analysis.mm_per_px > 0) {
          p.analysis.mm_per_px = body.analysis.mm_per_px;
        }
      }
      if (typeof body.name === 'string' && body.name.trim()) p.name = body.name.trim();
      if (body.plan !== undefined) {
        if (body.plan !== null && (body.plan.schema_version !== '1.0' || !Array.isArray(body.plan.floors))) {
          return fail(res, 422, 'Mặt bằng không đúng cấu trúc: thiếu schema_version hoặc danh sách tầng.');
        }
        p.plan = body.plan;
      }
      if (body.form_inputs === null) {
        p.form_inputs = null;
      } else if (body.form_inputs !== undefined) {
        const missing = FORM_KEYS.filter((k) => !(k in body.form_inputs));
        if (missing.length) return fail(res, 422, `Biểu mẫu thiếu trường '${missing[0]}'.`);
        p.form_inputs = body.form_inputs;
      }
      p.updated_at = new Date().toISOString();
      return send(res, 200, detailView(p));
    }
    if (!sub && method === 'DELETE') {
      projects.splice(projects.indexOf(p), 1);
      return send(res, 204, undefined);
    }
    if (sub === '/duplicate' && method === 'POST') {
      const copy = { ...p, id: nextProjectId++, name: `${p.name} (bản sao)`, updated_at: new Date().toISOString() };
      projects.push(copy);
      return send(res, 201, projectView(copy));
    }
    if (sub === '/versions' && method === 'GET') {
      return send(res, 200, [{ version_no: 1, created_at: p.updated_at, created_by: ownerOf(p), rules_version: 'mock', note: 'Bản hiện tại', is_current: true }]);
    }
  }

  // ---- Admin ----
  if (path.startsWith('/api/admin/')) {
    if (currentUser.role !== 'admin') return fail(res, 403, 'Bạn không có quyền thực hiện thao tác này.');

    if (path === '/api/admin/users' && method === 'GET') {
      return send(res, 200, users.map(publicUser));
    }
    if (path === '/api/admin/users' && method === 'POST') {
      const body = await readBody(req);
      if (!body || !body.username || !body.full_name || !body.password || !body.role) {
        return fail(res, 422, 'Thiếu thông tin tài khoản.');
      }
      if (users.some((u) => u.username === body.username)) return fail(res, 409, 'Tên đăng nhập đã tồn tại.');
      const u = { id: nextUserId++, username: body.username, full_name: body.full_name, role: body.role, is_active: true, password: body.password };
      users.push(u);
      return send(res, 201, publicUser(u));
    }
    const userMatch = path.match(/^\/api\/admin\/users\/(\d+)$/);
    if (userMatch && method === 'PATCH') {
      const u = users.find((x) => x.id === Number(userMatch[1]));
      if (!u) return fail(res, 404, 'Không tìm thấy người dùng.');
      const body = await readBody(req);
      if (!body) return fail(res, 422, 'Dữ liệu không hợp lệ.');
      if (typeof body.is_active === 'boolean') u.is_active = body.is_active;
      if (body.role === 'admin' || body.role === 'user') u.role = body.role;
      if (typeof body.password === 'string') {
        if (body.password.length < 8) return fail(res, 422, 'Mật khẩu cần ít nhất 8 ký tự.');
        u.password = body.password;
      }
      return send(res, 200, publicUser(u));
    }
  }

  return fail(res, 404, 'Không tìm thấy API này.');
});

function meView(u) {
  return {
    id: u.id,
    username: u.username,
    full_name: u.full_name,
    role: u.role,
    ai_calls_remaining_today: aiLeft(u),
  };
}

server.listen(PORT, '127.0.0.1', () => {
  console.log(`[dev-mock] API giả lập chạy tại http://127.0.0.1:${PORT} (chỉ dùng khi phát triển)`);
});
