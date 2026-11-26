import type { Device } from '../../../api/types';

/**
 * Ký hiệu thiết bị trên mặt bằng. Mọi kích thước là px màn hình, nhân với k (mm trên mỗi px)
 * để hình giữ cỡ khi phóng to. Vẽ quanh gốc (0, 0), phần cha đặt vị trí thiết bị.
 * Màu lấy từ token: camera đỏ, wifi xanh dương, rack xám đậm. Lỗi cứng có vòng đỏ đậm và dấu chấm than.
 *
 * Hướng: 0 = +y (Bắc), theo chiều kim đồng hồ. Thân hướng về phía vector (sin, cos), nên xoay -dir
 * so với hướng gốc (0, 1) hướng xuống của màn hình.
 */

interface SymbolProps {
  k: number;
  error?: boolean;
}

/** Camera dome: vòng tròn có chấm ở giữa. */
export function DomeSymbol({ k }: SymbolProps) {
  return (
    <g>
      <circle r={9 * k} fill="var(--color-surface)" stroke="var(--color-camera)" strokeWidth={2 * k} />
      <circle r={3 * k} fill="var(--color-camera)" />
    </g>
  );
}

/** Camera thân: ống kính chữ nhật, thân và đầu ống hướng về phía nhìn. */
export function BodySymbol({ k, dirDeg }: SymbolProps & { dirDeg: number }) {
  return (
    <g transform={`rotate(${-dirDeg})`}>
      <rect x={-6 * k} y={-5 * k} width={12 * k} height={10 * k} rx={1.5 * k} fill="var(--color-surface)" stroke="var(--color-camera)" strokeWidth={2 * k} />
      <rect x={-3.5 * k} y={5 * k} width={7 * k} height={5 * k} fill="var(--color-camera)" />
    </g>
  );
}

/** Wifi AP: vòng tròn đặc với vòng sóng bên ngoài. */
export function ApSymbol({ k }: SymbolProps) {
  return (
    <g>
      <circle r={13 * k} fill="none" stroke="var(--color-wifi)" strokeWidth={1.5 * k} strokeDasharray={`${3 * k} ${3 * k}`} />
      <circle r={8 * k} fill="var(--color-wifi)" stroke="var(--color-surface)" strokeWidth={2 * k} />
      <circle r={2.5 * k} fill="var(--color-surface)" />
    </g>
  );
}

/** Tủ rack: ô vuông xám đậm có chữ RACK. */
export function RackSymbol({ k }: SymbolProps) {
  return (
    <g>
      <rect x={-13 * k} y={-11 * k} width={26 * k} height={22 * k} rx={2 * k} fill="var(--color-plan-wall)" />
      <text y={0} dominantBaseline="central" textAnchor="middle" fontSize={8 * k} fontWeight={700} fill="var(--color-surface)">
        RACK
      </text>
    </g>
  );
}

/** Dấu lỗi cứng: vòng đỏ đậm quanh thiết bị và nhãn chấm than. Luôn đi kèm dòng chữ trong bảng. */
export function ErrorMark({ k, radiusPx }: { k: number; radiusPx: number }) {
  const r = radiusPx * k;
  return (
    <g pointerEvents="none">
      <circle r={r} fill="none" stroke="var(--color-danger)" strokeWidth={3 * k} />
      <g transform={`translate(${r * 0.75} ${-r * 0.75})`}>
        <circle r={6 * k} fill="var(--color-danger)" stroke="var(--color-surface)" strokeWidth={1.5 * k} />
        <text y={0} dominantBaseline="central" textAnchor="middle" fontSize={9 * k} fontWeight={800} fill="var(--color-surface)">
          !
        </text>
      </g>
    </g>
  );
}

/** Chọn chọn một ký hiệu theo loại thiết bị. */
export function DeviceGlyph({ device, k, error }: { device: Device; k: number; error: boolean }) {
  switch (device.type) {
    case 'camera_dome':
      return <DomeSymbol k={k} error={error} />;
    case 'camera_body':
      return <BodySymbol k={k} error={error} dirDeg={device.direction_deg} />;
    case 'ap':
      return <ApSymbol k={k} error={error} />;
    case 'rack':
      return <RackSymbol k={k} error={error} />;
  }
}
