export interface Novel {
  id: string
  title: string
  description: string
  genre: string
  style_guide: string
  created_at: string
  updated_at: string
}

export interface Character {
  id: string
  novel_id: string
  name: string
  base_identity: string
  current_state: string
  last_updated_chapter: number
  created_at: string
}

export interface NovelSetting {
  id: string
  novel_id: string
  category: string
  content: string
  priority: number
  created_at: string
}

export interface Chapter {
  id: string
  novel_id: string
  chapter_no: number
  title: string
  content: string
  summary: string
  status: string
  created_at: string
  updated_at: string
}

export interface Foreshadowing {
  id: string
  novel_id: string
  content: string
  status: "PLANTED" | "IN_PROGRESS" | "RESOLVED"
  priority: number
  planted_event_id: string | null
  resolved_event_id: string | null
  resolution_result: string
  created_at: string
}

export interface GenerationStartRequest {
  novel_id: string
  chapter_no: number
  user_instruction?: string
}

export interface GenerationStartResponse {
  thread_id: string
  message: string
}

export interface FactInput {
  category: string
  item: string
  value: string
}

export interface ReviewRequest {
  thread_id: string
  approved: boolean
  modified_content?: string
  facts?: FactInput[]
}

export interface ValidationViolation {
  rule: string
  severity: "error" | "warning"
  description: string
  suggestion: string
}

export interface ValidationReport {
  passed: boolean
  content_length: number
  error_count: number
  warning_count: number
  violations: ValidationViolation[]
}

export interface LLMValidationViolation {
  rule: string
  severity: "error" | "warning"
  description: string
  suggestion: string
  location?: string
}

export interface LLMValidationReport {
  passed: boolean
  original_word_count: number
  fixed_word_count: number
  error_count: number
  warning_count: number
  summary: string
  violations: LLMValidationViolation[]
}

export interface AuditIssue {
  severity: "critical" | "warning" | "info"
  category: string
  description: string
  suggestion: string
}

export interface AuditReport {
  passed: boolean
  overall_score: number
  critical_count: number
  warning_count: number
  summary: string
  issues: AuditIssue[]
}

export interface GenerationStatus {
  status: string
  review_type?: string
  outline?: string
  chapter_content?: string
  chapter_id?: string
  validation_report?: ValidationReport
  audit_report?: AuditReport
  error?: string
  // 双版本支持
  original_content?: string
  fixed_content?: string
  llm_validation_report?: LLMValidationReport
  selected_version?: string
}

export interface SelectVersionRequest {
  thread_id: string
  version: "original" | "fixed"
  manual_edit?: string
}

export interface CreateNovelRequest {
  title: string
  description: string
  style_guide?: string
}

export interface CreateCharacterRequest {
  novel_id: string
  name: string
  base_identity: string
  current_state?: string
}

export interface UpdateCharacterRequest {
  name?: string
  base_identity?: string
  current_state?: string
}

export interface CreateChapterRequest {
  novel_id: string
  chapter_no: number
  title?: string
  content?: string
  summary?: string
  status?: string
}

export interface UpdateChapterRequest {
  title?: string
  content?: string
  summary?: string
  status?: string
}

export interface CreateSettingRequest {
  novel_id: string
  category: string
  content: string
  priority?: number
}

export interface UpdateSettingRequest {
  category?: string
  content?: string
  priority?: number
}

export interface CreateForeshadowingRequest {
  novel_id: string
  content: string
  priority?: number
  planted_event_id?: string
}

export interface UpdateForeshadowingRequest {
  content?: string
  priority?: number
}

export interface NovelFact {
  id: string
  novel_id: string
  category: string
  item: string
  value: string
  source_chapter: number
  created_at: string
}

export interface CreateFactRequest {
  novel_id: string
  category: string
  item: string
  value: string
  source_chapter?: number
}

export interface UpdateFactRequest {
  category?: string
  item?: string
  value?: string
  source_chapter?: number
}
