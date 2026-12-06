import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github.css'

import {
  createSharedFile,
  deleteSharedFile,
  fetchSharedFileRaw,
  writeSharedFileRaw,
  type TexFileInfo,
} from '../lib/api'
import { useSharedFiles } from '../hooks/useSharedFiles'
import { LatexWorkbench } from '../components/LatexWorkbench'
import { useConfirm } from '../hooks/useConfirm'

function categoryOf(path: string): string {
  const ext = path.split('.').pop()?.toLowerCase() ?? ''
  if (['sty', 'cls', 'cfg'].includes(ext)) return 'Styles LaTeX'
  if (ext === 'bib') return 'Bibliographies'
  if (ext === 'md') return 'Modèles Markdown'
  if (ext === 'tex') return 'Snippets TeX'
  if (['toml', 'yaml', 'yml'].includes(ext)) return 'Configs'
  return 'Autres'
}

export default function SharedLibrary() {
  const [searchParams, setSearchParams] = useSearchParams()
  const currentPath = searchParams.get('file') ?? ''
  const qc = useQueryClient()
  const confirm = useConfirm()

  const { data: files, isLoading, refetch } = useSharedFiles()
  const [content, setContent] = useState('')
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(false)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  // Auto-selection du premier fichier
  useEffect(() => {
    if (!currentPath && files && files.length > 0) {
      setSearchParams({ file: files[0]!.path }, { replace: true })
    }
  }, [files, currentPath, setSearchParams])

  // Chargement du contenu
  useEffect(() => {
    if (!currentPath) return
    setLoading(true)
    setErrorMsg(null)
    fetchSharedFileRaw(currentPath)
      .then((c) => {
        setContent(c)
        setDraft(c)
        setEditing(false)
      })
      .catch((e: Error) => setErrorMsg(e.message))
      .finally(() => setLoading(false))
  }, [currentPath])

  const grouped = useMemo(() => {
    if (!files) return new Map<string, TexFileInfo[]>()
    const m = new Map<string, TexFileInfo[]>()
    for (const f of files) {
      const cat = categoryOf(f.path)
      if (!m.has(cat)) m.set(cat, [])
      m.get(cat)!.push(f)
    }
    return m
  }, [files])

  const handleSave = async () => {
    if (!currentPath) return
    setSaving(true)
    try {
      await writeSharedFileRaw(currentPath, draft)
      setContent(draft)
      setEditing(false)
    } catch (e) {
      setErrorMsg((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  const handleCreate = async () => {
    const path = prompt(
      'Nom du nouveau fichier (relatif à _shared/, ex: vocabulaire.txt)',
    )
    if (!path) return
    try {
      await createSharedFile(path, '')
      qc.invalidateQueries({ queryKey: ['shared-files'] })
      refetch()
      setSearchParams({ file: path })
    } catch (e) {
      setErrorMsg((e as Error).message)
    }
  }

  const handleDelete = async () => {
    if (!currentPath) return
    const ok = await confirm({
      title: `Supprimer ${currentPath} ?`,
      message: 'Le fichier sera supprimé de _shared, pour tous les livres qui l’utilisent. Action irréversible.',
      confirmLabel: 'Supprimer',
      danger: true,
    })
    if (!ok) return
    try {
      await deleteSharedFile(currentPath)
      qc.invalidateQueries({ queryKey: ['shared-files'] })
      refetch()
      setSearchParams({})
    } catch (e) {
      setErrorMsg((e as Error).message)
    }
  }

  const isMarkdown = currentPath.endsWith('.md')

  return (
    <div className="flex-1 min-h-0 flex">
      {/* Sidebar */}
      <aside className="w-72 shrink-0 border-r border-slate-200 bg-slate-50 overflow-y-auto">
        <div className="px-3 py-2 border-b border-slate-200 bg-white sticky top-0">
          <Link to="/projects" className="text-xs text-blue-600 hover:underline">
            ← Dashboard
          </Link>
          <div className="flex items-center justify-between mt-1">
            <h2 className="text-sm font-semibold">📚 Bibliothèque _shared</h2>
            <button
              type="button"
              onClick={handleCreate}
              className="text-xs px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 hover:bg-blue-100"
              title="Nouveau fichier"
            >
              + Nouveau
            </button>
          </div>
          <Link to="/socle" className="text-xs text-slate-500 hover:underline" title="Commiter et pousser _shared avec le socle">
            🗄️ Versionné par le socle →
          </Link>
        </div>
        {isLoading && <p className="p-3 text-xs text-slate-500">Chargement…</p>}
        {!isLoading && files && files.length === 0 && (
          <p className="p-3 text-xs text-slate-500">
            Aucun fichier. _shared/ peut etre absent ou vide.
          </p>
        )}
        <div className="p-2 space-y-3">
          {Array.from(grouped.entries()).map(([cat, catFiles]) => (
            <div key={cat}>
              <div className="text-[10px] uppercase tracking-wider text-slate-500 px-2 mb-1 font-medium">
                {cat}
              </div>
              <ul className="space-y-0.5">
                {catFiles.map((f) => {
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
      <main className="flex-1 min-w-0 flex flex-col bg-white">
        <div className="px-4 py-2 border-b border-slate-200 flex items-center justify-between shrink-0">
          <div className="text-sm">
            <span className="font-mono text-slate-700">
              {currentPath || '(aucun fichier)'}
            </span>
            {editing && (
              <span className="ml-2 text-amber-600 text-xs">● modifié</span>
            )}
          </div>
          <div className="flex gap-2">
            {!editing && currentPath && (
              <>
                <button
                  type="button"
                  onClick={() => setEditing(true)}
                  className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200"
                >
                  ✏️ Éditer
                </button>
                <button
                  type="button"
                  onClick={handleDelete}
                  className="text-xs px-2 py-1 rounded bg-red-50 text-red-700 hover:bg-red-100 border border-red-200"
                  title="Supprimer ce fichier"
                >
                  🗑
                </button>
              </>
            )}
            {editing && (
              <>
                <button
                  type="button"
                  onClick={handleSave}
                  disabled={saving || draft === content}
                  className={
                    'text-xs px-2 py-1 rounded ' +
                    (saving || draft === content
                      ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                      : 'bg-green-600 text-white hover:bg-green-700')
                  }
                >
                  {saving ? 'Sauvegarde…' : '💾 Sauvegarder'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDraft(content)
                    setEditing(false)
                  }}
                  className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200"
                >
                  ✕ Annuler
                </button>
              </>
            )}
          </div>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto">
          {errorMsg && (
            <div className="m-4 p-3 rounded border border-red-300 bg-red-50 text-red-700 text-sm">
              {errorMsg}
            </div>
          )}
          {loading && <p className="p-6 text-slate-500">Chargement…</p>}
          {!loading && currentPath && !editing &&
            (isMarkdown ? (
              <article className="prose prose-slate max-w-3xl px-6 py-4">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  rehypePlugins={[rehypeHighlight]}
                >
                  {content}
                </ReactMarkdown>
              </article>
            ) : (
              <pre className="p-4 font-mono text-xs whitespace-pre-wrap">
                {content}
              </pre>
            ))}
          {!loading && editing && isMarkdown && (
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="w-full h-full p-4 font-mono text-sm bg-slate-50 border-0 outline-none resize-none"
              spellCheck={false}
            />
          )}
          {/* I8 (v0.16) : .sty/.cls/.tex/.bib… dans l'éditeur LaTeX, palette des
              commandes définies par les styles de _shared. */}
          {!loading && editing && !isMarkdown && (
            <LatexWorkbench
              value={draft}
              onChange={setDraft}
              onSave={draft !== content && !saving ? () => void handleSave() : undefined}
              shared
              autoFocus
            />
          )}
        </div>
      </main>
    </div>
  )
}
