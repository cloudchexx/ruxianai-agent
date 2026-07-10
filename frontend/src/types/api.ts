// ─── Enums ───────────────────────────────────────────────────────────────────

export type StudyStatus =
  | 'uploaded'
  | 'screening'
  | 'diagnosing'
  | 'diagnosed'
  | 'reported'
  | 'signed'

export type AnnotationStatus =
  | 'proposed'
  | 'confirmed'
  | 'rejected'
  | 'modified'

export type GeometryType = 'bbox' | 'polygon' | 'point'

export type FindingType =
  | 'mass'
  | 'calcification'
  | 'asymmetry'
  | 'architectural_distortion'

export type BiradsCategory = '2' | '3' | '4A' | '4B' | '4C' | '5'

export type SuspicionLevel = 'low' | 'moderate' | 'high'

export type MammoView = 'L-CC' | 'R-CC' | 'L-MLO' | 'R-MLO'

// ─── Study ───────────────────────────────────────────────────────────────────

export interface StudyListItem {
  id: string
  patient_code: string
  study_date?: string
  status: StudyStatus
  stage1_risk?: string | null
  birads_overall?: string | null
  created_at: string
}

export interface StudyDetailResponse {
  id: string
  patient_id: string
  study_date?: string
  modality?: string
  description?: string
  status: StudyStatus
  clinical_info?: Record<string, unknown>
  stage1_risk?: string | null
  birads_overall?: string | null
  malignancy_score?: number | null
  created_at: string
  updated_at?: string
  images: ImageResponse[]
  diagnosis?: DiagnosisResponse | null
  annotations: AnnotationResponse[]
}

export interface StudyUploadResponse {
  study_id: string
  patient_id: string
  images: Array<{ id: string; view: string; preview_url?: string }>
}

// ─── Image ───────────────────────────────────────────────────────────────────

export interface ImageResponse {
  id: string
  study_id: string
  view: string
  storage_path: string
  original_filename?: string | null
  mime_type?: string | null
  file_size_bytes?: number | null
  width: number | null
  height: number | null
  laterality?: string | null
  created_at?: string | null
}

// ─── CAM Data ────────────────────────────────────────────────────────────────

export interface CamSsimScores {
  scores: number[]
  patch_count: number
}

export interface CamDataResponse {
  cam: Record<string, number[][]>  // {"L-MLO": [[float]], "R-MLO": [[float]]}
  image_size: [number, number]     // [width, height]
  roi_coords: Record<string, [number, number]>  // {"L-MLO": [y, x], "R-MLO": [y, x]}
  asymmetry_score: number
  ssim_scores: CamSsimScores
  dffdg_scores: Record<string, number>  // {"L-CC": float, "R-MLO": float, ...}
}

// ─── Diagnosis ───────────────────────────────────────────────────────────────

export interface Stage1Result {
  risk: string
  confidence: number
  uncertainty: number
  escalated: boolean
  latency_ms: number
  per_view_scores?: Record<string, number>
}

export interface Stage2Result {
  malignancy_score: number
  birads_overall: string
  fusion_prob: number
  global_prob: number
  local_prob: number
  cam_prob: number
  latency_ms: number
}

export interface LesionItem {
  id: string
  view: string
  bbox: Record<string, unknown>  // {x, y, w?, h?}
  type: string  // FindingType serialised from `type_`
  birads: string
  suspicion: string
  confidence: number
  freq_anomaly_band?: string | null
  description: string
}

export interface ContralateralComparison {
  asymmetry_score: number
  findings: string
}

export interface DiagnosisResponse {
  diagnosis_id: string
  study_id: string
  model_version: string
  status: string
  stage1: Stage1Result | null
  stage2: Stage2Result | null
  lesions: LesionItem[]
  contralateral_comparison: ContralateralComparison | null
  per_view_dffdg_scores?: Record<string, number> | null
  ssim_patch_scores?: number[] | null
  cam_heatmap_url?: string | null
}

// ─── Annotation ──────────────────────────────────────────────────────────────

export interface AnnotationResponse {
  id: string
  study_id: string
  image_id?: string | null
  diagnosis_id?: string | null
  created_by?: string | null
  status?: string | null
  geometry_type?: string | null
  coordinates?: Record<string, unknown> | null
  finding_type?: string | null
  birads?: string | null
  suspicion_level?: string | null
  ai_confidence?: number | null
  description?: string | null
  version?: number | null
  created_at?: string | null
  updated_at?: string | null
}

export interface AnnotationCreate {
  study_id: string
  image_id: string
  diagnosis_id?: string | null
  created_by: 'AI' | 'doctor'
  geometry: { type: string; coordinates: Record<string, unknown> }
  finding?: { type: string; birads: string; suspicion: string } | null
  description?: string | null
}

export interface AnnotationUpdate {
  geometry?: { type: string; coordinates: Record<string, unknown> }
  finding?: { type: string; birads: string; suspicion: string } | null
  description?: string | null
  status?: AnnotationStatus
}

// ─── Common ──────────────────────────────────────────────────────────────────

export interface PaginatedResponse<T> {
  total: number
  items: T[]
}

export interface StudyListParams {
  offset?: number
  limit?: number
  patient_code?: string
  status?: StudyStatus
}

// ─── WebSocket Events ────────────────────────────────────────────────────────

export type WsEventType =
  | 'annotation.created'
  | 'annotation.updated'
  | 'annotation.deleted'
  | 'diagnosis.progress'
  | 'diagnosis.completed'

export interface WsEvent {
  type: WsEventType
  study_id: string
  payload: Record<string, unknown>
}

// ─── Chat / Conversation ─────────────────────────────

export interface ChatRequest {
  message: string
  session_id?: string
}

export interface ToolAction {
  tool: string
  args: Record<string, unknown>
  status: 'success' | 'error' | 'empty'
}

export interface ChatResponse {
  reply: string
  session_id: string
  actions: ToolAction[]
  guardrail_hit: boolean
}

export interface ConversationMessage {
  id: string
  role: 'user' | 'agent' | 'system'
  content: string
  actions_taken?: Record<string, unknown>
  guardrail_hits?: string[]
  created_at?: string
}

export interface ConversationSession {
  session_id: string
  study_id: string
  messages: ConversationMessage[]
  created_at?: string
}

// ─── Report ───────────────────────────────────────────

export type ReportStatus = 'draft' | 'reviewed' | 'signed'

export interface ReportGenerateRequest {
  audience: 'radiologist' | 'breast_surgeon' | 'patient'
}

export interface ReportUpdateRequest {
  content?: string
  content_structured?: Record<string, unknown>
}

export interface ReportStatusUpdate {
  status: ReportStatus
  signed_by?: string
}

export interface ReportResponse {
  id: string
  study_id: string
  diagnosis_id?: string
  version: number
  status: ReportStatus
  content?: string
  content_structured?: Record<string, unknown>
  reviewed_by?: string
  signed_at?: string
  created_at?: string
  updated_at?: string
}
