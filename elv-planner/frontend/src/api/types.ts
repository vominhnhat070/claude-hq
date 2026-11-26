/** Kiểu dữ liệu theo HỢP ĐỒNG API (khớp backend/app/routers và backend/app/api_models.py). */

/** Vai trò đúng như backend: "admin" hoặc "user". */
export type UserRole = 'admin' | 'user';

/** Mã loại công trình, khớp Literal trong api_models.ProjectCreateIn. */
export type BuildingType = 'nha_o' | 'nha_pho' | 'showroom' | 'van_phong' | 'kho_xuong' | 'khac';

/** Trả về bởi /api/auth/login (trường user) và /api/auth/me. */
export interface CurrentUser {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  /** Số lượt AI còn lại trong ngày (tính theo UTC). */
  ai_calls_remaining_today: number;
}

/** Dòng trong danh sách người dùng (/api/admin/users). */
export interface AdminUser {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

/** Một dòng trong GET /api/projects. owner là họ tên của chủ dự án. */
export interface ProjectSummary {
  id: number;
  name: string;
  building_type: BuildingType | null;
  floors: number;
  updated_at: string;
  owner: string;
}

/** GET /api/projects/{id}, và phản hồi của create, duplicate, restore. */
export interface ProjectDetail {
  id: number;
  name: string;
  building_type: BuildingType | null;
  status: string;
  owner: string;
  current_version: number | null;
  plan: Record<string, unknown> | null;
  design: Record<string, unknown> | null;
  form_inputs: Record<string, unknown> | null;
  /** Kết quả phân tích gần nhất, lưu trên máy chủ. null nếu chưa phân tích. */
  analysis: ProjectAnalysis | null;
  created_at: string;
  updated_at: string;
}

export interface CreateProjectPayload {
  name: string;
  building_type?: BuildingType;
}

/** Dòng trong GET /api/projects/{id}/versions. */
export interface ProjectVersion {
  version_no: number;
  created_at: string;
  created_by: string;
  rules_version: string;
  note: string | null;
  is_current: boolean;
}

/* ------------------------------------------------------------------ */
/* Bản vẽ và biểu mẫu (theo backend/app/schemas/plan.schema.json và   */
/* design.schema.json). Đơn vị nội bộ: mm. Điểm là [x, y].            */
/* ------------------------------------------------------------------ */

export type Point = [number, number];

export type RoomType =
  | 'phong_ngu' | 'wc' | 'phong_thay_do' | 'phong_khach' | 'bep' | 'hanh_lang'
  | 'kho' | 'van_phong' | 'phong_hop' | 'thu_ngan' | 'trung_bay' | 'ngoai_troi'
  | 'ky_thuat' | 'cau_thang' | 'cong_san' | 'khac';

export type WallMaterial = 'gach' | 'be_tong' | 'vach_nhe';
export type OpeningKind = 'cua_di' | 'cua_so';
export type OpeningRole = 'chinh' | 'phu';

/** Trường chung: mọi phần tử đều có thể có assumed_fields (tên trường do hệ thống tự điền). */
interface AssumedMixin {
  assumed_fields?: string[];
}

export interface PlanRoom extends AssumedMixin {
  id: string;
  name: string;
  type: RoomType;
  polygon: Point[];
  area_m2: number;
  confidence: number;
  needs_confirmation: boolean;
}

export interface PlanWall extends AssumedMixin {
  id: string;
  p1: Point;
  p2: Point;
  thickness_mm: number;
  material: WallMaterial;
  confidence: number;
  needs_confirmation: boolean;
}

export interface PlanOpening extends AssumedMixin {
  id: string;
  kind: OpeningKind;
  wall_id: string;
  center_mm: Point;
  width_mm: number;
  role: OpeningRole;
  confidence: number;
}

export interface PlanDimension extends AssumedMixin {
  id: string;
  p1: Point;
  p2: Point;
  value_mm: number;
  read: boolean;
  confidence: number;
}

export interface PlanStair extends AssumedMixin {
  id: string;
  polygon: Point[];
  direction_deg: number;
  to_floor_id: string;
  confidence: number;
}

export interface PlanRiser extends AssumedMixin {
  id: string;
  kind: 'gieng_ky_thuat' | 'truc_cap_dung' | 'ong_ky_thuat';
  position_mm: Point;
  size_mm: Point;
  through_floor_ids: string[];
  confidence: number;
}

export interface PlanRackCandidate extends AssumedMixin {
  id: string;
  position_mm: Point;
  room_id?: string | null;
  score: number;
  note?: string;
  confidence: number;
}

export interface PlanFloor extends AssumedMixin {
  id: string;
  name: string;
  elevation_mm: number;
  rooms: PlanRoom[];
  walls: PlanWall[];
  openings?: PlanOpening[];
  dimensions?: PlanDimension[];
  stairs?: PlanStair[];
  risers?: PlanRiser[];
  rack_candidates?: PlanRackCandidate[];
}

export interface PlanDoc {
  schema_version: '1.0';
  project: {
    id: string;
    name: string;
    unit: 'mm';
    ceiling_height_mm: number;
    north_deg: number;
    address?: string;
    source?: { kind: 'ban_ve_that' | 'mau_tu_tao'; note?: string };
    assumed_fields: string[];
  };
  floors: PlanFloor[];
}

/** Giá trị biểu mẫu: luôn có cờ assumed (true nếu hệ thống tự điền). */
export interface Assumable<T> {
  value: T;
  assumed: boolean;
}

/** form_inputs đúng theo design.schema.json: đủ 7 trường, không có trường lạ. */
export interface FormInputs {
  building_type: Assumable<'nha_o' | 'nha_pho' | 'showroom' | 'van_phong' | 'kho_xuong' | 'khac'>;
  security_level: Assumable<'thap' | 'trung_binh' | 'cao'>;
  outdoor_observe_areas: Assumable<Array<{ name: string; room_id: string | null }>>;
  wifi_users: Assumable<number>;
  ceiling_height_mm: Assumable<number>;
  rack_location: Assumable<{ floor_id: string; room_id: string | null; position_mm: Point } | null>;
  retention_days: Assumable<number>;
}

/** Cảnh báo từ phân tích (analyze). ref là mã phần tử trong bản vẽ, nếu có. */
export interface AnalysisWarning {
  code: string;
  message: string;
  severity: 'info' | 'warning' | 'error';
  ref?: string | null;
}

/** Cảnh báo đã lưu trên máy chủ: id (w1, w2, ...) do máy chủ gán, confirmed do người dùng đặt. */
export interface StoredAnalysisWarning extends AnalysisWarning {
  id: string;
  confirmed: boolean;
}

/** Kết quả phân tích gần nhất của dự án (projects.analysis). */
export interface ProjectAnalysis {
  file_id: string;
  file_name: string;
  source: 'dxf' | 'ai' | 'mock' | 'claude_code';
  mm_per_px: number | null;
  scale_assumed: boolean;
  warnings: StoredAnalysisWarning[];
  analyzed_at: string;
}

/** Phần cập nhật analysis trong PUT /api/projects/{id}. Chỉ hai trường này được phép. */
export interface AnalysisPatch {
  confirmed_ids?: string[];
  mm_per_px?: number;
}

export interface UploadResult {
  file_id: string;
  kind: 'dxf' | 'dwg' | 'pdf' | 'image';
  name: string;
  size: number;
}

export interface AnalyzeResult {
  plan: PlanDoc;
  /** Cảnh báo đã được máy chủ lưu, có id và confirmed=false. */
  warnings: StoredAnalysisWarning[];
  source: 'dxf' | 'ai' | 'mock' | 'claude_code';
  scale: { mm_per_px: number; samples: number; spread: number; assumed: boolean };
  ai_calls_remaining_today: number;
  /** Đánh giá bản đọc cố định (chỉ có với DXF): gợi ý nhờ Claude Code phân tích lại khi kết quả kém. */
  quality?: { suggest: boolean; reasons: string[]; claude_code_available: boolean };
}

/** Phản hồi của /api/plan/validate. Mỗi mục có thể là chuỗi hoặc đối tượng có message. */
export type PlanIssueItem = string | { message: string; code?: string; ref?: string };

export interface PlanValidation {
  errors: PlanIssueItem[];
  warnings: PlanIssueItem[];
}

/* ------------------------------------------------------------------ */
/* Đề xuất thiết bị (DATA.md mục 11, schemas/design.schema.json).      */
/* Hướng: 0 = trục +y (Bắc), theo chiều kim đồng hồ. Đơn vị: mm.       */
/* ------------------------------------------------------------------ */

export type DeviceType = 'camera_dome' | 'camera_body' | 'ap' | 'rack';

export interface DeviceFov {
  angle_deg: number;
  range_mm: number;
  dir_deg: number;
}

export interface Device {
  id: string;
  code: string;
  type: DeviceType;
  floor_id: string;
  room_id: string | null;
  room_name: string | null;
  x: number;
  y: number;
  direction_deg: number;
  reason: string;
  locked: boolean;
  assumed: boolean;
  fov?: DeviceFov;
  coverage?: { radius_mm: number };
  assumed_fields?: string[];
}

/** Cảnh báo của đề xuất hoặc của kiểm tra. ref là mã phần tử, nếu có. */
export interface DeviceWarning {
  code: string;
  message: string;
  severity?: 'info' | 'warning' | 'error';
  ref?: string | null;
}

/** Lỗi cứng của một thiết bị. device_id null khi lỗi nằm ở cấu trúc chung. */
export interface DeviceIssue {
  code: string;
  message: string;
  device_id: string | null;
}

/** POST /api/projects/{id}/proposal */
export interface Proposal {
  devices: Device[];
  rack: { device_id: string; floor_id: string; reason: string };
  summary: { cameras: number; aps: number; by_type: Record<DeviceType, number> };
  warnings: DeviceWarning[];
  assumptions: string[];
}

/** POST /api/projects/{id}/proposal/validate */
export interface DeviceValidation {
  errors: DeviceIssue[];
  warnings: DeviceWarning[];
}


/* ------------------------------------------------------------------ */
/* Bước 4: tuyến dây (POST /api/projects/{id}/cabling, DATA.md mục 12). */
/* ------------------------------------------------------------------ */

export type TiaStatus = 'dat_chuan' | 'canh_bao' | 'vuot_90m' | 'khong_co_duong' | 'loi_khac';

export interface CableTia {
  status: 'ok' | 'warning' | 'error';
  code: string;
  message: string;
}

export interface CableRun {
  id: string;
  code: string;
  device_id: string;
  device_code: string;
  device_type: DeviceType;
  floor_id: string;
  to_device_id?: string;
  color: 'camera' | 'wifi';
  polyline: Point[];
  polyline_floors: string[];
  polyline_mm: Array<{ floor_id: string; point: Point }>;
  horizontal_mm: number;
  vertical_mm: number;
  slack_mm: number;
  spare_mm: number;
  waste_pct: number;
  total_mm: number;
  total_m: number;
  tia_status: TiaStatus;
  tia: CableTia;
  tia_message?: string;
  bin_id: string | null;
  bin: { index: number; offset_m: number } | null;
  label_hits: string[];
  crossings: number;
  manual_fields: string[];
  assumed_fields?: string[];
}

export interface CableBin {
  id: string;
  index: number;
  length_mm: number;
  cut_runs: string[];
  used_mm: number;
  remaining_mm: number;
  remaining_m: number;
  runs: Array<{ run_id: string; length_m: number }>;
}

export interface CablingWarning {
  code: string;
  severity: 'error' | 'warning';
  message: string;
  ref: string | null;
}

export interface BomItem {
  group: string;
  code: string;
  name: string;
  unit: string;
  qty: number;
  formula: string;
  assumed: boolean;
}

/** GET /api/projects/{id}/export/summary (DATA.md mục 13). reason là lý do khóa, null khi khả dụng. */
export interface ExportSummary {
  project_id: number;
  generated_at: string;
  formats: Array<{ format: 'dxf' | 'xlsx' | 'pdf'; available: boolean; reason: string | null }>;
}

export interface CablingResult {
  runs: CableRun[];
  bins: CableBin[];
  bom: { items: BomItem[]; conduit_m?: number; tray_m?: number } & Record<string, unknown>;
  tia: {
    ok: boolean;
    errors: CablingWarning[];
    warnings: CablingWarning[];
    longest: { run_id: string; length_m: number; limit_m: number } | null;
    power: { status: string; message: string; violations: unknown[] };
  };
  infrastructure: Record<string, unknown>;
  summary: { cameras: number; aps: number; runs: number; total_cable_m: number; longest_m: number; limit_m: number };
  warnings: CablingWarning[];
  assumptions: string[];
}

/** Sửa tay một tuyến, đơn vị mm. Chỉ gửi các trường đã đổi. */
export interface RunOverrideMm {
  horizontal_mm?: number;
  vertical_mm?: number;
  slack_mm?: number;
}
