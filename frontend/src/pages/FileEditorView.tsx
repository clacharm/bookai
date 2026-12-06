import { useCallback, useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { fetchFileRaw, writeFileRaw } from '../lib/api'
import { LatexWorkbench } from '../components/LatexWorkbench'
import { useToast } from '../hooks/useToast'
import { LoadingBlock } from '../components/ui'

/** I8 (v0.16) : édition d'un fichier LaTeX du livre (`.tex`, `.sty`, `.cls`,
 *  `.bib`) dans l'éditeur avec coloration et palette des commandes du style.
 *  Route : `/projects/:slug/edit?file=chemin/relatif`. */
export default function FileEditorView() {
  const { slug } = useParams<{ slug: string }>()
  const [searchParams] = useSearchParams()
  const file = searchParams.get('file') ?? ''
  const lineParam = Number(searchParams.get('line') ?? '')
  const initialLine = Number.isFinite(lineParam) && lineParam > 0 ? lineParam : undefined
  const toast = useToast()

  const [content, setContent] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!slug || !file) return
    setContent(null)
    setError(null)
    fetchFileRaw(slug, file)
      .then((c) => {
        setContent(c)
        setDraft(c)
      })
      .catch((e: Error) => setError(e.message))
  }, [slug, file])

  const dirty = content !== null && draft !== content

  // Garde-fou : quitter l'onglet avec des modifications non enregistrées.
  useEffect(() => {
    if (!dirty) return
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault()
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  const save = useCallback(async () => {
    if (!slug || !file || !dirty || saving) return
    setSaving(true)
    try {
      await writeFileRaw(slug, file, draft)
      setContent(draft)
      toast.success(`${file} enregistré`)
    } catch (e) {
      toast.error(`Enregistrement échoué : ${(e as Error).message}`)
    } finally {
      setSaving(false)
    }
  }, [slug, file, dirty, saving, draft, toast])

  if (!slug) return null

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div className="px-4 py-2 border-b border-slate-200 bg-white flex items-center justify-between gap-3 shrink-0">
        <div className="text-sm min-w-0 flex items-center gap-2">
          <Link to={`/projects/${slug}`} className="text-blue-600 hover:underline shrink-0">
            ← {slug}
          </Link>
          <span className="text-slate-300">/</span>
          <span className="font-mono text-slate-700 truncate" title={file}>
            {file || '(aucun fichier)'}
          </span>
          {dirty && <span className="text-amber-600 text-xs shrink-0">● modifié</span>}
        </div>
        <div className="flex gap-2 shrink-0">
          {file.endsWith('.tex') && (
            <Link
              to={`/projects/${slug}/correct?file=${encodeURIComponent(file)}`}
              className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200"
              title="Ouvrir ce fichier dans la vue Correction"
            >
              ✓ Corriger
            </Link>
          )}
          <button
            type="button"
            onClick={() => setDraft(content ?? '')}
            disabled={!dirty || saving}
            className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40"
          >
            Annuler
          </button>
          <button
            type="button"
            onClick={() => void save()}
            disabled={!dirty || saving}
            className={
              'text-xs px-2 py-1 rounded ' +
              (!dirty || saving
                ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                : 'bg-green-600 text-white hover:bg-green-700')
            }
          >
            {saving ? 'Enregistrement…' : '💾 Enregistrer'}
          </button>
        </div>
      </div>

      {error && (
        <div className="m-4 p-3 rounded border border-red-300 bg-red-50 text-red-700 text-sm">{error}</div>
      )}
      {!error && !file && (
        <p className="p-6 text-sm text-slate-500">
          Aucun fichier indiqué. Ouvrez un fichier depuis la page du livre ou la page Apparence.
        </p>
      )}
      {!error && file && content === null && <LoadingBlock className="p-6" />}
      {!error && file && content !== null && (
        <div className="flex-1 min-h-0">
          <LatexWorkbench
            value={draft}
            onChange={setDraft}
            onSave={() => void save()}
            slug={slug}
            spellcheckPath={file.endsWith('.tex') ? file : undefined}
            initialLine={initialLine}
            checkStructure={file.endsWith('.tex')}
            autoFocus
          />
        </div>
      )}
    </div>
  )
}
