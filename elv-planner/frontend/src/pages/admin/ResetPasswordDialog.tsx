import { useEffect, useState, type FormEvent } from 'react';
import { adminApi } from '../../api/endpoints';
import { errorMessage } from '../../api/client';
import type { AdminUser } from '../../api/types';
import { Button } from '../../components/Button';
import { Dialog } from '../../components/Dialog';
import { PasswordField } from '../../components/Field';
import { vi } from '../../i18n/vi';
import { passwordProblem } from '../../lib/rules';

interface Props {
  target: AdminUser | null;
  onClose: () => void;
  onDone: (name: string) => void;
}

export function ResetPasswordDialog({ target, onClose, onDone }: Props) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const open = target !== null;

  useEffect(() => {
    if (open) {
      setPassword('');
      setError(null);
      setFormError(null);
      setSubmitting(false);
    }
  }, [open, target?.id]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target) return;
    const problem = passwordProblem(password);
    if (problem) {
      setError(problem);
      document.getElementById('reset-password-input')?.focus();
      return;
    }
    setError(null);
    setFormError(null);
    setSubmitting(true);
    try {
      await adminApi.updateUser(target.id, { password });
      setPassword('');
      onDone(target.full_name || target.username);
    } catch (err) {
      setFormError(errorMessage(err) || vi.admin.actionFailed);
    } finally {
      setSubmitting(false);
    }
  }

  const name = target ? target.full_name || target.username : '';

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={target ? vi.admin.resetTitle(name) : ''}
      description={vi.admin.resetBody}
      footer={
        <>
          <Button onClick={onClose} disabled={submitting}>
            {vi.admin.cancel}
          </Button>
          <Button type="submit" form="reset-password-form" variant="primary" loading={submitting} loadingLabel={vi.admin.saving}>
            {vi.admin.resetSubmit}
          </Button>
        </>
      }
    >
      {formError ? (
        <div role="alert" className="mb-4 rounded-control border border-danger/40 bg-camera-soft/50 px-4 py-3">
          {formError}
        </div>
      ) : null}
      <form id="reset-password-form" onSubmit={handleSubmit} noValidate>
        <PasswordField
          id="reset-password-input"
          name="password"
          label={vi.admin.newPassword}
          hint={vi.admin.passwordHelp}
          error={error}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          required
        />
      </form>
    </Dialog>
  );
}
