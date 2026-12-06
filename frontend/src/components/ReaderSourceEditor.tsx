import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { fetchFileRaw, writeFileRaw } from '../lib/api'
import { LatexWorkbench } from './LatexWorkbench'
import { useToast } from '../hooks/useToast'
import { LoadingBlock } from './ui'

/** Panneau « Source LaTeX » du lecteur : le fichier de la page lue, dans l'éditeur
 *  (coloration, contrôle des accolades et des environnements, orthographe),
 *  enregistré par Ctrl-S ou le bouton, puis recompilé par le parent (`onSaved`).
 *
 *  `line` : ligne à montrer (SyncTeX, page lue) ; ignorée tant que le fichier
 *  est modifié, pour ne pas déplacer le curseur sous les doigts.
 *  `reloadKey` : le fichier a pu changer sur le disque (note appliquée, autre
 *  éditeur) ; il est relu s'il n'est pas modifié ici. */
export function ReaderSourceEditor({ slug, path, line, reloadKey, onDirty, onSaved, onClose, status, onCursorLine, onViewLine, reveal, tools }: {
  slug: string
  path: string
  line?: number
  reloadKey: number
  onDirty: (dirty: boolean) => void
  onSaved: (path: string) => void
  /** Replier le volet (absent dans une fenêtre détachée). */
  onClose?: () => void
  /** Bandeau d'état fourni par le parent (compilation en cours, réussie, échouée). */
  status?: ReactNode
  /** Synchronisation avec le PDF. */
  onCursorLine?: (line: number) => void
  onViewLine?: (line: number) => void
  reveal?: { line: number; select: boolean; nonce: number } | null
  /** Boutons ajoutés dans l'en-tête (détacher / rattacher le volet). */
  tools?: ReactNode
}) {
  const toast = useToast()
  const [content, setContent] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [stale, setStale] = useState(false)
  const dirty = content !== null && draft !== content
  const dirtyRef = useRef(dirty)
  dirtyRef.current = dirty

  useEffect(() => { onDirty(dirty) }, [dirty, onDirty])
  useEffect(() => () => onDirty(false), [onDirty])

  // Chargement, puis relecture quand le fichier a pu changer sur le disque.
  const [reads, setReads] = useState(0)
  const firstLoad = useRef(true)
  const forced = useRef(false)
  useEffect(() => {
    if (!firstLoad.current && !forced.current && dirtyRef.current) { setStale(true); return }
    firstLoad.current = false
    forced.current = false
    let active = true
    fetchFileRaw(slug, path)
      .then(c => { if (active) { setContent(c); setDraft(c); setStale(false); setError(null) } })
      .catch((e: Error) => { if (active) setError(e.message) })
    return () => { active = false }
  }, [slug, path, reloadKey, reads])
  const reread = () => { forced.current = true; setReads(n => n + 1) }

  // Garde-fou : quitter la page avec des modifications non enregistrées.
  useEffect(() => {
    if (!dirty) return
    const handler = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  const save = useCallback(async () => {
    if (!dirty || saving) return
    setSaving(true)
    try {
      await writeFileRaw(slug, path, draft)
      setContent(draft)
      setStale(false)
      onSaved(path)
    } catch (e) {
      toast.error(`Enregistrement échoué : ${(e as Error).message}`)
    } finally {
      setSaving(false)
    }
  }, [dirty, saving, slug, path, draft, onSaved, toast])

  return <div className="flex h-full min-h-0 flex-col bg-white">
    <div className="flex items-center gap-2 border-b border-slate-200 px-3 py-1.5 text-xs">
      <span className="truncate font-mono text-slate-700" title={path}>{path}</span>
      {dirty && <span className="shrink-0 text-amber-600">● modifié</span>}
      <span className="ml-auto flex shrink-0 gap-1">
        <button type="button" onClick={() => setDraft(content ?? '')} disabled={!dirty || saving}
          className="rounded bg-slate-100 px-2 py-1 hover:bg-slate-200 disabled:opacity-40">Annuler</button>
        <button type="button" onClick={() => void save()} disabled={!dirty || saving} title="Ctrl-S / Cmd-S"
          className={`rounded px-2 py-1 ${!dirty || saving ? 'bg-slate-200 text-slate-400' : 'bg-green-600 text-white hover:bg-green-700'}`}>
          {saving ? 'Enregistrement…' : '💾 Enregistrer'}
        </button>
        {tools}
        {onClose && <button type="button" onClick={onClose} aria-label="Replier la source" title="Replier la source"
          className="rounded px-2 py-1 hover:bg-slate-100">⟨</button>}
      </span>
    </div>
    {stale && <p role="status" className="flex items-center gap-2 bg-amber-50 px-3 py-1 text-xs text-amber-800">
      <span>Le fichier a changé sur le disque (note appliquée ?) : enregistrer écraserait cette version.</span>
      <button type="button" onClick={reread} className="ml-auto shrink-0 underline">Relire le fichier (abandonner mes modifications)</button>
    </p>}
    {status}
    {error ? <p role="alert" className="p-3 text-sm text-red-700">{error}</p>
      : content === null ? <LoadingBlock className="p-6" />
        : <LatexWorkbench
            className="min-h-0 flex-1"
            value={draft}
            onChange={setDraft}
            onSave={() => void save()}
            slug={slug}
            spellcheckPath={path}
            initialLine={dirty ? undefined : line}
            checkStructure
            compact
            onCursorLine={onCursorLine}
            onViewLine={onViewLine}
            reveal={reveal}
          />}
  </div>
}
