import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { projectsApi } from '../api/endpoints';
import { errorMessage } from '../api/client';
import type { ProjectDetail } from '../api/types';
import { Badge } from '../components/Badge';
import { Button } from '../components/Button';
import { ErrorBlock, LoadingBlock } from '../components/States';
import { vi } from '../i18n/vi';
import { buildingTypeLabel } from '../lib/format';
import { Stepper } from './Stepper';
import { UploadStep } from './steps/UploadStep';
import { ReviewStep } from './steps/ReviewStep';
import { DevicesStep } from './steps/DevicesStep';
import { CablingStep, hasConfirmedCabling } from './steps/CablingStep';
import { ExportStep } from './steps/ExportStep';
import { savedDevices } from '../lib/devices';

const TOTAL_STEPS = vi.wizard.steps.length;

/** Đã có phương án thiết bị được áp dụng (khối design có danh sách thiết bị). */
function hasAppliedDesign(project: ProjectDetail): boolean {
  return savedDevices(project.design) !== null;
}

/** Khung Wizard 5 bước: tải bản vẽ, kiểm tra mặt bằng, duyệt thiết bị, tuyến dây, tải xuống. */
export function WizardPage() {
  const { projectId: rawId, step: rawStep } = useParams();
  const navigate = useNavigate();
  const projectId = Number(rawId);
  const step = Number(rawStep);

  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  // Tải lại dự án mỗi khi đổi bước, để bước 2 thấy mặt bằng vừa được phân tích ở bước 1.
  useEffect(() => {
    if (!Number.isInteger(projectId)) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    projectsApi
      .get(projectId)
      .then((p) => {
        if (!cancelled) setProject(p);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err) || vi.wizard.projectFailed);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, attempt, step]);

  if (!Number.isInteger(step) || step < 1 || step > TOTAL_STEPS) {
    return <Navigate to={`/projects/${rawId}/steps/1`} replace />;
  }

  const stepInfo = vi.wizard.steps[step - 1];
  const goTo = (n: number) => navigate(`/projects/${projectId}/steps/${n}`);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Link
          to="/projects"
          className="inline-flex min-h-11 w-fit items-center gap-2 rounded-control px-2 text-base font-semibold text-accent-ink hover:bg-accent-soft"
        >
          <ArrowLeft className="size-5" aria-hidden="true" />
          {vi.wizard.back}
        </Link>
        {project ? (
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-lg font-bold wrap-anywhere">{project.name}</p>
            <Badge tone="accent">{buildingTypeLabel(project.building_type)}</Badge>
          </div>
        ) : null}
      </div>

      {loading && !project ? <LoadingBlock label={vi.wizard.projectLoading} /> : null}
      {error ? (
        <ErrorBlock message={vi.wizard.projectFailed} onRetry={() => setAttempt((n) => n + 1)} />
      ) : null}

      {project && !error ? (
        <>
          <Stepper current={step} total={TOTAL_STEPS} labels={vi.wizard.steps} onSelect={goTo} />

          {loading && project ? <LoadingBlock label={vi.wizard.projectLoading} /> : null}

          {!loading && step === 1 ? (
            <section aria-labelledby="wizard-step-title" className="flex flex-col gap-6">
              <h1 id="wizard-step-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
                {stepInfo.title}
              </h1>
              <UploadStep project={project} onAnalyzed={() => goTo(2)} />
            </section>
          ) : null}

          {!loading && step === 2 ? (
            <section aria-labelledby="wizard-step-title" className="flex flex-col gap-6">
              <h1 id="wizard-step-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
                {stepInfo.title}
              </h1>
              <ReviewStep project={project} />
            </section>
          ) : null}

          {!loading && step === 3 ? (
            <section aria-labelledby="wizard-step-title" className="flex flex-col gap-6">
              <h1 id="wizard-step-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
                {stepInfo.title}
              </h1>
              <DevicesStep project={project} onSaved={setProject} />
            </section>
          ) : null}

          {!loading && step === 4 ? (
            <section aria-labelledby="wizard-step-title" className="flex flex-col gap-6">
              <h1 id="wizard-step-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
                {stepInfo.title}
              </h1>
              <CablingStep project={project} onSaved={setProject} />
            </section>
          ) : null}

          {!loading && step === 5 ? (
            <section aria-labelledby="wizard-step-title" className="flex flex-col gap-6">
              <h1 id="wizard-step-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
                {stepInfo.title}
              </h1>
              <ExportStep project={project} />
            </section>
          ) : null}

          {/* Điện thoại: chừa chỗ cho ngăn thuộc tính dán dưới cùng (chiều cao đặt bởi bước 2), để nút Tiếp không bị che. */}
          <div className="flex flex-col-reverse gap-3 pb-[var(--plan-sheet-h,0px)] sm:flex-row sm:items-center sm:justify-between md:pb-0">
            <Button
              onClick={() => goTo(step - 1)}
              disabled={step === 1}
              icon={<ArrowLeft className="size-5" />}
              className="w-full sm:w-auto"
            >
              {vi.wizard.prev}
            </Button>
            <Button
              variant="primary"
              onClick={() => goTo(step + 1)}
              // Bước 3 mở bước 4 chỉ khi đã áp dụng phương án thiết bị (dự án có khối design).
              disabled={
                step === TOTAL_STEPS ||
                (step === 3 && !hasAppliedDesign(project)) ||
                // Bước 4 mở bước 5 chỉ khi đã xác nhận tuyến (có tuyến và bảng vật tư đã lưu).
                (step === 4 && !hasConfirmedCabling(project.design))
              }
              className="w-full sm:w-auto"
            >
              <span>{vi.wizard.next}</span>
              <ArrowRight className="size-5" aria-hidden="true" />
            </Button>
          </div>
        </>
      ) : null}
    </div>
  );
}
