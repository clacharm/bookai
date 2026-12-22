import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github.css'
import { mergeNotes, NoteConflict } from '../lib/noteConflict'
import { MOD_KEY } from '../lib/platform'

export type EditorMode = 'rendu' | 'texte' | 'cote'

const MODES: Array<[EditorMode, string]> = [
  ['rendu', 'Rendu'],
  ['texte', 'Texte'],
  ['cote', 'Côte à côte'],
]

interface Props {
  /** Charge le contenu (rappelé quand `docKey` change). */
  load: () => Promise<string>
  /** Enregistre le contenu. */
  save: (content: string) => Promise<void>
  /** Identité du document : un autre `docKey` recharge l'éditeur. */
  docKey: string
  title?: string
  initialMode?: EditorMode
  /** Ajoute en fin de document une ligne de note datée (zone « À traiter »). */
  quickNote?: boolean
  /** Prévient le parent quand le brouillon diffère de la version enregistrée. */
  onDirtyChange?: (dirty: boolean) => void
  quickNoteContext?: string
  /** Enregistre seul après une courte pause (tablette : l'onglet peut être fermé par le système). */
  autoSave?: boolean
}

const AUTOSAVE_MS = 1000

type Wrap = { before: string; after: string; placeholder: string }

const TOOLS: Array<{ label: string; title: string; wrap?: Wrap; linePrefix?: string }> = [
  { label: 'B', title: 'Gras', wrap: { before: '**', after: '**', placeholder: 'texte' } },
  { label: 'I', title: 'Italique', wrap: { before: '*', after: '*', placeholder: 'texte' } },
  { label: 'H2', title: 'Titre', linePrefix: '## ' },
  { label: '•', title: 'Liste', linePrefix: '- ' },
  { label: '☐', title: 'Tâche', linePrefix: '- [ ] ' },
  { label: '</>', title: 'Code', wrap: { before: '`', after: '`', placeholder: 'code' } },
  { label: '🔗', title: 'Lien', wrap: { before: '[', after: '](https://)', placeholder: 'texte' } },
]

