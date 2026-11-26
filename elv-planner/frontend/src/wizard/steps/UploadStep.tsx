import { useRef, useState, type DragEvent } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowRight, FileUp, Sparkles, Trash2, Upload } from 'lucide-react';
import { ApiError, errorMessage } from '../../api/client';
import { filesApi, planApi, projectsApi } from '../../api/endpoints';
import type { AnalyzeResult, BuildingType, FormInputs, PlanDoc, ProjectDetail, UploadResult } from '../../api/types';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { SelectField, TextField } from '../../components/Field';
import { useAuth } from '../../lib/auth';
import { cx, formatDateTime } from '../../lib/format';
import { labelPointOf } from '../../lib/plan';
import { vi } from '../../i18n/vi';

/** Giới hạn dung lượng tệp kiểm tra ở trình duyệt: khớp UPLOAD_MAX_MB của backend (đang đặt 100 MB).
 * Backend vẫn là nơi quyết định cuối cùng và trả lỗi 413 nếu cấu hình nhỏ hơn. */
export const UPLOAD_MAX_MB = 100;
const ACCEPT_EXT = ['dxf', 'dwg', 'pdf', 'jpg', 'jpeg', 'png'];
const ACCEPT_ATTR = '.dxf,.dwg,.pdf,.jpg,.jpeg,.png';

/** Bản vẽ mẫu: file_id do máy chủ (hoặc máy mô phỏng) nhận biết khi mock = true. */
const SAMPLES = [
  { fileId: 'sample-nha-o-1-tang', label: () => vi.upload.sampleHouse },
  { fileId: 'sample-showroom-2-tang', label: () => vi.upload.sampleShowroom },
] as const;

/** Mã mức an ninh trên giao diện ↔ mã trong schema. */
const SECURITY_CODES = ['thap', 'trung_binh', 'cao'] as const;
const ZONE_CODES = ['cong', 'san', 'bai_xe', 'mat_tien'] as const;
const DEFAULTS = {
  buildingType: 'khac' as BuildingType,
  security: 'trung_binh' as const,
  zones: ['mat_tien'] as const,
  wifi: 20,
  ceilingMm: 3000,
  retention: 30,
};

interface FormState {
  buildingType: string;
  security: string;
  outdoor: '' | 'co' | 'khong';
  zones: string[];
  wifi: string;
  ceiling: string;
  ceilingUnit: 'm' | 'mm';
  rack: string;
  retention: string;
}

type FormErrors = Partial<Record<'wifi' | 'ceiling' | 'retention', string>>;

interface UploadStepProps {
  project: ProjectDetail;
  onAnalyzed: () => void;
}

type UploadPhase =
  | { kind: 'idle' }
  | { kind: 'uploading'; progress: number; name: string }
  | { kind: 'ready'; file: UploadResult }
  | { kind: 'error'; message: string; dwg: boolean; file?: UploadResult };

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

function extensionOf(name: string): string {
  const i = name.lastIndexOf('.');
  return i >= 0 ? name.slice(i + 1).toLowerCase() : '';
}

