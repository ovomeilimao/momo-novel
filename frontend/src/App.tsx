import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { NovelsProvider } from "@/contexts/NovelsContext"
import { AppLayout } from "@/components/layout/AppLayout"
import NovelsPage from "@/pages/NovelsPage"
import NovelWorkspace from "@/pages/NovelWorkspace"
import ChaptersPanel from "@/pages/ChaptersPanel"
import CharactersPanel from "@/pages/CharactersPanel"
import SettingsPanel from "@/pages/SettingsPanel"
import ForeshadowingsPanel from "@/pages/ForeshadowingsPanel"
import FactsPanel from "@/pages/FactsPanel"
import GenerationPage from "@/pages/GenerationPage"
import ImportNovelPage from "@/pages/ImportNovelPage"
import ArchitectPage from "@/pages/ArchitectPage"

export default function App() {
  return (
    <BrowserRouter>
      <NovelsProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<NovelsPage />} />
            <Route path="import" element={<ImportNovelPage />} />
            <Route path="novels/:novelId" element={<NovelWorkspace />}>
              <Route index element={<Navigate to="chapters" replace />} />
              <Route path="chapters" element={<ChaptersPanel />} />
              <Route path="characters" element={<CharactersPanel />} />
              <Route path="settings" element={<SettingsPanel />} />
              <Route path="foreshadowings" element={<ForeshadowingsPanel />} />
              <Route path="facts" element={<FactsPanel />} />
              <Route path="generate" element={<GenerationPage />} />
              <Route path="architect" element={<ArchitectPage />} />
            </Route>
          </Route>
        </Routes>
      </NovelsProvider>
    </BrowserRouter>
  )
}
