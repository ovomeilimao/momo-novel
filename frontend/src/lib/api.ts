import axios from "axios"
import type {
  Novel,
  Character,
  NovelSetting,
  Chapter,
  Foreshadowing,
  NovelFact,
  GenerationStartRequest,
  GenerationStartResponse,
  ReviewRequest,
  GenerationStatus,
  SelectVersionRequest,
  CreateNovelRequest,
  CreateCharacterRequest,
  UpdateCharacterRequest,
  CreateChapterRequest,
  UpdateChapterRequest,
  CreateSettingRequest,
  UpdateSettingRequest,
  CreateForeshadowingRequest,
  UpdateForeshadowingRequest,
  CreateFactRequest,
  UpdateFactRequest,
} from "@/types"

const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
})

export const novelApi = {
  list: () => api.get<Novel[]>("/novels").then((r) => r.data),
  get: (id: string) => api.get<Novel>(`/novels/${id}`).then((r) => r.data),
  create: (data: CreateNovelRequest) =>
    api.post<Novel>("/novels", data).then((r) => r.data),
}

export const characterApi = {
  listByNovel: (novelId: string) =>
    api.get<Character[]>(`/characters/novel/${novelId}`).then((r) => r.data),
  get: (id: string) =>
    api.get<Character>(`/characters/${id}`).then((r) => r.data),
  create: (data: CreateCharacterRequest) =>
    api.post<Character>("/characters/", data).then((r) => r.data),
  update: (id: string, data: UpdateCharacterRequest) =>
    api.put<Character>(`/characters/${id}`, data).then((r) => r.data),
}

export const settingApi = {
  listByNovel: (novelId: string) =>
    api.get<NovelSetting[]>(`/settings/novel/${novelId}`).then((r) => r.data),
  create: (data: CreateSettingRequest) =>
    api.post<NovelSetting>("/settings/", data).then((r) => r.data),
  update: (id: string, data: UpdateSettingRequest) =>
    api.put<NovelSetting>(`/settings/${id}`, data).then((r) => r.data),
}

export const chapterApi = {
  listByNovel: (novelId: string) =>
    api.get<Chapter[]>(`/chapters/novel/${novelId}`).then((r) => r.data),
  get: (id: string) =>
    api.get<Chapter>(`/chapters/${id}`).then((r) => r.data),
  create: (data: CreateChapterRequest) =>
    api.post<Chapter>("/chapters/", data).then((r) => r.data),
  update: (id: string, data: UpdateChapterRequest) =>
    api.put<Chapter>(`/chapters/${id}`, data).then((r) => r.data),
}

export const foreshadowingApi = {
  listUnresolved: (novelId: string) =>
    api
      .get<Foreshadowing[]>(`/foreshadowings/novel/${novelId}/unresolved`)
      .then((r) => r.data),
  create: (data: CreateForeshadowingRequest) =>
    api.post<Foreshadowing>("/foreshadowings/", data).then((r) => r.data),
  update: (id: string, data: UpdateForeshadowingRequest) =>
    api
      .put<Foreshadowing>(`/foreshadowings/${id}`, data)
      .then((r) => r.data),
  resolve: (id: string) =>
    api
      .put<Foreshadowing>(`/foreshadowings/${id}/resolve`)
      .then((r) => r.data),
}

export const factApi = {
  listByNovel: (novelId: string) =>
    api.get<NovelFact[]>(`/facts/novel/${novelId}`).then((r) => r.data),
  create: (data: CreateFactRequest) =>
    api.post<NovelFact>("/facts/", data).then((r) => r.data),
  update: (id: string, data: UpdateFactRequest) =>
    api.put<NovelFact>(`/facts/${id}`, data).then((r) => r.data),
  delete: (id: string) =>
    api.delete(`/facts/${id}`).then((r) => r.data),
}

export const generationApi = {
  start: (data: GenerationStartRequest) =>
    api
      .post<GenerationStartResponse>("/generate/start", data)
      .then((r) => r.data),
  review: (data: ReviewRequest) =>
    api.post("/generate/review", data).then((r) => r.data),
  status: (threadId: string) =>
    api
      .get<GenerationStatus>(`/generate/status/${threadId}`)
      .then((r) => r.data),
  selectVersion: (data: SelectVersionRequest) =>
    api.post("/generate/select-version", data).then((r) => r.data),
}

// ── SSE 流式生成 ──

export interface StreamTokenEvent {
  text: string
}

export interface StreamDoneEvent {
  outline?: string
  content?: string
  original_content?: string
  fixed_content?: string
  validation_report?: import("@/types").LLMValidationReport
}

export interface StreamErrorEvent {
  message: string
}

/**
 * SSE 流式生成大纲
 * yield 每个 token 文片，最终 yield 完整大纲
 */
export async function* streamOutline(
  threadId: string,
  signal?: AbortSignal,
): AsyncGenerator<{ type: "token"; text: string } | { type: "done"; outline: string } | { type: "error"; message: string }> {
  const response = await fetch(`/api/generate/stream/outline?thread_id=${encodeURIComponent(threadId)}`, { signal })
  if (!response.ok) {
    yield { type: "error", message: `HTTP ${response.status}` }
    return
  }
  yield* parseSSE(response)
}

