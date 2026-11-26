import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { Waypoints } from 'lucide-react';
import { authApi } from '../api/endpoints';
import { ApiError, errorMessage } from '../api/client';
import { Button } from '../components/Button';
import { PasswordField, TextField } from '../components/Field';
import { vi } from '../i18n/vi';
import { useAuth } from '../lib/auth';

interface LocationState {
  from?: string;
}

export function LoginPage() {
  const { status, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as LocationState | null)?.from ?? '/projects';

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [usernameError, setUsernameError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  if (status === 'authenticated') return <Navigate to={from} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    const u = username.trim();
    const p = password;
    const uErr = u ? null : vi.auth.required;
    const pErr = p ? null : vi.auth.required;
    setUsernameError(uErr);
    setPasswordError(pErr);
    if (uErr || pErr) {
      // Đưa focus về ô đầu tiên còn lỗi.
      document.getElementById(uErr ? 'login-username' : 'login-password')?.focus();
      setFormError(vi.auth.required);
      return;
    }

    setSubmitting(true);
    try {
      const res = await authApi.login(u, p);
      signIn(res.user);
      navigate(from, { replace: true });
    } catch (err) {
      // 401 là sai tài khoản hoặc mật khẩu. Các mã khác (429 khóa tạm, 403 phiên, mạng) giữ thông báo của máy chủ.
      if (err instanceof ApiError && err.status === 401) {
        setFormError(vi.auth.invalidCredentials);
      } else {
        setFormError(errorMessage(err));
      }
      setPassword('');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <span className="flex size-12 items-center justify-center rounded-card bg-accent text-white" aria-hidden="true">
            <Waypoints className="size-7" />
          </span>
          <div>
            <p className="text-xl font-bold tracking-tight">{vi.app.name}</p>
            <p className="mt-1 text-sm text-ink-soft">{vi.app.tagline}</p>
          </div>
        </div>

        <section className="rounded-card bg-surface p-6 shadow-card ring-1 ring-line sm:p-8" aria-labelledby="login-title">
          <h1 id="login-title" className="text-2xl font-bold tracking-tight">
            {vi.auth.loginTitle}
          </h1>
          <p className="mt-2 text-ink-soft">{vi.auth.loginLead}</p>

          {formError ? (
            <div
              role="alert"
              className="mt-5 rounded-control border border-danger/40 bg-camera-soft/50 px-4 py-3 text-ink"
            >
              {formError}
            </div>
          ) : null}

          <form className="mt-6 flex flex-col gap-5" onSubmit={handleSubmit} noValidate>
            <TextField
              id="login-username"
              name="username"
              label={vi.auth.username}
              hint={vi.auth.usernameHelp}
              error={usernameError}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
            <PasswordField
              id="login-password"
              name="password"
              label={vi.auth.password}
              error={passwordError}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
            <Button
              type="submit"
              variant="primary"
              block
              loading={submitting}
              loadingLabel={vi.auth.submittingLogin}
            >
              {vi.auth.submitLogin}
            </Button>
          </form>
        </section>
      </div>
    </div>
  );
}
