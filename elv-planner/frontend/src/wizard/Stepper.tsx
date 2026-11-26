import { Check } from 'lucide-react';
import { vi } from '../i18n/vi';
import { cx } from '../lib/format';

interface StepperProps {
  current: number; // 1..total
  total: number;
  labels: Array<{ label: string }>;
  onSelect: (step: number) => void;
}

/**
 * Thanh bước. Máy tính: đủ 5 bước theo hàng ngang, mỗi bước là một nút.
 * Điện thoại: dạng rút gọn gồm dòng "Bước x trên 5", tên bước hiện tại và thanh tiến độ.
 * Cả hai đều là danh sách nút, bàn phím tab được.
 */
export function Stepper({ current, total, labels, onSelect }: StepperProps) {
  const currentLabel = labels[current - 1]?.label ?? '';
  const percent = Math.round((current / total) * 100);

  return (
    <nav aria-label={vi.wizard.stepsLabel}>
      {/* Điện thoại */}
      <div className="md:hidden">
        <div className="flex items-baseline justify-between gap-3">
          <p className="text-sm font-semibold text-accent-ink">{vi.wizard.compactProgress(current, total)}</p>
          <p className="text-sm text-ink-soft tabular">{percent}%</p>
        </div>
        <p className="mt-1 text-lg font-bold wrap-anywhere">{currentLabel}</p>
        <div
          className="mt-3 h-2 w-full overflow-hidden rounded-full bg-line"
          role="progressbar"
          aria-valuemin={1}
          aria-valuemax={total}
          aria-valuenow={current}
          aria-valuetext={vi.wizard.compactProgress(current, total)}
          aria-label={vi.wizard.stepsLabel}
        >
          <div className="h-full rounded-full bg-accent transition-[width] duration-200 ease-out" style={{ width: `${percent}%` }} />
        </div>
      </div>

      {/* Máy tính */}
      <ol className="hidden grid-cols-5 gap-2 md:grid">
        {labels.map((step, index) => {
          const n = index + 1;
          const isCurrent = n === current;
          const isDone = n < current;
          return (
            <li key={step.label} className="min-w-0">
              <button
                type="button"
                onClick={() => onSelect(n)}
                aria-current={isCurrent ? 'step' : undefined}
                className={cx(
                  'flex min-h-11 w-full items-center gap-3 rounded-card border px-3 py-2.5 text-left transition-colors duration-150',
                  isCurrent
                    ? 'border-accent bg-accent-soft text-accent-ink'
                    : 'border-line bg-surface text-ink hover:border-line-strong hover:bg-surface-muted',
                )}
              >
                <span
                  className={cx(
                    'flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-bold tabular',
                    isCurrent && 'bg-accent text-white',
                    isDone && 'bg-success-soft text-success',
                    !isCurrent && !isDone && 'bg-surface-muted text-ink-soft ring-1 ring-line-strong/50',
                  )}
                  aria-hidden="true"
                >
                  {isDone ? <Check className="size-4" /> : n}
                </span>
                <span className="min-w-0 text-sm font-semibold leading-snug wrap-anywhere">{step.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
