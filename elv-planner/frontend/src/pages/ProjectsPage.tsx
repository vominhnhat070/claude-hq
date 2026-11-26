import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Copy, FolderOpen, Plus, Search, Trash2 } from 'lucide-react';
import { projectsApi } from '../api/endpoints';
import { errorMessage } from '../api/client';
import type { ProjectSummary } from '../api/types';
import { Badge } from '../components/Badge';
import { Button } from '../components/Button';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/States';
import { useToast } from '../components/Toast';
import { vi } from '../i18n/vi';
import { useAuth } from '../lib/auth';
import { buildingTypeLabel, formatDateTime, normalizeSearch, ownerName } from '../lib/format';
import { NewProjectDialog } from './projects/NewProjectDialog';

export function ProjectsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const isAdmin = user?.role === 'admin';

  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [creating, setCreating] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<ProjectSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [duplicatingId, setDuplicatingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setProjects(await projectsApi.list());
    } catch (err) {
      setLoadError(errorMessage(err) || vi.projects.loadFailed);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    if (!projects) return [];
    const q = normalizeSearch(query);
    if (!q) return projects;
    return projects.filter((p) => {
      const haystack = normalizeSearch(
        [p.name, buildingTypeLabel(p.building_type), isAdmin ? ownerName(p.owner) : ''].join(' '),
      );
      return haystack.includes(q);
    });
  }, [projects, query, isAdmin]);

  async function handleDuplicate(project: ProjectSummary) {
    setDuplicatingId(project.id);
    try {
      await projectsApi.duplicate(project.id);
      toast.show(vi.projects.duplicated);
      await load();
    } catch (err) {
      toast.show(errorMessage(err), 'error');
    } finally {
      setDuplicatingId(null);
    }
  }

  async function handleDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await projectsApi.remove(pendingDelete.id);
      setProjects((current) => (current ?? []).filter((p) => p.id !== pendingDelete.id));
      toast.show(vi.projects.deleted);
      setPendingDelete(null);
    } catch (err) {
      toast.show(errorMessage(err), 'error');
    } finally {
      setDeleting(false);
    }
  }

  // Cột thao tác có độ rộng cố định: hàng tiêu đề không có nút, nên cột "auto" sẽ làm lệch các cột.
  const gridCols = isAdmin
    ? 'md:grid-cols-[minmax(0,2.2fr)_minmax(0,1.1fr)_minmax(0,0.8fr)_minmax(0,1.2fr)_minmax(0,1fr)_21rem]'
    : 'md:grid-cols-[minmax(0,2.4fr)_minmax(0,1.2fr)_minmax(0,0.8fr)_minmax(0,1.3fr)_21rem]';

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{vi.projects.title}</h1>
          <p className="mt-2 max-w-2xl text-ink-soft">{vi.projects.lead}</p>
        </div>
        <Button variant="primary" onClick={() => setCreating(true)} icon={<Plus className="size-5" />} className="w-full sm:w-auto">
          {vi.projects.newProject}
        </Button>
      </div>

      {projects && projects.length > 0 ? (
        <div className="relative">
          <label htmlFor="project-search" className="mb-1.5 block text-sm font-semibold">
            {vi.projects.searchLabel}
          </label>
          <Search className="pointer-events-none absolute left-3 top-[calc(50%+0.6rem)] size-5 -translate-y-1/2 text-ink-soft" aria-hidden="true" />
          <input
            id="project-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={vi.projects.searchPlaceholder}
            autoComplete="off"
            className="min-h-11 w-full rounded-control border border-line-strong bg-surface py-2 pl-10 pr-3 text-base placeholder:text-ink-soft/80"
          />
        </div>
      ) : null}

      {loadError ? <ErrorBlock message={loadError} onRetry={() => void load()} /> : null}
      {!projects && !loadError ? <LoadingBlock /> : null}

      {projects && projects.length === 0 ? (
        <EmptyBlock
          title={vi.projects.emptyTitle}
          body={vi.projects.emptyBody}
          action={
            <Button variant="primary" onClick={() => setCreating(true)} icon={<Plus className="size-5" />}>
              {vi.projects.newProject}
            </Button>
          }
        />
      ) : null}

      {projects && projects.length > 0 && filtered.length === 0 ? (
        <p role="status" className="rounded-card bg-surface p-6 text-center text-ink-soft ring-1 ring-line">
          {vi.projects.searchNoResult(query.trim())}
        </p>
      ) : null}

      {filtered.length > 0 ? (
        <ul className="flex flex-col gap-3" aria-label={vi.projects.title}>
          <li aria-hidden="true" className={`hidden rounded-control px-4 py-2 text-sm font-semibold text-ink-soft md:grid md:items-center md:gap-4 ${gridCols}`}>
            <span>{vi.projects.colName}</span>
            <span>{vi.projects.colType}</span>
            <span>{vi.projects.colFloors}</span>
            <span>{vi.projects.colUpdated}</span>
            {isAdmin ? <span>{vi.projects.colOwner}</span> : null}
            <span className="sr-only">{vi.admin.colActions}</span>
          </li>
          {filtered.map((project) => (
            <ProjectRow
              key={project.id}
              project={project}
              isAdmin={isAdmin}
              gridCols={gridCols}
              duplicating={duplicatingId === project.id}
              onOpen={() => navigate(`/projects/${project.id}/steps/1`)}
              onDuplicate={() => void handleDuplicate(project)}
              onDelete={() => setPendingDelete(project)}
            />
          ))}
        </ul>
      ) : null}

      <NewProjectDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(id) => {
          setCreating(false);
          toast.show(vi.newProject.created);
          navigate(`/projects/${id}/steps/1`);
        }}
      />

      <ConfirmDialog
        open={pendingDelete !== null}
        title={vi.projects.deleteTitle}
        body={pendingDelete ? vi.projects.deleteBody(pendingDelete.name) : ''}
        confirmLabel={vi.projects.deleteConfirm}
        busyLabel={vi.projects.deleting}
        cancelLabel={vi.projects.cancel}
        danger
        busy={deleting}
        onConfirm={() => void handleDelete()}
        onCancel={() => {
          if (!deleting) setPendingDelete(null);
        }}
      />
    </div>
  );
}

