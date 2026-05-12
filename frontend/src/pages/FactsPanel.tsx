import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { Plus, Database, Pencil, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { ScrollArea } from "@/components/ui/scroll-area"
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select"
import { factApi } from "@/lib/api"
import type { NovelFact } from "@/types"

const CATEGORIES = ["物价", "距离", "年龄", "数量", "时间", "其他"]

export default function FactsPanel() {
  const { novelId } = useParams()
  const [facts, setFacts] = useState<NovelFact[]>([])
  const [loading, setLoading] = useState(true)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<NovelFact | null>(null)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ category: "", item: "", value: "", source_chapter: 1 })

  useEffect(() => {
    if (!novelId) return
    factApi.listByNovel(novelId).then(setFacts).catch(() => {}).finally(() => setLoading(false))
  }, [novelId])

  const openCreate = () => {
    setEditTarget(null)
    setForm({ category: "", item: "", value: "", source_chapter: 1 })
    setDialogOpen(true)
  }

  const openEdit = (f: NovelFact) => {
    setEditTarget(f)
    setForm({ category: f.category, item: f.item, value: f.value, source_chapter: f.source_chapter })
    setDialogOpen(true)
  }

  const handleSave = async () => {
    if (!form.category.trim() || !form.item.trim() || !form.value.trim()) return
    setSaving(true)
    try {
      if (editTarget) {
        const updated = await factApi.update(editTarget.id, form)
        setFacts((prev) => prev.map((f) => (f.id === updated.id ? updated : f)))
      } else {
        const created = await factApi.create({ novel_id: novelId!, ...form })
        setFacts((prev) => [...prev, created])
      }
      setDialogOpen(false)
    } catch {
      // handled by UI
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm("确定删除这条数据事实？")) return
    try {
      await factApi.delete(id)
      setFacts((prev) => prev.filter((f) => f.id !== id))
    } catch {
      // handled by UI
    }
  }

  const grouped = facts.reduce<Record<string, NovelFact[]>>((acc, f) => {
    const cat = f.category || "其他"
    if (!acc[cat]) acc[cat] = []
    acc[cat].push(f)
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
          <h2 className="text-sm font-semibold">数据事实</h2>
          <p className="text-xs text-muted-foreground mt-0.5">{facts.length} 条数据</p>
        </div>
        <Button size="sm" onClick={openCreate} className="gap-1.5">
          <Plus className="h-3.5 w-3.5" /> 添加数据
        </Button>
      </div>

      <ScrollArea className="h-[calc(100vh-10rem)]">
        <div className="p-6 space-y-6">
          {Object.keys(grouped).length === 0 ? (
            <div className="flex flex-col items-center py-20">
              <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-secondary">
                <Database className="h-7 w-7 text-muted-foreground" />
              </div>
              <h3 className="mt-4 text-base font-medium">还没有数据事实</h3>
              <p className="mt-1 text-sm text-muted-foreground">
                添加价格、距离、年龄等数值数据，帮助 AI 保持一致性
              </p>
              <Button variant="outline" size="sm" className="mt-4" onClick={openCreate}>
                <Plus className="mr-1 h-3 w-3" /> 添加第一条数据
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
                      .sort((a, b) => a.item.localeCompare(b.item))
                      .map((f) => (
                        <div
                          key={f.id}
                          className="group relative rounded-lg border bg-card/50 p-4 transition-colors hover:bg-card"
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="text-sm font-medium">{f.item}</span>
                                <span className="text-muted-foreground">=</span>
                                <span className="text-sm">{f.value}</span>
                              </div>
                            </div>
                            <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-7 w-7"
                                onClick={() => openEdit(f)}
                              >
                                <Pencil className="h-3 w-3" />
                              </Button>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-7 w-7 text-destructive hover:text-destructive"
                                onClick={() => handleDelete(f.id)}
                              >
                                <Trash2 className="h-3 w-3" />
                              </Button>
                            </div>
                          </div>
                          <div className="mt-2 flex items-center gap-2">
                            <Badge variant="outline" className="text-[10px]">
                              第 {f.source_chapter} 章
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
            <DialogTitle>{editTarget ? "编辑数据事实" : "添加数据事实"}</DialogTitle>
            <DialogDescription>
              {editTarget ? "修改数据事实内容" : "记录小说中的数值数据，AI 创作时会自动参考以保持一致性"}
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
              <Label htmlFor="fact-item">名称</Label>
              <Input
                id="fact-item"
                placeholder="如：米价、王家村到县城距离"
                value={form.item}
                onChange={(e) => setForm((f) => ({ ...f, item: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fact-value">数值</Label>
              <Input
                id="fact-value"
                placeholder="如：三文钱一斤、三十里路"
                value={form.value}
                onChange={(e) => setForm((f) => ({ ...f, value: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fact-chapter">来源章节</Label>
              <Input
                id="fact-chapter"
                type="number"
                min={1}
                value={form.source_chapter}
                onChange={(e) => setForm((f) => ({ ...f, source_chapter: parseInt(e.target.value) || 1 }))}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>取消</Button>
            <Button onClick={handleSave} disabled={!form.category.trim() || !form.item.trim() || !form.value.trim() || saving}>
              {saving ? "保存中..." : "保存"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
