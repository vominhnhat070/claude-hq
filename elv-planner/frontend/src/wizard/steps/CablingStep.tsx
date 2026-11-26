import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Check, Loader2, Save } from 'lucide-react';
import { ApiError, errorMessage } from '../../api/client';
import { cablingApi, projectsApi } from '../../api/endpoints';
import type { CableBin, CablingResult, CablingWarning, Device, PlanDoc, ProjectDetail, RunOverrideMm } from '../../api/types';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../../components/States';
import { useToast } from '../../components/Toast';
import { vi } from '../../i18n/vi';
import { TIA_LIMIT_M, runTone } from '../../lib/cabling';
import { savedDevices } from '../../lib/devices';
import { CablePlan, DEFAULT_CABLE_LAYERS, type CableLayers } from './CablePlan';
import { CableTable, RunToneBadge, type LengthField } from './CableTable';

const BIN_MM = 305000;

const fmtM = (m: number, digits = 1) =>
  m.toLocaleString('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** Đã có tuyến được lưu trong dự án (bước 4 đã xác nhận ít nhất một lần). */
export function hasConfirmedCabling(design: Record<string, unknown> | null): boolean {
  return !!design && Array.isArray(design.cable_runs) && (design.cable_runs as unknown[]).length > 0 && design.bom != null;
}

interface CablingStepProps {
  project: ProjectDetail;
  onSaved: (project: ProjectDetail) => void;
}

/** Bước 4: tuyến dây từ thiết bị đã áp dụng tới rack, thùng cáp, TIA-568 và vật tư. */
export function CablingStep({ project, onSaved }: CablingStepProps) {
  const plan = project.plan as unknown as PlanDoc | null;
  const devices = savedDevices(project.design);
  const hasDevices = !!devices && devices.length > 0;
  if (!plan || !Array.isArray(plan.floors) || plan.floors.length === 0) {
    return <EmptyBlock title={vi.step3.noPlanTitle} body={vi.step3.noPlanBody} action={<BackLink to={`/projects/${project.id}/steps/1`} label={vi.step3.backToUpload} />} />;
  }
  if (!hasDevices) {
    return <EmptyBlock title={vi.step4.noDevicesTitle} body={vi.step4.noDevicesBody} action={<BackLink to={`/projects/${project.id}/steps/3`} label={vi.step4.backToStep3} />} />;
  }
  return <CablingEditor key={`${project.id}:${project.updated_at}`} project={project} plan={plan} devices={devices!} onSaved={onSaved} />;
}

function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className="inline-flex min-h-11 items-center justify-center rounded-control bg-accent px-4 font-semibold text-white hover:bg-accent-hover">
      {label}
    </Link>
  );
}

