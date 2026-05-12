import { useState } from "react"
import { Outlet } from "react-router-dom"
import { Sidebar } from "./Sidebar"
import { cn } from "@/lib/utils"
import { PanelLeftClose, PanelLeft } from "lucide-react"
import { Button } from "@/components/ui/button"
import { TooltipProvider } from "@/components/ui/tooltip"

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <TooltipProvider delayDuration={200}>
      <div className="flex h-screen overflow-hidden bg-background">
        <aside
          className={cn(
            "relative flex-shrink-0 border-r bg-card transition-[width] duration-200 ease-out",
            collapsed ? "w-0 overflow-hidden" : "w-64"
          )}
        >
          <Sidebar />
        </aside>

        <div className="flex flex-1 flex-col overflow-hidden">
          <header className="flex h-12 flex-shrink-0 items-center gap-2 border-b px-4">
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              onClick={() => setCollapsed(!collapsed)}
            >
              {collapsed ? (
                <PanelLeft className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </Button>
          </header>

          <main className="flex-1 overflow-auto scrollbar-thin">
            <Outlet />
          </main>
        </div>
      </div>
    </TooltipProvider>
  )
}
