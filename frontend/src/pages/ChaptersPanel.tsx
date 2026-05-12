import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { FileText, Clock, BookOpen, Plus, Pencil, Save, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog"
import { chapterApi } from "@/lib/api"
import type { Chapter } from "@/types"

export default function ChaptersPanel() {
  const { novelId } = useParams()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Chapter | null>(null)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [editForm, setEditForm] = useState({ title: "", content: "", summary: "" })
  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createForm, setCreateForm] = useState({ chapter_no: 1, title: "", content: "", summary: "" })

  useEffect(() => {
    if (!novelId) return
    chapterApi.listByNovel(novelId).then((chs) => {
      setChapters(chs)
      if (chs.length > 0) {
        setCreateForm((f) => ({ ...f, chapter_no: Math.max(...chs.map((c) => c.chapter_no)) + 1 }))
      }
    }).catch(() => {}).finally(() => setLoading(false))
  }, [novelId])

  const openCreate = () => {
    const nextNo = chapters.length > 0 ? Math.max(...chapters.map((c) => c.chapter_no)) + 1 : 1
    setCreateForm({ chapter_no: nextNo, title: "", content: "", summary: "" })
    setCreateOpen(true)
  }

  const handleCreate = async () => {
    if (!novelId) return
    setCreating(true)
    try {
      const chapter = await chapterApi.create({
        novel_id: novelId,
        chapter_no: createForm.chapter_no,
        title: createForm.title,
        content: createForm.content,
        summary: createForm.summary,
        status: "DRAFT",
      })
      setChapters((prev) => [...prev, chapter].sort((a, b) => a.chapter_no - b.chapter_no))
      setSelected(chapter)
      setCreateOpen(false)
    } catch {
      // handled by UI
    } finally {
      setCreating(false)
    }
  }

  const startEdit = () => {
    if (!selected) return
    setEditForm({
      title: selected.title || "",
      content: selected.content || "",
      summary: selected.summary || "",
    })
    setEditing(true)
  }

  const cancelEdit = () => {
    setEditing(false)
  }

  const handleSave = async () => {
    if (!selected) return
    setSaving(true)
    try {
      const updated = await chapterApi.update(selected.id, {
        title: editForm.title,
        content: editForm.content,
        summary: editForm.summary,
      })
      setChapters((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
      setSelected(updated)
      setEditing(false)
    } catch {
      // handled by UI
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="flex gap-4">
            <Skeleton className="h-12 w-12 rounded-lg flex-shrink-0" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-3 w-full" />
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (chapters.length === 0 && !createOpen) {
    return (
      <>
        <div className="flex flex-col items-center justify-center py-24">
          <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-secondary">
            <BookOpen className="h-7 w-7 text-muted-foreground" />
          </div>
          <h2 className="mt-4 text-base font-medium">还没有章节</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            开始创作你的第一个章节，或使用 AI 生成
          </p>
          <Button onClick={openCreate} className="mt-6 gap-1.5">
            <Plus className="h-4 w-4" /> 手动创建章节
          </Button>
        </div>
        <CreateChapterDialog
          open={createOpen}
          onOpenChange={setCreateOpen}
          form={createForm}
          setForm={setCreateForm}
          onSubmit={handleCreate}
          creating={creating}
        />
      </>
    )
  }

  return (
    <div className="flex h-full">
      <div className="w-80 flex-shrink-0 border-r">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <div>
            <h2 className="text-sm font-semibold">章节列表</h2>
            <p className="text-xs text-muted-foreground mt-0.5">共 {chapters.length} 章</p>
          </div>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={openCreate}>
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </div>
        <ScrollArea className="h-[calc(100vh-10rem)]">
          <div className="p-2 space-y-0.5">
            {chapters
              .sort((a, b) => a.chapter_no - b.chapter_no)
              .map((ch) => (
                <button
                  key={ch.id}
                  onClick={() => { setSelected(ch); setEditing(false) }}
                  className={`w-full text-left rounded-md px-3 py-2.5 transition-colors ${
                    selected?.id === ch.id
                      ? "bg-accent text-accent-foreground"
                      : "hover:bg-accent/50 text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <FileText className="h-3.5 w-3.5 flex-shrink-0" />
                    <span className="text-sm font-medium truncate">
                      第 {ch.chapter_no} 章{ch.title ? `  ${ch.title}` : ""}
                    </span>
                  </div>
                  {ch.summary && (
                    <p className="mt-1 text-xs line-clamp-2 pl-5.5 opacity-70">
                      {ch.summary}
                    </p>
                  )}
                </button>
              ))}
          </div>
        </ScrollArea>
      </div>

      <div className="flex-1 overflow-auto">
        {selected ? (
          editing ? (
            <div className="p-6 lg:p-8 max-w-4xl">
              <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                  <Badge variant="outline" className="font-mono text-xs">
                    第 {selected.chapter_no} 章
                  </Badge>
                  <span className="text-sm text-muted-foreground">编辑模式</span>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="ghost" size="sm" onClick={cancelEdit} disabled={saving}>
                    <X className="mr-1.5 h-3 w-3" /> 取消
                  </Button>
                  <Button size="sm" onClick={handleSave} disabled={saving}>
                    <Save className="mr-1.5 h-3 w-3" /> {saving ? "保存中..." : "保存"}
                  </Button>
                </div>
              </div>
              <div className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="edit-title">章节标题</Label>
                  <Input
                    id="edit-title"
                    placeholder="输入章节标题"
                    value={editForm.title}
                    onChange={(e) => setEditForm((f) => ({ ...f, title: e.target.value }))}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-summary">章节摘要</Label>
                  <Textarea
                    id="edit-summary"
                    placeholder="简要概括本章内容"
                    rows={3}
                    value={editForm.summary}
                    onChange={(e) => setEditForm((f) => ({ ...f, summary: e.target.value }))}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-content">正文内容</Label>
                  <Textarea
                    id="edit-content"
                    placeholder="在此编写章节正文..."
                    className="min-h-[400px] font-[inherit] leading-relaxed"
                    value={editForm.content}
                    onChange={(e) => setEditForm((f) => ({ ...f, content: e.target.value }))}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="p-6 lg:p-8">
              <div className="mb-6">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-3">
                    <Badge variant="outline" className="font-mono text-xs">
                      第 {selected.chapter_no} 章
                    </Badge>
                    <Badge variant={selected.status === "APPROVED" ? "success" : "secondary"}>
                      {selected.status === "APPROVED" ? "已完成" : selected.status}
                    </Badge>
                  </div>
                  <Button variant="outline" size="sm" onClick={startEdit}>
                    <Pencil className="mr-1.5 h-3 w-3" /> 编辑
                  </Button>
                </div>
                <h1 className="text-xl font-semibold">
                  {selected.title || `第 ${selected.chapter_no} 章`}
                </h1>
                {selected.summary && (
                  <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
                    {selected.summary}
                  </p>
                )}
                <div className="mt-3 flex items-center gap-1 text-xs text-muted-foreground">
                  <Clock className="h-3 w-3" />
                  {new Date(selected.updated_at).toLocaleString("zh-CN")}
                </div>
              </div>
              {selected.content ? (
                <div className="prose-novel">
                  {selected.content.split("\n").map((para, i) =>
                    para.trim() ? <p key={i}>{para}</p> : null
                  )}
                </div>
              ) : (
                <div className="flex flex-col items-center py-16 text-muted-foreground">
                  <p className="text-sm">本章暂无正文内容</p>
                  <Button variant="outline" size="sm" className="mt-3" onClick={startEdit}>
                    <Pencil className="mr-1.5 h-3 w-3" /> 开始编写
                  </Button>
                </div>
              )}
            </div>
          )
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            选择一个章节查看内容，或点击 + 创建新章节
          </div>
        )}
      </div>

      <CreateChapterDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        form={createForm}
        setForm={setCreateForm}
        onSubmit={handleCreate}
        creating={creating}
      />
    </div>
  )
}

function CreateChapterDialog({
  open,
  onOpenChange,
  form,
  setForm,
  onSubmit,
  creating,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  form: { chapter_no: number; title: string; content: string; summary: string }
  setForm: React.Dispatch<React.SetStateAction<{ chapter_no: number; title: string; content: string; summary: string }>>
  onSubmit: () => void
  creating: boolean
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>创建新章节</DialogTitle>
          <DialogDescription>
            手动创建一个新章节，可以之后再填写正文内容
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="create-no">章节号</Label>
              <Input
                id="create-no"
                type="number"
                min={1}
                value={form.chapter_no}
                onChange={(e) => setForm((f) => ({ ...f, chapter_no: parseInt(e.target.value) || 1 }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="create-title">章节标题（可选）</Label>
              <Input
                id="create-title"
                placeholder="输入章节标题"
                value={form.title}
                onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              />
            </div>
          </div>
          <div className="space-y-2">
            <Label htmlFor="create-summary">章节摘要（可选）</Label>
            <Textarea
              id="create-summary"
              placeholder="简要概括本章内容"
              rows={2}
              value={form.summary}
              onChange={(e) => setForm((f) => ({ ...f, summary: e.target.value }))}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="create-content">正文内容（可选）</Label>
            <Textarea
              id="create-content"
              placeholder="可以先创建章节，稍后再编写正文..."
              className="min-h-[200px]"
              value={form.content}
              onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>取消</Button>
          <Button onClick={onSubmit} disabled={creating}>
            {creating ? "创建中..." : "创建章节"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