interface RowProps {
  project: ProjectSummary;
  isAdmin: boolean;
  gridCols: string;
  duplicating: boolean;
  onOpen: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
}

function ProjectRow({ project, isAdmin, gridCols, duplicating, onOpen, onDuplicate, onDelete }: RowProps) {
  const typeLabel = buildingTypeLabel(project.building_type);
  const owner = ownerName(project.owner);
  return (
    <li
      className={`flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card ring-1 ring-line md:grid md:items-center md:gap-4 md:px-4 md:py-3 ${gridCols}`}
    >
      <div className="min-w-0">
        <p className="text-base font-semibold wrap-anywhere">{project.name}</p>
        <p className="text-sm text-ink-soft md:hidden">{vi.projects.updatedAt(formatDateTime(project.updated_at))}</p>
      </div>

      <div className="flex items-center gap-2 md:block">
        <span className="text-sm text-ink-soft md:hidden">{vi.projects.colType}:</span>
        <Badge tone="accent">{typeLabel}</Badge>
      </div>

      <div className="text-base tabular whitespace-nowrap md:text-ink">
        <span className="text-sm text-ink-soft md:hidden">{vi.projects.colFloors}: </span>
        {vi.projects.floorsValue(project.floors)}
      </div>

      <div className="hidden text-sm text-ink-soft md:block">{formatDateTime(project.updated_at)}</div>

      {isAdmin ? (
        <div className="text-base">
          <span className="text-sm text-ink-soft md:hidden">{vi.projects.colOwner}: </span>
          <span className="wrap-anywhere">{owner}</span>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 md:justify-end">
        <Button variant="primary" onClick={onOpen} className="flex-1 md:flex-none" icon={<FolderOpen className="size-5" />}>
          {vi.projects.open}
        </Button>
        <Button
          onClick={onDuplicate}
          loading={duplicating}
          loadingLabel={vi.projects.duplicating}
          icon={<Copy className="size-5" />}
          aria-label={`${vi.projects.duplicate}: ${project.name}`}
          className="flex-1 md:flex-none"
        >
          {vi.projects.duplicate}
        </Button>
        <Button
          variant="ghost"
          onClick={onDelete}
          icon={<Trash2 className="size-5" />}
          aria-label={`${vi.projects.delete}: ${project.name}`}
          className="text-danger hover:bg-camera-soft"
        >
          {vi.projects.delete}
        </Button>
      </div>
    </li>
  );
}
