import { useCallback, useEffect, useState } from 'react';
import { KeyRound, Lock, Plus, Unlock } from 'lucide-react';
import { adminApi } from '../api/endpoints';
import { errorMessage } from '../api/client';
import type { AdminUser, UserRole } from '../api/types';
import { Badge } from '../components/Badge';
import { Button } from '../components/Button';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/States';
import { useToast } from '../components/Toast';
import { vi } from '../i18n/vi';
import { useAuth } from '../lib/auth';
import { CreateUserDialog } from './admin/CreateUserDialog';
import { ResetPasswordDialog } from './admin/ResetPasswordDialog';

const ROLE_OPTIONS: UserRole[] = ['user', 'admin'];

export function AdminUsersPage() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminUser | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setUsers(await adminApi.listUsers());
    } catch (err) {
      setLoadError(errorMessage(err) || vi.admin.loadFailed);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function replaceUser(updated: AdminUser) {
    setUsers((current) => (current ?? []).map((u) => (u.id === updated.id ? { ...u, ...updated } : u)));
  }

  async function toggleActive(target: AdminUser) {
    if (me && target.id === me.id) {
      toast.show(vi.admin.selfLockBlocked, 'error');
      return;
    }
    const next = !target.is_active;
    setBusyId(target.id);
    try {
      const updated = await adminApi.updateUser(target.id, { is_active: next });
      replaceUser({ ...target, ...updated, is_active: next });
      const name = target.full_name || target.username;
      toast.show(next ? vi.admin.unlockedOk(name) : vi.admin.lockedOk(name));
    } catch (err) {
      toast.show(errorMessage(err) || vi.admin.actionFailed, 'error');
    } finally {
      setBusyId(null);
    }
  }

  async function changeRole(target: AdminUser, role: UserRole) {
    if (role === target.role) return;
    setBusyId(target.id);
    try {
      const updated = await adminApi.updateUser(target.id, { role });
      replaceUser({ ...target, ...updated, role });
      toast.show(vi.admin.roleOk(target.full_name || target.username));
    } catch (err) {
      toast.show(errorMessage(err) || vi.admin.actionFailed, 'error');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{vi.admin.title}</h1>
          <p className="mt-2 max-w-2xl text-ink-soft">{vi.admin.lead}</p>
        </div>
        <Button variant="primary" onClick={() => setCreating(true)} icon={<Plus className="size-5" />} className="w-full sm:w-auto">
          {vi.admin.newUser}
        </Button>
      </div>

      {loadError ? <ErrorBlock message={loadError} onRetry={() => void load()} /> : null}
      {!users && !loadError ? <LoadingBlock /> : null}

      {users && users.length === 0 ? (
        <EmptyBlock title={vi.admin.emptyTitle} body={vi.admin.emptyBody} />
      ) : null}

      {users && users.length > 0 ? (
        <ul className="flex flex-col gap-3" aria-label={vi.admin.title}>
          {users.map((u) => {
            const isMe = me?.id === u.id;
            const name = u.full_name || u.username;
            const busy = busyId === u.id;
            return (
              <li
                key={u.id}
                className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card ring-1 ring-line md:grid md:grid-cols-[minmax(0,2fr)_minmax(0,1.1fr)_minmax(0,1fr)_auto] md:items-center md:gap-4"
              >
                <div className="min-w-0">
                  <p className="font-semibold wrap-anywhere">
                    {name} {isMe ? <span className="font-normal text-ink-soft">{vi.admin.you}</span> : null}
                  </p>
                  <p className="text-sm text-ink-soft wrap-anywhere">{u.username}</p>
                </div>

                <div className="flex items-center gap-2">
                  <label htmlFor={`role-${u.id}`} className="text-sm text-ink-soft md:sr-only">
                    {vi.admin.roleLabel}
                  </label>
                  <select
                    id={`role-${u.id}`}
                    value={u.role}
                    disabled={busy || isMe}
                    onChange={(e) => void changeRole(u, e.target.value as UserRole)}
                    className="min-h-11 min-w-0 flex-1 rounded-control border border-line-strong bg-surface px-3 text-base disabled:bg-surface-muted disabled:text-ink-soft md:flex-none"
                    aria-label={`${vi.admin.roleLabel}: ${name}`}
                  >
                    {ROLE_OPTIONS.map((r) => (
                      <option key={r} value={r}>
                        {vi.admin.roles[r] ?? r}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  {u.is_active ? (
                    <Badge tone="success">{vi.admin.active}</Badge>
                  ) : (
                    <Badge tone="confirm" icon={<Lock className="size-4" aria-hidden="true" />}>
                      {vi.admin.locked}
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 md:justify-end">
                  <Button
                    onClick={() => void toggleActive(u)}
                    disabled={busy || isMe}
                    icon={u.is_active ? <Lock className="size-5" /> : <Unlock className="size-5" />}
                    aria-label={`${u.is_active ? vi.admin.lock : vi.admin.unlock}: ${name}`}
                    className="flex-1 md:flex-none"
                  >
                    {u.is_active ? vi.admin.lock : vi.admin.unlock}
                  </Button>
                  <Button
                    onClick={() => setResetTarget(u)}
                    disabled={busy}
                    icon={<KeyRound className="size-5" />}
                    aria-label={`${vi.admin.resetPassword}: ${name}`}
                    className="flex-1 md:flex-none"
                  >
                    {vi.admin.resetPassword}
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      ) : null}

      <CreateUserDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(created) => {
          setCreating(false);
          toast.show(vi.admin.createdOk(created.full_name || created.username));
          void load();
        }}
      />

      <ResetPasswordDialog
        target={resetTarget}
        onClose={() => setResetTarget(null)}
        onDone={(name) => {
          setResetTarget(null);
          toast.show(vi.admin.resetOk(name));
        }}
      />
    </div>
  );
}