function parseNum(raw: string): number | null {
  const s = raw.trim().replace(/\s/g, '').replace(',', '.');
  if (s === '') return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

/** Biến biểu mẫu thành form_inputs đúng schema: mỗi giá trị là {value, assumed}. */
function buildFormInputs(form: FormState, projectType: BuildingType | null, plan: PlanDoc | null): { inputs: FormInputs; ceilingMm: number; ceilingAssumed: boolean } {
  const buildingBlank = form.buildingType === '';
  const securityBlank = form.security === '';
  const wifiN = parseNum(form.wifi);
  const ceilN = parseNum(form.ceiling);
  const retN = parseNum(form.retention);

  const ceilingMm = ceilN === null ? DEFAULTS.ceilingMm : Math.round(form.ceilingUnit === 'm' ? ceilN * 1000 : ceilN);
  const zonesChosen = form.zones.filter((z): z is (typeof ZONE_CODES)[number] => (ZONE_CODES as readonly string[]).includes(z));

  let outdoorValue: Array<{ name: string; room_id: string | null }>;
  let outdoorAssumed: boolean;
  if (form.outdoor === 'khong') {
    outdoorValue = [];
    outdoorAssumed = false;
  } else if (form.outdoor === 'co' && zonesChosen.length > 0) {
    outdoorValue = zonesChosen.map((z) => ({ name: vi.upload.zoneOptions[z], room_id: null }));
    outdoorAssumed = false;
  } else {
    outdoorValue = DEFAULTS.zones.map((z) => ({ name: vi.upload.zoneOptions[z], room_id: null }));
    outdoorAssumed = true;
  }

  const rackParts = form.rack ? form.rack.split('|') : null;
  let rack: FormInputs['rack_location'];
  if (rackParts && rackParts.length === 2 && plan) {
    const [floorId, roomId] = rackParts;
    const floor = plan.floors.find((f) => f.id === floorId);
    const room = floor?.rooms.find((r) => r.id === roomId);
    rack = room
      ? { value: { floor_id: floorId, room_id: roomId, position_mm: labelPointOf(room.polygon) }, assumed: false }
      : { value: null, assumed: true };
  } else {
    rack = { value: null, assumed: true };
  }

  const inputs: FormInputs = {
    building_type: buildingBlank
      ? { value: projectType ?? DEFAULTS.buildingType, assumed: true }
      : { value: form.buildingType as FormInputs['building_type']['value'], assumed: false },
    security_level: securityBlank
      ? { value: DEFAULTS.security, assumed: true }
      : { value: form.security as FormInputs['security_level']['value'], assumed: false },
    outdoor_observe_areas: { value: outdoorValue, assumed: outdoorAssumed },
    wifi_users: wifiN === null ? { value: DEFAULTS.wifi, assumed: true } : { value: Math.round(wifiN), assumed: false },
    ceiling_height_mm: { value: ceilingMm, assumed: ceilN === null },
    rack_location: rack,
    retention_days: retN === null ? { value: DEFAULTS.retention, assumed: true } : { value: Math.round(retN), assumed: false },
  };
  return { inputs, ceilingMm, ceilingAssumed: ceilN === null };
}

/** Đặt chiều cao trần vào mặt bằng và cập nhật danh sách trường giả định. */
function applyCeiling(plan: PlanDoc, ceilingMm: number, assumed: boolean): PlanDoc {
  const others = plan.project.assumed_fields.filter((f) => f !== 'ceiling_height_mm');
  return {
    ...plan,
    project: {
      ...plan.project,
      ceiling_height_mm: ceilingMm,
      assumed_fields: assumed ? [...others, 'ceiling_height_mm'] : others,
    },
  };
}

export function UploadStep({ project, onAnalyzed }: UploadStepProps) {
  const { user } = useAuth();
  const projectId = project.id;
  const fileInput = useRef<HTMLInputElement>(null);
  const [phase, setPhase] = useState<UploadPhase>({ kind: 'idle' });
  const [dragOver, setDragOver] = useState(false);
  const [busy, setBusy] = useState<null | 'analyze' | 'sample' | 'claude'>(null);
  const [analyzeError, setAnalyzeError] = useState<{ message: string; dwg: boolean } | null>(null);
  const [quota, setQuota] = useState<number | null>(user?.ai_calls_remaining_today ?? null);
  const [mockUsed, setMockUsed] = useState(false);
  // Phân tích gần nhất lưu trên máy chủ (projects.analysis). Tải lại dự án sau mỗi bước nên luôn mới.
  const meta = project.analysis;
  const [form, setForm] = useState<FormState>(() => initialForm(project.form_inputs));
  const [errors, setErrors] = useState<FormErrors>({});

  const existingPlan = (project.plan as unknown as PlanDoc | null) ?? null;
  const uploading = phase.kind === 'uploading';
  const file = phase.kind === 'ready' ? phase.file : phase.kind === 'error' ? phase.file ?? null : null;

  // ---- Tải tệp ----
  const acceptFile = (f: File): string | null => {
    const ext = extensionOf(f.name);
    if (!ACCEPT_EXT.includes(ext)) return vi.upload.badType;
    if (f.size > UPLOAD_MAX_MB * 1024 * 1024) return vi.upload.tooLarge(UPLOAD_MAX_MB);
    return null;
  };

  const startUpload = async (f: File) => {
    const problem = acceptFile(f);
    if (problem) {
      setPhase({ kind: 'error', message: problem, dwg: false });
      return;
    }
    setAnalyzeError(null);
    setPhase({ kind: 'uploading', progress: 0, name: f.name });
    try {
      const result = await filesApi.upload(projectId, f, (fraction) =>
        setPhase((cur) => (cur.kind === 'uploading' ? { ...cur, progress: fraction } : cur)),
      );
      setPhase({ kind: 'ready', file: result });
    } catch (err) {
      const dwg = extensionOf(f.name) === 'dwg' || (err instanceof ApiError && err.status === 422 && /dwg/i.test(err.detail ?? ''));
      setPhase({
        kind: 'error',
        message: err instanceof ApiError && err.status !== 0 ? errorMessage(err) : vi.upload.uploadFailed,
        dwg,
      });
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f && !uploading && busy === null) void startUpload(f);
  };

  // ---- Biểu mẫu ----
  const validate = (): FormErrors => {
    const next: FormErrors = {};
    const wifi = form.wifi.trim() === '' ? null : parseNum(form.wifi);
    if (form.wifi.trim() !== '' && (wifi === null || !Number.isInteger(wifi) || wifi < 0 || wifi > 10000)) next.wifi = vi.upload.errWifi;
    const ceil = form.ceiling.trim() === '' ? null : parseNum(form.ceiling);
    if (form.ceiling.trim() !== '' && ceil === null) next.ceiling = vi.upload.errCeiling;
    if (ceil !== null) {
      const mm = form.ceilingUnit === 'm' ? ceil * 1000 : ceil;
      if (mm < 2000 || mm > 10000) next.ceiling = vi.upload.errCeiling;
    }
    const ret = form.retention.trim() === '' ? null : parseNum(form.retention);
    if (form.retention.trim() !== '' && (ret === null || !Number.isInteger(ret) || ret < 1 || ret > 365)) next.retention = vi.upload.errRetention;
    return next;
  };

  // ---- Phân tích ----
  const runAnalysis = async (body: { file_id: string; mock?: boolean; engine?: 'claude_code' }, kind: 'analyze' | 'sample' | 'claude') => {
    const formErrors = validate();
    setErrors(formErrors);
    if (Object.keys(formErrors).length > 0) return;

    setBusy(kind);
    setAnalyzeError(null);
    try {
      const result: AnalyzeResult = await planApi.analyze(projectId, body);
      const { inputs, ceilingMm, ceilingAssumed } = buildFormInputs(form, project.building_type, result.plan);
      const plan = applyCeiling(result.plan, ceilingMm, ceilingAssumed);
      // Kết quả phân tích (nguồn, tỉ lệ, cảnh báo) đã được máy chủ lưu khi analyze thành công.
      await projectsApi.save(projectId, { plan, form_inputs: inputs });

      if (typeof result.ai_calls_remaining_today === 'number') setQuota(result.ai_calls_remaining_today);
      if (result.source === 'mock') setMockUsed(true);
      onAnalyzed();
    } catch (err) {
      const dwg = file?.kind === 'dwg' || (err instanceof ApiError && err.status === 422 && /dwg/i.test(err.detail ?? ''));
      setAnalyzeError({ message: errorMessage(err) || vi.upload.analyzeFailed, dwg });
    } finally {
      setBusy(null);
    }
  };

  const onAnalyzeClick = () => {
    if (!file) return;
    void runAnalysis({ file_id: file.file_id }, 'analyze');
  };

  const dwgFile = file?.kind === 'dwg';
  const showDwgHelp = (analyzeError?.dwg ?? false) || (phase.kind === 'error' && phase.dwg);
  const errorText = analyzeError?.message ?? (phase.kind === 'error' ? phase.message : null);

  const lastAnalysisRooms = existingPlan && meta ? existingPlan.floors.reduce((n, f) => n + f.rooms.length, 0) : 0;
  const lastAnalysisWalls = existingPlan && meta ? existingPlan.floors.reduce((n, f) => n + f.walls.length, 0) : 0;

  const rackOptions = (existingPlan?.floors ?? []).flatMap((f) =>
    f.rooms.map((r) => ({ value: `${f.id}|${r.id}`, label: `${f.name} · ${vi.plan.roomTypes[r.type] ?? r.type} · ${r.name}` })),
  );

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <p className="max-w-2xl text-ink-soft">{vi.upload.lead}</p>
        {quota !== null ? (
          <p className="inline-flex w-fit items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-sm font-semibold text-accent-ink">
            <Sparkles className="size-4" aria-hidden="true" />
            {vi.upload.aiQuota(quota)}
          </p>
        ) : (
          <p className="text-sm text-ink-soft">{vi.nav.aiQuotaUnknown}</p>
        )}
      </header>

      {meta && existingPlan ? (
        <section aria-labelledby="last-analysis" className="flex flex-col gap-2 rounded-card border border-line bg-surface p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col gap-1">
            <h2 id="last-analysis" className="text-base font-bold">{vi.upload.lastAnalysis}</h2>
            <p className="text-sm text-ink-soft wrap-anywhere">
              {meta.file_name} · {formatDateTime(meta.analyzed_at)} · {vi.upload.lastAnalysisSummary(lastAnalysisRooms, lastAnalysisWalls)}
            </p>
            {meta.source === 'mock' ? <Badge tone="confirm">{vi.upload.mockBadge}</Badge> : null}
            {meta.source === 'dxf' || meta.source === 'claude_code' ? (
              <div className="mt-2 flex flex-col gap-1">
                <Button
                  variant="secondary"
                  onClick={() => void runAnalysis({ file_id: meta.file_id, engine: 'claude_code' }, 'claude')}
                  disabled={busy !== null}
                  loading={busy === 'claude'}
                  loadingLabel={vi.upload.claudeCodeBusy}
                >
                  {vi.upload.claudeCode}
                </Button>
                <p className="text-sm text-ink-soft">{vi.upload.claudeCodeHint}</p>
              </div>
            ) : null}
          </div>
          <Link
            to={`/projects/${projectId}/steps/2`}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-control border border-line-strong bg-surface px-4 font-semibold text-ink hover:bg-surface-muted"
          >
            {vi.upload.lastAnalysisOpen}
            <ArrowRight className="size-5" aria-hidden="true" />
          </Link>
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        {/* Cột trái: tải tệp và phân tích */}
        <section aria-labelledby="upload-title" className="flex flex-col gap-5 rounded-card bg-surface p-5 shadow-card ring-1 ring-line sm:p-6">
          <h2 id="upload-title" className="text-lg font-bold">{vi.upload.cardTitle}</h2>

          <div
            role="region"
            aria-label={vi.upload.dropTitle}
            onDragOver={(e) => {
              e.preventDefault();
              if (!dragOver) setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
            className={cx(
              'flex flex-col items-center gap-3 rounded-card border-2 border-dashed px-4 py-8 text-center transition-colors duration-150',
              dragOver ? 'border-accent bg-accent-soft' : 'border-line-strong bg-surface-muted',
            )}
          >
            <span className="flex size-12 items-center justify-center rounded-full bg-accent-soft text-accent-ink" aria-hidden="true">
              <Upload className="size-6" />
            </span>
            <p className="text-lg font-semibold">{dragOver ? vi.upload.dropActive : vi.upload.dropTitle}</p>
            <p className="text-sm text-ink-soft">{vi.upload.dropOr}</p>
            <Button onClick={() => fileInput.current?.click()} disabled={uploading || busy !== null} icon={<FileUp className="size-5" />}>
              {file ? vi.upload.replaceFile : vi.upload.chooseFile}
            </Button>
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPT_ATTR}
              className="hidden"
              aria-label={vi.upload.chooseFile}
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = '';
                if (f) void startUpload(f);
              }}
            />
            <p className="text-sm text-ink-soft">{vi.upload.formats}</p>
            <p className="text-sm text-ink-soft">{vi.upload.limit(UPLOAD_MAX_MB)}</p>
          </div>

          {uploading ? (
            <div className="flex flex-col gap-2" role="status">
              <p className="text-sm font-semibold">{vi.upload.uploading(Math.round(phase.progress * 100))}</p>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-line"
                role="progressbar"
                aria-label={vi.upload.uploading(Math.round(phase.progress * 100))}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(phase.progress * 100)}
              >
                <div className="h-full rounded-full bg-accent transition-[width] duration-150" style={{ width: `${Math.round(phase.progress * 100)}%` }} />
              </div>
              <p className="text-sm text-ink-soft wrap-anywhere">{phase.name}</p>
            </div>
          ) : null}

          {file && phase.kind !== 'uploading' ? (
            <div className="flex flex-col gap-3 rounded-card border border-line bg-surface-muted p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 items-start gap-3">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-control bg-success-soft text-success" aria-hidden="true">
                  <FileUp className="size-5" />
                </span>
                <div className="min-w-0">
                  <p className="font-semibold wrap-anywhere">{file.name}</p>
                  <p className="text-sm text-ink-soft">
                    {vi.upload.uploaded} · {vi.upload.kindLabel[file.kind]} · {formatSize(file.size)}
                  </p>
                </div>
              </div>
              <Button variant="ghost" onClick={() => setPhase({ kind: 'idle' })} icon={<Trash2 className="size-5" />} className="self-start sm:self-auto">
                {vi.upload.removeFile}
              </Button>
            </div>
          ) : null}

          {errorText ? (
            <div role="alert" className="flex flex-col gap-3 rounded-card border border-danger/30 bg-camera-soft/40 p-4">
              <p className="flex items-start gap-2 font-medium text-ink">
                <AlertTriangle className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden="true" />
                <span className="wrap-anywhere">{errorText}</span>
              </p>
              {showDwgHelp || dwgFile ? (
                <div className="flex flex-col gap-2 rounded-control bg-surface p-3 text-sm text-ink">
                  <p className="font-bold">{vi.upload.dwgHelpTitle}</p>
                  <p>{vi.upload.dwgHelpBody}</p>
                  <ol className="ml-5 list-decimal space-y-1">
                    {vi.upload.dwgHelpSteps.map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                  </ol>
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="flex flex-col gap-3 border-t border-line pt-5">
            <Button
              variant="primary"
              block
              onClick={onAnalyzeClick}
              disabled={!file || uploading || busy !== null}
              loading={busy === 'analyze'}
              loadingLabel={vi.upload.analyzing}
              icon={<ArrowRight className="size-5" />}
            >
              {vi.upload.analyze}
            </Button>
            {!file ? <p className="text-sm text-ink-soft">{vi.upload.needFile}</p> : null}
          </div>

          <div className="flex flex-col gap-3 border-t border-line pt-5">
            <h3 className="text-base font-bold">{vi.upload.samplesTitle}</h3>
            <p className="text-sm text-ink-soft">{vi.upload.samplesBody}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {SAMPLES.map((s) => (
                <Button
                  key={s.fileId}
                  onClick={() => void runAnalysis({ file_id: s.fileId, mock: true }, 'sample')}
                  disabled={uploading || busy !== null}
                  loading={busy === 'sample'}
                  loadingLabel={vi.upload.analyzing}
                  className="w-full justify-start"
                >
                  {s.label()}
                </Button>
              ))}
            </div>
            {mockUsed ? <Badge tone="confirm">{vi.upload.mockBadge}</Badge> : null}
          </div>
        </section>

        {/* Cột phải: biểu mẫu bổ sung (không bắt buộc) */}
        <form
          aria-labelledby="form-title"
          className="flex flex-col gap-5 rounded-card bg-surface p-5 shadow-card ring-1 ring-line sm:p-6"
          onSubmit={(e) => e.preventDefault()}
          noValidate
        >
          <div className="flex flex-col gap-1">
            <h2 id="form-title" className="text-lg font-bold">{vi.upload.formTitle}</h2>
            <p className="text-sm text-ink-soft">{vi.upload.formLead}</p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              id="f-building"
              label={vi.projects.colType}
              value={form.buildingType}
              onChange={(e) => setForm({ ...form, buildingType: e.target.value })}
              options={[
                { value: '', label: vi.upload.notAnswered },
                ...Object.entries(vi.projects.buildingTypes).map(([value, label]) => ({ value, label })),
              ]}
              hint={form.buildingType === '' ? vi.upload.defaultAssumed(vi.projects.buildingTypes[project.building_type ?? DEFAULTS.buildingType] ?? vi.projects.buildingTypes.khac) : undefined}
            />
            <SelectField
              id="f-security"
              label={vi.upload.securityLevel}
              value={form.security}
              onChange={(e) => setForm({ ...form, security: e.target.value })}
              options={[
                { value: '', label: vi.upload.notAnswered },
                ...SECURITY_CODES.map((c) => ({ value: c, label: vi.upload.securityOptions[c] })),
              ]}
              hint={form.security === '' ? vi.upload.defaultAssumed(vi.upload.securityOptions[DEFAULTS.security]) : undefined}
            />
          </div>

          <fieldset className="flex flex-col gap-3">
            <legend className="text-sm font-semibold text-ink">{vi.upload.outdoorCamera}</legend>
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={vi.upload.outdoorCamera}>
              {(['co', 'khong'] as const).map((v) => (
                <label
                  key={v}
                  className={cx(
                    'inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-control border px-4 text-base font-semibold',
                    form.outdoor === v ? 'border-accent bg-accent-soft text-accent-ink' : 'border-line-strong bg-surface text-ink hover:bg-surface-muted',
                  )}
                >
                  <input
                    type="radio"
                    name="outdoor"
                    value={v}
                    checked={form.outdoor === v}
                    onChange={() => setForm({ ...form, outdoor: v })}
                    className="size-5 accent-accent"
                  />
                  {v === 'co' ? vi.upload.outdoorYes : vi.upload.outdoorNo}
                </label>
              ))}
            </div>
            {form.outdoor === '' ? (
              <p className="text-sm text-ink-soft">{vi.upload.defaultAssumed(vi.upload.outdoorYes)}</p>
            ) : null}

            {form.outdoor !== 'khong' ? (
              <fieldset className="flex flex-col gap-2 rounded-control border border-line p-3">
                <legend className="px-1 text-sm font-semibold text-ink">{vi.upload.outdoorZones}</legend>
                <div className="grid grid-cols-2 gap-2">
                  {ZONE_CODES.map((z) => (
                    <label key={z} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-control px-2 text-base hover:bg-surface-muted">
                      <input
                        type="checkbox"
                        className="size-5 accent-accent"
                        checked={form.zones.includes(z)}
                        onChange={(e) =>
                          setForm({
                            ...form,
                            zones: e.target.checked ? [...form.zones, z] : form.zones.filter((x) => x !== z),
                          })
                        }
                      />
                      {vi.upload.zoneOptions[z]}
                    </label>
                  ))}
                </div>
                {form.zones.length === 0 ? <p className="px-1 text-sm text-ink-soft">{vi.upload.defaultAssumed(vi.upload.zoneOptions.mat_tien)}</p> : null}
              </fieldset>
            ) : null}
          </fieldset>

          <TextField
            id="f-wifi"
            label={vi.upload.wifiUsers}
            inputMode="numeric"
            value={form.wifi}
            onChange={(e) => setForm({ ...form, wifi: e.target.value })}
            hint={form.wifi.trim() === '' ? vi.upload.defaultAssumed(String(DEFAULTS.wifi)) : vi.upload.wifiUsersHint}
            error={errors.wifi}
          />

          <div className="grid grid-cols-[minmax(0,1fr)_7.5rem] items-end gap-3">
            <TextField
              id="f-ceiling"
              label={vi.upload.ceiling}
              inputMode="decimal"
              value={form.ceiling}
              onChange={(e) => setForm({ ...form, ceiling: e.target.value })}
              hint={form.ceiling.trim() === '' ? vi.upload.defaultAssumed('3,0 m') : undefined}
              error={errors.ceiling}
              placeholder={form.ceilingUnit === 'm' ? '3,0' : '3000'}
            />
            <SelectField
              id="f-ceiling-unit"
              label={vi.upload.ceilingUnit}
              value={form.ceilingUnit}
              onChange={(e) => setForm({ ...form, ceilingUnit: e.target.value as 'm' | 'mm' })}
              options={[
                { value: 'm', label: vi.upload.dataUnit.m },
                { value: 'mm', label: vi.upload.dataUnit.mm },
              ]}
            />
          </div>

          <SelectField
            id="f-rack"
            label={vi.upload.rack}
            value={form.rack}
            onChange={(e) => setForm({ ...form, rack: e.target.value })}
            options={[{ value: '', label: vi.upload.rackAuto }, ...rackOptions]}
            hint={rackOptions.length === 0 ? vi.upload.rackHelpNoPlan : vi.upload.rackHelpPlan}
          />

          <TextField
            id="f-retention"
            label={vi.upload.retention}
            inputMode="numeric"
            value={form.retention}
            onChange={(e) => setForm({ ...form, retention: e.target.value })}
            hint={form.retention.trim() === '' ? vi.upload.defaultAssumed(`${DEFAULTS.retention} ngày`) : vi.upload.retentionHint}
            error={errors.retention}
          />

          {Object.keys(errors).length > 0 ? (
            <p role="alert" className="text-sm font-medium text-danger">
              {vi.upload.saveFailed}
            </p>
          ) : null}
        </form>
      </div>
    </div>
  );
}

function initialForm(saved: Record<string, unknown> | null): FormState {
  const base: FormState = {
    buildingType: '',
    security: '',
    outdoor: '',
    zones: [],
    wifi: '',
    ceiling: '',
    ceilingUnit: 'm',
    rack: '',
    retention: '',
  };
  if (!saved) return base;
  // Chỉ điền lại những ô người dùng đã trả lời (assumed = false), các ô giả định để trống.
  const pick = (key: string) => {
    const item = saved[key] as { value?: unknown; assumed?: boolean } | undefined;
    return item && item.assumed === false ? item.value : undefined;
  };
  const bt = pick('building_type');
  if (typeof bt === 'string') base.buildingType = bt;
  const sec = pick('security_level');
  if (typeof sec === 'string') base.security = sec;
  const areas = pick('outdoor_observe_areas') as Array<{ name: string }> | undefined;
  if (Array.isArray(areas)) {
    base.outdoor = areas.length === 0 ? 'khong' : 'co';
    base.zones = areas
      .map((a) => Object.entries(vi.upload.zoneOptions).find(([, label]) => label === a.name)?.[0])
      .filter((z): z is string => !!z);
  }
  const wifi = pick('wifi_users');
  if (typeof wifi === 'number') base.wifi = String(wifi);
  const ceil = pick('ceiling_height_mm');
  if (typeof ceil === 'number') base.ceiling = String(ceil / 1000).replace('.', ',');
  const ret = pick('retention_days');
  if (typeof ret === 'number') base.retention = String(ret);
  return base;
}

