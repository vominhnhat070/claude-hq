import { useEffect, useState, type FormEvent } from 'react';
import { adminApi } from '../../api/endpoints';
import { errorMessage } from '../../api/client';
import type { AdminUser, UserRole } from '../../api/types';
import { Button } from '../../components/Button';
import { Dialog } from '../../components/Dialog';
import { PasswordField, SelectField, TextField } from '../../components/Field';
import { vi } from '../../i18n/vi';
import { FULL_NAME_MAX, USERNAME_MAX, passwordProblem, usernameProblem } from '../../lib/rules';

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (user: AdminUser) => void;
}

interface Values {
  username: string;
  fullName: string;
  password: string;
  role: UserRole;
}

const EMPTY: Values = { username: '', fullName: '', password: '', role: 'user' };
const ROLE_OPTIONS: UserRole[] = ['user', 'admin'];

export function CreateUserDialog({ open, onClose, onCreated }: Props) {
  const [values, setValues] = useState<Values>(EMPTY);
  const [errors, setErrors] = useState<Partial<Record<keyof Values, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setValues(EMPTY);
      setErrors({});
      setFormError(null);
      setSubmitting(false);
    }
  }, [open]);

  function set<K extends keyof Values>(key: K, value: Values[K]) {
    setValues((v) => ({ ...v, [key]: value }));
  }

  function validate(v: Values): Partial<Record<keyof Values, string>> {
    const next: Partial<Record<keyof Values, string>> = {};
    const usernameError = usernameProblem(v.username);
    if (usernameError) next.username = usernameError;
    const name = v.fullName.trim();
    if (!name) next.fullName = vi.admin.fullNameRequired;
    else if (name.length > FULL_NAME_MAX) next.fullName = vi.admin.fullNameTooLong;
    const passwordError = passwordProblem(v.password);
    if (passwordError) next.password = passwordError;
    return next;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setFormError(null);
    const firstKey = Object.keys(found)[0];
    if (firstKey) {
      document.getElementById(`create-user-${firstKey}`)?.focus();
      return;
    }
    setSubmitting(true);
    try {
      const created = await adminApi.createUser({
        username: values.username.trim(),
        full_name: values.fullName.trim(),
        password: values.password,
        role: values.role,
      });
      onCreated(created);
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={vi.admin.createTitle}
      footer={
        <>
          <Button onClick={onClose} disabled={submitting}>
            {vi.admin.cancel}
          </Button>
          <Button type="submit" form="create-user-form" variant="primary" loading={submitting} loadingLabel={vi.admin.saving}>
            {vi.admin.createSubmit}
          </Button>
        </>
      }
    >
      {formError ? (
        <div role="alert" className="mb-4 rounded-control border border-danger/40 bg-camera-soft/50 px-4 py-3">
          {formError}
        </div>
      ) : null}
      <form id="create-user-form" className="flex flex-col gap-5" onSubmit={handleSubmit} noValidate>
        <TextField
          id="create-user-username"
          name="username"
          label={vi.admin.username}
          hint={vi.admin.usernameHelp}
          error={errors.username}
          value={values.username}
          maxLength={USERNAME_MAX}
          onChange={(e) => set('username', e.target.value)}
          autoCapitalize="none"
          spellCheck={false}
          autoComplete="off"
          required
        />
        <TextField
          id="create-user-fullName"
          name="full_name"
          label={vi.admin.fullName}
          error={errors.fullName}
          value={values.fullName}
          maxLength={FULL_NAME_MAX}
          onChange={(e) => set('fullName', e.target.value)}
          autoComplete="off"
          required
        />
        <PasswordField
          id="create-user-password"
          name="password"
          label={vi.admin.initialPassword}
          hint={vi.admin.passwordHelp}
          error={errors.password}
          value={values.password}
          onChange={(e) => set('password', e.target.value)}
          autoComplete="new-password"
          required
        />
        <SelectField
          id="create-user-role"
          name="role"
          label={vi.admin.role}
          options={ROLE_OPTIONS.map((r) => ({ value: r, label: vi.admin.roles[r] ?? r }))}
          value={values.role}
          onChange={(e) => set('role', e.target.value as UserRole)}
        />
      </form>
    </Dialog>
  );
}