function CablingEditor({
  project,
  plan,
  devices,
  onSaved,
}: {
  project: ProjectDetail;
  plan: PlanDoc;
  devices: Device[];
  onSaved: (p: ProjectDetail) => void;
}) {
  const toast = useToast();
  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const [loadError, setLoadError] = useState<{ message: string; blocked: boolean } | null>(null);
  const [result, setResult] = useState<CablingResult | null>(null);
  const [overrides, setOverrides] = useState<Record<string, RunOverrideMm>>({});
  const overridesRef = useRef(overrides);
  overridesRef.current = overrides;
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [confirmed, setConfirmed] = useState(hasConfirmedCabling(project.design));
  const [applyError, setApplyError] = useState<string | null>(null);
  const [floorIndex, setFloorIndex] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [layers, setLayers] = useState<CableLayers>(DEFAULT_CABLE_LAYERS);
  const seqRef = useRef(0);
  const started = useRef(false);

  const compute = async (next: Record<string, RunOverrideMm>, initial: boolean, rollback?: Record<string, RunOverrideMm>) => {
    const seq = ++seqRef.current;
    if (initial) setPhase('loading');
    else setBusy(true);
    try {
      const r = await cablingApi.compute(project.id, next);
      if (seq !== seqRef.current) return;
      setResult(r);
      setLoadError(null);
      setPhase('ready');
      setSelectedId((prev) => (prev && r.runs.some((x) => x.id === prev) ? prev : null));
    } catch (err) {
      if (seq !== seqRef.current) return;
      const message = errorMessage(err) || vi.step4.failed;
      if (initial) {
        setLoadError({ message, blocked: err instanceof ApiError && err.status === 409 });
        setPhase('error');
      } else {
        if (rollback) setOverrides(rollback);
        toast.show(`${vi.step4.recalcFailed} ${message}`, 'error');
      }
    } finally {
      if (seq === seqRef.current && !initial) setBusy(false);
    }
  };

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void compute({}, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onEdit = (runId: string, field: LengthField, mm: number) => {
    const prev = overridesRef.current;
    const next = { ...prev, [runId]: { ...(prev[runId] ?? {}), [field]: mm } };
    setOverrides(next);
    setDirty(true);
    void compute(next, false, prev);
  };

  const confirm = async () => {
    if (!result) return;
    setSaving(true);
    setApplyError(null);
    try {
      const design = {
        ...(project.design ?? {}),
        cable_runs: result.runs,
        bins: result.bins,
        bom: result.bom,
      };
      const updated = await projectsApi.save(project.id, { design });
      setConfirmed(true);
      setDirty(false);
      toast.show(vi.step4.confirmed);
      onSaved(updated);
    } catch (err) {
      setApplyError(errorMessage(err) || vi.step4.confirmFailed);
    } finally {
      setSaving(false);
    }
  };

  const floorIdx = Math.min(floorIndex, plan.floors.length - 1);
  const runs = result?.runs ?? [];
  const blocked = runs.some((r) => runTone(r.total_m) === 'error');
  const canConfirm = phase === 'ready' && !busy && !saving && !!result && runs.length > 0 && !blocked;

  const codeMap = useMemo(() => new Map(runs.map((r) => [r.id, r.code] as const)), [runs]);
  const codeOf = (runId: string) => codeMap.get(runId) ?? runId;

  const warningList = useMemo(() => {
    if (!result) return [] as CablingWarning[];
    const seen = new Set<string>();
    const out: CablingWarning[] = [];
    for (const w of [...result.warnings, ...result.tia.errors, ...result.tia.warnings]) {
      const key = `${w.code}|${w.message}`;
      if (!seen.has(key)) {
        seen.add(key);
        out.push(w);
      }
    }
    return out;
  }, [result]);

  if (phase === 'loading') return <LoadingBlock label={vi.step4.loading} />;

  if (phase === 'error' && loadError) {
    return (
      <div className="flex flex-col gap-3">
        <ErrorBlock message={loadError.message || vi.step4.failed} onRetry={() => void compute(overridesRef.current, true)} />
        {loadError.blocked ? <BackLink to={`/projects/${project.id}/steps/3`} label={vi.step4.backToStep3} /> : null}
      </div>
    );
  }

  if (!result) return null;

  const statusLine = blocked
    ? { tone: 'danger' as const, text: vi.step4.blockedByTia }
    : dirty
      ? { tone: 'warn' as const, text: vi.step4.unsavedOverrides }
      : confirmed
        ? { tone: 'ok' as const, text: vi.step4.confirmedNote }
        : { tone: 'muted' as const, text: vi.step4.unconfirmedNote };

  return (
    <div className="flex flex-col gap-6">
      {/* Số liệu chính và xác nhận */}
      <section aria-labelledby="step4-summary" className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card ring-1 ring-line sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <h2 id="step4-summary" className="text-base font-bold">
            {vi.step4.summary.title}
          </h2>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <Button onClick={() => void compute(overridesRef.current, false)} loading={busy} loadingLabel={vi.step4.recalculating} disabled={busy || saving} className="w-full sm:w-auto">
              {vi.step4.recalc}
            </Button>
            <Button
              variant="primary"
              onClick={() => void confirm()}
              disabled={!canConfirm}
              loading={saving}
              loadingLabel={vi.step4.confirming}
              icon={<Save className="size-5" />}
              className="w-full sm:w-auto"
            >
              {vi.step4.confirm}
            </Button>
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Metric label={vi.step4.summary.cameras} value={String(result.summary.cameras)} />
          <Metric label={vi.step4.summary.aps} value={String(result.summary.aps)} />
          <Metric label={vi.step4.summary.runs} value={String(result.summary.runs)} />
          <Metric label={vi.step4.summary.totalCable} value={`${fmtM(result.summary.total_cable_m)} m`} />
          <div className="col-span-2 flex flex-col gap-1 rounded-control bg-surface-muted p-3 md:col-span-2">
            <dt className="text-sm text-ink-soft">{vi.step4.summary.longest}</dt>
            <dd className="flex flex-wrap items-center gap-2">
              <span className="text-lg font-bold tabular">{fmtM(result.summary.longest_m)} m</span>
              <span className="text-sm text-ink-soft">/ {vi.step4.summary.limit(TIA_LIMIT_M)}</span>
              <RunToneBadge totalM={result.summary.longest_m} />
            </dd>
          </div>
          <div className="col-span-2 flex flex-col gap-1 rounded-control bg-surface-muted p-3 md:col-span-2">
            <dt className="text-sm text-ink-soft">{vi.step4.summary.bins}</dt>
            <dd className="flex flex-wrap items-center gap-2">
              <span className="text-lg font-bold tabular">{result.bins.length}</span>
              <span className="text-sm text-ink-soft">{vi.step4.summary.binSize(BIN_MM / 1000)}</span>
            </dd>
          </div>
        </dl>

        <div role="status" aria-live="polite" className="flex flex-col gap-2 text-sm">
          <p
            className={
              statusLine.tone === 'danger'
                ? 'flex items-start gap-2 font-semibold text-danger'
                : statusLine.tone === 'warn'
                  ? 'flex items-start gap-2 rounded-control bg-warn-soft p-3 font-semibold text-warn-ink'
                  : statusLine.tone === 'ok'
                    ? 'flex items-start gap-2 text-success'
                    : 'text-ink-soft'
            }
          >
            {statusLine.tone === 'danger' || statusLine.tone === 'warn' ? <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : null}
            {statusLine.tone === 'ok' ? <Check className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : null}
            <span>{statusLine.text}</span>
          </p>
          {busy ? (
            <p className="flex items-center gap-2 text-ink-soft">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              {vi.step4.recalculating}
            </p>
          ) : null}
          {applyError ? (
            <p role="alert" className="rounded-control bg-camera-soft p-3 font-semibold text-camera-ink">
              {applyError}
            </p>
          ) : null}
        </div>
      </section>

      {/* Mặt bằng tuyến */}
      <section aria-labelledby="step4-plan" className="flex flex-col gap-3">
        <h2 id="step4-plan" className="text-lg font-bold">
          {vi.step4.plan.title}
        </h2>
        <CablePlan
          plan={plan}
          floorIndex={floorIdx}
          onFloorChange={setFloorIndex}
          runs={runs}
          devices={devices}
          selectedId={selectedId}
          onSelect={setSelectedId}
          layers={layers}
          onLayersChange={setLayers}
        />
      </section>

      {/* Bảng tuyến */}
      <section aria-labelledby="step4-table" className="flex flex-col gap-3">
        <h2 id="step4-table" className="text-lg font-bold">
          {vi.step4.table.caption}
        </h2>
        <p className="text-sm text-ink-soft">{vi.step4.editHint}</p>
        {runs.length === 0 ? (
          <p className="rounded-card border border-dashed border-line-strong bg-surface px-4 py-6 text-center text-ink-soft">{vi.step4.table.empty}</p>
        ) : (
          <CableTable runs={runs} selectedId={selectedId} onSelect={(id) => setSelectedId((cur) => (cur === id ? null : id))} onEdit={onEdit} />
        )}
      </section>

      {/* Thùng, TIA, cảnh báo */}
      <section aria-label={vi.step4.bins.title} className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-3 rounded-card bg-surface p-4 ring-1 ring-line">
          <h2 className="text-base font-bold">{vi.step4.bins.title}</h2>
          {result.bins.length === 0 ? <p className="text-ink-soft">{vi.step4.bins.empty}</p> : null}
          <ul className="flex flex-col gap-3">
            {result.bins.map((b) => (
              <BinCard key={b.id} bin={b} codeMap={codeMap} />
            ))}
          </ul>
        </div>

        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-2 rounded-card bg-surface p-4 ring-1 ring-line">
            <h2 className="text-base font-bold">{vi.step4.tia.title}</h2>
            <p className={result.tia.ok ? 'flex items-center gap-2 text-success' : 'flex items-center gap-2 font-semibold text-danger'}>
              {result.tia.ok ? <Check className="size-4" aria-hidden="true" /> : <AlertTriangle className="size-4" aria-hidden="true" />}
              {result.tia.ok ? vi.step4.tia.ok : vi.step4.tia.failed}
            </p>
            {result.tia.longest ? (
              <p className="text-sm">{vi.step4.tia.longest(codeOf(result.tia.longest.run_id), fmtM(result.tia.longest.length_m))}</p>
            ) : null}
            <p className="text-sm text-ink-soft">{vi.step4.tia.limitNote}</p>
            <p className="text-sm">
              <span className="font-semibold">{vi.step4.tia.power}: </span>
              {result.tia.power.status === 'chua_kiem_tra' ? vi.step4.tia.powerUnknown : result.tia.power.message}
            </p>
          </div>

          <div className="flex flex-col gap-2 rounded-card bg-surface p-4 ring-1 ring-line">
            <h2 className="text-base font-bold">
              {vi.step4.warnings.title} ({warningList.length})
            </h2>
            {warningList.length === 0 ? (
              <p className="text-ink-soft">{vi.step4.warnings.none}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {warningList.map((w) => (
                  <li key={`${w.code}|${w.message}`} className="flex items-start gap-2 text-sm">
                    <AlertTriangle className={w.severity === 'error' ? 'mt-0.5 size-4 shrink-0 text-danger' : 'mt-0.5 size-4 shrink-0 text-warn-ink'} aria-hidden="true" />
                    <span className="wrap-anywhere">{w.message}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      {/* Vật tư và giả định */}
      <section aria-labelledby="step4-bom" className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-3">
          <h2 id="step4-bom" className="text-lg font-bold">
            {vi.step4.bom.title}
          </h2>
          {result.bom.items.length === 0 ? (
            <p className="rounded-card border border-dashed border-line-strong bg-surface px-4 py-6 text-center text-ink-soft">{vi.step4.bom.empty}</p>
          ) : (
            <div className="overflow-x-auto rounded-card bg-surface ring-1 ring-line">
              <table className="w-full min-w-[32rem] border-collapse text-left text-sm">
                <thead className="bg-surface-muted text-ink-soft">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">{vi.step4.bom.code}</th>
                    <th scope="col" className="px-3 py-2 font-semibold">{vi.step4.bom.item}</th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">{vi.step4.bom.qty}</th>
                    <th scope="col" className="px-3 py-2 font-semibold">{vi.step4.bom.unit}</th>
                    <th scope="col" className="px-3 py-2 font-semibold">{vi.step4.bom.formula}</th>
                  </tr>
                </thead>
                <tbody>
                  {result.bom.items.map((it, i) => (
                    <tr key={`${it.code}-${i}`} className="border-t border-line align-top">
                      <td className="px-3 py-2 font-semibold">{it.code}</td>
                      <td className="px-3 py-2">
                        {it.name}
                        {it.assumed ? (
                          <span className="ml-2 inline-block">
                            <Badge tone="confirm">{vi.step3.assumedBadge}</Badge>
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-2 text-right tabular">{it.qty}</td>
                      <td className="px-3 py-2">{it.unit}</td>
                      <td className="px-3 py-2 text-ink-soft wrap-anywhere">{it.formula}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="flex flex-col gap-2 rounded-card bg-surface p-4 ring-1 ring-line">
          <h2 className="text-base font-bold">{vi.step3.warnings.assumptionsTitle}</h2>
          {result.assumptions.length === 0 ? (
            <p className="text-ink-soft">{vi.step3.warnings.assumptionsNone}</p>
          ) : (
            <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm">
              {result.assumptions.map((a) => (
                <li key={a} className="wrap-anywhere">
                  {a}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <p className="text-sm text-ink-soft">{vi.step4.applyHint}</p>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-control bg-surface-muted p-3">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className="text-lg font-bold tabular">{value}</dd>
    </div>
  );
}

function BinCard({ bin, codeMap }: { bin: CableBin; codeMap: Map<string, string> }) {
  const pct = Math.min(100, (bin.used_mm / bin.length_mm) * 100);
  return (
    <li className="flex flex-col gap-2 rounded-control border border-line p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-bold">
          {bin.id} ({fmtM(bin.length_mm / 1000, 0)} m)
        </span>
        <span className="text-sm text-ink-soft tabular">
          {vi.step4.bins.used(fmtM(bin.used_mm / 1000))}, {vi.step4.bins.remaining(fmtM(bin.remaining_m))}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={`${vi.step4.bins.progress} ${bin.id}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
        className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
      >
        <div className="h-full rounded-full bg-wifi" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-sm">
        <span className="font-semibold">{vi.step4.bins.cuts}: </span>
        <span className="wrap-anywhere">{bin.runs.map((r) => `${codeMap.get(r.run_id) ?? r.run_id} (${fmtM(r.length_m)} m)`).join(', ') || '—'}</span>
      </p>
    </li>
  );
}
