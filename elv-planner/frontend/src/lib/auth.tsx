import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { authApi } from '../api/endpoints';
import { setUnauthorizedHandler } from '../api/client';
import type { CurrentUser } from '../api/types';

type AuthStatus = 'checking' | 'anonymous' | 'authenticated';

interface AuthContextValue {
  status: AuthStatus;
  user: CurrentUser | null;
  /** Gọi sau khi đăng nhập thành công. */
  signIn: (user: CurrentUser) => void;
  /** Tải lại thông tin người dùng (ví dụ sau khi dùng lượt AI). */
  refresh: () => Promise<void>;
  /** Xóa phiên phía client. Việc gọi API đăng xuất do người gọi thực hiện. */
  clearSession: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('checking');
  const [user, setUser] = useState<CurrentUser | null>(null);

  const clearSession = useCallback(() => {
    setUser(null);
    setStatus('anonymous');
  }, []);

  const signIn = useCallback((next: CurrentUser) => {
    setUser(next);
    setStatus('authenticated');
  }, []);

  const refresh = useCallback(async () => {
    try {
      const me = await authApi.me();
      signIn(me);
    } catch {
      clearSession();
    }
  }, [clearSession, signIn]);

  // Khi bất kỳ API nào trả 401, quay về trạng thái chưa đăng nhập.
  useEffect(() => {
    setUnauthorizedHandler(clearSession);
    return () => setUnauthorizedHandler(null);
  }, [clearSession]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, signIn, refresh, clearSession }),
    [status, user, signIn, refresh, clearSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth phải dùng bên trong AuthProvider');
  return ctx;
}
