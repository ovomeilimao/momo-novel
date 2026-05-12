import { useState, useEffect, useRef, useCallback } from "react"
import { useNavigate } from "react-router-dom"
import {
  Upload, Loader2, Check, X, BookOpen,
  ArrowLeft, FolderOpen, AlertCircle,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"
import { importApi } from "@/lib/api"
import type { ImportStatusResponse } from "@/lib/api"

type Phase = "config" | "importing" | "completed" | "error"

const PHASE_LABELS: Record<string, string> = {
  parsing: "解析小说文件",
  analyzing: "分析章节内容",
  completed: "导入完成",
}

export default function ImportNovelPage() {
  const navigate = useNavigate()

  const [phase, setPhase] = useState<Phase>("config")
  const [taskId, setTaskId] = useState<string | null>(null)
  const [novelDir, setNovelDir] = useState("")
  const [novelTitle, setNovelTitle] = useState("")
  const [novelDescription, setNovelDescription] = useState("")
  const [genre, setGenre] = useState("修仙")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState("")
  const [importResult, setImportResult] = useState<ImportStatusResponse["result"]>(null)
  const [progress, setProgress] = useState<ImportStatusResponse["progress"]>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  useEffect(() => {
    return stopPolling
  }, [stopPolling])

  const pollStatus = useCallback((tid: string) => {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const status = await importApi.getStatus(tid)

        if (status.progress) {
          setProgress(status.progress)
        }

        if (status.status === "completed") {
          stopPolling()
          setImportResult(status.result)
          setPhase("completed")
        } else if (status.status === "failed") {
          stopPolling()
          setError(status.error || "导入失败")
          setPhase("error")
        }
      } catch {
        // ignore transient poll errors
      }
    }, 2000)
  }, [stopPolling])

  const handleStart = async () => {
    if (!novelDir.trim()) {
      setError("请输入小说目录路径")
      return
    }

    setSubmitting(true)
    setError("")

    try {
      const res = await importApi.startNovelImport({
        novel_dir: novelDir.trim(),
        novel_title: novelTitle.trim() || undefined,
        novel_description: novelDescription.trim() || undefined,
        genre: genre.trim() || undefined,
      })

      setTaskId(res.task_id)
      setPhase("importing")
      pollStatus(res.task_id)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "启动导入失败"
      setError(msg)
      setPhase("error")
    } finally {
      setSubmitting(false)
    }
  }

  const getProgressValue = () => {
    if (!progress || progress.total_chapters === 0) return 0
    return Math.min((progress.current_chapter / progress.total_chapters) * 100, 100)
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-shrink-0 border-b px-6 py-4">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/")}
            className="gap-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            返回
          </Button>
          <h1 className="text-base font-semibold">导入小说</h1>
        </div>
      </div>

      <ScrollArea className="flex-1">
        <div className="mx-auto max-w-2xl p-6 lg:p-8">
          {phase === "config" && (
            <div className="animate-fade-in">
              <div className="mb-8 text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
                  <Upload className="h-7 w-7 text-primary" />
                </div>
                <h2 className="text-xl font-semibold">导入已有小说</h2>
                <p className="mt-1.5 text-sm text-muted-foreground">
                  从本地目录导入已编写的小说，系统将自动分析章节内容、提取角色和事件
                </p>
              </div>

              <div className="space-y-5 rounded-xl border bg-card p-6">
                <div className="space-y-2">
                  <Label htmlFor="novel-dir">
                    小说目录路径 <span className="text-destructive">*</span>
                  </Label>
                  <div className="flex gap-2">
                    <Input
                      id="novel-dir"
                      placeholder="例如: D:\novel\寒途问道"
                      value={novelDir}
                      onChange={(e) => setNovelDir(e.target.value)}
                    />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    支持 .txt 和 .md 格式，文件名应包含章节号（如 001.txt 或 第1章.txt）
                  </p>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="novel-title">小说标题</Label>
                  <Input
                    id="novel-title"
                    placeholder="留空则使用目录名"
                    value={novelTitle}
                    onChange={(e) => setNovelTitle(e.target.value)}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="novel-description">小说简介</Label>
                  <Textarea
                    id="novel-description"
                    placeholder="可选，简要描述小说内容..."
                    rows={3}
                    value={novelDescription}
                    onChange={(e) => setNovelDescription(e.target.value)}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="genre">小说类型</Label>
                  <Input
                    id="genre"
                    placeholder="例如: 修仙、玄幻、都市"
                    value={genre}
                    onChange={(e) => setGenre(e.target.value)}
                  />
                </div>

                {error && (
                  <div className="rounded-lg bg-destructive/10 px-4 py-3 text-sm text-destructive">
                    {error}
                  </div>
                )}

                <Button
                  onClick={handleStart}
                  disabled={submitting}
                  className="w-full gap-2"
                  size="lg"
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <FolderOpen className="h-4 w-4" />
                  )}
                  {submitting ? "启动中..." : "开始导入"}
                </Button>
              </div>
            </div>
          )}

          {phase === "importing" && (
            <div className="animate-fade-in">
              <div className="mb-8 text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
                  <Loader2 className="h-7 w-7 text-primary animate-spin" />
                </div>
                <h2 className="text-xl font-semibold">正在导入小说</h2>
                <p className="mt-1.5 text-sm text-muted-foreground">
                  {progress?.message || "正在处理..."}
                </p>
              </div>

              <div className="space-y-4 rounded-xl border bg-card p-6">
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">进度</span>
                    <span className="font-medium">
                      {progress ? `${progress.current_chapter} / ${progress.total_chapters} 章` : "..."}
                    </span>
                  </div>
                  <Progress value={getProgressValue()} className="h-2" />
                </div>

                {progress && (
                  <div className="flex items-center gap-2 text-sm">
                    <Badge variant="outline">
                      {PHASE_LABELS[progress.phase] || progress.phase}
                    </Badge>
                    <span className="text-muted-foreground">
                      第 {progress.current_chapter} 章
                    </span>
                  </div>
                )}

                <p className="text-xs text-muted-foreground">
                  导入过程可能需要几分钟，取决于章节数量。请耐心等待...
                </p>
              </div>
            </div>
          )}

          {phase === "completed" && importResult && (
            <div className="animate-fade-in text-center py-12">
              <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-success/10">
                <Check className="h-8 w-8 text-success" />
              </div>
              <h2 className="text-xl font-semibold">导入完成</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                小说 "{importResult.novel_title}" 已成功导入
              </p>

              <div className="mt-8 grid grid-cols-2 gap-4 max-w-sm mx-auto">
                <div className="rounded-lg border bg-card p-4">
                  <div className="text-2xl font-bold text-primary">
                    {importResult.chapters_imported}
                  </div>
                  <div className="text-xs text-muted-foreground">章节</div>
                </div>
                <div className="rounded-lg border bg-card p-4">
                  <div className="text-2xl font-bold text-primary">
                    {importResult.characters_created + (importResult.characters_updated || 0)}
                  </div>
                  <div className="text-xs text-muted-foreground">角色</div>
                </div>
                <div className="rounded-lg border bg-card p-4">
                  <div className="text-2xl font-bold text-primary">
                    {importResult.events_created}
                  </div>
                  <div className="text-xs text-muted-foreground">事件</div>
                </div>
                <div className="rounded-lg border bg-card p-4">
                  <div className="text-2xl font-bold text-primary">
                    {importResult.foreshadowings_created + (importResult.foreshadowings_updated || 0)}
                  </div>
                  <div className="text-xs text-muted-foreground">伏笔</div>
                </div>
              </div>

              {importResult.errors && importResult.errors.length > 0 && (
                <div className="mt-6 rounded-lg bg-warning/10 px-4 py-3 text-left max-w-md mx-auto">
                  <div className="flex items-center gap-2 text-sm font-medium text-warning mb-2">
                    <AlertCircle className="h-4 w-4" />
                    部分章节导入失败
                  </div>
                  <ul className="text-xs text-muted-foreground space-y-1">
                    {importResult.errors.map((err, i) => (
                      <li key={i}>{err}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="mt-8 flex items-center justify-center gap-3">
                <Button
                  variant="outline"
                  onClick={() => navigate("/")}
                >
                  返回首页
                </Button>
                <Button
                  onClick={() => navigate(`/novels/${importResult.novel_id}/chapters`)}
                  className="gap-1.5"
                >
                  <BookOpen className="h-4 w-4" />
                  查看小说
                </Button>
              </div>
            </div>
          )}

          {phase === "error" && (
            <div className="animate-fade-in text-center py-16">
              <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-destructive/10">
                <X className="h-7 w-7 text-destructive" />
              </div>
              <h2 className="text-lg font-semibold">导入出错</h2>
              <p className="mt-2 text-sm text-muted-foreground max-w-md mx-auto">
                {error || "发生未知错误"}
              </p>
              <Button
                variant="outline"
                className="mt-6"
                onClick={() => {
                  setPhase("config")
                  setError("")
                  setTaskId(null)
                  setProgress(null)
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
