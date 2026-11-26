import { api, requestBlob, uploadFile } from './client';
import type {
  AdminUser,
  CablingResult,
  RunOverrideMm,
  AnalysisPatch,
  AnalyzeResult,
  ExportSummary,
  CreateProjectPayload,
  CurrentUser,
  Device,
  DeviceValidation,
  FormInputs,
  PlanDoc,
  PlanValidation,
  Proposal,
  ProjectDetail,
  ProjectSummary,
  ProjectVersion,
  UploadResult,
  UserRole,
} from './types';
import type { ExportFormat } from '../lib/exportFiles';

/** Đúng theo HỢP ĐỒNG API (backend/app/routers). Mọi đường dẫn đều bắt đầu bằng /api. */

export const authApi = {
  /** Trả về { user }. Backend đặt cookie phiên và cookie CSRF. */
  login: (username: string, password: string) =>
    api.post<{ user: CurrentUser }>('/api/auth/login', { username, password }),
  logout: () => api.post<{ ok: boolean }>('/api/auth/logout'),
  me: () => api.get<CurrentUser>('/api/auth/me'),
};

export const projectsApi = {
  /** Danh sách tóm tắt. Thêm ?mine=1 để chỉ lấy dự án của mình (kể cả khi là admin). */
  list: () => api.get<ProjectSummary[]>('/api/projects'),
  create: (payload: CreateProjectPayload) => api.post<ProjectDetail>('/api/projects', payload),
  get: (id: number) => api.get<ProjectDetail>(`/api/projects/${id}`),
  remove: (id: number) => api.delete<void>(`/api/projects/${id}`),
  duplicate: (id: number) => api.post<ProjectDetail>(`/api/projects/${id}/duplicate`),
  versions: (id: number) => api.get<ProjectVersion[]>(`/api/projects/${id}/versions`),
  /** Lưu mặt bằng, biểu mẫu, phương án thiết bị (design) và/hoặc phân tích. Chỉ gửi trường cần đổi. */
  save: (
    id: number,
    payload: { plan?: PlanDoc; form_inputs?: FormInputs; analysis?: AnalysisPatch; design?: Record<string, unknown> },
  ) => api.put<ProjectDetail>(`/api/projects/${id}`, payload),
};

export const proposalApi = {
  /** Đề xuất camera, AP và rack theo mặt bằng đã lưu. Không ghi gì. 409 nếu chưa có mặt bằng. */
  propose: (projectId: number) => api.post<Proposal>(`/api/projects/${projectId}/proposal`, {}),
  /** Kiểm tra lỗi cứng và cảnh báo của danh sách thiết bị. Không ghi gì. */
  validate: (projectId: number, devices: Device[]) =>
    api.post<DeviceValidation>(`/api/projects/${projectId}/proposal/validate`, { devices }),
};

export const cablingApi = {
  /** Tính tuyến, thùng và vật tư từ thiết bị đã lưu. Không ghi gì. 409 khi chưa áp dụng thiết bị hoặc chưa có rack. */
  compute: (projectId: number, overrides?: Record<string, RunOverrideMm>) =>
    api.post<CablingResult>(`/api/projects/${projectId}/cabling`, overrides && Object.keys(overrides).length ? { overrides } : {}),
};

export const filesApi = {
  /** Tải bản vẽ lên dự án. onProgress nhận tỉ lệ từ 0 đến 1. */
  upload: (projectId: number, file: File, onProgress?: (fraction: number) => void) =>
    uploadFile<UploadResult>(`/api/projects/${projectId}/upload`, file, onProgress),
  /** Ảnh PNG xem trước của tệp đã tải (dùng làm src của thẻ img hoặc image trong SVG). */
  previewUrl: (projectId: number, fileId: string) =>
    `/api/projects/${projectId}/files/${encodeURIComponent(fileId)}/preview`,
};

export const planApi = {
  /** Phân tích tệp đã tải. mock=true dùng cho bản vẽ mẫu (dữ liệu giả lập). */
  analyze: (
    projectId: number,
    body: { file_id: string; known_scale_mm_per_px?: number; mock?: boolean; engine?: 'claude_code' },
  ) => api.post<AnalyzeResult>(`/api/projects/${projectId}/analyze`, body),
  validate: (plan: PlanDoc) => api.post<PlanValidation>('/api/plan/validate', { plan }),
};

export interface CreateUserPayload {
  username: string;
  full_name: string;
  password: string;
  role: UserRole;
}

export interface UpdateUserPayload {
  is_active?: boolean;
  role?: UserRole;
  password?: string;
}

export const adminApi = {
  listUsers: () => api.get<AdminUser[]>('/api/admin/users'),
  createUser: (payload: CreateUserPayload) => api.post<AdminUser>('/api/admin/users', payload),
  updateUser: (id: number, payload: UpdateUserPayload) =>
    api.patch<AdminUser>(`/api/admin/users/${id}`, payload),
};

export const exportApi = {
  /** Ba định dạng và lý do khóa (nếu có). Không ghi gì. */
  summary: (projectId: number) => api.get<ExportSummary>(`/api/projects/${projectId}/export/summary`),
  /** Tạo file xuất của phiên bản hiện tại (POST có CSRF). Trả về blob và Content-Disposition. */
  download: (projectId: number, format: ExportFormat) =>
    requestBlob('POST', `/api/projects/${projectId}/export/${format}`),
};
