import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router'
import { getDocument, type PDFDocumentProxy } from 'pdfjs-dist'
import { ReadingPdf } from '../components/ReadingPdf'
import { Button, LoadingBlock } from '../components/ui'
import { openPdf, pdfUrl } from '../lib/api'
import { aiError } from '../lib/readingApi'
import { fetchCompare, matchPage, type Anchor, type CompareSection, type Side } from '../lib/translationApi'

/** Page physique de chaque destination nommée (ancre hyperref) d'un PDF. */
async function pagesOf(url: string, sections: CompareSection[]): Promise<Map<string, number>> {
  const task = getDocument({ url })
  const pdf: PDFDocumentProxy = await task.promise
  const out = new Map<string, number>()
  try {
    for (const s of sections) {
      const dest = await pdf.getDestination(s.anchor).catch(() => null)
      const ref = dest?.[0]
      if (ref && typeof ref === 'object') {
        try {
          out.set(s.label, (await pdf.getPageIndex(ref as Parameters<PDFDocumentProxy['getPageIndex']>[0])) + 1)
        } catch {
          // destination sans page : ignorée
        }
      }
    }
  } finally {
    void task.destroy()
  }
  return out
}

/** Comparer l'original et la traduction : deux PDF côte à côte, alignés section par section (\label communs). */
export default function CompareView() {
  const { slug } = useParams<{ slug: string }>()
  const [params] = useSearchParams()
  const lang = params.get('lang') || 'fr'
  const info = useQuery({ queryKey: ['translation-compare', slug, lang], queryFn: () => fetchCompare(slug!, lang), enabled: !!slug })
  const [pages, setPages] = useState({ original: 1, translated: 1 })
  const [linked, setLinked] = useState(true)
  const [anchors, setAnchors] = useState<Anchor[]>([])
  const [totals, setTotals] = useState({ original: 0, translated: 0 })
  const [alignError, setAlignError] = useState<string | null>(null)
  const leader = useRef<Side>('original')
  const stamp = info.dataUpdatedAt // nouvelle URL après recompilation : le PDF n'est pas repris du cache

  const urls = useMemo(() => {
    if (!slug || !info.data) return null
    const u = (p: string) => `${pdfUrl(slug, p)}&v=${stamp}`
    return { original: u(info.data.original.pdf), translated: u(info.data.translated.pdf) }
  }, [slug, info.data, stamp])

  useEffect(() => {
    const data = info.data
    if (!data || !urls || !data.original.exists || !data.translated.exists) return
    let active = true
    const translatedTitles = new Map(data.translated.sections.map((s) => [s.label, s.title]))
    const common = data.original.sections.filter((s) => translatedTitles.has(s.label))
    Promise.all([
      pagesOf(urls.original, common),
      pagesOf(urls.translated, data.translated.sections.filter((s) => common.some((c) => c.label === s.label))),
    ])
      .then(([left, right]) => {
        if (!active) return
        const list: Anchor[] = []
        for (const s of common) {
          const o = left.get(s.label)
          const t = right.get(s.label)
          // ordre croissant des deux côtés : une étiquette déplacée ne casse pas l'alignement
          if (o && t && (!list.length || (o >= list[list.length - 1]!.original && t >= list[list.length - 1]!.translated))) {
            list.push({ label: s.label, title: translatedTitles.get(s.label) || s.title, original: o, translated: t })
          }
        }
        setAnchors(list)
      })
      .catch((e) => active && setAlignError(aiError(e)))
    Promise.all([getDocument({ url: urls.original }).promise, getDocument({ url: urls.translated }).promise])
      .then(([a, b]) => {
        if (active) setTotals({ original: a.numPages, translated: b.numPages })
        void a.destroy()
        void b.destroy()
      })
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [info.data, urls])

  const turn = (side: Side, page: number) => {
    setPages((cur) => {
      const next = { ...cur, [side]: page }
      if (linked && leader.current === side) {
        const other: Side = side === 'original' ? 'translated' : 'original'
        next[other] = matchPage(anchors, side, page, totals[other])
      }
      return next
    })
  }
  const jump = (label: string) => {
    const a = anchors.find((x) => x.label === label)
    if (a) setPages({ original: a.original, translated: a.translated })
  }
  const current = [...anchors].reverse().find((a) => a.original <= pages.original)

  if (!slug) return null
  if (info.isLoading) return <LoadingBlock />
  if (info.isError) return <p className="p-6 text-red-700">{aiError(info.error)}</p>
  const data = info.data!
  const pane = (side: Side, label: string) => {
    const doc = data[side]
    return (
      <div
        className="min-h-0 min-w-0 flex flex-col border border-slate-200 rounded overflow-hidden bg-slate-100"
        onPointerDownCapture={() => (leader.current = side)}
        onWheelCapture={() => (leader.current = side)}
        onMouseEnter={() => (leader.current = side)}
      >
        <div className="flex items-center gap-2 px-2 py-1 text-xs bg-white border-b border-slate-200">
          <b>{label}</b>
          <code>{doc.pdf}</code>
          {doc.exists && (
            <button type="button" className="ml-auto underline" onClick={() => void openPdf(slug, doc.pdf)}>
              ouvrir à part
            </button>
          )}
        </div>
        <div className="flex-1 min-h-0">
          {doc.exists && urls ? (
            <ReadingPdf key={urls[side]} url={urls[side]} page={pages[side]} onPage={(p) => turn(side, p)} />
          ) : (
            <p className="p-6 text-sm text-slate-600">
              {doc.pdf} n'existe pas encore : compilez-le depuis la page{' '}
              <Link className="underline" to={`/projects/${slug}/translate`}>
                Traduction
              </Link>
              {side === 'original' ? ' ou le projet' : ' (« Générer et compiler »)'}.
            </p>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="p-3 h-[calc(100vh-6.5rem)] flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Link to={`/projects/${slug}/translate`} className="text-slate-500 hover:underline">
          ← Traduction
        </Link>
        <h1 className="font-bold">Comparer l'original et la traduction ({lang})</h1>
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={linked} onChange={(e) => setLinked(e.target.checked)} />
          Défilement lié (section par section)
        </label>
        <select
          aria-label="Aller à la section"
          value={current?.label ?? ''}
          onChange={(e) => jump(e.target.value)}
          className="border rounded px-2 py-1 text-sm max-w-md"
          disabled={!anchors.length}
        >
          <option value="" disabled>
            {anchors.length ? 'Aller à…' : 'sections à repérer (compilez les deux PDF)'}
          </option>
          {anchors.map((a) => (
            <option key={a.label} value={a.label}>
              {a.title.replace(/\\[a-zA-Z]+\*?|[{}]/g, '')}
            </option>
          ))}
        </select>
        <Button size="xs" variant="ghost" to={`/projects/${slug}/translate`}>
          Revue paragraphe par paragraphe
        </Button>
        {alignError && <span className="text-xs text-amber-700">Alignement impossible : {alignError}</span>}
        {!alignError && data.original.exists && data.translated.exists && !anchors.length && (
          <span className="text-xs text-slate-500">
            Aucune section commune repérée (étiquettes \label et hyperref) : défilement page à page.
          </span>
        )}
      </div>
      <div className="flex-1 min-h-0 grid grid-cols-2 gap-2">
        {pane('original', 'Original')}
        {pane('translated', `Traduction (${lang})`)}
      </div>
    </div>
  )
}
