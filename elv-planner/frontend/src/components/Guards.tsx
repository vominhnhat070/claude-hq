import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { vi } from '../i18n/vi';
import { useAuth } from '../lib/auth';
import { LoadingBlock } from './States';

/** Chỉ cho vào khi đã đăng nhập. Nhớ trang định mở để quay lại sau khi đăng nhập. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === 'checking') return <LoadingBlock label={vi.auth.checking} />;
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

/** Chỉ quản trị viên. Người dùng thường bị chuyển về danh sách dự án. */
export function RequireAdmin() {
  const { user } = useAuth();
  if (user?.role !== 'admin') return <Navigate to="/projects" replace />;
  return <Outlet />;
}
