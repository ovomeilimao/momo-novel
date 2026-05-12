import { useState, useEffect, useRef, useCallback } from "react"
import { useParams, useNavigate } from "react-router-dom"
import {
  Sparkles, Check, X, Pencil, Loader2,
  FileText, BookOpen, ArrowLeft,
  Database, Plus, Trash2, ChevronDown, ChevronRight,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import { generationApi, chapterApi, streamOutline, streamContent } from "@/lib/api"
import type { GenerationStatus, FactInput, ValidationReport, AuditReport, LLMValidationReport } from "@/types"

const FACT_CATEGORIES = ["物价", "距离", "年龄", "数量", "时间", "其他"]

type Phase = "config" | "generating-outline" | "review-outline" | "generating-content" | "review-content" | "updating" | "completed" | "error"

const STEPS = [
  { key: "outline", label: "大纲生成" },
  { key: "review-outline", label: "大纲审核" },
  { key: "content", label: "正文写作" },
  { key: "review-content", label: "正文审核" },
  { key: "done", label: "完成" },
]

function getStepIndex(phase: Phase): number {
  switch (phase) {
    case "config": return -1
    case "generating-outline": return 0
    case "review-outline": return 1
    case "generating-content": return 2
    case "review-content": return 3
    case "updating":
    case "completed": return 4
    case "error": return -1
  }
}

function getProgressValue(phase: Phase): number {
  const idx = getStepIndex(phase)
  if (idx < 0) return 0
  return Math.min(((idx + 1) / STEPS.length) * 100, 100)
}

export default function GenerationPage() {
  const { novelId } = useParams()
  const navigate = useNavigate()

  const [phase, setPhase] = useState<Phase>("config")
  const [threadId, setThreadId] = useState<string | null>(null)
  const [chapterNo, setChapterNo] = useState(1)
  const [instruction, setInstruction] = useState("")
  const [outline, setOutline] = useState("")
  const [content, setContent] = useState("")
  const [editedContent, setEditedContent] = useState("")
  const [isEditing, setIsEditing] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState("")
  const [streamingText, setStreamingText] = useState("")
  const [facts, setFacts] = useState<FactInput[]>([])
  const [factsOpen, setFactsOpen] = useState(false)
  const [factForm, setFactForm] = useState<FactInput>({ category: "", item: "", value: "" })
  const [validationReport, setValidationReport] = useState<ValidationReport | null>(null)
  const [auditReport, setAuditReport] = useState<AuditReport | null>(null)
  const [validationOpen, setValidationOpen] = useState(false)
  const [auditOpen, setAuditOpen] = useState(false)
  // 双版本支持
  const [originalContent, setOriginalContent] = useState("")
  const [fixedContent, setFixedContent] = useState("")
  const [llmReport, setLlmReport] = useState<LLMValidationReport | null>(null)
  const [selectedTab, setSelectedTab] = useState<"original" | "fixed">("fixed")
  const [isSelecting, setIsSelecting] = useState(false)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    if (!novelId) return
    chapterApi.listByNovel(novelId).then((chapters) => {
      if (chapters.length > 0) {
        const maxNo = Math.max(...chapters.map((c) => c.chapter_no))
        setChapterNo(maxNo + 1)
      }
    }).catch(() => {})
  }, [novelId])

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const cancelStream = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort()
      abortRef.current = null
    }
  }, [])

  useEffect(() => {
    return () => {
      stopPolling()
      cancelStream()
    }
  }, [stopPolling, cancelStream])

  // ── 轮询：用于 updating / completed 阶段 ──
  const pollStatus = useCallback((tid: string) => {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const status: GenerationStatus = await generationApi.status(tid)

        if (status.error) {
          stopPolling()
          setError(status.error)
          setPhase("error")
          return
        }

        if (status.validation_report) {
          setValidationReport(status.validation_report)
        }
        if (status.audit_report) {
          setAuditReport(status.audit_report)
        }

        if (status.status === "completed") {
          stopPolling()
          if (status.chapter_content) setContent(status.chapter_content)
          if (status.outline) setOutline(status.outline)
          setPhase("completed")
        }
        // "updating" 和 "waiting_for_review" 继续轮询
      } catch {
        // ignore transient poll errors
      }
    }, 2000)
  }, [stopPolling])

  // ── 流式生成大纲 ──
  const startStreamOutline = useCallback((tid: string) => {
    cancelStream()
    const controller = new AbortController()
    abortRef.current = controller
    setStreamingText("")
    setPhase("generating-outline")

    ;(async () => {
      try {
        let fullText = ""
        for await (const event of streamOutline(tid, controller.signal)) {
          if (event.type === "token") {
            fullText += event.text
            setStreamingText(fullText)
          } else if (event.type === "done") {
            setOutline(event.outline || fullText)
            setEditedContent(event.outline || fullText)
            setPhase("review-outline")
            return
          } else if (event.type === "error") {
            setError(event.message)
            setPhase("error")
            return
          }
        }
        // stream ended without done event
        if (fullText) {
          setOutline(fullText)
          setEditedContent(fullText)
          setPhase("review-outline")
        }
      } catch (err: unknown) {
        if (controller.signal.aborted) return
        const msg = err instanceof Error ? err.message : "流式大纲生成失败"
        setError(msg)
        setPhase("error")
      }
    })()
  }, [cancelStream])

  // ── 流式生成正文 ──
  const startStreamContent = useCallback((tid: string) => {
    cancelStream()
    const controller = new AbortController()
    abortRef.current = controller
    setStreamingText("")
    setValidationReport(null)
    setAuditReport(null)
    setValidationOpen(false)
    setAuditOpen(false)
    setPhase("generating-content")

    ;(async () => {
      try {
        let fullText = ""
        for await (const event of streamContent(tid, controller.signal)) {
          if (event.type === "token") {
            fullText += event.text
            setStreamingText(fullText)
          } else if (event.type === "validating") {
            // LLM 校验中，保持加载状态
            setStreamingText(fullText + "\n\n[正在校验和修复...]")
          } else if (event.type === "done") {
            const orig = event.original_content || event.content || fullText
            const fixed = event.fixed_content || event.content || fullText
            setOriginalContent(orig)
            setFixedContent(fixed)
            setContent(fixed) // 默认展示修复版
            setEditedContent(fixed)
            setSelectedTab("fixed")
            if (event.validation_report) {
              setLlmReport(event.validation_report)
            }
            setPhase("review-content")
            return
          } else if (event.type === "error") {
            setError(event.message)
            setPhase("error")
            return
          }
        }
        // stream ended without done event
        if (fullText) {
          setOriginalContent(fullText)
          setFixedContent(fullText)
          setContent(fullText)
          setEditedContent(fullText)
          setPhase("review-content")
        }
      } catch (err: unknown) {
        if (controller.signal.aborted) return
        const msg = err instanceof Error ? err.message : "流式正文生成失败"
        setError(msg)
        setPhase("error")
      }
    })()
  }, [cancelStream])

  const handleStart = async () => {
    if (!novelId) return
    setSubmitting(true)
    setError("")
    try {
      const res = await generationApi.start({
        novel_id: novelId,
        chapter_no: chapterNo,
        user_instruction: instruction || undefined,
      })
      setThreadId(res.thread_id)
      startStreamOutline(res.thread_id)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "启动生成失败"
      setError(msg)
      setPhase("error")
    } finally {
      setSubmitting(false)
    }
  }

  const handleReview = async (approved: boolean) => {
    if (!threadId) return
    setSubmitting(true)
    setError("")
    try {
      const modifiedContent = isEditing ? editedContent : undefined
      const reviewFacts = (phase === "review-content" && approved && facts.length > 0) ? facts : undefined
      const res = await generationApi.review({ thread_id: threadId, approved, modified_content: modifiedContent, facts: reviewFacts })
      setIsEditing(false)

      if (phase === "review-outline") {
        if (approved) {
          startStreamContent(threadId)
        } else {
          startStreamOutline(threadId)
        }
      } else if (phase === "review-content") {
        if (approved) {
          if (res.status === "completed") {
            if (res.state?.chapter_content) setContent(res.state.chapter_content)
            if (res.state?.outline) setOutline(res.state.outline)
            setPhase("completed")
          } else {
            // post_update 在后台执行，立即开始轮询
            setPhase("updating")
            pollStatus(threadId)
          }
        } else {
          startStreamContent(threadId)
        }
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "提交审核失败"
      setError(msg)
    } finally {
      setSubmitting(false)
    }
  }

  const currentStepIdx = getStepIndex(phase)

  // ── 版本选择 ──
  const handleSelectVersion = async (version: "original" | "fixed") => {
    if (!threadId) return
    setIsSelecting(true)
    setError("")
    try {
      const manualEdit = isEditing ? editedContent : undefined
      await generationApi.selectVersion({
        thread_id: threadId,
        version,
        manual_edit: manualEdit,
      })
      setIsEditing(false)
      setPhase("updating")
      pollStatus(threadId)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "版本选择失败"
      setError(msg)
    } finally {
      setIsSelecting(false)
    }
  }

  // 切换 Tab 时同步内容到编辑区
  const switchTab = (tab: "original" | "fixed") => {
    setSelectedTab(tab)
    const text = tab === "original" ? originalContent : fixedContent
    setContent(text)
    setEditedContent(text)
    setIsEditing(false)
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-shrink-0 border-b px-6 py-4">
        <div className="flex items-center gap-3 mb-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate(`/novels/${novelId}/chapters`)}
            className="gap-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            返回
          </Button>
          <h1 className="text-base font-semibold">章节生成工作流</h1>
          {phase !== "config" && (
            <Badge variant="outline" className="font-mono text-xs">
              第 {chapterNo} 章
            </Badge>
          )}
        </div>

        {phase !== "config" && (
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              {STEPS.map((step, i) => (
                <div key={step.key} className="flex items-center gap-2">
                  <div
                    className={cn(
                      "flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-semibold transition-colors",
                      i <= currentStepIdx
                        ? "bg-primary text-primary-foreground"
                        : "bg-secondary text-muted-foreground"
                    )}
                  >
                    {i < currentStepIdx ? (
                      <Check className="h-3 w-3" />
                    ) : (
                      i + 1
                    )}
                  </div>
                  <span
                    className={cn(
                      "text-xs hidden sm:inline",
                      i <= currentStepIdx ? "text-foreground font-medium" : "text-muted-foreground"
                    )}
                  >
                    {step.label}
                  </span>
                  {i < STEPS.length - 1 && (
                    <div className={cn(
                      "h-px w-6",
                      i < currentStepIdx ? "bg-primary" : "bg-border"
                    )} />
                  )}
                </div>
              ))}
            </div>
            <Progress value={getProgressValue(phase)} className="h-1" />
          </div>
        )}
      </div>

      <ScrollArea className="flex-1">
        <div className="mx-auto max-w-3xl p-6 lg:p-8">
          {phase === "config" && (
            <div className="animate-fade-in">
              <div className="mb-8 text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
                  <Sparkles className="h-7 w-7 text-primary" />
                </div>
                <h2 className="text-xl font-semibold">开始生成新章节</h2>
                <p className="mt-1.5 text-sm text-muted-foreground">
                  AI 将根据已有的上下文信息为你生成大纲和正文
                </p>
              </div>

              <div className="space-y-5 rounded-xl border bg-card p-6">
                <div className="space-y-2">
                  <Label htmlFor="chapter-no">章节号</Label>
                  <Input
                    id="chapter-no"
                    type="number"
                    min={1}
                    value={chapterNo}
                    onChange={(e) => setChapterNo(parseInt(e.target.value) || 1)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="instruction">创作指示（可选）</Label>
                  <Textarea
                    id="instruction"
                    placeholder="例如：本章需要揭示主角的身世之谜，并引入新的反派角色..."
                    rows={4}
                    value={instruction}
                    onChange={(e) => setInstruction(e.target.value)}
                  />
                  <p className="text-xs text-muted-foreground">
                    提供额外指示可以引导 AI 的创作方向
                  </p>
                </div>
                <Button
                  onClick={handleStart}
                  disabled={submitting}
                  className="w-full gap-2"
                  size="lg"
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4" />
                  )}
                  {submitting ? "启动中..." : "开始生成"}
                </Button>
              </div>
            </div>
          )}

          {(phase === "generating-outline" || phase === "generating-content") && (
            <div className="animate-fade-in">
              <div className="mb-4 flex items-center gap-3">
                <Loader2 className="h-5 w-5 text-primary animate-spin" />
                <h2 className="text-lg font-semibold">
                  {phase === "generating-outline" && "AI 正在构思大纲..."}
                  {phase === "generating-content" && "AI 正在撰写正文..."}
                </h2>
              </div>
              <div className="rounded-xl border bg-card p-6">
                <div className={phase === "generating-content" ? "prose-novel" : ""}>
                  {streamingText ? (
                    streamingText.split("\n").map((line, i) => {
                      if (!line.trim()) return <br key={i} />
                      if (line.startsWith("## ")) {
                        return (
                          <h3 key={i} className="mb-2 mt-4 text-sm font-semibold text-foreground first:mt-0">
                            {line.replace("## ", "")}
                          </h3>
                        )
                      }
                      if (line.startsWith("- ")) {
                        return (
                          <p key={i} className="text-sm leading-relaxed text-muted-foreground pl-3 py-0.5">
                            {line}
                          </p>
                        )
                      }
                      return (
                        <p key={i} className="text-sm leading-relaxed">{line}</p>
                      )
                    })
                  ) : (
                    <div className="flex items-center gap-1.5 py-8 justify-center">
                      <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle" />
                      <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle [animation-delay:300ms]" />
                      <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle [animation-delay:600ms]" />
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {phase === "updating" && (
            <div className="flex flex-col items-center py-20 animate-fade-in">
              <div className="relative">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10">
                  <Loader2 className="h-8 w-8 text-primary animate-spin" />
                </div>
              </div>
              <h2 className="mt-6 text-lg font-semibold">正在更新状态...</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                持久化章节、提取事件、更新角色状态、管理伏笔
              </p>
              <div className="mt-6 flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle" />
                <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle [animation-delay:300ms]" />
                <span className="h-1.5 w-1.5 rounded-full bg-primary animate-pulse-subtle [animation-delay:600ms]" />
              </div>
            </div>
          )}

          {(phase === "review-outline" || phase === "review-content") && (
            <div className="animate-fade-in">
              <div className="mb-6 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  {phase === "review-outline" ? (
                    <FileText className="h-5 w-5 text-primary" />
                  ) : (
                    <BookOpen className="h-5 w-5 text-primary" />
                  )}
                  <div>
                    <h2 className="text-lg font-semibold">
                      {phase === "review-outline" ? "审核大纲" : "审核正文"}
                    </h2>
                    <p className="text-sm text-muted-foreground">
                      {phase === "review-outline"
                        ? "请审核 AI 生成的大纲，通过后将进入正文写作"
                        : "请审核 AI 撰写的正文，通过后将完成本章创作"}
                    </p>
                  </div>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (isEditing) {
                      setIsEditing(false)
                      setEditedContent(phase === "review-outline" ? outline : content)
                    } else {
                      setIsEditing(true)
                    }
                  }}
                  className="gap-1.5"
                >
                  <Pencil className="h-3 w-3" />
                  {isEditing ? "取消编辑" : "手动修改"}
                </Button>
              </div>

              {/* ── 数据事实折叠区域（仅正文审核阶段） ── */}
              {phase === "review-content" && (
                <div className="mb-4">
                  <button
                    type="button"
                    className="flex items-center gap-2 w-full text-left text-sm font-medium text-muted-foreground hover:text-foreground transition-colors py-2"
                    onClick={() => setFactsOpen(!factsOpen)}
                  >
                    {factsOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    <Database className="h-4 w-4" />
                    <span>本章数据事实</span>
                    {facts.length > 0 && (
                      <Badge variant="secondary" className="text-[10px] px-1.5 py-0 ml-1">
                        {facts.length}
                      </Badge>
                    )}
                  </button>

                  {factsOpen && (
                    <div className="mt-2 space-y-3 rounded-lg border bg-muted/30 p-4">
                      {/* 已添加的事实列表 */}
                      {facts.length > 0 && (
                        <div className="space-y-2">
                          {facts.map((f, i) => (
                            <div key={i} className="flex items-center gap-2 text-sm bg-background rounded-md px-3 py-2 border">
                              <Badge variant="outline" className="text-[10px] shrink-0">{f.category}</Badge>
                              <span className="font-medium">{f.item}</span>
                              <span className="text-muted-foreground">=</span>
                              <span className="flex-1">{f.value}</span>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-6 w-6 shrink-0"
                                onClick={() => setFacts((prev) => prev.filter((_, idx) => idx !== i))}
                              >
                                <Trash2 className="h-3 w-3 text-destructive" />
                              </Button>
                            </div>
                          ))}
                        </div>
                      )}

                      {/* 添加表单 */}
                      <div className="flex items-end gap-2">
                        <div className="w-28 shrink-0">
                          <Label className="text-[10px] text-muted-foreground mb-1 block">分类</Label>
                          <Select
                            value={factForm.category}
                            onValueChange={(v) => setFactForm((f) => ({ ...f, category: v }))}
                          >
                            <SelectTrigger className="h-8 text-xs">
                              <SelectValue placeholder="选择" />
                            </SelectTrigger>
                            <SelectContent>
                              {FACT_CATEGORIES.map((cat) => (
                                <SelectItem key={cat} value={cat} className="text-xs">{cat}</SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        </div>
                        <div className="flex-1">
                          <Label className="text-[10px] text-muted-foreground mb-1 block">名称</Label>
                          <Input
                            className="h-8 text-xs"
                            placeholder="如：米价"
                            value={factForm.item}
                            onChange={(e) => setFactForm((f) => ({ ...f, item: e.target.value }))}
                          />
                        </div>
                        <div className="flex-1">
                          <Label className="text-[10px] text-muted-foreground mb-1 block">数值</Label>
                          <Input
                            className="h-8 text-xs"
                            placeholder="如：三文钱一斤"
                            value={factForm.value}
                            onChange={(e) => setFactForm((f) => ({ ...f, value: e.target.value }))}
                          />
                        </div>
                        <Button
                          variant="outline"
                          size="sm"
                          className="h-8 gap-1 shrink-0"
                          disabled={!factForm.category || !factForm.item.trim() || !factForm.value.trim()}
                          onClick={() => {
                            setFacts((prev) => [...prev, factForm])
                            setFactForm({ category: "", item: "", value: "" })
                          }}
                        >
                          <Plus className="h-3 w-3" />
                          添加
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* ── LLM 校验报告折叠区域（仅正文审核阶段） ── */}
              {phase === "review-content" && llmReport && (
                <div className="mb-4">
                  <button
                    type="button"
                    className="flex items-center gap-2 w-full text-left text-sm font-medium text-muted-foreground hover:text-foreground transition-colors py-2"
                    onClick={() => setValidationOpen(!validationOpen)}
                  >
                    {validationOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    <Sparkles className="h-4 w-4" />
                    <span>LLM 校验</span>
                    <Badge
                      variant={llmReport.passed ? "secondary" : "destructive"}
                      className="text-[10px] px-1.5 py-0 ml-1"
                    >
                      {llmReport.passed ? "通过" : "有问题"}
                    </Badge>
                    {llmReport.error_count > 0 && (
                      <Badge variant="destructive" className="text-[10px] px-1.5 py-0">
                        {llmReport.error_count} error
                      </Badge>
                    )}
                    {llmReport.warning_count > 0 && (
                      <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                        {llmReport.warning_count} warning
                      </Badge>
                    )}
                    {llmReport.summary && (
                      <span className="text-[11px] text-muted-foreground ml-2 truncate">
                        {llmReport.summary}
                      </span>
                    )}
                  </button>

                  {validationOpen && (
                    <div className="mt-2 space-y-2 rounded-lg border bg-muted/30 p-4">
                      {/* 字数对比 */}
                      <div className="flex items-center gap-4 text-xs text-muted-foreground mb-2">
                        <span>原版 {llmReport.original_word_count} 字</span>
                        <span>→</span>
                        <span>修复版 {llmReport.fixed_word_count} 字</span>
                      </div>
                      {llmReport.violations.length === 0 ? (
                        <p className="text-xs text-muted-foreground">未发现问题</p>
                      ) : (
                        llmReport.violations.map((v, i) => (
                          <div
                            key={i}
                            className={cn(
                              "rounded-md border px-3 py-2 text-xs",
                              v.severity === "error"
                                ? "border-destructive/30 bg-destructive/5"
                                : "border-yellow-500/30 bg-yellow-500/5"
                            )}
                          >
                            <div className="flex items-center gap-2 mb-1">
                              <Badge
                                variant={v.severity === "error" ? "destructive" : "outline"}
                                className="text-[10px] px-1.5 py-0"
                              >
                                {v.severity}
                              </Badge>
                              <span className="font-medium">{v.rule}</span>
                              {v.location && (
                                <span className="text-muted-foreground">({v.location})</span>
                              )}
                            </div>
                            <p className="text-muted-foreground">{v.description}</p>
                            {v.suggestion && (
                              <p className="mt-1 text-muted-foreground/80">建议: {v.suggestion}</p>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* ── 连续性审计报告折叠区域（仅正文审核阶段） ── */}
              {phase === "review-content" && auditReport && (
                <div className="mb-4">
                  <button
                    type="button"
                    className="flex items-center gap-2 w-full text-left text-sm font-medium text-muted-foreground hover:text-foreground transition-colors py-2"
                    onClick={() => setAuditOpen(!auditOpen)}
                  >
                    {auditOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    <BookOpen className="h-4 w-4" />
                    <span>连续性审计</span>
                    <Badge
                      variant={auditReport.passed ? "secondary" : "destructive"}
                      className="text-[10px] px-1.5 py-0 ml-1"
                    >
                      {auditReport.passed ? "通过" : "未通过"}
                    </Badge>
                    <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                      评分 {auditReport.overall_score}
                    </Badge>
                    {auditReport.critical_count > 0 && (
                      <Badge variant="destructive" className="text-[10px] px-1.5 py-0">
                        {auditReport.critical_count} critical
                      </Badge>
                    )}
                  </button>

                  {auditOpen && (
                    <div className="mt-2 space-y-2 rounded-lg border bg-muted/30 p-4">
                      {auditReport.summary && (
                        <p className="text-xs mb-2">{auditReport.summary}</p>
                      )}
                      {auditReport.issues.length === 0 ? (
                        <p className="text-xs text-muted-foreground">未发现问题</p>
                      ) : (
                        auditReport.issues.map((issue, i) => (
                          <div
                            key={i}
                            className={cn(
                              "rounded-md border px-3 py-2 text-xs",
                              issue.severity === "critical"
                                ? "border-destructive/30 bg-destructive/5"
                                : issue.severity === "warning"
                                ? "border-yellow-500/30 bg-yellow-500/5"
                                : "border-blue-500/30 bg-blue-500/5"
                            )}
                          >
                            <div className="flex items-center gap-2 mb-1">
                              <Badge
                                variant={issue.severity === "critical" ? "destructive" : "outline"}
                                className="text-[10px] px-1.5 py-0"
                              >
                                {issue.severity}
                              </Badge>
                              <span className="font-medium">{issue.category}</span>
                            </div>
                            <p className="text-muted-foreground">{issue.description}</p>
                            {issue.suggestion && (
                              <p className="mt-1 text-muted-foreground/80">建议: {issue.suggestion}</p>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* ── 版本切换 Tab（仅正文审核阶段有双版本时） ── */}
              {phase === "review-content" && originalContent && fixedContent && originalContent !== fixedContent && (
                <div className="mb-3 flex items-center gap-1 rounded-lg bg-muted p-1">
                  <button
                    type="button"
                    className={cn(
                      "flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                      selectedTab === "original"
                        ? "bg-background text-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                    onClick={() => switchTab("original")}
                  >
                    原版（{originalContent.length} 字）
                  </button>
                  <button
                    type="button"
                    className={cn(
                      "flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                      selectedTab === "fixed"
                        ? "bg-background text-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                    onClick={() => switchTab("fixed")}
                  >
                    修复版（{fixedContent.length} 字）
                  </button>
                </div>
              )}

              <div className="rounded-xl border bg-card">
                {isEditing ? (
                  <Textarea
                    value={editedContent}
                    onChange={(e) => setEditedContent(e.target.value)}
                    className="min-h-[400px] border-0 bg-transparent p-6 text-sm leading-relaxed focus-visible:ring-0 resize-none"
                  />
                ) : (
                  <div className="p-6">
                    <div className={phase === "review-content" ? "prose-novel" : ""}>
                      {(phase === "review-outline" ? outline : content)
                        .split("\n")
                        .map((line, i) => {
                          if (!line.trim()) return <br key={i} />
                          if (line.startsWith("## ")) {
                            return (
                              <h3 key={i} className="mb-2 mt-4 text-sm font-semibold text-foreground first:mt-0">
                                {line.replace("## ", "")}
                              </h3>
                            )
                          }
                          if (line.startsWith("- ")) {
                            return (
                              <p key={i} className="text-sm leading-relaxed text-muted-foreground pl-3 py-0.5">
                                {line}
                              </p>
                            )
                          }
                          return (
                            <p key={i} className="text-sm leading-relaxed">{line}</p>
                          )
                        })}
                    </div>
                  </div>
                )}
              </div>

              {error && (
                <div className="mt-4 rounded-lg bg-destructive/10 px-4 py-3 text-sm text-destructive">
                  {error}
                </div>
              )}

              {/* ── 底部按钮：大纲审核 vs 正文审核（版本选择） ── */}
              {phase === "review-content" && originalContent && fixedContent && originalContent !== fixedContent ? (
                <div className="mt-6 flex items-center justify-between">
                  <Button
                    variant="outline"
                    onClick={() => startStreamContent(threadId!)}
                    disabled={isSelecting}
                    className="gap-1.5"
                  >
                    <X className="h-3.5 w-3.5" />
                    重新生成
                  </Button>
                  <div className="flex items-center gap-3">
                    <Button
                      variant="outline"
                      onClick={() => handleSelectVersion("original")}
                      disabled={isSelecting}
                      className="gap-1.5"
                    >
                      {isSelecting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <FileText className="h-3.5 w-3.5" />
                      )}
                      使用原版
                    </Button>
                    <Button
                      onClick={() => handleSelectVersion("fixed")}
                      disabled={isSelecting}
                      className="gap-1.5"
                    >
                      {isSelecting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Check className="h-3.5 w-3.5" />
                      )}
                      使用修复版
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="mt-6 flex items-center justify-end gap-3">
                  <Button
                    variant="outline"
                    onClick={() => handleReview(false)}
                    disabled={submitting}
                    className="gap-1.5"
                  >
                    <X className="h-3.5 w-3.5" />
                    驳回重写
                  </Button>
                  <Button
                    onClick={() => handleReview(true)}
                    disabled={submitting}
                    className="gap-1.5"
                  >
                    {submitting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    {isEditing ? "提交修改并通过" : "通过"}
                  </Button>
                </div>
              )}
            </div>
          )}

          {phase === "completed" && (
            <div className="animate-fade-in text-center py-12">
              <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-success/10">
                <Check className="h-8 w-8 text-success" />
              </div>
              <h2 className="text-xl font-semibold">章节创作完成</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                第 {chapterNo} 章已生成并保存，事件和角色状态已自动更新
              </p>
              <div className="mt-8 flex items-center justify-center gap-3">
                <Button
                  variant="outline"
                  onClick={() => navigate(`/novels/${novelId}/chapters`)}
                >
                  查看章节列表
                </Button>
                <Button
                  onClick={() => {
                    setPhase("config")
                    setThreadId(null)
                    setOutline("")
                    setContent("")
                    setEditedContent("")
                    setError("")
                    setStreamingText("")
                    setFacts([])
                    setFactsOpen(false)
                    setValidationReport(null)
                    setAuditReport(null)
                    setValidationOpen(false)
                    setAuditOpen(false)
                    setChapterNo((prev) => prev + 1)
                    setInstruction("")
                  }}
                  className="gap-1.5"
                >
                  <Sparkles className="h-4 w-4" />
                  继续生成下一章
                </Button>
              </div>

              {content && (
                <div className="mt-10 text-left">
                  <h3 className="mb-4 text-sm font-semibold text-muted-foreground">正文预览</h3>
                  <div className="rounded-xl border bg-card p-6">
                    <div className="prose-novel">
                      {content.split("\n").map((para, i) =>
                        para.trim() ? <p key={i}>{para}</p> : null
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {phase === "error" && (
            <div className="animate-fade-in text-center py-16">
              <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-destructive/10">
                <X className="h-7 w-7 text-destructive" />
              </div>
              <h2 className="text-lg font-semibold">生成出错</h2>
              <p className="mt-2 text-sm text-muted-foreground max-w-md mx-auto">
                {error || "发生未知错误"}
              </p>
              <Button
                variant="outline"
                className="mt-6"
                onClick={() => {
                  setPhase("config")
                  setError("")
                  setThreadId(null)
                  setStreamingText("")
                }}
              >
                重试
              </Button>
            </div>
          )}
        </div>
      </ScrollArea>
    </div>
  )
}