/** Éditeur Markdown : rendu / texte / côte à côte, Ctrl-S, barre d'outils, garde-fou avant fermeture. */
export function MarkdownEditor({ load, save, docKey, title, initialMode = 'cote', quickNote = false, onDirtyChange, quickNoteContext, autoSave = false }: Props) {
  const [mode, setMode] = useState<EditorMode>(initialMode)
  const [saved, setSaved] = useState('')
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [conflict, setConflict] = useState<NoteConflict | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const dirty = draft !== saved

  useEffect(() => {
    onDirtyChange?.(dirty)
  }, [dirty, onDirtyChange])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    setConflict(null)
    load()
      .then((c) => {
        if (cancelled) return
        setSaved(c)
        setDraft(c)
      })
      .catch((e: Error) => !cancelled && setError(`Chargement impossible : ${e.message}`))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- recharge uniquement quand le document change
  }, [docKey])

  const doSave = useCallback(async () => {
    if (!dirty || saving || conflict) return
    setSaving(true)
    setError(null)
    try {
      await save(draft)
      setSaved(draft)
    } catch (e) {
      if (e instanceof NoteConflict) setConflict(e)
      else setError(`Sauvegarde impossible : ${(e as Error).message}`)
    } finally {
      setSaving(false)
    }
  }, [dirty, saving, conflict, save, draft])

  // Après un échec, on ne réessaie qu'à la modification suivante (le brouillon n'a pas changé).
  useEffect(() => {
    if (!autoSave || !dirty || saving || conflict) return
    const timer = window.setTimeout(() => void doSave(), AUTOSAVE_MS)
    const onHide = () => { if (document.visibilityState === 'hidden') void doSave() }
    document.addEventListener('visibilitychange', onHide)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onHide)
    }
  }, [autoSave, dirty, saving, conflict, doSave])

  /** Sortie de conflit : `next` devient le brouillon, comparé à la version du disque. */
  const resolve = (next: string) => {
    if (!conflict) return
    conflict.accept()
    setSaved(conflict.content)
    setDraft(next)
    setConflict(null)
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        void doSave()
      }
    }
    const onUnload = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('beforeunload', onUnload)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('beforeunload', onUnload)
    }
  }, [doSave, dirty])

  const edit = (next: string, selStart: number, selEnd: number) => {
    setDraft(next)
    requestAnimationFrame(() => {
      area.current?.focus()
      area.current?.setSelectionRange(selStart, selEnd)
    })
  }

  const applyTool = (tool: (typeof TOOLS)[number]) => {
    const ta = area.current
    if (!ta) return
    const { selectionStart: s, selectionEnd: e } = ta
    if (tool.wrap) {
      const { before, after, placeholder } = tool.wrap
      const picked = draft.slice(s, e) || placeholder
      edit(draft.slice(0, s) + before + picked + after + draft.slice(e), s + before.length, s + before.length + picked.length)
    } else if (tool.linePrefix) {
      const lineStart = draft.lastIndexOf('\n', s - 1) + 1
      edit(draft.slice(0, lineStart) + tool.linePrefix + draft.slice(lineStart), s + tool.linePrefix.length, e + tool.linePrefix.length)
    }
  }

  const addQuickNote = () => {
    const stamp = new Date().toLocaleDateString('fr-FR')
    const line = `- [ ] (${stamp}) ${quickNoteContext ? quickNoteContext + ' — ' : ''}`
    const marker = '## À traiter'
    const at = draft.indexOf(marker)
    let next: string
    let caret: number
    if (at >= 0) {
      const lineEnd = draft.indexOf('\n', at)
      const insertAt = lineEnd === -1 ? draft.length : lineEnd + 1
      const prefix = lineEnd === -1 ? '\n' : ''
      next = draft.slice(0, insertAt) + prefix + line + '\n' + draft.slice(insertAt)
      caret = insertAt + prefix.length + line.length
    } else {
      next = draft.replace(/\n*$/, '\n') + line + '\n'
      caret = next.length - 1
    }
    if (mode === 'rendu') setMode('cote')
    edit(next, caret, caret)
  }

  const showText = mode !== 'rendu'
  const showRender = mode !== 'texte'

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-slate-200 px-3 py-2 text-sm">
        {title && <span className="font-mono text-xs text-slate-600">{title}</span>}
        {dirty && <span className="text-xs text-amber-600">● modifié</span>}
        <div className="ml-auto flex overflow-hidden rounded border border-slate-300 text-xs">
          {MODES.map(([m, label]) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`px-2 py-1 ${mode === m ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}
            >
              {label}
            </button>
          ))}
        </div>
        {quickNote && (
          <button type="button" onClick={addQuickNote} className="rounded bg-slate-100 px-2 py-1 text-xs hover:bg-slate-200">
            ＋ Note
          </button>
        )}
        <button
          type="button"
          onClick={() => void doSave()}
          disabled={!dirty || saving || !!conflict}
          title={`${MOD_KEY} + S`}
          className={`rounded px-2 py-1 text-xs ${
            dirty && !saving && !conflict ? 'bg-green-600 text-white hover:bg-green-700' : 'cursor-not-allowed bg-slate-200 text-slate-400'
          }`}
        >
          {saving ? 'Sauvegarde…' : '💾 Sauvegarder'}
        </button>
      </div>

      {showText && (
        <div className="flex shrink-0 gap-1 border-b border-slate-100 bg-slate-50 px-3 py-1">
          {TOOLS.map((t) => (
            <button
              key={t.label}
              type="button"
              title={t.title}
              onClick={() => applyTool(t)}
              className="min-w-7 rounded px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-200"
            >
              {t.label}
            </button>
          ))}
        </div>
      )}

      {error && <div className="m-3 rounded border border-red-300 bg-red-50 p-2 text-sm text-red-700">{error}</div>}
      {conflict && (
        <div role="alert" className="m-3 max-h-[60%] shrink-0 overflow-y-auto rounded border border-amber-400 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-semibold">Cette note a été modifiée ailleurs (autre appareil, autre fenêtre ou IA).</p>
          <p className="mt-1">Rien n’a été écrasé. « Réunir » part de l’autre version et y ajoute vos nouvelles lignes ; vos suppressions ne sont pas reprises.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className="rounded bg-green-600 px-3 py-1.5 text-white" onClick={() => resolve(mergeNotes(saved, draft, conflict.content))}>Réunir les deux</button>
            <button type="button" className="rounded border border-amber-400 px-3 py-1.5" onClick={() => resolve(draft)}>Garder la mienne</button>
            <button type="button" className="rounded border border-amber-400 px-3 py-1.5" onClick={() => resolve(conflict.content)}>Prendre l’autre</button>
          </div>
          <details className="mt-2">
            <summary className="cursor-pointer">Voir l’autre version</summary>
            <pre className="mt-1 whitespace-pre-wrap text-xs">{conflict.content || '(note supprimée)'}</pre>
          </details>
        </div>
      )}
      {loading ? (
        <p className="p-6 text-slate-500">Chargement…</p>
      ) : (
        <div className="flex min-h-0 flex-1">
          {showText && (
            <textarea
              ref={area}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              spellCheck
              lang="fr"
              className={`h-full resize-none bg-slate-50 p-4 font-mono text-sm outline-none ${
                showRender ? 'w-1/2 border-r border-slate-200' : 'w-full'
              }`}
            />
          )}
          {showRender && (
            <div className={`min-w-0 overflow-y-auto ${showText ? 'w-1/2' : 'w-full'}`}>
              <article className="prose prose-slate max-w-3xl px-6 py-4">
                <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
                  {draft}
                </ReactMarkdown>
              </article>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
