import { lazy, Suspense, useEffect, useState } from 'react'
import { Route, Routes, Link } from 'react-router'
import { ToastProvider } from './components/Toaster'
import { Breadcrumbs } from './components/Breadcrumbs'
import { ShortcutsHelp } from './components/ShortcutsHelp'
import { StartupSyncNotice } from './components/StartupSyncNotice'
import { ConfirmProvider, LoadingBlock, ThemeToggle } from './components/ui'
import { fetchHealth } from './lib/api'

const Library = lazy(() => import('./pages/Library'))
const Reader = lazy(() => import('./pages/Reader'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const ProjectDetail = lazy(() => import('./pages/ProjectDetail'))
const CollectionView = lazy(() => import('./pages/CollectionView'))
const VolumeDetail = lazy(() => import('./pages/VolumeDetail'))
const CorrectionView = lazy(() => import('./pages/CorrectionView'))
const DecisionsEditor = lazy(() => import('./pages/DecisionsEditor'))
const DocsView = lazy(() => import('./pages/DocsView'))
const CreateProject = lazy(() => import('./pages/CreateProject'))
const SharedLibrary = lazy(() => import('./pages/SharedLibrary'))
const AuditView = lazy(() => import('./pages/AuditView'))
const AnalysisView = lazy(() => import('./pages/AnalysisView'))
const AllowlistView = lazy(() => import('./pages/AllowlistView'))
const SpecsView = lazy(() => import('./pages/SpecsView'))
const AppearanceView = lazy(() => import('./pages/AppearanceView'))
const DashboardProjectView = lazy(() => import('./pages/DashboardProjectView'))
const DocumentsView = lazy(() => import('./pages/DocumentsView'))
const GitView = lazy(() => import('./pages/GitView'))
const SettingsView = lazy(() => import('./pages/SettingsView'))
const FileEditorView = lazy(() => import('./pages/FileEditorView'))
const SearchView = lazy(() => import('./pages/SearchView'))
const TranslationView = lazy(() => import('./pages/TranslationView'))
const CompareView = lazy(() => import('./pages/CompareView'))

function Loading() {
  return <LoadingBlock />
}

/** Version du backend (`/api/health`), affichée dans l'en-tête et dans le
 *  titre de la fenêtre : « bookai 1.1.2 ». */
function useAppVersion(): string | null {
  const [version, setVersion] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    fetchHealth()
      .then((h) => {
        if (!alive) return
        setVersion(h.bookai_version)
        document.title = `bookai ${h.bookai_version}`
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [])
  return version
}

function Layout({ children }: { children: React.ReactNode }) {
  const version = useAppVersion()
  return (
    <div className="h-screen flex flex-col">
      <header className="bg-chrome text-chrome-fg px-4 sm:px-6 h-12 flex items-center justify-between shrink-0">
        <Link to="/" className="text-lg font-semibold tracking-tight hover:opacity-90">
          📚 bookai
          {version && (
            <span className="ml-1.5 text-xs font-normal opacity-60 align-middle" title={`bookai ${version}`}>
              {version}
            </span>
          )}
        </Link>
        <nav className="flex items-center gap-1 sm:gap-3" aria-label="Navigation principale">
          <Link to="/projects" className="text-sm px-2 py-1 rounded opacity-85 hover:opacity-100 hover:bg-white/10 transition-colors">
            🛠️ Projets
          </Link>
          <span className="hidden md:inline text-xs opacity-50">Plateforme locale d'écriture de livres</span>
          <Link to="/settings" className="text-sm px-2 py-1 rounded opacity-85 hover:opacity-100 hover:bg-white/10 transition-colors">
            ⚙️ Réglages
          </Link>
          <ShortcutsHelp />
          <ThemeToggle />
        </nav>
      </header>
      <Breadcrumbs />
      <main className="flex-1 min-h-0 flex flex-col overflow-y-auto">{children}</main>
    </div>
  )
}

function App() {
  return (
    <ToastProvider>
      <StartupSyncNotice />
      <ConfirmProvider>
      <Layout>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/" element={<Library />} />
          <Route path="/library/:slug/read" element={<Reader />} />
          <Route path="/projects" element={<Dashboard />} />
          <Route path="/new" element={<CreateProject />} />
          <Route path="/shared" element={<SharedLibrary />} />
          <Route path="/collections/:name" element={<CollectionView />} />
          <Route path="/projects/:slug" element={<ProjectDetail />} />
          <Route path="/projects/:slug/volumes/:volume" element={<VolumeDetail />} />
          <Route path="/projects/:slug/correct" element={<CorrectionView />} />
          <Route path="/projects/:slug/edit" element={<FileEditorView />} />
          <Route path="/projects/:slug/search" element={<SearchView />} />
          <Route path="/projects/:slug/decisions" element={<DecisionsEditor />} />
          <Route path="/projects/:slug/docs" element={<DocsView />} />
          <Route path="/projects/:slug/audit" element={<AuditView />} />
          <Route path="/projects/:slug/analyze" element={<AnalysisView />} />
          <Route path="/projects/:slug/allowlist" element={<AllowlistView />} />
          <Route path="/projects/:slug/specs" element={<SpecsView />} />
          <Route path="/projects/:slug/appearance" element={<AppearanceView />} />
          <Route path="/projects/:slug/dashboard" element={<DashboardProjectView />} />
          <Route path="/projects/:slug/documents" element={<DocumentsView />} />
          <Route path="/projects/:slug/git" element={<GitView />} />
          <Route path="/projects/:slug/translate" element={<TranslationView />} />
          <Route path="/projects/:slug/translate/compare" element={<CompareView />} />
          <Route path="/socle" element={<GitView />} />
          <Route path="/settings" element={<SettingsView />} />
        </Routes>
      </Suspense>
      </Layout>
      </ConfirmProvider>
    </ToastProvider>
  )
}

export default App