/**
 * SSE 流式生成正文
 * yield 每个 token 文片，最终 yield 完整正文
 */
export async function* streamContent(
  threadId: string,
  signal?: AbortSignal,
): AsyncGenerator<{ type: "token"; text: string } | { type: "done"; content: string; original_content?: string; fixed_content?: string; validation_report?: import("@/types").LLMValidationReport } | { type: "error"; message: string }> {
  const response = await fetch(`/api/generate/stream/content?thread_id=${encodeURIComponent(threadId)}`, { signal })
  if (!response.ok) {
    yield { type: "error", message: `HTTP ${response.status}` }
    return
  }
  yield* parseSSE(response)
}

async function* parseSSE(
  response: Response,
): AsyncGenerator<{ type: "token"; text: string } | { type: "done"; outline?: string; content?: string; original_content?: string; fixed_content?: string } | { type: "validating"; message?: string } | { type: "error"; message: string }> {
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ""

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split("\n")
      buffer = lines.pop() || ""

      let eventType = ""
      for (const line of lines) {
        if (line.startsWith("event: ")) {
          eventType = line.slice(7).trim()
        } else if (line.startsWith("data: ")) {
          const data = line.slice(6)
          try {
            const parsed = JSON.parse(data)
            if (eventType === "token") {
              yield { type: "token", text: parsed.text }
            } else if (eventType === "done") {
              yield { type: "done", ...parsed }
            } else if (eventType === "validating") {
              yield { type: "validating", message: parsed.message }
            } else if (eventType === "error") {
              yield { type: "error", message: parsed.message }
            }
          } catch {
            // skip malformed JSON
          }
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export interface ImportNovelRequest {
  novel_dir: string
  novel_title?: string
  novel_description?: string
  genre?: string
  style_guide?: string
}

export interface ImportNovelResponse {
  task_id: string
  status: string
  message: string
}

export interface ImportStatusResponse {
  task_id: string
  status: string
  progress?: {
    total_chapters: number
    current_chapter: number
    phase: string
    message: string
  }
  result?: {
    novel_id: string
    novel_title: string
    chapters_imported: number
    events_created: number
    characters_created: number
    characters_updated: number
    foreshadowings_created: number
    foreshadowings_updated: number
    errors: string[]
  }
  error?: string
}

export const importApi = {
  startNovelImport: (data: ImportNovelRequest) =>
    api
      .post<ImportNovelResponse>("/import/novel", data)
      .then((r) => r.data),
  getStatus: (taskId: string) =>
    api
      .get<ImportStatusResponse>(`/import/status/${taskId}`)
      .then((r) => r.data),
}

// ── NovelArchitect 蓝图设计 ──

export interface ArchitectChatResponse {
  reply: string
  suggest_blueprint: boolean
  blueprint_updated: boolean
}

export interface ArchitectBlueprintResponse {
  blueprint: Record<string, unknown> | null
  version?: number
  updated_at?: string
  message?: string
}

export interface ArchitectProgressResponse {
  novel_id: string
  title: string
  total_chapters: number
  last_chapter_no: number
  last_chapter_title: string
  has_blueprint: boolean
  blueprint_version: number
}

export interface ArchitectHistoryItem {
  id: string
  role: "user" | "assistant"
  content: string
  created_at: string | null
}

export const architectApi = {
  chat: (novelId: string, message: string) =>
    api
      .post<ArchitectChatResponse>("/architect/chat", { novel_id: novelId, message })
      .then((r) => r.data),
  getHistory: (novelId: string) =>
    api
      .get<ArchitectHistoryItem[]>(`/architect/history/${novelId}`)
      .then((r) => r.data),
  clearHistory: (novelId: string) =>
    api
      .post<{ message: string; deleted: number }>(`/architect/history/${novelId}/clear`)
      .then((r) => r.data),
  generateBlueprint: (novelId: string) =>
    api
      .post<{ blueprint: Record<string, unknown>; message: string }>(
        "/architect/blueprint/generate",
        { novel_id: novelId },
      )
      .then((r) => r.data),
  getBlueprint: (novelId: string) =>
    api
      .get<ArchitectBlueprintResponse>(`/architect/blueprint/${novelId}`)
      .then((r) => r.data),
  updateBlueprint: (novelId: string, data: { blueprint?: Record<string, unknown>; instruction?: string }) =>
    api
      .put<{ blueprint: Record<string, unknown>; message: string }>(
        `/architect/blueprint/${novelId}`,
        data,
      )
      .then((r) => r.data),
  patchBlueprint: (novelId: string, field: string, value: unknown) =>
    api
      .patch<{ blueprint: Record<string, unknown>; message: string }>(
        `/architect/blueprint/${novelId}`,
        { field, value },
      )
      .then((r) => r.data),
  getProgress: (novelId: string) =>
    api
      .get<ArchitectProgressResponse>(`/architect/progress/${novelId}`)
      .then((r) => r.data),
}
