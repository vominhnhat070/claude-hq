import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// Chỉ đọc biến môi trường khi chạy trên Node; không cần @types/node.
declare const process: { env: Record<string, string | undefined> } | undefined;

// Dev: /api được chuyển tới backend FastAPI ở cổng 8000.
// Có thể đổi khi thử với mock: VITE_API_TARGET=http://127.0.0.1:8010
const apiTarget = (typeof process !== 'undefined' && process?.env.VITE_API_TARGET) || 'http://localhost:8000';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: false,
      },
    },
  },
  preview: {
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: false,
      },
    },
  },
});
