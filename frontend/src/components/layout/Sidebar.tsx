import { Link, useParams, useLocation } from "react-router-dom"
import {
  BookOpen,
  Users,
  Globe,
  FileText,
  Sparkles,
  Plus,
  ChevronRight,
  Lightbulb,
  Database,
  Compass,
} from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { useNovels } from "@/contexts/NovelsContext"

const novelNavItems = [
  { label: "章节", icon: FileText, path: "chapters" },
  { label: "角色", icon: Users, path: "characters" },
  { label: "世界观", icon: Globe, path: "settings" },
  { label: "伏笔", icon: Lightbulb, path: "foreshadowings" },
  { label: "数据事实", icon: Database, path: "facts" },
  { label: "蓝图设计", icon: Compass, path: "architect" },
]

export function Sidebar() {
  const { novelId } = useParams()
  const location = useLocation()
  const { novels } = useNovels()

  const currentNovel = novels.find((n) => n.id === novelId)

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-12 items-center gap-2 px-4">
        <BookOpen className="h-5 w-5 text-primary" />
        <span className="text-sm font-semibold tracking-tight">Momo Novel</span>
      </div>

      <Separator />

      <ScrollArea className="flex-1">
        <div className="p-3">
          {novelId && currentNovel ? (
            <>
              <Link
                to="/"
                className="mb-3 flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <ChevronRight className="h-3 w-3 rotate-180" />
                返回小说列表
              </Link>

              <div className="mb-4 rounded-md bg-secondary/50 px-3 py-2.5">
                <p className="text-sm font-medium leading-tight truncate">
                  {currentNovel.title}
                </p>
                <p className="mt-1 text-xs text-muted-foreground line-clamp-2">
                  {currentNovel.description}
                </p>
              </div>

              <Link to={`/novels/${novelId}/generate`}>
                <Button size="sm" className="mb-4 w-full gap-1.5">
                  <Sparkles className="h-3.5 w-3.5" />
                  生成新章节
                </Button>
              </Link>

              <nav className="space-y-0.5">
                {novelNavItems.map((item) => {
                  const fullPath = `/novels/${novelId}/${item.path}`
                  const isActive = location.pathname.startsWith(fullPath)
                  return (
                    <Link
                      key={item.path}
                      to={fullPath}
                      className={cn(
                        "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors",
                        isActive
                          ? "bg-accent text-accent-foreground font-medium"
                          : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
                      )}
                    >
                      <item.icon className="h-4 w-4 flex-shrink-0" />
                      {item.label}
                    </Link>
                  )
                })}
              </nav>
            </>
          ) : (
            <>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  我的小说
                </span>
                <Link to="/?create=true">
                  <Button variant="ghost" size="icon" className="h-6 w-6">
                    <Plus className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </div>
              <nav className="space-y-0.5">
                {novels.map((novel) => (
                  <Link
                    key={novel.id}
                    to={`/novels/${novel.id}/chapters`}
                    className={cn(
                      "flex flex-col gap-0.5 rounded-md px-2.5 py-2 transition-colors",
                      "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
                    )}
                  >
                    <span className="text-sm font-medium text-foreground truncate">
                      {novel.title}
                    </span>
                    <span className="text-xs truncate">{novel.description}</span>
                  </Link>
                ))}
                {novels.length === 0 && (
                  <p className="px-2.5 py-4 text-center text-xs text-muted-foreground">
                    还没有小说，点击上方 + 创建
                  </p>
                )}
              </nav>
            </>
          )}
        </div>
      </ScrollArea>
    </div>
  )
}
