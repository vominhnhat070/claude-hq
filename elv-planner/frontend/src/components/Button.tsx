import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { cx } from '../lib/format';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  /** Hiện spinner và khóa nút trong lúc chờ máy chủ. */
  loading?: boolean;
  loadingLabel?: string;
  icon?: ReactNode;
  block?: boolean;
}

// Mọi nút tối thiểu 44px chiều cao (vùng chạm trên điện thoại).
const variants: Record<Variant, string> = {
  primary:
    'bg-accent text-white hover:bg-accent-hover disabled:bg-accent/50 disabled:text-white/90',
  secondary:
    'bg-surface text-ink border border-line-strong hover:bg-surface-muted disabled:text-ink-soft disabled:border-line',
  ghost: 'bg-transparent text-accent-ink hover:bg-accent-soft disabled:text-ink-soft',
  danger: 'bg-danger text-white hover:bg-danger-hover disabled:bg-danger/50',
};

export function Button({
  variant = 'secondary',
  loading = false,
  loadingLabel,
  icon,
  block = false,
  className,
  children,
  disabled,
  type = 'button',
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cx(
        'inline-flex min-h-11 items-center justify-center gap-2 rounded-control px-4 py-2 text-base font-semibold',
        'transition-colors duration-150 ease-out active:translate-y-px',
        'focus-visible:outline-accent',
        block && 'w-full',
        variants[variant],
        className,
      )}
      {...rest}
    >
      {loading ? (
        <Loader2 className="size-5 motion-safe:animate-spin" aria-hidden="true" />
      ) : (
        icon && <span className="inline-flex shrink-0" aria-hidden="true">{icon}</span>
      )}
      <span>{loading && loadingLabel ? loadingLabel : children}</span>
    </button>
  );
}

/** Nút chỉ có biểu tượng: bắt buộc có nhãn truy cập. */
export function IconButton({
  label,
  children,
  className,
  variant = 'ghost',
  ...rest
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> & {
  label: string;
  children: ReactNode;
  variant?: Variant;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cx(
        'inline-flex size-11 shrink-0 items-center justify-center rounded-control',
        'transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50',
        variants[variant],
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}
