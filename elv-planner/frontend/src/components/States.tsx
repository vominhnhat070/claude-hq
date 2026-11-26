import type { ReactNode } from 'react';
import { AlertCircle, Inbox, Loader2 } from 'lucide-react';
import { vi } from '../i18n/vi';
import { Button } from './Button';

export function LoadingBlock({ label = vi.app.loading }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-3 py-12 text-ink-soft">
      <Loader2 className="size-5 motion-safe:animate-spin" aria-hidden="true" />
      <span className="text-base">{label}</span>
    </div>
  );
}

export function ErrorBlock({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-card border border-danger/30 bg-camera-soft/40 p-4 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-2 text-danger">
        <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
        <p className="font-medium text-ink">{message}</p>
      </div>
      {onRetry ? (
        <Button onClick={onRetry} className="shrink-0">
          {vi.common.retry}
        </Button>
      ) : null}
    </div>
  );
}

export function EmptyBlock({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card border border-dashed border-line-strong bg-surface px-6 py-12 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-accent-soft text-accent-ink">
        <Inbox className="size-6" aria-hidden="true" />
      </span>
      <h2 className="text-lg font-bold">{title}</h2>
      <p className="max-w-md text-ink-soft">{body}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
