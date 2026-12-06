import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button, LoadingBlock } from './ui'
import { UnitRowView, type ReviewProps } from './TranslationUnitEditor'
import { aiError } from '../lib/readingApi'
import { fetchDocument, type DocumentRow } from '../lib/translationApi'

type UnitDocRow = Extract<DocumentRow, { kind: 'unit' }>

const STATUS_LABEL: Record<string, string> = { ia: 'IA', relu: 'relu ✓', 'a-revoir': 'à revoir' }

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
}

/** Lecture côte à côte d'un chapitre, comme l'atelier de traduction de Bibliothèque : le chapitre entier en
 *  deux colonnes, un paragraphe par ligne (même hauteur, un seul défilement), original à gauche, traduction
 *  à droite. Clic sur un paragraphe : ses actions (corriger, relu, nouvelle proposition de l'IA…).
 *  Clavier : ↓/j ↑/k paragraphe suivant/précédent, Entrée ouvrir/fermer, Échap fermer, ←/→ chapitre. */
export function ParallelReader(
  props: Omit<ReviewProps, 'file'> & {
    file: string
    files: { file: string; done: number; units: number }[]
    onFile: (file: string) => void
  },
) {
  const { slug, lang, file, onFile } = props
  const doc = useQuery({
    queryKey: ['translation-document', slug, lang, file],
    queryFn: () => fetchDocument(slug, lang, file),
  })
  const [current, setCurrent] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const rowRefs = useRef(new Map<string, HTMLDivElement>())
  const units = useMemo(
    () => (doc.data?.rows.filter((r): r is UnitDocRow => r.kind === 'unit') ?? []),
    [doc.data],
  )
  const keys = units.map((u) => u.key)
  const done = units.filter((u) => u.translation).length

  useEffect(() => {
    setCurrent(null)
    setOpen(false)
  }, [file])

  useEffect(() => {
    if (current) rowRefs.current.get(current)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [current])

  // Dernières valeurs pour le gestionnaire clavier (installé une seule fois).
  const state = useRef({ keys, current, open, previous: doc.data?.previous, next: doc.data?.next })
  state.current = { keys, current, open, previous: doc.data?.previous, next: doc.data?.next }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (typing(e.target) || e.metaKey || e.ctrlKey || e.altKey) return
      const s = state.current
      const index = s.current ? s.keys.indexOf(s.current) : -1
      if (e.key === 'ArrowDown' || e.key === 'j') {
        const nextKey = s.keys[Math.min(s.keys.length - 1, index + 1)]
        if (nextKey) setCurrent(nextKey)
      } else if (e.key === 'ArrowUp' || e.key === 'k') {
        const prevKey = s.keys[Math.max(0, index - 1)]
        if (prevKey) setCurrent(prevKey)
      } else if (e.key === 'Enter' && s.current) {
        setOpen((o) => !o)
      } else if (e.key === 'Escape') {
        setOpen(false)
      } else if (e.key === 'ArrowRight' && s.next) {
        onFile(s.next)
      } else if (e.key === 'ArrowLeft' && s.previous) {
        onFile(s.previous)
      } else {
        return
      }
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onFile])

  if (doc.isLoading) return <LoadingBlock />
  if (doc.isError) return <p className="text-sm text-red-700">{aiError(doc.error)}</p>
  const data = doc.data!

  return (
    <section aria-label="Lecture côte à côte">
      <div className="sticky top-0 z-10 bg-white/95 backdrop-blur border-b border-slate-200 py-2 mb-2 flex flex-wrap items-center gap-2">
        <Button size="xs" disabled={!data.previous} onClick={() => data.previous && onFile(data.previous)} title="Chapitre précédent (←)">
          ‹
        </Button>
        <select
          aria-label="Chapitre"
          value={file}
          onChange={(e) => onFile(e.target.value)}
          className="border rounded px-2 py-1 text-sm max-w-xs"
        >
          {props.files.map((f) => (
            <option key={f.file} value={f.file}>
              {f.file} ({f.done}/{f.units})
            </option>
          ))}
        </select>
        <Button size="xs" disabled={!data.next} onClick={() => data.next && onFile(data.next)} title="Chapitre suivant (→)">
          ›
        </Button>
        <h3 className="font-semibold">{data.title}</h3>
        <span className="text-xs text-slate-500">
          {done}/{units.length} paragraphes traduits
          {units.length - done > 0 && (
            <>
              {' '}· <span className="px-1 rounded bg-amber-100 text-amber-800">{units.length - done} en VO</span>
            </>
          )}
        </span>
        <span className="text-[11px] text-slate-400 ml-auto">
          Clic : actions · ↓/↑ (j/k) paragraphe · Entrée ouvrir · ←/→ chapitre
        </span>
      </div>
      <div className="grid grid-cols-2 gap-x-6 text-xs text-slate-500 font-medium px-2 mb-1">
        <div>Original ({props.sourceLang})</div>
        <div>Traduction ({lang})</div>
      </div>
      <div>
        {data.rows.map((row, i) =>
          row.kind === 'static' ? (
            <div
              key={`s${i}`}
              className="tex-read px-2 py-1 border-b border-slate-100 text-slate-600 bg-slate-50/60"
              title="Passage non traduit (code, image…), identique dans les deux versions"
              dangerouslySetInnerHTML={{ __html: row.html }}
            />
          ) : (
            <div
              key={row.key}
              ref={(el) => {
                if (el) rowRefs.current.set(row.key, el)
                else rowRefs.current.delete(row.key)
              }}
              className={`border-b border-slate-100 scroll-mt-24 ${current === row.key ? 'ring-2 ring-blue-300 rounded' : ''}`}
            >
              <div
                role="button"
                tabIndex={0}
                aria-label={`Paragraphe ${keys.indexOf(row.key) + 1}`}
                onClick={() => {
                  setOpen(current === row.key ? !open : true)
                  setCurrent(row.key)
                }}
                className="grid grid-cols-2 gap-x-6 px-2 py-1.5 cursor-pointer hover:bg-slate-50"
              >
                <div className="tex-read text-slate-600 min-w-0" dangerouslySetInnerHTML={{ __html: row.source_html }} />
                <div className="min-w-0 relative">
                  {row.translation_html ? (
                    <div
                      className={`tex-read min-w-0 ${row.status === 'a-revoir' ? 'bg-amber-50' : ''}`}
                      dangerouslySetInnerHTML={{ __html: row.translation_html }}
                    />
                  ) : (
                    <div className="tex-read min-w-0 border-l-4 border-amber-400 bg-amber-50 pl-2 text-slate-500 italic">
                      <div className="not-italic text-[11px] font-sans text-amber-800">
                        {row.reason ? `VO · proposition de l'IA écartée : ${row.reason}` : 'VO · pas encore traduit'}
                      </div>
                      <div dangerouslySetInnerHTML={{ __html: row.source_html }} />
                    </div>
                  )}
                  {row.status && (
                    <span
                      className={`absolute top-0 right-0 text-[10px] font-sans px-1 rounded ${
                        row.status === 'relu'
                          ? 'bg-green-100 text-green-800'
                          : row.status === 'a-revoir'
                            ? 'bg-amber-100 text-amber-800'
                            : 'text-slate-400'
                      }`}
                      title={row.model ? `traduit par ${row.model}` : undefined}
                    >
                      {STATUS_LABEL[row.status] ?? row.status}
                    </span>
                  )}
                </div>
              </div>
              {open && current === row.key && (
                <div className="px-2 pb-2">
                  <UnitRowView {...props} file={file} row={row} onSaved={() => (void doc.refetch(), props.onChanged())} />
                </div>
              )}
            </div>
          ),
        )}
      </div>
    </section>
  )
}
