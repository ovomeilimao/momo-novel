import { useState, useEffect, useRef, useCallback } from "react"
import { useParams } from "react-router-dom"
import Markdown from "react-markdown"
import {
  Send,
  FileJson,
  ChevronDown,
  ChevronRight,
  Loader2,
  BookOpen,
  Wand2,
  RotateCw,
  Trash2,
  Pencil,
  Check,
  X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { Input } from "@/components/ui/input"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import {
  architectApi,
  type ArchitectHistoryItem,
  type ArchitectBlueprintResponse,
} from "@/lib/api"

// ------------------------------------------------------------------
// Blueprint 各 section 的展开状态
// ------------------------------------------------------------------
type SectionKey =
  | "title"
  | "synopsis"
  | "world_setting"
  | "volume_outline"
  | "pacing_guide"
  | "anti_patterns"
  | "differentiation"
  | "creation_notes"

const SECTION_LABELS: Record<SectionKey, string> = {
  title: "书名",
  synopsis: "简介",
  world_setting: "世界观设定",
  volume_outline: "分卷大纲",
  pacing_guide: "节奏规划",
  anti_patterns: "避坑清单",
  differentiation: "差异化",
  creation_notes: "创作建议",
}

// ------------------------------------------------------------------
// 主页面
// ------------------------------------------------------------------
export default function ArchitectPage() {
  const { novelId } = useParams<{ novelId: string }>()
  const [messages, setMessages] = useState<ArchitectHistoryItem[]>([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)
  const [blueprint, setBlueprint] = useState<ArchitectBlueprintResponse | null>(null)
  const [blueprintLoading, setBlueprintLoading] = useState(false)
  const [expandedSections, setExpandedSections] = useState<Set<SectionKey>>(
    new Set(["title", "synopsis", "volume_outline"]),
  )
  const scrollRef = useRef<HTMLDivElement>(null)

  // 加载历史对话和蓝图
  useEffect(() => {
    if (!novelId) return
    architectApi.getHistory(novelId).then(setMessages).catch(console.error)
    architectApi.getBlueprint(novelId).then(setBlueprint).catch(console.error)
  }, [novelId])

  // 自动滚到底部
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  const toggleSection = useCallback((key: SectionKey) => {
    setExpandedSections((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  // 发送消息
  const handleSend = async () => {
    if (!input.trim() || !novelId || loading) return
    const userMsg = input.trim()
    setInput("")
    setLoading(true)

    // 乐观插入用户消息
    const tempUser: ArchitectHistoryItem = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: userMsg,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, tempUser])

    try {
      const res = await architectApi.chat(novelId, userMsg)
      const agentMsg: ArchitectHistoryItem = {
        id: `temp-${Date.now()}-agent`,
        role: "assistant",
        content: res.reply,
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, agentMsg])

      // 如果蓝图被自动更新了，刷新蓝图显示
      if (res.blueprint_updated) {
        architectApi.getBlueprint(novelId).then(setBlueprint).catch(console.error)
      }
    } catch (err) {
      console.error(err)
      const errMsg: ArchitectHistoryItem = {
        id: `temp-${Date.now()}-err`,
        role: "assistant",
        content: "抱歉，发生了错误，请重试。",
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, errMsg])
    } finally {
      setLoading(false)
    }
  }

  // 生成蓝图
  const handleGenerateBlueprint = async () => {
    if (!novelId || blueprintLoading) return
    setBlueprintLoading(true)
    try {
      const res = await architectApi.generateBlueprint(novelId)
      setBlueprint({
        blueprint: res.blueprint,
        version: 1,
        message: res.message,
      })
      // 刷新对话历史（agent 会插入生成确认消息）
      const history = await architectApi.getHistory(novelId)
      setMessages(history)
    } catch (err) {
      console.error(err)
    } finally {
      setBlueprintLoading(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  // 行内编辑保存
  const handleFieldSave = async (field: string, value: unknown) => {
    if (!novelId) return
    const res = await architectApi.patchBlueprint(novelId, field, value)
    setBlueprint((prev) =>
      prev ? { ...prev, blueprint: res.blueprint, version: (prev.version ?? 0) + 1 } : prev,
    )
  }

  if (!novelId) return null

  return (
    <div className="flex h-full">
      {/* 左侧：对话区 */}
      <div className="flex flex-1 flex-col border-r">
        {/* 顶部操作栏 */}
        <div className="flex h-10 items-center justify-between border-b px-4">
          <span className="text-xs text-muted-foreground">蓝图设计对话</span>
          <Button
            variant="ghost"
            size="sm"
            className="gap-1.5 text-xs text-muted-foreground"
            onClick={async () => {
              if (!novelId) return
              if (messages.length === 0) return
              await architectApi.clearHistory(novelId)
              setMessages([])
            }}
          >
            <RotateCw className="h-3 w-3" />
            新会话
          </Button>
        </div>

        {/* 对话消息 */}
        <ScrollArea className="flex-1 p-4" ref={scrollRef}>
          <div className="mx-auto max-w-2xl space-y-4">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
                <BookOpen className="mb-4 h-12 w-12" />
                <p className="text-lg font-medium">小说蓝图设计</p>
                <p className="mt-1 text-sm">
                  和 AI 编剧聊聊你的小说创意，一起设计世界观、人设和主线大纲
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {[
                    "我想写一本系统流修仙小说",
                    "帮我想一个都市异能的设定",
                    "主角是一个穿越到废柴身上的天才",
                  ].map((q) => (
                    <Button
                      key={q}
                      variant="outline"
                      size="sm"
                      className="text-xs"
                      onClick={() => {
                        setInput(q)
                      }}
                    >
                      {q}
                    </Button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-lg px-4 py-2.5 text-sm leading-relaxed ${
                    msg.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-muted"
                  }`}
                >
                  {msg.role === "assistant" ? (
                    <div className="prose prose-sm dark:prose-invert max-w-none prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0.5 prose-headings:my-1.5 prose-strong:text-inherit">
                      <Markdown>{msg.content}</Markdown>
                    </div>
                  ) : (
                    <div className="whitespace-pre-wrap">{msg.content}</div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="flex items-center gap-2 rounded-lg bg-muted px-4 py-2.5 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  思考中...
                </div>
              </div>
            )}
          </div>
        </ScrollArea>

        <Separator />

        {/* 输入区 */}
        <div className="p-4">
          <div className="mx-auto max-w-2xl">
            <div className="flex gap-2">
              <Textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="描述你的小说创意..."
                className="min-h-[44px] max-h-32 resize-none"
                rows={1}
              />
              <Button
                onClick={handleSend}
                disabled={!input.trim() || loading}
                className="flex-shrink-0 self-end"
              >
                <Send className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* 右侧：蓝图预览 */}
      <div className="w-[420px] flex-shrink-0 flex flex-col bg-card">
        <div className="flex h-12 items-center justify-between border-b px-4">
          <div className="flex items-center gap-2">
            <FileJson className="h-4 w-4 text-primary" />
            <span className="text-sm font-medium">小说蓝图</span>
            {blueprint?.version && (
              <Badge variant="secondary" className="text-xs">
                v{blueprint.version}
              </Badge>
            )}
          </div>
          <div className="flex gap-1">
            {blueprint?.blueprint && (
              <Button
                variant="ghost"
                size="sm"
                className="gap-1 text-xs"
                onClick={handleGenerateBlueprint}
                disabled={blueprintLoading}
              >
                {blueprintLoading ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Wand2 className="h-3.5 w-3.5" />
                )}
                重新生成
              </Button>
            )}
          </div>
        </div>

        <ScrollArea className="flex-1 p-4">
          {!blueprint?.blueprint ? (
            <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
              <FileJson className="mb-4 h-10 w-10" />
              <p className="text-sm">尚未生成蓝图</p>
              <p className="mt-1 text-xs">
                在左侧和 AI 编剧聊完后，点击生成蓝图
              </p>
            </div>
          ) : (
            <BlueprintPreview
              blueprint={blueprint.blueprint}
              expandedSections={expandedSections}
              onToggle={toggleSection}
              onSave={handleFieldSave}
            />
          )}
        </ScrollArea>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------
// 行内编辑组件
// ------------------------------------------------------------------
type SaveFn = (field: string, value: unknown) => Promise<void>

function EditableField({
  field,
  value,
  onSave,
  multiline = false,
  displayPrefix = "",
  className = "",
}: {
  field: string
  value: string
  onSave: SaveFn
  multiline?: boolean
  displayPrefix?: string
  className?: string
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value)
  const [saving, setSaving] = useState(false)

  const handleSave = async () => {
    if (draft === value) {
      setEditing(false)
      return
    }
    setSaving(true)
    try {
      await onSave(field, draft)
      setEditing(false)
    } catch (err) {
      console.error(err)
    } finally {
      setSaving(false)
    }
  }

  const handleCancel = () => {
    setDraft(value)
    setEditing(false)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !multiline) {
      e.preventDefault()
      handleSave()
    }
    if (e.key === "Escape") handleCancel()
  }

  if (editing) {
    return (
      <div className="flex items-start gap-1">
        {multiline ? (
          <Textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            className="min-h-[60px] text-sm"
            autoFocus
          />
        ) : (
          <Input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            className="h-7 text-sm"
            autoFocus
          />
        )}
        <div className="flex flex-col gap-0.5">
          <Button
            size="icon"
            variant="ghost"
            className="h-6 w-6"
            onClick={handleSave}
            disabled={saving}
          >
            <Check className="h-3.5 w-3.5" />
          </Button>
          <Button
            size="icon"
            variant="ghost"
            className="h-6 w-6"
            onClick={handleCancel}
          >
            <X className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    )
  }

  return (
    <span
      className={`group inline-flex items-center gap-1 cursor-pointer hover:bg-accent/50 rounded px-1 -mx-1 ${className}`}
      onClick={() => {
        setDraft(value)
        setEditing(true)
      }}
    >
      {displayPrefix && <span className="text-muted-foreground">{displayPrefix}</span>}
      <span>{value || "未设定"}</span>
      <Pencil className="h-3 w-3 opacity-0 group-hover:opacity-50 transition-opacity" />
    </span>
  )
}


// ------------------------------------------------------------------
// Blueprint 预览组件
// ------------------------------------------------------------------
function BlueprintPreview({
  blueprint,
  expandedSections,
  onToggle,
  onSave,
}: {
  blueprint: Record<string, unknown>
  expandedSections: Set<SectionKey>
  onToggle: (key: SectionKey) => void
  onSave: SaveFn
}) {
  return (
    <div className="space-y-3">
      {/* 书名 */}
      <BlueprintSection
        title={SECTION_LABELS.title}
        sectionKey="title"
        expanded={expandedSections.has("title")}
        onToggle={onToggle}
      >
        <TitleContent blueprint={blueprint} onSave={onSave} />
      </BlueprintSection>

      {/* 简介 */}
      <BlueprintSection
        title={SECTION_LABELS.synopsis}
        sectionKey="synopsis"
        expanded={expandedSections.has("synopsis")}
        onToggle={onToggle}
      >
        <EditableField
          field="synopsis"
          value={(blueprint.synopsis as string) || ""}
          onSave={onSave}
          multiline
          className="text-sm leading-relaxed text-foreground/80"
        />
      </BlueprintSection>

      {/* 世界观 */}
      <BlueprintSection
        title={SECTION_LABELS.world_setting}
        sectionKey="world_setting"
        expanded={expandedSections.has("world_setting")}
        onToggle={onToggle}
      >
        <WorldSettingContent data={blueprint.world_setting as Record<string, unknown>} onSave={onSave} />
      </BlueprintSection>

      {/* 分卷大纲 */}
      <BlueprintSection
        title={SECTION_LABELS.volume_outline}
        sectionKey="volume_outline"
        expanded={expandedSections.has("volume_outline")}
        onToggle={onToggle}
      >
        <VolumeOutlineContent data={blueprint.volume_outline as Record<string, unknown>[]} onSave={onSave} />
      </BlueprintSection>

      {/* 节奏规划 */}
      <BlueprintSection
        title={SECTION_LABELS.pacing_guide}
        sectionKey="pacing_guide"
        expanded={expandedSections.has("pacing_guide")}
        onToggle={onToggle}
      >
        <PacingContent data={blueprint.pacing_guide as Record<string, unknown>} onSave={onSave} />
      </BlueprintSection>

      {/* 避坑清单 */}
      <BlueprintSection
        title={SECTION_LABELS.anti_patterns}
        sectionKey="anti_patterns"
        expanded={expandedSections.has("anti_patterns")}
        onToggle={onToggle}
      >
        <ListContent data={blueprint.anti_patterns as string[]} field="anti_patterns" onSave={onSave} />
      </BlueprintSection>

      {/* 差异化 */}
      <BlueprintSection
        title={SECTION_LABELS.differentiation}
        sectionKey="differentiation"
        expanded={expandedSections.has("differentiation")}
        onToggle={onToggle}
      >
        <DifferentiationContent data={blueprint.differentiation as Record<string, unknown>} onSave={onSave} />
      </BlueprintSection>

      {/* 创作建议 */}
      <BlueprintSection
        title={SECTION_LABELS.creation_notes}
        sectionKey="creation_notes"
        expanded={expandedSections.has("creation_notes")}
        onToggle={onToggle}
      >
        <EditableField
          field="creation_notes"
          value={(blueprint.creation_notes as string) || ""}
          onSave={onSave}
          multiline
          className="text-sm leading-relaxed text-foreground/80"
        />
      </BlueprintSection>
    </div>
  )
}

// ------------------------------------------------------------------
// 通用子组件
// ------------------------------------------------------------------

function BlueprintSection({
  title,
  sectionKey,
  expanded,
  onToggle,
  children,
}: {
  title: string
  sectionKey: SectionKey
  expanded: boolean
  onToggle: (key: SectionKey) => void
  children: React.ReactNode
}) {
  return (
    <Card className="overflow-hidden">
      <CardHeader
        className="cursor-pointer select-none py-2.5 px-4"
        onClick={() => onToggle(sectionKey)}
      >
        <CardTitle className="flex items-center justify-between text-sm">
          <span>{title}</span>
          {expanded ? (
            <ChevronDown className="h-4 w-4 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-4 w-4 text-muted-foreground" />
          )}
        </CardTitle>
      </CardHeader>
      {expanded && <CardContent className="pt-0 pb-3 px-4">{children}</CardContent>}
    </Card>
  )
}

function TitleContent({ blueprint, onSave }: { blueprint: Record<string, unknown>; onSave: SaveFn }) {
  const selected = blueprint.selected_title as string | undefined
  const options = blueprint.title_options as string[] | undefined

  if (selected) {
    return (
      <EditableField
        field="selected_title"
        value={selected}
        onSave={onSave}
        className="text-lg font-semibold"
      />
    )
  }
  if (options && options.length > 0) {
    return (
      <div className="space-y-2">
        <div className="flex flex-wrap gap-2">
          {options.map((t, i) => (
            <Badge key={i} variant="outline">
              {t}
            </Badge>
          ))}
        </div>
        <EditableField
          field="selected_title"
          value=""
          onSave={onSave}
          displayPrefix="选定书名："
          className="text-sm"
        />
      </div>
    )
  }
  return <p className="text-sm text-muted-foreground">未设定</p>
}

function WorldSettingContent({ data, onSave }: { data: Record<string, unknown>; onSave: SaveFn }) {
  if (!data) return <p className="text-sm text-muted-foreground">未设定</p>

  const ps = data.power_system as Record<string, unknown> | undefined
  const factions = data.factions as Record<string, unknown>[] | undefined

  return (
    <div className="space-y-2 text-sm">
      <EditableField
        field="world_setting.background"
        value={(data.background as string) || ""}
        onSave={onSave}
        multiline
        className="text-foreground/80"
      />
      {ps && (
        <div className="flex flex-wrap items-center gap-1">
          <span className="font-medium">修炼体系：</span>
          <EditableField
            field="world_setting.power_system.name"
            value={(ps.name as string) || ""}
            onSave={onSave}
            className="text-foreground/80"
          />
          {ps.levels && (
            <span className="text-muted-foreground">
              {" "}
              — {(ps.levels as string[]).join(" → ")}
            </span>
          )}
        </div>
      )}
      <EditableField
        field="world_setting.core_mechanic"
        value={(data.core_mechanic as string) || ""}
        onSave={onSave}
        multiline
        displayPrefix="亮点："
        className="text-foreground/80"
      />
      {factions && factions.length > 0 && (
        <div>
          <span className="font-medium">势力：</span>
          <ul className="mt-1 space-y-1">
            {factions.map((f, i) => (
              <li key={i} className="text-foreground/80">
                · {f.name as string} — {f.description as string}
                {f.stance && (
                  <span className="text-muted-foreground"> ({f.stance as string})</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function VolumeOutlineContent({ data, onSave }: { data: Record<string, unknown>[]; onSave: SaveFn }) {
  if (!data || data.length === 0)
    return <p className="text-sm text-muted-foreground">未设定</p>

  return (
    <div className="space-y-3">
      {data.map((v, i) => {
        const pp = v.plot_points as Record<string, unknown> | undefined
        return (
          <div key={i} className="rounded-md border px-3 py-2 text-sm">
            <div className="font-medium">
              第{v.volume as number}卷《
              <EditableField
                field={`volume_outline.${i}.title`}
                value={(v.title as string) || ""}
                onSave={onSave}
                className="font-medium"
              />
              》
              <span className="ml-2 text-xs text-muted-foreground">
                {v.chapters as string}章
              </span>
            </div>
            <EditableField
              field={`volume_outline.${i}.core_conflict`}
              value={(v.core_conflict as string) || ""}
              onSave={onSave}
              multiline
              className="text-foreground/80"
            />
            {pp && (
              <div className="mt-1.5 space-y-0.5 text-xs text-muted-foreground">
                <EditableField
                  field={`volume_outline.${i}.plot_points.opening`}
                  value={(pp.opening as string) || ""}
                  onSave={onSave}
                  displayPrefix="开局："
                  className="text-xs text-muted-foreground"
                />
                <EditableField
                  field={`volume_outline.${i}.plot_points.rising`}
                  value={(pp.rising as string) || ""}
                  onSave={onSave}
                  displayPrefix="发展："
                  className="text-xs text-muted-foreground"
                />
                <EditableField
                  field={`volume_outline.${i}.plot_points.climax`}
                  value={(pp.climax as string) || ""}
                  onSave={onSave}
                  displayPrefix="高潮："
                  className="text-xs text-muted-foreground"
                />
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function PacingContent({ data, onSave }: { data: Record<string, unknown>; onSave: SaveFn }) {
  if (!data) return <p className="text-sm text-muted-foreground">未设定</p>

  return (
    <div className="space-y-1 text-sm">
      <div>
        <span className="font-medium">小高潮：</span>
        <EditableField
          field="pacing_guide.small_climax_interval"
          value={(data.small_climax_interval as string) || ""}
          onSave={onSave}
          className="text-foreground/80"
        />
      </div>
      <div>
        <span className="font-medium">大高潮：</span>
        <EditableField
          field="pacing_guide.big_climax_interval"
          value={(data.big_climax_interval as string) || ""}
          onSave={onSave}
          className="text-foreground/80"
        />
      </div>
      <div>
        <span className="font-medium">打脸节奏：</span>
        <EditableField
          field="pacing_guide.face_slap_pattern"
          value={(data.face_slap_pattern as string) || ""}
          onSave={onSave}
          className="text-foreground/80"
        />
      </div>
    </div>
  )
}

function ListContent({ data, field, onSave }: { data: string[]; field: string; onSave: SaveFn }) {
  if (!data || data.length === 0)
    return <p className="text-sm text-muted-foreground">无</p>

  return (
    <ul className="space-y-1 text-sm">
      {data.map((item, i) => (
        <li key={i} className="text-foreground/80">
          · <EditableField
              field={`${field}.${i}`}
              value={item}
              onSave={onSave}
              className="text-foreground/80"
            />
        </li>
      ))}
    </ul>
  )
}

function DifferentiationContent({ data, onSave }: { data: Record<string, unknown>; onSave: SaveFn }) {
  if (!data) return <p className="text-sm text-muted-foreground">未设定</p>

  const similar = data.similar_works as string[] | undefined

  return (
    <div className="space-y-1.5 text-sm">
      {similar && similar.length > 0 && (
        <div>
          <span className="font-medium">同类作品：</span>
          <span className="text-foreground/80">{similar.join("、")}</span>
        </div>
      )}
      <div>
        <span className="font-medium">差异化优势：</span>
        <EditableField
          field="differentiation.our_advantage"
          value={(data.our_advantage as string) || ""}
          onSave={onSave}
          multiline
          className="text-foreground/80"
        />
      </div>
    </div>
  )
}
