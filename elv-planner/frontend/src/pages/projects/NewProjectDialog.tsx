import { useEffect, useState, type FormEvent } from 'react';
import { projectsApi } from '../../api/endpoints';
import { errorMessage } from '../../api/client';
import { Button } from '../../components/Button';
import { SelectField, TextField } from '../../components/Field';
import { Dialog } from '../../components/Dialog';
import { vi } from '../../i18n/vi';
import { PROJECT_NAME_MAX } from '../../lib/rules';
import type { BuildingType } from '../../api/types';

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (projectId: number) => void;
}

export function NewProjectDialog({ open, onClose, onCreated }: Props) {
  const [name, setName] = useState('');
  const [buildingType, setBuildingType] = useState<BuildingType | ''>('');
  const [nameError, setNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Mỗi lần mở lại hộp thoại là một form trống.
  useEffect(() => {
    if (open) {
      setName('');
      setBuildingType('');
      setNameError(null);
      setFormError(null);
      setSubmitting(false);
    }
  }, [open]);

  const typeOptions = [
    { value: '', label: vi.newProject.buildingTypeNone },
    ...Object.entries(vi.projects.buildingTypes).map(([value, label]) => ({ value, label })),
  ];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setNameError(vi.newProject.nameRequired);
      return;
    }
    if (trimmed.length > PROJECT_NAME_MAX) {
      setNameError(vi.newProject.nameTooLong);
      return;
    }
    setNameError(null);
    setFormError(null);
    setSubmitting(true);
    try {
      const created = await projectsApi.create(
        buildingType ? { name: trimmed, building_type: buildingType } : { name: trimmed },
      );
      onCreated(created.id);
    } catch (err) {
      setFormError(errorMessage(err));
      setSubmitting(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={vi.newProject.title}
      footer={
        <>
          <Button onClick={onClose} disabled={submitting}>
            {vi.projects.cancel}
          </Button>
          <Button type="submit" form="new-project-form" variant="primary" loading={submitting} loadingLabel={vi.newProject.creating}>
            {vi.newProject.create}
          </Button>
        </>
      }
    >
      {formError ? (
        <div role="alert" className="mb-4 rounded-control border border-danger/40 bg-camera-soft/50 px-4 py-3">
          {formError}
        </div>
      ) : null}
      <form id="new-project-form" className="flex flex-col gap-5" onSubmit={handleSubmit} noValidate>
        <TextField
          id="new-project-name"
          name="name"
          label={vi.newProject.name}
          hint={vi.newProject.nameHelp}
          error={nameError}
          value={name}
          maxLength={PROJECT_NAME_MAX}
          onChange={(e) => setName(e.target.value)}
          autoFocus
          required
        />
        <SelectField
          id="new-project-type"
          name="building_type"
          label={vi.newProject.buildingType}
          hint={vi.newProject.buildingTypeHelp}
          options={typeOptions}
          value={buildingType}
          onChange={(e) => setBuildingType(e.target.value as BuildingType | '')}
        />
      </form>
    </Dialog>
  );
}
