import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, Check, FileCode, FileSpreadsheet, FileText, type LucideIcon } from 'lucide-react';
import { errorMessage } from '../../api/client';
import { cablingApi, exportApi } from '../../api/endpoints';
import type { CablingResult, ExportSummary, ProjectDetail } from '../../api/types';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { ErrorBlock, LoadingBlock } from '../../components/States';
import { vi } from '../../i18n/vi';
import { TIA_LIMIT_M } from '../../lib/cabling';
import { saveBlob } from '../../lib/download';
import { savedDevices } from '../../lib/devices';
import {
  BULK_GAP_MS,
  EXPORT_FORMATS,
  formatFileSize,
  parseDispositionFilename,
  stepForExportMessage,
  summarizeForExport,
  type ExportFormat,
} from '../../lib/exportFiles';
import { hasConfirmedCabling } from './CablingStep';

const fmtM = (m: number, digits = 1) =>
  m.toLocaleString('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: digits });

const FORMAT_ICON: Record<ExportFormat, LucideIcon> = { dxf: FileCode, xlsx: FileSpreadsheet, pdf: FileText };

type FileStatus = 'idle' | 'working' | 'done' | 'error';
interface FileState {
  status: FileStatus;
  filename?: string;
  size?: number;
  error?: string;
}
const IDLE: FileState = { status: 'idle' };

const goto = (projectId: number, step: number) => `/projects/${projectId}/steps/${step}`;

interface ExportStepProps {
  project: ProjectDetail;
}

/** Bước 5: tóm tắt số liệu, cảnh báo, ba định dạng tải xuống (DXF, Excel, PDF). */
export function ExportStep({ project }: ExportStepProps) {
  const navigate = useNavigate();
  const devices = savedDevices(project.design) ?? [];
  const confirmed = hasConfirmedCabling(project.design);

  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const [loadError, setLoadError] = useState('');
  const [summary, setSummary] = useState<ExportSummary | null>(null);
  const [cabling, setCabling] = useState<CablingResult | null>(null);
  const [cablingError, setCablingError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [files, setFiles] = useState<Record<ExportFormat, FileState>>({ dxf: IDLE, xlsx: IDLE, pdf: IDLE });
  const [bulk, setBulk] = useState<{ running: boolean; note: string | null }>({ running: false, note: null });

  useEffect(() => {
    let cancelled = false;
    setPhase('loading');
    Promise.allSettled([exportApi.summary(project.id), cablingApi.compute(project.id)]).then(([s, c]) => {
      if (cancelled) return;
      if (s.status === 'rejected') {
        setLoadError(errorMessage(s.reason));
        setPhase('error');
        return;
      }
      setSummary(s.value);
      if (c.status === 'fulfilled') {
        setCabling(c.value);
        setCablingError(null);
      } else {
        setCabling(null);
        setCablingError(errorMessage(c.reason));
      }
      setPhase('ready');
    });
    return () => {
      cancelled = true;
    };
  }, [project.id, project.updated_at, attempt]);

  if (phase === 'loading') return <LoadingBlock label={vi.step5.loading} />;
  if (phase === 'error') {
    return <ErrorBlock message={loadError || vi.step5.failed} onRetry={() => setAttempt((n) => n + 1)} />;
  }

  const infoOf = (fmt: ExportFormat) => summary?.formats.find((f) => f.format === fmt);
  const available = (fmt: ExportFormat) => !!infoOf(fmt)?.available && cabling !== null;
  const allAvailable = EXPORT_FORMATS.every(available);
  // Lý do khóa đầu tiên (nếu có): dùng để chỉ đúng bước cần quay lại.
  const blockReason = EXPORT_FORMATS.map((f) => infoOf(f)?.reason).find((r) => !!r) ?? cablingError;
  const blockedStep = blockReason ? stepForExportMessage(blockReason) ?? 4 : null;
  const stats = cabling ? summarizeForExport(cabling, devices) : null;

  const downloadOne = async (fmt: ExportFormat): Promise<boolean> => {
    setFiles((prev) => ({ ...prev, [fmt]: { status: 'working' } }));
    try {
      const { blob, disposition } = await exportApi.download(project.id, fmt);
      const filename = parseDispositionFilename(disposition) ?? `elv-planner.${fmt}`;
      saveBlob(blob, filename);
      setFiles((prev) => ({ ...prev, [fmt]: { status: 'done', filename, size: blob.size } }));
      return true;
    } catch (err) {
      setFiles((prev) => ({ ...prev, [fmt]: { status: 'error', error: errorMessage(err) || vi.step5.fileFailed } }));
      return false;
    }
  };

  const downloadAll = async () => {
    setBulk({ running: true, note: null });
    for (let i = 0; i < EXPORT_FORMATS.length; i += 1) {
      const fmt = EXPORT_FORMATS[i];
      const name = vi.step5.formats[fmt].name;
      setBulk({ running: true, note: vi.step5.bulkRunning(i + 1, EXPORT_FORMATS.length, name) });
      const ok = await downloadOne(fmt);
      if (!ok) {
        setBulk({ running: false, note: vi.step5.bulkStopped(name) });
        return;
      }
      if (i < EXPORT_FORMATS.length - 1) await new Promise((resolve) => setTimeout(resolve, BULK_GAP_MS));
    }
    setBulk({ running: false, note: vi.step5.bulkDone });
  };

  return (
    <div className="flex flex-col gap-6">
      <p className="text-ink-soft">{vi.step5.intro}</p>

      {!confirmed && !blockReason ? (
        <p role="note" className="flex items-start gap-2 rounded-control bg-warn-soft p-3 font-semibold text-warn-ink">
          <AlertTriangle className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
          <span>{vi.step5.unconfirmed}</span>
        </p>
      ) : null}

      {blockReason ? (
        <section
          role="alert"
          aria-labelledby="step5-blocked"
          className="flex flex-col gap-3 rounded-card border border-danger/40 bg-camera-soft/50 p-4 sm:p-5"
        >
          <h2 id="step5-blocked" className="flex items-center gap-2 text-base font-bold text-danger">
            <AlertTriangle className="size-5 shrink-0" aria-hidden="true" />
            {vi.step5.blockedTitle}
          </h2>
          <p className="wrap-anywhere font-semibold text-ink">{blockReason}</p>
          <p className="text-ink-soft">{vi.step5.blockedBody}</p>
          <Button variant="primary" onClick={() => navigate(goto(project.id, blockedStep ?? 4))} className="w-full sm:w-auto">
            {vi.step5.goStep(blockedStep ?? 4)}
          </Button>
        </section>
      ) : null}

      {stats && cabling ? (
        <>
          {/* Tóm tắt số liệu */}
          <section aria-labelledby="step5-summary" className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card ring-1 ring-line sm:p-5">
            <h2 id="step5-summary" className="text-base font-bold">
              {vi.step5.summaryTitle}
            </h2>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Metric label={vi.step5.metrics.dome} value={String(stats.domeCount)} />
              <Metric label={vi.step5.metrics.body} value={String(stats.bodyCount)} />
              <Metric label={vi.step5.metrics.aps} value={String(stats.apCount)} />
              <Metric label={vi.step5.metrics.runs} value={String(stats.runCount)} />
              <Metric label={vi.step5.metrics.totalCable} value={`${fmtM(stats.totalM)} m`} />
              <div className="col-span-1 flex flex-col gap-1 rounded-control bg-surface-muted p-3">
                <dt className="text-sm text-ink-soft">{vi.step5.metrics.longest}</dt>
                <dd className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <span className="text-lg font-bold tabular">{fmtM(stats.longestM)} m</span>
                  <span className="text-sm text-ink-soft">{vi.step5.limitOk(TIA_LIMIT_M)}</span>
                </dd>
              </div>
              <Metric label={vi.step5.metrics.bins} value={String(stats.binCount)} />
              <Metric
                label={vi.step5.metrics.over}
                value={String(stats.overLimitRuns.length)}
                tone={stats.overLimitRuns.length > 0 ? 'danger' : 'normal'}
              />
            </dl>

            {stats.overLimitRuns.length > 0 ? (
              <div role="alert" className="flex flex-col gap-2 rounded-control border-2 border-danger bg-camera-soft p-4">
                <p className="flex items-center gap-2 text-base font-bold text-danger">
                  <AlertTriangle className="size-5 shrink-0" aria-hidden="true" />
                  {vi.step5.redTitle(stats.overLimitRuns.length)}
                </p>
                <p className="text-ink">{vi.step5.redBody}</p>
                {stats.longestRun ? (
                  <p className="text-sm font-semibold text-camera-ink">
                    {vi.step5.redLongest(stats.longestRun.code, fmtM(stats.longestRun.total_m))}
                  </p>
                ) : null}
              </div>
            ) : null}
          </section>

          {/* Giả định */}
          <section aria-labelledby="step5-assumptions" className="flex flex-col gap-2 rounded-card bg-surface p-4 ring-1 ring-line sm:p-5">
            <h2 id="step5-assumptions" className="flex flex-wrap items-center gap-2 text-base font-bold">
              {vi.step5.assumptionsTitle}
              {stats.assumedDevices + stats.assumedBomItems + stats.assumptionCount > 0 ? (
                <Badge tone="confirm">{stats.assumedDevices + stats.assumedBomItems + stats.assumptionCount}</Badge>
              ) : null}
            </h2>
            {stats.assumedDevices + stats.assumedBomItems + stats.assumptionCount === 0 ? (
              <p className="text-ink-soft">{vi.step5.assumptionsNone}</p>
            ) : (
              <>
                <p>{vi.step5.assumptionsBody(stats.assumedDevices, stats.assumedBomItems, stats.assumptionCount)}</p>
                <p className="text-sm text-ink-soft">{vi.step5.assumptionsNote}</p>
              </>
            )}
            <div>
              <Button
                variant="ghost"
                onClick={() => void downloadOne('xlsx')}
                disabled={!available('xlsx') || files.xlsx.status === 'working' || bulk.running}
                className="w-full sm:w-auto"
              >
                {vi.step5.assumptionsExcel}
              </Button>
            </div>
          </section>
        </>
      ) : null}

      {/* Ba định dạng */}
      <section aria-labelledby="step5-files" className="flex flex-col gap-3">
        <h2 id="step5-files" className="sr-only">
          {vi.step5.downloadAll}
        </h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {EXPORT_FORMATS.map((fmt) => (
            <FormatCard
              key={fmt}
              fmt={fmt}
              available={available(fmt)}
              reason={infoOf(fmt)?.reason ?? cablingError}
              backStep={stepForExportMessage(infoOf(fmt)?.reason ?? cablingError) ?? 4}
              state={files[fmt]}
              busy={bulk.running}
              onDownload={() => void downloadOne(fmt)}
              onBack={(step) => navigate(goto(project.id, step))}
            />
          ))}
        </div>
      </section>

      {/* Tải tất cả và quay lại */}
      <section aria-labelledby="step5-actions" className="flex flex-col gap-3 rounded-card bg-surface-muted p-4 ring-1 ring-line sm:p-5">
        <h2 id="step5-actions" className="text-base font-bold">
          {vi.step5.actionsTitle}
        </h2>
        <div role="status" aria-live="polite" className="min-h-6 text-sm">
          {bulk.note ? (
            <p className={bulk.running ? 'text-ink-soft' : bulk.note === vi.step5.bulkDone ? 'font-semibold text-success' : 'font-semibold text-danger'}>
              {bulk.note}
            </p>
          ) : null}
          {!allAvailable ? <p className="text-ink-soft">{vi.step5.bulkDisabled}</p> : null}
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <Button
            variant="secondary"
            onClick={() => navigate(goto(project.id, 4))}
            disabled={bulk.running}
            className="w-full sm:w-auto"
          >
            {vi.step5.backStep4}
          </Button>
          <Button
            variant="primary"
            onClick={() => void downloadAll()}
            disabled={!allAvailable || bulk.running || Object.values(files).some((f) => f.status === 'working')}
            loading={bulk.running}
            loadingLabel={bulk.note ?? vi.step5.downloading}
            icon={<FileText className="size-5" />}
            className="w-full sm:w-auto"
          >
            {vi.step5.downloadAll}
          </Button>
        </div>
      </section>
    </div>
  );
}

function Metric({ label, value, tone = 'normal' }: { label: string; value: string; tone?: 'normal' | 'danger' }) {
  return (
    <div className="flex flex-col gap-1 rounded-control bg-surface-muted p-3">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className={tone === 'danger' ? 'text-lg font-bold tabular text-danger' : 'text-lg font-bold tabular'}>{value}</dd>
    </div>
  );
}

function FormatCard({
  fmt,
  available,
  reason,
  backStep,
  state,
  busy,
  onDownload,
  onBack,
}: {
  fmt: ExportFormat;
  available: boolean;
  reason: string | null;
  backStep: number;
  state: FileState;
  busy: boolean;
  onDownload: () => void;
  onBack: (step: number) => void;
}) {
  const info = vi.step5.formats[fmt];
  const Icon = FORMAT_ICON[fmt];
  const working = state.status === 'working';
  const titleId = `export-${fmt}-title`;

  return (
    <article aria-labelledby={titleId} className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card ring-1 ring-line transition-shadow duration-200 hover:shadow-lg sm:p-5">
      <div className="flex items-start gap-3">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-ink">
          <Icon className="size-6" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h3 id={titleId} className="text-lg font-bold wrap-anywhere">
            {info.name}
          </h3>
          <p className="mt-1 text-ink-soft">{info.desc}</p>
        </div>
      </div>
      <p className="text-sm text-ink-soft wrap-anywhere">
        <span className="font-semibold text-ink">{vi.step5.layersLabel}: </span>
        {info.contents}
      </p>

      <div role="status" aria-live="polite" className="flex min-h-6 flex-col gap-2 text-sm">
        {state.status === 'done' ? (
          <p className="flex items-start gap-2 font-semibold text-success">
            <Check className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span className="wrap-anywhere">
              {vi.step5.ready}: {state.filename}
              {state.size !== undefined ? ` (${vi.step5.sizeLabel.toLowerCase()} ${formatFileSize(state.size)})` : ''}
            </span>
          </p>
        ) : null}
        {!available && reason ? (
          <p className="wrap-anywhere font-semibold text-danger">{reason}</p>
        ) : null}
      </div>

      {state.status === 'error' && state.error ? (
        <div role="alert" className="flex flex-col gap-2 rounded-control border border-danger/40 bg-camera-soft/50 p-3">
          <p className="wrap-anywhere font-semibold text-ink">{state.error}</p>
          <Button variant="secondary" onClick={() => onBack(stepForExportMessage(state.error) ?? 4)} className="w-full">
            {vi.step5.goStep(stepForExportMessage(state.error) ?? 4)}
          </Button>
        </div>
      ) : null}

      <div className="mt-auto flex flex-col gap-2">
        {!available ? (
          <Button variant="secondary" onClick={() => onBack(backStep)} className="w-full">
            {vi.step5.goStep(backStep)}
          </Button>
        ) : (
          <Button
            variant={state.status === 'done' ? 'secondary' : 'primary'}
            onClick={onDownload}
            disabled={busy || working}
            loading={working}
            loadingLabel={vi.step5.downloading}
            icon={<Icon className="size-5" />}
            className="w-full"
          >
            {state.status === 'done' ? vi.step5.redownload : vi.step5.download}
            <span className="sr-only">{vi.step5.srOnlyFormat(info.name)}</span>
          </Button>
        )}
      </div>
    </article>
  );
}
