/** One line of the live code screen: a file an agent writes or edits, or a command it runs. */
export type CodeKind = 'write' | 'edit' | 'command' | 'read' | 'delegate' | 'warn' | 'info';

export interface CodeEntry {
  id: string;
  ts: number;
  agentId: string;
  kind: CodeKind;
  tool: string;
  /** File path (write, edit, read). */
  file?: string;
  /** The code written, the new text of an edit, the command, or what was handed over. */
  text: string;
  /** The text an edit replaces. */
  before?: string;
}

export const CODE_LIMITS = { text: 6000, before: 2000, entries: 300 } as const;

interface ToolBlock {
  id?: string;
  name?: string;
  input?: Record<string, unknown>;
}

const str = (v: unknown): string => (typeof v === 'string' ? v : '');
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n)}\n… (còn ${s.length - n} ký tự)` : s);

/**
 * Turns a tool call into something worth showing on the code screen, or null when it has nothing to show.
 * Pure: it only reads the tool's input.
 */
export function codeEntryFrom(block: ToolBlock, agentId: string, ts: number): CodeEntry | null {
  const tool = block.name ?? '';
  const input = block.input ?? {};
  const id = block.id || `${ts}-${tool}`;
  const base = { id, ts, agentId, tool };

  switch (tool) {
    case 'Write':
      return { ...base, kind: 'write', file: str(input['file_path']), text: clip(str(input['content']), CODE_LIMITS.text) };
    case 'Edit':
      return {
        ...base,
        kind: 'edit',
        file: str(input['file_path']),
        text: clip(str(input['new_string']), CODE_LIMITS.text),
        before: clip(str(input['old_string']), CODE_LIMITS.before),
      };
    case 'MultiEdit': {
      const edits = Array.isArray(input['edits']) ? (input['edits'] as Array<Record<string, unknown>>) : [];
      return {
        ...base,
        kind: 'edit',
        file: str(input['file_path']),
        text: clip(edits.map((e) => str(e['new_string'])).join('\n…\n'), CODE_LIMITS.text),
        before: clip(edits.map((e) => str(e['old_string'])).join('\n…\n'), CODE_LIMITS.before),
      };
    }
    case 'Bash':
    case 'PowerShell':
      return { ...base, kind: 'command', text: clip(str(input['command']), CODE_LIMITS.text) };
    case 'Read':
      return { ...base, kind: 'read', file: str(input['file_path']), text: '' };
    case 'Glob':
    case 'Grep':
      return { ...base, kind: 'read', text: str(input['pattern']) };
    case 'Agent':
    case 'Task': {
      const who = str(input['subagent_type']) || 'general-purpose';
      const what = str(input['description']);
      return { ...base, kind: 'delegate', text: what ? `${who}: ${what}` : who };
    }
    case 'Skill':
      return { ...base, kind: 'delegate', text: `skill ${str(input['skill'])}` };
    default:
      return null;
  }
}
