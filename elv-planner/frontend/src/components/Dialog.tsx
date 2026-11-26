import { useEffect, useId, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { vi } from '../i18n/vi';
import { IconButton } from './Button';

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  /** Mô tả ngắn nằm ngay dưới tiêu đề. */
  description?: string;
}

/**
 * Hộp thoại dùng thẻ <dialog> gốc: có bẫy focus, phím Esc và trả focus về nút đã mở.
 * Trên điện thoại hộp thoại chiếm gần hết chiều rộng và cuộn được bên trong.
 */
export function Dialog({ open, onClose, title, description, children, footer }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onClose={onClose}
      className={[
        'm-auto w-[calc(100%-2rem)] max-w-lg rounded-card bg-surface p-0 text-ink shadow-pop',
        'backdrop:bg-ink/40',
        'max-h-[calc(100dvh-2rem)] overflow-hidden',
        'open:flex open:flex-col',
      ].join(' ')}
    >
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <h2 id={titleId} className="text-lg font-bold leading-snug wrap-anywhere">
            {title}
          </h2>
          {description ? (
            <p id={descId} className="mt-1 text-sm text-ink-soft">
              {description}
            </p>
          ) : null}
        </div>
        <IconButton label={vi.admin.closeDialog} onClick={onClose}>
          <X className="size-5" aria-hidden="true" />
        </IconButton>
      </div>
      <div className="min-h-0 overflow-y-auto px-5 py-5">{children}</div>
      {footer ? (
        <div className="flex flex-col-reverse gap-2 border-t border-line px-5 py-4 sm:flex-row sm:justify-end">
          {footer}
        </div>
      ) : null}
    </dialog>
  );
}
