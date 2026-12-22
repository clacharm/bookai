import { useEffect, useRef, useState, type ReactNode } from 'react'
import { getDocument, GlobalWorkerOptions, TextLayer, type PDFDocumentProxy } from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import 'pdfjs-dist/web/pdf_viewer.css'
import { inDesktopApp } from '../lib/api'
import { swipeDirection, type TouchStart } from '../lib/readingMode'

GlobalWorkerOptions.workerSrc = workerUrl

/** Défilement cumulé (px) au-delà du bord de la page avant de changer de page. */
const SEUIL_MOLETTE = 70
/** Balayage horizontal cumulé (px) qui tourne la page. */
const SEUIL_BALAYAGE = 50
/** Pause après un changement de page : l'inertie du trackpad ne doit pas en sauter plusieurs. */
const PAUSE_MS = 350
/** Durée maximale de cette pause, même si l'inertie continue. */
const PAUSE_MAX_MS = 900

/** Lien du PDF (annotation Link) placé sur la page affichée, en pixels CSS. */
type Lien = { x: number; y: number; w: number; h: number; page?: number; cible?: number | null; url?: string }

/** Ordonnée PDF visée par une destination explicite (/XYZ gauche haut, /FitH haut…), ou null. */
function ordonnee(dest: unknown[]): number | null {
  const mode = (dest[1] as { name?: string } | undefined)?.name
  const v = mode === 'XYZ' ? dest[3] : mode === 'FitH' || mode === 'FitBH' ? dest[2] : null
  return typeof v === 'number' ? v : null
}

function editable(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
}

/** Navigation par page physique, commune au PDF et aux références des notes. */
/** Endroit du PDF à montrer (synchronisation avec la source) : page, boîte en points depuis le haut gauche. */
export interface PdfReveal { page: number; x: number; y: number; w: number; h: number; mark: boolean; nonce: number }

