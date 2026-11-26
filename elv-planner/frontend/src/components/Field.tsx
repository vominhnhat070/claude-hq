import { useId, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { vi } from '../i18n/vi';
import { cx } from '../lib/format';

interface ShellProps {
  id: string;
  label: string;
  hint?: string;
  error?: string | null;
  required?: boolean;
  children: ReactNode;
}

/** Khung chung: nhãn luôn hiện, gợi ý và lỗi gắn với ô bằng aria-describedby. */
function FieldShell({ id, label, hint, error, required, children }: ShellProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold text-ink">
        {label}
        {required ? <span className="ml-1 font-normal text-ink-soft">({vi.common.required.toLowerCase()})</span> : null}
      </label>
      {children}
      {hint && !error ? (
        <p id={`${id}-hint`} className="text-sm text-ink-soft">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-sm font-medium text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function describedByFor(id: string, hint?: string, error?: string | null): string | undefined {
  const ids = [error ? `${id}-error` : null, hint && !error ? `${id}-hint` : null].filter(Boolean);
  return ids.length ? ids.join(' ') : undefined;
}

function useFieldId(explicit?: string): string {
  const generated = useId();
  return explicit ?? `f-${generated}`;
}

const controlBase =
  'min-h-11 w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-base text-ink ' +
  'placeholder:text-ink-soft/80 transition-colors duration-150 ' +
  'aria-[invalid=true]:border-danger aria-[invalid=true]:ring-1 aria-[invalid=true]:ring-danger ' +
  'disabled:bg-surface-muted disabled:text-ink-soft';

type TextProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  hint?: string;
  error?: string | null;
  required?: boolean;
};

export function TextField({ id: idProp, label, hint, error, required, className, ...rest }: TextProps) {
  const id = useFieldId(idProp);
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} required={required}>
      <input
        {...rest}
        id={id}
        className={cx(controlBase, className)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedByFor(id, hint, error)}
        required={required}
      />
    </FieldShell>
  );
}

export function PasswordField({ id: idProp, label, hint, error, required, className, ...rest }: TextProps) {
  const id = useFieldId(idProp);
  const [visible, setVisible] = useState(false);
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} required={required}>
      <div className="relative">
        <input
          {...rest}
          id={id}
          type={visible ? 'text' : 'password'}
          className={cx(controlBase, 'pr-12', className)}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedByFor(id, hint, error)}
          required={required}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? vi.auth.hidePassword : vi.auth.showPassword}
          aria-pressed={visible}
          className="absolute right-1 top-1/2 inline-flex size-11 -translate-y-1/2 items-center justify-center rounded-control text-ink-soft hover:bg-surface-muted hover:text-ink"
        >
          {visible ? <EyeOff className="size-5" aria-hidden="true" /> : <Eye className="size-5" aria-hidden="true" />}
        </button>
      </div>
    </FieldShell>
  );
}

export interface SelectOption {
  value: string;
  label: string;
}

type SelectProps = SelectHTMLAttributes<HTMLSelectElement> & {
  id?: string;
  label: string;
  options: SelectOption[];
  hint?: string;
  error?: string | null;
  required?: boolean;
};

export function SelectField({ id: idProp, label, options, hint, error, required, className, ...rest }: SelectProps) {
  const id = useFieldId(idProp);
  return (
    <FieldShell id={id} label={label} hint={hint} error={error} required={required}>
      <select
        {...rest}
        id={id}
        className={cx(controlBase, 'pr-8', className)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedByFor(id, hint, error)}
        required={required}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </FieldShell>
  );
}
