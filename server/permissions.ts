/** How long a question waits before it is denied on its own. */
export const DEFAULT_TIMEOUT_MS = 5 * 60_000;

/** Holds approval questions that wait for the user to click Allow or Deny on the web. */
export class PermissionBroker {
  private pending = new Map<string, (allow: boolean) => void>();

  /** Resolves true/false when answered; an unanswered question is denied after `timeoutMs`. */
  ask(requestId: string, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<boolean> {
    return new Promise<boolean>((resolve) => {
      const timer = setTimeout(() => this.resolve(requestId, false), timeoutMs);
      this.pending.set(requestId, (allow) => {
        clearTimeout(timer);
        resolve(allow);
      });
    });
  }

  has(requestId: string): boolean {
    return this.pending.has(requestId);
  }

  resolve(requestId: string, allow: boolean): boolean {
    const done = this.pending.get(requestId);
    if (!done) return false;
    this.pending.delete(requestId);
    done(allow);
    return true;
  }

  /** Used when a run is interrupted: nothing may stay allowed by accident. */
  cancelAll(): void {
    for (const id of [...this.pending.keys()]) this.resolve(id, false);
  }
}
