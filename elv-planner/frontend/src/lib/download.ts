/**
 * Lưu một Blob thành file trên máy người dùng (tạo liên kết tạm rồi bấm). Thu hồi URL sau ít giây
 * để trình duyệt kịp bắt đầu tải.
 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
