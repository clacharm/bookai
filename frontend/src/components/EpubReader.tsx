import ePub, { type Book, type Rendition } from 'epubjs'
import { useEffect, useRef, useState } from 'react'

interface TocItem {
  label: string
  href: string
}

type Flow = 'paginated' | 'scrolled-doc'

/** Lecteur EPUB (epubjs) : pages ou défilement, boutons Précédent/Suivant, sommaire, touches ← → ↑ ↓. */
export function EpubReader({ url }: { url: string }) {
  const viewer = useRef<HTMLDivElement>(null)
  const rendition = useRef<Rendition | null>(null)
  const [toc, setToc] = useState<TocItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flow, setFlow] = useState<Flow>('paginated')
  const [chapter, setChapter] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [atStart, setAtStart] = useState(true)
  const [atEnd, setAtEnd] = useState(false)
  const flowRef = useRef<Flow>(flow)

  useEffect(() => {
    const container = viewer.current
    if (!container) return
    let book: Book | null = null
    let cancelled = false
    const turn = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight' || e.key === 'PageDown' || (e.key === ' ' && !e.shiftKey)) {
        if (flowRef.current === 'paginated') {
          e.preventDefault()
          void rendition.current?.next()
        }
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp' || (e.key === ' ' && e.shiftKey)) {
        if (flowRef.current === 'paginated') {
          e.preventDefault()
          void rendition.current?.prev()
        }
      }
    }
    ;(async () => {
      try {
        const res = await fetch(url)
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = await res.arrayBuffer()
        if (cancelled) return
        book = ePub(data)
        const r = book.renderTo(container, {
          width: '100%',
          height: '100%',
          flow: flowRef.current,
          spread: 'none',
        })
        rendition.current = r
        r.on('keyup', turn) // les touches pressées dans le texte du livre (cadre séparé)
        r.on('relocated', (loc: { start: { cfi: string; href: string; index: number }; atStart?: boolean; atEnd?: boolean }) => {
          setAtStart(Boolean(loc.atStart))
          setAtEnd(Boolean(loc.atEnd))
          const pct = book?.locations.length() ? book.locations.percentageFromCfi(loc.start.cfi) : null
          setProgress(pct)
          const section = book?.navigation?.get(loc.start.href)
          if (section) setChapter(section.label.trim())
        })
        await r.display()
        const nav = await book.loaded.navigation
        if (!cancelled) setToc(nav.toc.map((t) => ({ label: t.label.trim(), href: t.href })))
        // Calcul des positions en tâche de fond : donne le pourcentage de lecture
        await book.ready
        await book.locations.generate(1600)
      } catch (e) {
        if (!cancelled) setError((e as Error).message)
      }
    })()
    window.addEventListener('keyup', turn)
    return () => {
      cancelled = true
      window.removeEventListener('keyup', turn)
      rendition.current = null
      book?.destroy()
    }
  }, [url])

  const changeFlow = (next: Flow) => {
    flowRef.current = next
    setFlow(next)
    rendition.current?.flow(next)
  }

  if (error) return <p className="p-6 text-red-600">Lecture de l'EPUB impossible : {error}</p>

  const btn =
    'rounded border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 enabled:hover:bg-slate-100 disabled:opacity-40'
  return (
    <div className="flex h-full">
      <nav className="w-64 shrink-0 overflow-y-auto border-r border-slate-200 bg-white p-3 text-sm">
        <h3 className="mb-2 text-xs font-semibold uppercase text-slate-500">Sommaire</h3>
        {toc.map((t) => (
          <button
            key={t.href}
            type="button"
            onClick={() => void rendition.current?.display(t.href)}
            className="block w-full truncate rounded px-2 py-1 text-left hover:bg-slate-100"
            title={t.label}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <div className="flex min-w-0 flex-1 flex-col bg-white">
        <div ref={viewer} className="mx-auto min-h-0 w-full max-w-3xl flex-1" />
        <div className="flex shrink-0 items-center gap-3 border-t border-slate-200 bg-slate-50 px-4 py-2">
          <button type="button" className={btn} disabled={atStart} onClick={() => void rendition.current?.prev()}>
            ◀ Précédent
          </button>
          <button type="button" className={btn} disabled={atEnd} onClick={() => void rendition.current?.next()}>
            Suivant ▶
          </button>
          <span className="min-w-0 flex-1 truncate text-center text-xs text-slate-500">
            {chapter}
            {progress !== null && ` — ${Math.round(progress * 100)} %`}
          </span>
          <div className="flex overflow-hidden rounded border border-slate-300 text-xs">
            {(
              [
                ['paginated', 'Pages'],
                ['scrolled-doc', 'Défilement'],
              ] as const
            ).map(([f, label]) => (
              <button
                key={f}
                type="button"
                onClick={() => changeFlow(f)}
                className={`px-3 py-1.5 ${flow === f ? 'bg-slate-900 text-white' : 'bg-white hover:bg-slate-100'}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
