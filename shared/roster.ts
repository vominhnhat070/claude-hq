/**
 * "Required team": which team members a request needs, and which of them never got any work.
 * Pure text matching on the request, so a wrong guess is possible: it only ever adds one follow-up round, never loops.
 */

/** Lower case, no accents, so "Đăng nhập" and "dang nhap" are the same. */
const plain = (s: string): string =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd');

const BUILD_VERB = /\b(lam|tao|xay dung|xay|thiet ke|code|viet|phat trien|build|create|make|develop|design)\b/;
const BUILD_THING = /\b(web|website|trang web|trang|landing|app|ung dung|giao dien|frontend|backend|api|dashboard|cua hang|shop|portfolio|blog|phan mem|he thong|du an|san pham)\b/;
const WRITES_TEXT = /\b(trang web|website|landing|trang chu|gioi thieu|blog|portfolio|noi dung|bai viet|cua hang|quan|thuong hieu|ban hang)\b/;
const HAS_DATA = /\b(co so du lieu|csdl|database|sql|sqlite|postgres|mysql|luu tru|luu (thong tin|du lieu|don|khach)|quan ly|danh sach|don hang|ton kho|bao cao|thong ke|import|export|nhap xuat|excel|csv|crud)\b/;
const NEEDS_SECURITY = /\b(form|dang nhap|dang ky|tai khoan|mat khau|thanh toan|payment|login|signup|upload|tai len|email|api key|token|admin)\b/;
const NEEDS_RESEARCH = /\b(nghien cuu|doi thu|thi truong|tham khao|xu huong|so sanh|anh|hinh anh|hinh minh hoa|photo|image)\b/;

/**
 * The team members a build request needs (subagent names such as `hq-designer`), or an empty list when the request
 * is not a build task (a question, a chat). QA is always in the list for a build and always last.
 */
export function requiredAgents(request: string): string[] {
  const t = plain(request);
  if (!BUILD_VERB.test(t) || !BUILD_THING.test(t)) return [];
  const need = new Set<string>(['hq-designer', 'hq-coder']);
  if (NEEDS_RESEARCH.test(t)) need.add('hq-researcher');
  if (WRITES_TEXT.test(t)) need.add('hq-writer');
  if (HAS_DATA.test(t)) need.add('hq-data');
  if (NEEDS_SECURITY.test(t)) need.add('hq-security');
  need.add('hq-qa');
  return [...need];
}

/** Which required members never got any work (in the required order). */
export function missingAgents(required: readonly string[], delegated: ReadonlySet<string>): string[] {
  return required.filter((a) => !delegated.has(a));
}

/** The subagent name at the start of a hand-over text such as "hq-coder: Write index.html", or null. */
export function agentNameOf(text: string): string | null {
  return /^(hq-[a-z]+)\b/.exec(text)?.[1] ?? null;
}

/** The one follow-up round: give the missing members their part, then QA again. */
export function buildRosterPrompt(original: string, missing: readonly string[]): string {
  const needsQa = missing.includes('hq-qa');
  return [
    'The run is finished, but these required team members never worked on it: ' + missing.join(', ') + '.',
    '1. Look at the files already in the project folder.',
    '2. Give each missing member their part with the Agent tool, with a precise brief based on what is on disk and on the original request below. Do not redo work that is already good.',
    needsQa ? '3. hq-qa goes last, after the others are done.' : '3. When they are done, run hq-qa again on everything that changed.',
    '4. Finish with the QA result and how to open or run the product.',
    '',
    'Original request:',
    original,
  ].join('\n');
}