export function ReadingPdf({ url, page, onPage, onPoint, onViewCenter, reveal, tools, onSystemOpen, reading = false }: {
  url: string; page: number; onPage: (page: number) => void
  /** Clic (ou fin de sélection) sur la page : point en points PDF, depuis le haut gauche. */
  onPoint?: (page: number, x: number, y: number) => void
  /** Défilement : centre de la partie visible de la page, en points PDF. */
  onViewCenter?: (page: number, x: number, y: number) => void
  /** Aller à une boîte (centrée à l'écran) ; `mark` l'encadre un instant. */
  reveal?: PdfReveal | null
  /** Boutons ajoutés à droite de la barre (détacher / rattacher le volet). */
  tools?: ReactNode
  /** Application de bureau : ouvre le PDF dans Aperçu (un lien `target="_blank"` n'y fait rien). */
  onSystemOpen?: () => void
  /** Mode lecture (tablette) : gros boutons de page, sans lien vers le lecteur système. */
  reading?: boolean
}) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null)
  const [error, setError] = useState('')
  const [width, setWidth] = useState(800)
  const [zoom, setZoom] = useState(1)
  const canvas = useRef<HTMLCanvasElement>(null)
  const textContainer = useRef<HTMLDivElement>(null)
  const container = useRef<HTMLDivElement>(null)
  const feuille = useRef<HTMLDivElement>(null)
  const [liens, setLiens] = useState<Lien[]>([])
  // Ordonnée PDF à montrer après le rendu (lien vers une autre page), et
  // conversion PDF → pixels de la page affichée (lien vers la même page).
  const cibleY = useRef<number | null>(null)
  const versPixels = useRef<((y: number) => number) | null>(null)
  // Échelle (pixels par point) de la page affichée, et page à laquelle elle correspond.
  const echelle = useRef<{ page: number; scale: number; width: number } | null>(null)
  const revealRef = useRef<PdfReveal | null>(null)
  const [marque, setMarque] = useState<PdfReveal | null>(null)
  const appliquerReveal = () => {
    const r = revealRef.current
    const e = echelle.current
    if (!r || !e || e.page !== r.page || !container.current || !feuille.current) return
    revealRef.current = null
    const el = container.current
    el.scrollTop = Math.max(0, feuille.current.offsetTop + (r.y + r.h / 2) * e.scale - el.clientHeight / 2)
    if (r.mark) {
      setMarque(r)
      window.setTimeout(() => setMarque(m => (m?.nonce === r.nonce ? null : m)), 1600)
    }
  }
  // Dernières valeurs, lues par les gestionnaires clavier et molette.
  const etat = useRef({ page, onPage, total: 0 })
  etat.current = { page, onPage, total: pdf?.numPages ?? 0 }
  const molette = useRef({ x: 0, y: 0, pause: 0, plafond: 0, dernier: 0, force: 0 })
  // Après un retour arrière à la molette, on arrive en bas de la page précédente :
  // tout de suite (les pages d'un livre ont la même taille), puis corrigé après le
  // rendu seulement si la hauteur a changé (sinon on ne contrarie pas le geste en cours).
  const allerEnBas = useRef<number | null>(null)

  const montrer = (y: number) => {
    if (!container.current || !feuille.current || !versPixels.current) return
    container.current.scrollTop = Math.max(0, feuille.current.offsetTop + versPixels.current(y) - 16)
  }

  const suivreLien = (l: Lien) => {
    if (!l.page) return
    if (l.page === etat.current.page) {
      if (l.cible != null) montrer(l.cible)
      return
    }
    allerEnBas.current = null
    cibleY.current = l.cible ?? null
    if (l.cible == null && container.current) container.current.scrollTop = 0
    etat.current.onPage(l.page)
  }

  const tourner = (delta: number, versLeBas = false) => {
    const { page: p, onPage: aller, total } = etat.current
    const cible = p + delta
    if (!total || cible < 1 || cible > total) return false
    const el = container.current
    allerEnBas.current = versLeBas && el ? el.scrollHeight : null
    if (el) el.scrollTop = versLeBas ? el.scrollHeight : 0
    aller(cible)
    return true
  }

  // Synchronisation : aller à la boîte demandée (tout de suite si la page est déjà dessinée).
  useEffect(() => {
    if (!reveal) return
    revealRef.current = reveal
    appliquerReveal()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reveal?.nonce])

  // Point de la page sous un clic ou une sélection, en points PDF depuis le haut gauche.
  const pointPdf = (clientX: number, clientY: number) => {
    const e = echelle.current
    const r = canvas.current?.getBoundingClientRect()
    if (!e || !r) return null
    return { x: (clientX - r.left) / e.scale, y: (clientY - r.top) / e.scale, page: e.page }
  }
  const surRelache = (ev: React.MouseEvent) => {
    if (!onPoint || ev.button !== 0 || (ev.target as HTMLElement).closest('a,button')) return
    const sel = window.getSelection()
    let x = ev.clientX, y = ev.clientY
    if (sel && !sel.isCollapsed && sel.rangeCount && textContainer.current?.contains(sel.anchorNode)) {
      const rect = sel.getRangeAt(0).getClientRects()[0]
      if (rect) { x = rect.left + 2; y = rect.top + rect.height / 2 }
    }
    const p = pointPdf(x, y)
    if (p) onPoint(p.page, p.x, p.y)
  }
  const defilTimer = useRef<number | undefined>(undefined)
  const surDefilement = () => {
    if (!onViewCenter) return
    window.clearTimeout(defilTimer.current)
    defilTimer.current = window.setTimeout(() => {
      const e = echelle.current
      const el = container.current
      if (!e || !el || !feuille.current) return
      const y = (el.scrollTop + el.clientHeight / 2 - feuille.current.offsetTop) / e.scale
      onViewCenter(e.page, e.width / 2, Math.max(0, y))
    }, 200)
  }

  // Clavier : flèches gauche/droite, Page précédente/suivante. Ignoré quand on écrit
  // (note en cours, champ de page) et quand ce lecteur est caché (deux lecteurs coexistent).
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || editable(e.target)) return
      if (!container.current || container.current.offsetParent === null) return
      const el = container.current
      let delta = 0
      if (e.key === 'ArrowRight') delta = 1
      else if (e.key === 'ArrowLeft') delta = -1
      else if (e.key === 'PageDown' && el.scrollTop + el.clientHeight >= el.scrollHeight - 2) delta = 1
      else if (e.key === 'PageUp' && el.scrollTop <= 0) delta = -1
      if (delta && tourner(delta)) e.preventDefault()
    }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  }, [])

  // Molette et trackpad : défiler normalement dans la page ; une fois au bord, continuer
  // à défiler tourne la page. Balayage horizontal à deux doigts : page suivante ou précédente.
  const surMolette = (e: React.WheelEvent<HTMLDivElement>) => {
    if (e.ctrlKey) return  // pincement = zoom du navigateur
    const el = e.currentTarget
    const m = molette.current
    const maintenant = Date.now()
    // Deltas en pixels (une molette en « lignes » : ~16 px par ligne).
    const k = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? el.clientHeight : 1
    const dx = e.deltaX * k, dy = e.deltaY * k
    const fort = Math.max(Math.abs(dx), Math.abs(dy))
    const ecart = maintenant - m.dernier
    m.dernier = maintenant
    // Après un changement de page, l'inertie du trackpad continue d'envoyer des
    // événements de plus en plus faibles : on les ignore. Un nouveau geste se
    // reconnaît à une pause (> 120 ms) ou à une accélération ; la pause est
    // plafonnée pour ne jamais bloquer longtemps.
    if (maintenant < m.pause) {
      const nouveauGeste = ecart > 120 || (fort > 6 && fort > m.force * 1.6)
      const faiblit = fort <= m.force
      m.force = fort
      // Avant le plafond : tout ce qui n'est pas un nouveau geste est ignoré ; après,
      // seulement l'inertie qui faiblit (un défilement soutenu reprend la main).
      if (!nouveauGeste && (maintenant < m.plafond || faiblit)) { m.pause = maintenant + 150; return }
      m.pause = 0
    }
    m.force = fort
    if (ecart > 300) { m.x = 0; m.y = 0 }  // nouveau geste : on repart de zéro
    const tol = 4  // positions fractionnaires (écrans Retina)
    const enBas = el.scrollTop + el.clientHeight >= el.scrollHeight - tol
    const enHaut = el.scrollTop <= tol
    const aGauche = el.scrollLeft <= tol
    const aDroite = el.scrollLeft + el.clientWidth >= el.scrollWidth - tol
    const tourne = (delta: number, versLeBas = false) => {
      if (tourner(delta, versLeBas)) { m.pause = maintenant + PAUSE_MS; m.plafond = maintenant + PAUSE_MAX_MS }
      m.x = 0; m.y = 0
    }
    if (Math.abs(dx) > Math.abs(dy) * 1.2) {
      // Balayage horizontal : page suivante (vers la gauche) ou précédente, une fois au bord.
      if ((dx > 0 && !aDroite) || (dx < 0 && !aGauche)) { m.x = 0; return }
      m.x += dx; m.y = 0
      if (Math.abs(m.x) >= SEUIL_BALAYAGE) tourne(m.x > 0 ? 1 : -1)
      return
    }
    m.x = 0
    if ((dy > 0 && enBas) || (dy < 0 && enHaut)) {
      m.y += dy
      if (Math.abs(m.y) >= SEUIL_MOLETTE) tourne(m.y > 0 ? 1 : -1, m.y < 0)
    } else {
      m.y = 0
    }
  }

  // Doigt : balayage horizontal = page suivante ou précédente. Rien si la page est zoomée
  // (le doigt la déplace), si plusieurs doigts sont posés ou si du texte est sélectionné.
  const doigt = useRef<TouchStart | null>(null)
  const surToucher = (e: React.TouchEvent) => {
    const t = e.touches[0]
    doigt.current = e.touches.length === 1 && t ? { x: t.clientX, y: t.clientY, at: Date.now() } : null
  }
  const surLever = (e: React.TouchEvent<HTMLDivElement>) => {
    const debut = doigt.current
    const t = e.changedTouches[0]
    doigt.current = null
    if (!debut || !t || (window.visualViewport?.scale ?? 1) > 1.01) return
    if (e.currentTarget.scrollWidth > e.currentTarget.clientWidth + 4) return
    if (window.getSelection()?.isCollapsed === false) return
    const sens = swipeDirection(debut, t.clientX, t.clientY)
    if (sens) tourner(sens)
  }

  // Page mémorisée au-delà de la fin (livre raccourci depuis) : dernière page.
  useEffect(() => {
    if (pdf && page > pdf.numPages) etat.current.onPage(pdf.numPages)
  }, [pdf, page])

  useEffect(() => {
    const task = getDocument({ url, isEvalSupported: false })
    let active = true
    setPdf(null); setError('')
    task.promise.then(doc => { if (active) setPdf(doc) }).catch(e => { if (active) setError(String(e)) })
    return () => { active = false; void task.destroy() }
  }, [url])
  useEffect(() => {
    if (!container.current) return
    // Redessin après un court délai : glisser un séparateur ne redessine pas la page à chaque pixel.
    let timer: number | undefined
    const observer = new ResizeObserver(entries => {
      const w = entries[0]?.contentRect.width
      if (!w || w <= 0) return
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setWidth(w), 120)
    })
    observer.observe(container.current)
    return () => { observer.disconnect(); window.clearTimeout(timer) }
  }, [])
  useEffect(() => {
    if (!pdf || !canvas.current) return
    let active = true
    let render: ReturnType<Awaited<ReturnType<PDFDocumentProxy['getPage']>>['render']> | undefined
    let text: TextLayer | undefined
    pdf.getPage(Math.min(page, pdf.numPages)).then(p => {
      if (!active || !canvas.current) return
      const viewport = p.getViewport({ scale: (width - 32) / p.getViewport({ scale: 1 }).width * zoom })
      const ratio = window.devicePixelRatio || 1
      const el = canvas.current
      el.width = Math.floor(viewport.width * ratio)
      el.height = Math.floor(viewport.height * ratio)
      el.style.width = `${viewport.width}px`
      el.style.height = `${viewport.height}px`
      if (textContainer.current) {
        textContainer.current.replaceChildren()
        textContainer.current.style.setProperty('--scale-factor', String(viewport.scale))
        text = new TextLayer({ textContentSource: p.streamTextContent(), container: textContainer.current, viewport })
        void text.render().catch(() => undefined)
      }
      versPixels.current = y => viewport.convertToViewportPoint(0, y)[1]
      echelle.current = { page: Math.min(page, pdf.numPages), scale: viewport.scale, width: viewport.width / viewport.scale }
      // Liens du PDF (table des matières, renvois, URL), placés par-dessus la page.
      setLiens([])
      void p.getAnnotations({ intent: 'display' }).then(async annots => {
        const trouves: Lien[] = []
        for (const a of annots) {
          if (a.subtype !== 'Link' || !Array.isArray(a.rect)) continue
          const [x1, y1, x2, y2] = viewport.convertToViewportRectangle(a.rect)
          const boite = { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1) }
          if (typeof a.url === 'string') { trouves.push({ ...boite, url: a.url }); continue }
          try {
            const dest = typeof a.dest === 'string' ? await pdf.getDestination(a.dest) : a.dest
            if (!Array.isArray(dest) || dest.length === 0) continue
            const ref = dest[0]
            const index = typeof ref === 'number' ? ref : await pdf.getPageIndex(ref)
            trouves.push({ ...boite, page: index + 1, cible: ordonnee(dest) })
          } catch { /* destination introuvable : lien ignoré */ }
        }
        if (active) setLiens(trouves)
      }).catch(() => undefined)
      render = p.render({ canvasContext: el.getContext('2d')!, viewport, transform: [ratio, 0, 0, ratio, 0, 0] })
      return render.promise.then(() => {
        if (allerEnBas.current != null && container.current) {
          if (container.current.scrollHeight !== allerEnBas.current) container.current.scrollTop = container.current.scrollHeight
          allerEnBas.current = null
        } else if (cibleY.current != null) {
          montrer(cibleY.current)
          cibleY.current = null
        }
        appliquerReveal()
      })
    }).catch(e => { if (active) setError(String(e)) })
    return () => { active = false; render?.cancel(); text?.cancel() }
  }, [pdf, page, width, zoom])
  const fleche = reading ? 'min-h-10 min-w-12 rounded border border-slate-300 text-lg disabled:opacity-30' : ''
  return <div className="h-full min-h-0 flex flex-col">
    <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-3 py-2 text-sm">
      <button type="button" className={fleche} aria-label="Page précédente" disabled={page <= 1 || !pdf} onClick={() => onPage(page - 1)}>←</button>
      <label>Page <input aria-label="Page PDF" type="number" min="1" max={pdf?.numPages ?? 1} value={page}
        className="w-16 rounded border border-slate-300 px-1" onChange={e => onPage(Math.min(pdf?.numPages ?? 1, Math.max(1, Number(e.target.value))))} /></label>
      <span>/ {pdf?.numPages ?? '…'}</span>
      <button type="button" className={fleche} aria-label="Page suivante" disabled={!pdf || page >= pdf.numPages} onClick={() => onPage(page + 1)}>→</button>
      <select aria-label="Zoom PDF" value={zoom} onChange={e => setZoom(Number(e.target.value))} className="ml-auto rounded border border-slate-300">
        <option value="1">Largeur</option><option value="1.25">125 %</option><option value="1.5">150 %</option><option value="2">200 %</option>
      </select>
      {onSystemOpen
        ? <button type="button" onClick={onSystemOpen} className="text-blue-600 hover:underline">Lecteur système</button>
        : !inDesktopApp && !reading && <a href={`${url}#page=${page}`} target="_blank" rel="noreferrer" className="text-blue-600">Lecteur système</a>}
      {tools}
    </div>
    <div ref={container} onWheel={surMolette} onScroll={surDefilement} onTouchStart={surToucher} onTouchEnd={surLever} onTouchCancel={() => { doigt.current = null }} className="flex-1 min-h-0 overflow-auto overscroll-contain bg-slate-200 p-4">
      {error ? <p role="alert" className="text-red-700">{error}</p> : !pdf ? <p>Chargement du PDF…</p> : null}
      <div ref={feuille} onMouseUp={surRelache} className="relative w-fit mx-auto bg-white shadow">
        <canvas ref={canvas} role="img" aria-label={`Page PDF ${page}`} />
        <div ref={textContainer} className="textLayer" />
        {marque && echelle.current?.page === marque.page && <div aria-hidden className="pointer-events-none absolute z-20 rounded border-2 border-amber-500 bg-amber-300/25 transition-opacity"
          style={{ left: marque.x * echelle.current.scale - 4, top: marque.y * echelle.current.scale - 3, width: marque.w * echelle.current.scale + 8, height: marque.h * echelle.current.scale + 6 }} />}
        <div className="absolute inset-0 z-10 pointer-events-none">
          {liens.map((l, i) => {
            const style = { left: l.x, top: l.y, width: l.w, height: l.h }
            const classe = 'absolute pointer-events-auto rounded-sm hover:bg-blue-500/15'
            return l.url
              ? <a key={i} href={l.url} target="_blank" rel="noreferrer" title={l.url} className={classe} style={style} />
              : <button key={i} type="button" aria-label={`Aller à la page ${l.page}`} title={`Page ${l.page}`}
                  className={`${classe} cursor-pointer`} style={style} onClick={() => suivreLien(l)} />
          })}
        </div>
      </div>
    </div>
  </div>
}
