import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { LogOut, Sparkles, Waypoints } from 'lucide-react';
import { authApi } from '../api/endpoints';
import { vi } from '../i18n/vi';
import { useAuth } from '../lib/auth';
import { cx } from '../lib/format';
import { Button } from './Button';
import { useToast } from './Toast';

/** Khung chung: thanh trên, điều hướng, số lượt AI và nút đăng xuất. Mọi trang đã đăng nhập đều nằm trong khung này. */
export function AppShell() {
  const { user, clearSession } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const mainRef = useRef<HTMLElement>(null);
  const [loggingOut, setLoggingOut] = useState(false);

  // Khi đổi trang, đưa focus về nội dung chính để người dùng bàn phím và trình đọc màn hình biết trang đã đổi.
  const isFirstRender = useRef(true);
  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    mainRef.current?.focus({ preventScroll: false });
  }, [location.pathname]);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await authApi.logout();
    } catch {
      toast.show(vi.nav.logoutFailed, 'error');
    } finally {
      clearSession();
      setLoggingOut(false);
      navigate('/login', { replace: true });
    }
  }

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    cx(
      'inline-flex min-h-11 items-center px-3 text-base font-semibold border-b-2 transition-colors duration-150',
      isActive
        ? 'border-accent text-accent-ink'
        : 'border-transparent text-ink-soft hover:text-ink hover:border-line-strong',
    );

  const quota = user?.ai_calls_remaining_today;

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-control focus:bg-surface focus:px-4 focus:py-3 focus:shadow-pop"
      >
        {vi.app.skipToContent}
      </a>

      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 sm:px-6">
          <div className="flex min-h-11 items-center gap-2 pr-2">
            <span className="flex size-8 items-center justify-center rounded-control bg-accent text-white" aria-hidden="true">
              <Waypoints className="size-5" />
            </span>
            <span className="text-lg font-bold tracking-tight">{vi.app.name}</span>
          </div>

          <nav aria-label={vi.nav.main} className="order-last flex w-full basis-full items-center gap-1 sm:order-none sm:w-auto sm:basis-auto">
            <NavLink to="/projects" className={linkClass}>
              {vi.nav.projects}
            </NavLink>
            {user?.role === 'admin' ? (
              <NavLink to="/admin/users" className={linkClass}>
                {vi.nav.admin}
              </NavLink>
            ) : null}
          </nav>

          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            {quota !== undefined ? (
              <span
                className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-sm font-semibold text-accent-ink"
                title={vi.nav.aiQuota(quota)}
              >
                <Sparkles className="size-4" aria-hidden="true" />
                <span>{vi.nav.aiQuota(quota)}</span>
              </span>
            ) : (
              <span className="text-sm text-ink-soft">{vi.nav.aiQuotaUnknown}</span>
            )}
            <Button
              variant="ghost"
              onClick={handleLogout}
              loading={loggingOut}
              loadingLabel={vi.nav.loggingOut}
              icon={<LogOut className="size-5" />}
              aria-label={user ? `${vi.nav.logout}, ${vi.nav.signedInAs(user.full_name || user.username)}` : vi.nav.logout}
              className="px-3"
            >
              <span className="hidden sm:inline">{vi.nav.logout}</span>
            </Button>
          </div>
        </div>
      </header>

      <main
        id="main"
        ref={mainRef}
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 focus:outline-none sm:px-6 sm:py-8"
      >
        <Outlet />
      </main>
    </div>
  );
}
