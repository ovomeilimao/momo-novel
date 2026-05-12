import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { Plus, Globe, Pencil } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { ScrollArea } from "@/components/ui/scroll-area"
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select"
import { settingApi } from "@/lib/api"
import type { NovelSetting } from "@/types"

const CATEGORIES = ["地理", "历史", "社会", "魔法体系", "科技", "文化", "宗教", "其他"]

export default function SettingsPanel() {
  const { novelId } = useParams()
  const [settings, setSettings] = useState<NovelSetting[]>([])
  const [loading, setLoading] = useState(true)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<NovelSetting | null>(null)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ category: "", content: "", priority: 5 })

  useEffect(() => {
    if (!novelId) return
    settingApi.listByNovel(novelId).then(setSettings).catch(() => {}).finally(() => setLoading(false))
  }, [novelId])

  const openCreate = () => {
    setEditTarget(null)
    setForm({ category: "", content: "", priority: 5 })
    setDialogOpen(true)
  }

  const openEdit = (s: NovelSetting) => {
    setEditTarget(s)
    setForm({ category: s.category, content: s.content, priority: s.priority })
    setDialogOpen(true)
  }

  const handleSave = async () => {
    if (!form.category.trim() || !form.content.trim()) return
    setSaving(true)
    try {
      if (editTarget) {
        const updated = await settingApi.update(editTarget.id, form)
        setSettings((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
      } else {
        const created = await settingApi.create({ novel_id: novelId!, ...form })
        setSettings((prev) => [...prev, created])
      }
      setDialogOpen(false)
    } catch {
      // handled by UI
    } finally {
      setSaving(false)
    }
  }

  const grouped = settings.reduce<Record<string, NovelSetting[]>>((acc, s) => {
    const cat = s.category || "其他"
    if (!acc[cat]) acc[cat] = []
    acc[cat].push(s)
    return acc
  }, {})

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="space-y-2">
            <Skeleton className="h-4 w-1/4" />
            <Skeleton className="h-20 w-full rounded-lg" />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="h-full overflow-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b">
        <div>
          <h2 className="text-sm font-semibold">世界观设定</h2>
          <p className="text-xs text-muted-foreground mt-0.5">{settings.length} 条设定</p>
        </div>
        <Button size="sm" onClick={openCreate} className="gap-1.5">
          <Plus className="h-3.5 w-3.5" /> 添加设定
        </Button>
      </div>

      <ScrollArea className="h-[calc(100vh-10rem)]">
        <div className="p-6 space-y-6">
          {Object.keys(grouped).length === 0 ? (
            <div className="flex flex-col items-center py-20">
              <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-secondary">
                <Globe className="h-7 w-7 text-muted-foreground" />
              </div>
              <h3 className="mt-4 text-base font-medium">还没有世界观设定</h3>
              <p className="mt-1 text-sm text-muted-foreground">
                添加地理、历史、魔法体系等设定来丰富你的世界
              </p>
              <Button variant="outline" size="sm" className="mt-4" onClick={openCreate}>
                <Plus className="mr-1 h-3 w-3" /> 添加第一条设定
              </Button>
            </div>
          ) : (
            Object.entries(grouped)
              .sort(([a], [b]) => a.localeCompare(b))
              .map(([category, items]) => (
                <section key={category}>
                  <div className="flex items-center gap-2 mb-3">
                    <h3 className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                      {category}
                    </h3>
                    <Badge variant="secondary" className="text-[10px] px-1.5 py-0">
                      {items.length}
                    </Badge>
                  </div>
                  <div className="space-y-2">
                    {items
                      .sort((a, b) => b.priority - a.priority)
                      .map((s) => (
                        <div
                          key={s.id}
                          className="group relative rounded-lg border bg-card/50 p-4 transition-colors hover:bg-card"
                        >
                          <div className="flex items-start justify-between gap-3">
                            <p className="text-sm leading-relaxed flex-1">{s.content}</p>
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                              onClick={() => openEdit(s)}
                            >
                              <Pencil className="h-3 w-3" />
                            </Button>
                          </div>
                          <div className="mt-2 flex items-center gap-2">
                            <Badge variant="outline" className="text-[10px]">
                              优先级 {s.priority}
                            </Badge>
                          </div>
                        </div>
                      ))}
                  </div>
                </section>
              ))
          )}
        </div>
      </ScrollArea>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editTarget ? "编辑设定" : "添加世界观设定"}</DialogTitle>
            <DialogDescription>
              {editTarget ? "修改世界观设定内容" : "添加新的世界观设定，AI 创作时会自动检索相关设定"}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label>分类</Label>
              <Select value={form.category} onValueChange={(v) => setForm((f) => ({ ...f, category: v }))}>
                <SelectTrigger>
                  <SelectValue placeholder="选择分类" />
                </SelectTrigger>
                <SelectContent>
                  {CATEGORIES.map((cat) => (
                    <SelectItem key={cat} value={cat}>{cat}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="setting-content">设定内容</Label>
              <Textarea
                id="setting-content"
                placeholder="详细描述这条世界观设定"
                rows={5}
                value={form.content}
                onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="setting-priority">优先级（1-10，越高越重要）</Label>
              <Input
                id="setting-priority"
                type="number"
                min={1}
                max={10}
                value={form.priority}
                onChange={(e) => setForm((f) => ({ ...f, priority: parseInt(e.target.value) || 5 }))}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>取消</Button>
            <Button onClick={handleSave} disabled={!form.category.trim() || !form.content.trim() || saving}>
              {saving ? "保存中..." : "保存"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
