import { createContext, useContext, useEffect, useState, useCallback } from "react"
import type { ReactNode } from "react"
import { novelApi } from "@/lib/api"
import type { Novel } from "@/types"

interface NovelsContextValue {
  novels: Novel[]
  loading: boolean
  addNovel: (novel: Novel) => void
  refresh: () => void
}

const NovelsContext = createContext<NovelsContextValue>({
  novels: [],
  loading: true,
  addNovel: () => {},
  refresh: () => {},
})

export function NovelsProvider({ children }: { children: ReactNode }) {
  const [novels, setNovels] = useState<Novel[]>([])
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(() => {
    novelApi.list().then(setNovels).catch(() => {}).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const addNovel = useCallback((novel: Novel) => {
    setNovels((prev) => [novel, ...prev])
  }, [])

  return (
    <NovelsContext.Provider value={{ novels, loading, addNovel, refresh }}>
      {children}
    </NovelsContext.Provider>
  )
}

export function useNovels() {
  return useContext(NovelsContext)
}
