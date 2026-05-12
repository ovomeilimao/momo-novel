import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { Plus, Lightbulb, CheckCircle2, Clock, ArrowRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { ScrollArea } from "@/components/ui/scroll-area"
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog"
import { Textarea } from "@/components/ui/textarea"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { foreshadowingApi } from "@/lib/api"
import type { Foreshadowing } from "@/types"

const statusConfig: Record<string, { label: string; variant: "default" | "warning" | "success"; icon: typeof Clock }> = {
  PLANTED: { label: "已埋设", variant: "default", icon: Lightbulb },
  IN_PROGRESS: { label: "推进中", variant: "warning", icon: ArrowRight },
  RESOLVED: { label: "已回收", variant: "success", icon: CheckCircle2 },
}

export default function ForeshadowingsPanel() {
  const { novelId } = useParams()
  const [items, setItems] = useState<Foreshadowing[]>([])
  const [loading, setLoading] = useState(true)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ content: "", priority: 5 })

  useEffect(() => {
    if (!novelId) return
    foreshadowingApi.listUnresolved(novelId).then(setItems).catch(() => {}).finally(() => setLoading(false))
  }, [novelId])

  const handleCreate = async () => {
    if (!form.content.trim()) return
    setSaving(true)
    try {
      const created = await foreshadowingApi.create({ novel_id: novelId!, ...form })
      setItems((prev) => [...prev, created])
      setDialogOpen(false)
      setForm({ content: "", priority: 5 })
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
          <Skeleton key={i} className="h-24 w-full rounded-lg" />
        ))}
      </div>
    )
  }

  return (
    <div className="h-full overflow-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b">
        <div>
          <h2 className="text-sm font-semibold">伏笔管理</h2>
          <p className="text-xs text-muted-foreground mt-0.5">{items.length} 条未回收伏笔</p>
        </div>
        <Button size="sm" onClick={() => setDialogOpen(true)} className="gap-1.5">
          <Plus className="h-3.5 w-3.5" /> 埋设伏笔
        </Button>
      </div>

      <ScrollArea className="h-[calc(100vh-10rem)]">
        <div className="p-6">
          {items.length === 0 ? (
            <div className="flex flex-col items-center py-20">
              <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-secondary">
                <Lightbulb className="h-7 w-7 text-muted-foreground" />
              </div>
              <h3 className="mt-4 text-base font-medium">还没有伏笔</h3>
              <p className="mt-1 text-sm text-muted-foreground">
                埋设伏笔后，AI 会在后续章节中自动追踪和推进
              </p>
              <Button variant="outline" size="sm" className="mt-4" onClick={() => setDialogOpen(true)}>
                <Plus className="mr-1 h-3 w-3" /> 埋设第一个伏笔
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              {items
                .sort((a, b) => b.priority - a.priority)
                .map((fs) => {
                  const cfg = statusConfig[fs.status] || statusConfig.PLANTED
                  const Icon = cfg.icon
                  return (
                    <div
                      key={fs.id}
                      className="rounded-lg border bg-card/50 p-4 transition-colors hover:bg-card"
                    >
                      <div className="flex items-start gap-3">
                        <div className="mt-0.5 flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary flex-shrink-0">
                          <Icon className="h-3.5 w-3.5" />
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm leading-relaxed">{fs.content}</p>
                          <div className="mt-2.5 flex flex-wrap items-center gap-2">
                            <Badge variant={cfg.variant} className="text-[10px]">
                              {cfg.label}
                            </Badge>
                            <Badge variant="outline" className="text-[10px]">
                              优先级 {fs.priority}
                            </Badge>
                          </div>
                          {fs.resolution_result && (
                            <div className="mt-3 rounded-md bg-success/10 px-3 py-2 text-xs text-success leading-relaxed">
                              回收结果：{fs.resolution_result}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )
                })}
            </div>
          )}
        </div>
      </ScrollArea>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>埋设新伏笔</DialogTitle>
            <DialogDescription>
              添加新的伏笔，AI 会在后续章节生成时自动检索并考虑推进或回收
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="fs-content">伏笔内容</Label>
              <Textarea
                id="fs-content"
                placeholder="描述这个伏笔的内容，例如：主角在第一章发现的神秘符号"
                rows={4}
                value={form.content}
                onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
              />
            </div>
            <div className="grid grid-cols-1 gap-4">
              <div className="space-y-2">
                <Label htmlFor="fs-priority">优先级（1-10）</Label>
                <Input
                  id="fs-priority"
                  type="number"
                  min={1}
                  max={10}
                  value={form.priority}
                  onChange={(e) => setForm((f) => ({ ...f, priority: parseInt(e.target.value) || 5 }))}
                />
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>取消</Button>
            <Button onClick={handleCreate} disabled={!form.content.trim() || saving}>
              {saving ? "保存中..." : "埋设"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
