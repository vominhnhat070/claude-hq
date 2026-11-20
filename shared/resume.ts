import type { AgentEvent } from './events';

/**
 * Did the last run stop before the Orchestrator finished (the account's usage limit, a crash, or the user pressing Stop)?
 * True when the newest Orchestrator started and then hit an error with no "done" after it.
 */
export function interruptedRun(events: readonly AgentEvent[]): boolean {
  let orchestrator: string | null = null;
  let from = -1;
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]!;
    if (e.type === 'agent_started' && e.role === 'orchestrator') {
      orchestrator = e.agentId;
      from = i;
      break;
    }
  }
  if (!orchestrator) return false;
  for (let i = events.length - 1; i > from; i--) {
    const e = events[i]!;
    if (e.type === 'agent_done' && e.agentId === orchestrator) return false;
    if (e.type === 'agent_error' && e.agentId === orchestrator) return true;
  }
  return false;
}

const RESUME_FIRST_LINE = 'The previous run on this task was stopped before it finished. Continue it, do not start over.';

/** Is this request the "continue" request built by `buildResumePrompt`? Then only QA is required, not the whole team again. */
export function isResumePrompt(text: string): boolean {
  return text.startsWith(RESUME_FIRST_LINE);
}

/** The request that continues a stopped run: look at what is already on disk, then finish only what is missing. */
export function buildResumePrompt(original: string): string {
  return [
    RESUME_FIRST_LINE,
    '1. List the files already in the project folder and read the main ones.',
    '2. Compare them with the original request below and write down what is done and what is missing.',
    '3. Hand only the missing or broken parts to the right team members, then finish with hq-qa as usual.',
    '',
    'Original request:',
    original,
  ].join('\n');
}
