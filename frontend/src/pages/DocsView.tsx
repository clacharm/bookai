import { useCallback, useEffect, useMemo } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'

import { MarkdownEditor } from '../components/MarkdownEditor'
import { fetchFileRaw, writeFileRaw, type TexFileInfo } from '../lib/api'
import { useMdFiles } from '../hooks/useMdFiles'

export default function DocsView() {
  const { slug } = useParams<{ slug: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const currentPath = searchParams.get('file') ?? ''

  const { data: files, isLoading: filesLoading } = useMdFiles(slug)

  const loadDoc = useCallback(() => fetchFileRaw(slug!, currentPath), [slug, currentPath])
  const saveDoc = useCallback((c: string) => writeFileRaw(slug!, currentPath, c).then(() => undefined), [slug, currentPath])

  // Auto-selection du premier fichier si rien n'est selectionne
  useEffect(() => {
    if (!currentPath && files && files.length > 0) {
      const preferred =
        files.find((f) =>
          /^(README|CLAUDE)\.md$/i.test(f.path.split('/').pop() ?? ''),
        ) ?? files[0]
      if (preferred) {
        setSearchParams({ file: preferred.path }, { replace: true })
      }
    }
  }, [files, currentPath, setSearchParams])

  // Groupement par sous-dossier
  const grouped = useMemo(() => {
    if (!files) return new Map<string, TexFileInfo[]>()
    const m = new Map<string, TexFileInfo[]>()
    for (const f of files) {
      const parts = f.path.split('/')
      const dir = parts.length > 1 ? parts.slice(0, -1).join('/') : '(racine)'
      if (!m.has(dir)) m.set(dir, [])
      m.get(dir)!.push(f)
    }
    return m
  }, [files])

  if (!slug) {
    return <div className="p-8 text-red-600">slug manquant</div>
  }

  return (
    <div className="flex-1 min-h-0 flex">
      {/* Sidebar */}
      <aside className="w-72 shrink-0 border-r border-slate-200 bg-slate-50 overflow-y-auto">
        <div className="px-3 py-2 border-b border-slate-200 bg-white sticky top-0">
          <Link
            to={`/projects/${slug}`}
            className="text-xs text-blue-600 hover:underline"
          >
            ← {slug}
          </Link>
          <h2 className="text-sm font-semibold mt-1">📚 Documentation</h2>
        </div>
        {filesLoading && (
          <p className="p-3 text-xs text-slate-500">Chargement…</p>
        )}
        {!filesLoading && files && files.length === 0 && (
          <p className="p-3 text-xs text-slate-500">Aucun fichier .md.</p>
        )}
        <div className="p-2 space-y-3">
          {Array.from(grouped.entries()).map(([dir, dirFiles]) => (
            <div key={dir}>
              <div className="text-[10px] uppercase tracking-wider text-slate-500 px-2 mb-1 font-medium">
                {dir}
              </div>
              <ul className="space-y-0.5">
                {dirFiles.map((f) => {
                  const isActive = currentPath === f.path
                  const name = f.path.split('/').pop()
                  return (
                    <li key={f.path}>
                      <button
                        type="button"
                        onClick={() => setSearchParams({ file: f.path })}
                        className={
                          'w-full text-left px-2 py-1 rounded text-sm font-mono truncate ' +
                          (isActive
                            ? 'bg-blue-100 text-blue-900 font-semibold'
                            : 'hover:bg-slate-200 text-slate-700')
                        }
                        title={f.path}
                      >
                        {name}
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          ))}
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 min-w-0 bg-white">
        {currentPath ? (
          <MarkdownEditor
            docKey={`${slug}:${currentPath}`}
            title={currentPath}
            initialMode="rendu"
            load={loadDoc}
            save={saveDoc}
          />
        ) : (
          <p className="p-6 text-slate-500">(aucun fichier)</p>
        )}
      </main>
    </div>
  )
}
