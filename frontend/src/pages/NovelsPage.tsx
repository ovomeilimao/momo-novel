import { useState, useEffect } from "react"
import { Link, useSearchParams, useNavigate } from "react-router-dom"
import { Plus, Upload, BookOpen, Clock } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { novelApi } from "@/lib/api"
import { useNovels } from "@/contexts/NovelsContext"

export default function NovelsPage() {
  const { novels, loading, addNovel } = useNovels()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [open, setOpen] = useState(searchParams.get("create") === "true")
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ title: "", description: "", style_guide: "" })

  useEffect(() => {
    if (searchParams.get("create") === "true") {
      setOpen(true)
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  const handleCreate = async () => {
    if (!form.title.trim()) return
    setCreating(true)
    try {
      const novel = await novelApi.create(form)
      addNovel(novel)
      setOpen(false)
      setForm({ title: "", description: "", style_guide: "" })
    } catch {
      // handled by UI
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl p-6 lg:p-8">
      <div className="mb-8 flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">我的小说</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            管理你的 AI 辅助创作项目
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => navigate("/import")} className="gap-1.5">
            <Upload className="h-4 w-4" />
            导入小说
          </Button>
          <Button onClick={() => setOpen(true)} className="gap-1.5">
            <Plus className="h-4 w-4" />
            新建小说
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Card key={i}>
              <CardHeader>
                <Skeleton className="h-5 w-3/4" />
                <Skeleton className="mt-2 h-4 w-full" />
                <Skeleton className="mt-1 h-4 w-2/3" />
              </CardHeader>
            </Card>
          ))}
        </div>
      ) : novels.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-secondary">
            <BookOpen className="h-8 w-8 text-muted-foreground" />
          </div>
          <h2 className="mt-4 text-lg font-medium">开始你的创作之旅</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">
            创建你的第一部小说，AI 将协助你完成大纲、角色和正文的创作
          </p>
          <Button onClick={() => setOpen(true)} className="mt-6 gap-1.5">
            <Plus className="h-4 w-4" />
            创建第一部小说
          </Button>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {novels.map((novel) => (
            <Link key={novel.id} to={`/novels/${novel.id}/chapters`}>
              <Card className="group cursor-pointer transition-colors hover:border-primary/30 hover:bg-card/80">
                <CardHeader>
                  <CardTitle className="text-base">{novel.title}</CardTitle>
                  <CardDescription className="line-clamp-2">
                    {novel.description || "暂无描述"}
                  </CardDescription>
                  <div className="flex items-center gap-1 pt-2 text-xs text-muted-foreground">
                    <Clock className="h-3 w-3" />
                    {new Date(novel.created_at).toLocaleDateString("zh-CN")}
                  </div>
                </CardHeader>
              </Card>
            </Link>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>创建新小说</DialogTitle>
            <DialogDescription>
              填写小说的基本信息，创建后可以添加角色和世界观设定
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="title">小说标题</Label>
              <Input
                id="title"
                placeholder="输入小说标题"
                value={form.title}
                onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="desc">简介</Label>
              <Textarea
                id="desc"
                placeholder="简要描述小说的题材、背景和核心冲突"
                rows={3}
                value={form.description}
                onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="style">风格指南（可选）</Label>
              <Textarea
                id="style"
                placeholder="描述你期望的写作风格，如：叙事节奏、语言风格、氛围基调等"
                rows={2}
                value={form.style_guide}
                onChange={(e) => setForm((f) => ({ ...f, style_guide: e.target.value }))}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>取消</Button>
            <Button onClick={handleCreate} disabled={!form.title.trim() || creating}>
              {creating ? "创建中..." : "创建"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
