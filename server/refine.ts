/**
 * The prompt agent. Before the orchestrator starts, it asks the ECC `prompt-optimizer` skill to turn a short
 * request into a detailed, complete one. The skill is advisory only: it analyses and rewrites, it never does the task.
 */
import { attachmentBlock, type Attachment } from './uploads';

export const REFINE_SKILL = 'ecc:prompt-optimizer';

/** The prompt agent only reads and rewrites. Everything else is refused without bothering the user. */
export const REFINE_TOOLS: ReadonlySet<string> = new Set(['Read', 'Glob', 'Grep', 'Skill']);

/** Longest rewritten prompt we pass on (the bridge accepts 20 000 characters). */
const MAX_OPTIMIZED = 8000;

/** What the prompt agent is asked: use the skill, never ask questions, never do the task, answer with the prompt only. */
export function refineRequest(draft: string): string {
  return [
    `Use the ${REFINE_SKILL} skill on the draft prompt below.`,
    '',
    'Rules for this run:',
    '- Do NOT do the task itself and do NOT write or change any file. You only rewrite the prompt.',
    '- Do NOT ask me questions. Where context is missing, assume a sensible default and say so inside the prompt.',
    '- If the draft is only a short follow-up in an ongoing conversation, keep the rewrite close to it and invent no context.',
    '- Reply with ONLY the "Optimized Prompt — Full Version" inside one fenced code block. No diagnosis, no other sections.',
    '- Write the prompt in the same language as the draft.',
    '',
    'DRAFT PROMPT:',
    '<<<',
    draft,
    '>>>',
  ].join('\n');
}

/**
 * Pulls the rewritten prompt out of the skill's answer: the first fenced code block.
 * If there is none (or it is empty), the original prompt is used, so a failed rewrite never blocks the task.
 */
export function extractOptimized(answer: string, draft: string): string {
  return extractBlock(answer) ?? draft;
}

/** The first fenced code block of an answer, or null when there is no usable one. */
export function extractBlock(answer: string): string | null {
  const m = /```[^\n]*\n([\s\S]*?)```/.exec(answer);
  const body = m?.[1]?.trim() ?? '';
  if (body.length < 10) return null;
  return body.length > MAX_OPTIMIZED ? `${body.slice(0, MAX_OPTIMIZED)}…` : body;
}

/**
 * The prompt workspace: the user writes an idea with the prompt agent, then keeps adding comments and data.
 * First round (no current prompt): same as an automatic rewrite. Later rounds: improve the user's latest version.
 */
export function composeRequest(idea: string, current?: string, feedback?: string, files: readonly AttachedFile[] = []): string {
  const base = composeBase(idea, current, feedback);
  if (files.length === 0) return base;
  return [
    base,
    '',
    attachmentBlock(files),
    '',
    'Use what these files show to make the prompt precise. Name each file inside the prompt where it matters, so whoever receives the prompt knows to read it.',
  ].join('\n');
}

/** A file the user attached: its display name and where to read it. */
export type AttachedFile = Pick<Attachment, 'name' | 'path'>;

function composeBase(idea: string, current?: string, feedback?: string): string {
  if (!current?.trim()) return refineRequest(idea);
  return [
    `Use the ${REFINE_SKILL} skill to improve a prompt that I am writing together with you.`,
    '',
    'Rules for this run:',
    '- Do NOT do the task itself and do NOT write or change any file. You only improve the prompt.',
    '- Do NOT ask me questions. Where context is missing, assume a sensible default and say so inside the prompt.',
    '- Keep what is already in my current prompt, including my own edits. Fold my new comments and data into it.',
    '- My extra data can be pasted text, or paths of files in the project: read those files and use what they contain.',
    '- Reply with ONLY the improved prompt, in full, inside one fenced code block. No diagnosis, no other sections.',
    '- Write the prompt in the same language as my current prompt.',
    '',
    'ORIGINAL IDEA:',
    '<<<',
    idea,
    '>>>',
    '',
    'MY CURRENT PROMPT (latest version):',
    '<<<',
    current,
    '>>>',
    '',
    'MY NEW COMMENTS AND EXTRA DATA:',
    '<<<',
    feedback?.trim() || '(none)',
    '>>>',
  ].join('\n');
}

/** Demo mode: a fake round of the workspace, so the whole flow can be tried for free. */
export function demoCompose(idea: string, current?: string, feedback?: string, fileNames: readonly string[] = []): string {
  const note = feedback?.trim();
  const body = !current?.trim() ? demoOptimized(idea) : note ? `${current.trimEnd()}\n\n- Bổ sung theo ý bạn: ${note}` : current;
  // The attachments line is rewritten every round, so it always matches the files that are attached now.
  const clean = body.replace(/\n*Tệp đính kèm cần dùng:.*$/m, '').trimEnd();
  return fileNames.length > 0 ? `${clean}\n\nTệp đính kèm cần dùng: ${fileNames.join(', ')}` : clean;
}

/** Demo mode: a fake but realistic rewrite, so the whole flow can be tried for free. */
export function demoOptimized(draft: string): string {
  return [
    `Mục tiêu: ${draft.trim()}`,
    '',
    'Yêu cầu chi tiết:',
    '- Dùng công nghệ sẵn có của dự án, theo đúng cấu trúc và quy ước hiện tại.',
    '- Nêu rõ phạm vi: file/thư mục nào được sửa, phần nào không được đụng tới.',
    '- Xử lý lỗi và trường hợp biên; không để lộ khoá bí mật.',
    '',
    'Quy trình: /plan → /tdd → /code-review → /verify.',
    '',
    'Tiêu chí nghiệm thu:',
    '- Toàn bộ test chạy qua, bao phủ từ 80%.',
    '- Giao diện chạy tốt trên điện thoại và máy tính.',
    '',
    '(Bản demo: đây là nội dung mẫu, không phải kết quả thật.)',
  ].join('\n');
}
