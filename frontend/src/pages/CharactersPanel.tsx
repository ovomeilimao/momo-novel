import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { Plus, Users, Pencil } from "lucide-react"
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
import { characterApi } from "@/lib/api"
import type { Character } from "@/types"

export default function CharactersPanel() {
  const { novelId } = useParams()
  const [characters, setCharacters] = useState<Character[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Character | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<Character | null>(null)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ name: "", base_identity: "", current_state: "" })

  useEffect(() => {
    if (!novelId) return
    characterApi.listByNovel(novelId).then(setCharacters).catch(() => {}).finally(() => setLoading(false))
  }, [novelId])

  const openCreate = () => {
    setEditTarget(null)
    setForm({ name: "", base_identity: "", current_state: "" })
    setDialogOpen(true)
  }

  const openEdit = (ch: Character) => {
    setEditTarget(ch)
    setForm({ name: ch.name, base_identity: ch.base_identity, current_state: ch.current_state || "" })
    setDialogOpen(true)
  }

  const handleSave = async () => {
    if (!form.name.trim() || !form.base_identity.trim()) return
    setSaving(true)
    try {
      if (editTarget) {
        const updated = await characterApi.update(editTarget.id, form)
        setCharacters((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
        if (selected?.id === updated.id) setSelected(updated)
      } else {
        const created = await characterApi.create({ novel_id: novelId!, ...form })
        setCharacters((prev) => [...prev, created])
      }
      setDialogOpen(false)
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
            <Skeleton className="h-10 w-10 rounded-full flex-shrink-0" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-1/4" />
              <Skeleton className="h-3 w-3/4" />
            </div>
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="flex h-full">
      <div className="w-72 flex-shrink-0 border-r">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <div>
            <h2 className="text-sm font-semibold">角色列表</h2>
            <p className="text-xs text-muted-foreground mt-0.5">{characters.length} 个角色</p>
          </div>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={openCreate}>
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </div>
        <ScrollArea className="h-[calc(100vh-10rem)]">
          <div className="p-2 space-y-0.5">
            {characters.map((ch) => (
              <button
                key={ch.id}
                onClick={() => setSelected(ch)}
                className={`w-full text-left rounded-md px-3 py-2.5 transition-colors ${
                  selected?.id === ch.id
                    ? "bg-accent text-accent-foreground"
                    : "hover:bg-accent/50 text-muted-foreground hover:text-foreground"
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary text-xs font-semibold flex-shrink-0">
                    {ch.name.slice(0, 1)}
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{ch.name}</p>
                    <p className="text-xs truncate opacity-70">{ch.base_identity}</p>
                  </div>
                </div>
              </button>
            ))}
            {characters.length === 0 && (
              <div className="flex flex-col items-center py-12">
                <Users className="h-8 w-8 text-muted-foreground/50" />
                <p className="mt-2 text-xs text-muted-foreground">暂无角色</p>
                <Button variant="outline" size="sm" className="mt-3" onClick={openCreate}>
                  <Plus className="mr-1 h-3 w-3" /> 创建角色
                </Button>
              </div>
            )}
          </div>
        </ScrollArea>
      </div>

      <div className="flex-1 overflow-auto">
        {selected ? (
          <div className="p-6 lg:p-8 max-w-2xl">
            <div className="flex items-start justify-between mb-6">
              <div className="flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary text-lg font-semibold">
                  {selected.name.slice(0, 1)}
                </div>
                <div>
                  <h1 className="text-lg font-semibold">{selected.name}</h1>
                  <p className="text-sm text-muted-foreground">{selected.base_identity}</p>
                </div>
              </div>
              <Button variant="outline" size="sm" onClick={() => openEdit(selected)}>
                <Pencil className="mr-1.5 h-3 w-3" /> 编辑
              </Button>
            </div>

            <div className="space-y-5">
              <section>
                <h3 className="text-xs font-medium uppercase tracking-wider text-muted-foreground mb-2">
                  当前状态
                </h3>
                <div className="rounded-lg bg-secondary/50 p-4 text-sm leading-relaxed">
                  {selected.current_state || "暂无状态描述"}
                </div>
              </section>

              {selected.last_updated_chapter > 0 && (
                <section>
                  <h3 className="text-xs font-medium uppercase tracking-wider text-muted-foreground mb-2">
                    最近出场
                  </h3>
                  <Badge variant="outline">第 {selected.last_updated_chapter} 章</Badge>
                </section>
              )}
            </div>
          </div>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            选择一个角色查看详情
          </div>
        )}
      </div>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editTarget ? "编辑角色" : "创建新角色"}</DialogTitle>
            <DialogDescription>
              {editTarget ? "修改角色信息，保存后自动更新 embedding" : "添加新角色到当前小说"}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="char-name">角色名称</Label>
              <Input
                id="char-name"
                placeholder="输入角色名称"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="char-identity">角色身份</Label>
              <Textarea
                id="char-identity"
                placeholder="描述角色的身份、背景、性格特征等"
                rows={3}
                value={form.base_identity}
                onChange={(e) => setForm((f) => ({ ...f, base_identity: e.target.value }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="char-state">当前状态（可选）</Label>
              <Textarea
                id="char-state"
                placeholder="角色当前所处的状态、情感、位置等"
                rows={2}
                value={form.current_state}
                onChange={(e) => setForm((f) => ({ ...f, current_state: e.target.value }))}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>取消</Button>
            <Button onClick={handleSave} disabled={!form.name.trim() || !form.base_identity.trim() || saving}>
              {saving ? "保存中..." : "保存"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
