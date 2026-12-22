import ePub, { type Book, type Rendition } from 'epubjs'
import { useEffect, useRef, useState } from 'react'
import { readPosition, swipeDirection, writePosition, type TouchStart } from '../lib/readingMode'

interface TocItem {
  label: string
  href: string
}

type Flow = 'paginated' | 'scrolled-doc'

/** Lecteur EPUB (epubjs) : pages ou défilement, boutons Précédent/Suivant, sommaire, touches ← → ↑ ↓. */
export function EpubReader({ url, reading = false }: { url: string; /** Mode lecture (tablette) : sommaire replié. */ reading?: boolean }) {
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
  const finger = useRef<TouchStart | null>(null)
  const turnPage = (way: -1 | 1) => void (way > 0 ? rendition.current?.next() : rendition.current?.prev())
  const [tocOpen, setTocOpen] = useState(false)

  useEffect(() => {
    const container = viewer.current
    if (!container) return
    let book: Book | null = null
    let cancelled = false
    let positioned = false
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
          if (positioned) writePosition(url, loc.start.cfi)
          setAtStart(Boolean(loc.atStart))
          setAtEnd(Boolean(loc.atEnd))
          const pct = book?.locations.length() ? book.locations.percentageFromCfi(loc.start.cfi) : null
          setProgress(pct)
          const section = book?.navigation?.get(loc.start.href)
          if (section) setChapter(section.label.trim())
        })
        // Reprise à la dernière position ; début du livre si elle n'existe plus (EPUB régénéré).
        const last = readPosition(url)
        try {
          await r.display(last ?? undefined)
        } catch {
          await r.display()
        }
        positioned = true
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
    // epubjs ne suit que la taille de la fenêtre : recaler les pages quand le volet change
    // de largeur (notes ouvertes ou fermées).
    let size = `${container.clientWidth}x${container.clientHeight}`
    let timer: number | undefined
    const observer = new ResizeObserver(() => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        const { clientWidth: w, clientHeight: h } = container
        if (!positioned || !w || !h || size === `${w}x${h}`) return
        size = `${w}x${h}`
        rendition.current?.resize(w, h)
      }, 150)
    })
    observer.observe(container)
    return () => {
      observer.disconnect()
      window.clearTimeout(timer)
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
      <nav className={`${reading && !tocOpen ? 'hidden' : ''} w-64 shrink-0 overflow-y-auto border-r border-slate-200 bg-white p-3 text-sm`}>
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
        <div className="relative min-h-0 flex-1">
          <div ref={viewer} className="mx-auto h-full w-full max-w-3xl" />
          {/* Safari ne transmet pas les gestes faits dans le cadre du livre (isolé, sans scripts) :
              toucher ou balayer un bord tourne la page. */}
          {reading && flow === 'paginated' && ([-1, 1] as const).map((way) => (
            <button
              key={way}
              type="button"
              tabIndex={-1}
              aria-label={way > 0 ? 'Bord droit : page suivante' : 'Bord gauche : page précédente'}
              className={`absolute inset-y-0 w-[12%] opacity-0 ${way > 0 ? 'right-0' : 'left-0'}`}
              onClick={() => turnPage(way)}
              onTouchStart={(e) => {
                const t = e.touches[0]
                finger.current = e.touches.length === 1 && t ? { x: t.clientX, y: t.clientY, at: Date.now() } : null
              }}
              onTouchEnd={(e) => {
                const start = finger.current
                const t = e.changedTouches[0]
                finger.current = null
                const swipe = start && t ? swipeDirection(start, t.clientX, t.clientY) : 0
                if (swipe) turnPage(swipe)
              }}
            />
          ))}
        </div>
        <div className="flex shrink-0 items-center gap-3 border-t border-slate-200 bg-slate-50 px-4 py-2">
          {reading && (
            <button type="button" className={btn} aria-pressed={tocOpen} aria-label="Sommaire" onClick={() => setTocOpen((v) => !v)}>
              ☰
            </button>
          )}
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
