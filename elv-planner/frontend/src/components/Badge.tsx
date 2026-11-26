import type { ReactNode } from 'react';
import { AlertTriangle, Camera, Check, Wifi } from 'lucide-react';
import { cx } from '../lib/format';

/**
 * Nhãn trạng thái. Màu luôn đi kèm biểu tượng và chữ, không chỉ dựa vào màu:
 * camera = đỏ, wifi = xanh dương, vàng = cần xác nhận.
 */
export type BadgeTone = 'neutral' | 'camera' | 'wifi' | 'confirm' | 'success' | 'accent';

const tones: Record<BadgeTone, string> = {
  neutral: 'bg-surface-muted text-ink-soft ring-line-strong/40',
  camera: 'bg-camera-soft text-camera-ink ring-camera/30',
  wifi: 'bg-wifi-soft text-wifi-ink ring-wifi/30',
  confirm: 'bg-warn-soft text-warn-ink ring-warn/40',
  success: 'bg-success-soft text-success ring-success/30',
  accent: 'bg-accent-soft text-accent-ink ring-accent/30',
};

const defaultIcon: Partial<Record<BadgeTone, ReactNode>> = {
  camera: <Camera className="size-4" aria-hidden="true" />,
  wifi: <Wifi className="size-4" aria-hidden="true" />,
  confirm: <AlertTriangle className="size-4" aria-hidden="true" />,
  success: <Check className="size-4" aria-hidden="true" />,
};

export function Badge({
  tone = 'neutral',
  icon,
  children,
  className,
}: {
  tone?: BadgeTone;
  icon?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const shown = icon ?? defaultIcon[tone] ?? null;
  return (
    <span
      className={cx(
        'inline-flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold ring-1 ring-inset',
        tones[tone],
        className,
      )}
    >
      {shown}
      <span className="min-w-0 wrap-anywhere">{children}</span>
    </span>
  );
}
