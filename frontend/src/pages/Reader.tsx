import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useLibrary } from '../hooks/useLibrary'
import { useConfirm } from '../hooks/useConfirm'
import { NotesPane } from '../components/NotesPane'
import { SourceNotesPane } from '../components/SourceNotesPane'
import { ReadingPdf, type PdfReveal } from '../components/ReadingPdf'
import { ReaderSourceEditor } from '../components/ReaderSourceEditor'
import { detachPane, openReaderLink, PANE_LABELS, type LinkMessage, type ReaderPane } from '../lib/readerLink'
import { compileChapter, compileProject, fetchProject, fetchTexFiles, fileUrl, FORMAT_LABELS, inDesktopApp, openPdf, saveDownload, type BookFormat } from '../lib/api'
import { aiError, fetchPageSources, synctexEdit, synctexView } from '../lib/readingApi'
import { isTouchScreen, READING_MODE_KEY, readPosition, usePortrait, useVisibleArea, writePosition } from '../lib/readingMode'
import { LoadingBlock } from '../components/ui'

const EpubReader = lazy(() => import('../components/EpubReader').then(m => ({ default: m.EpubReader })))
const FORMATS: BookFormat[] = ['pdf', 'liseuse', 'epub']
type ReaderView = 'livre' | 'cote' | 'notes'
const VIEWS: Array<[ReaderView, string]> = [['livre', '📖 Livre'], ['cote', '⇄ Côte à côte'], ['notes', '📝 Notes']]
const EDITOR_KEY = 'bookai.reader.editor'
const AUTOCOMPILE_KEY = 'bookai.reader.autocompile'
const SYNC_KEY = 'bookai.reader.syncscroll'

function readFlag(key: string, fallback: boolean): boolean {
  try {
    const v = localStorage.getItem(key)
    return v === null ? fallback : v === 'on'
  } catch {
    return fallback
  }
}

// Largeurs des volets (en % de la zone) : source à gauche, notes à droite ; le PDF prend le reste.
const WIDTHS_KEY = 'bookai.reader.widths'
const DEFAULT_WIDTHS = { editor: 36, notes: 30 }
type Widths = typeof DEFAULT_WIDTHS
const MIN_PANE = 12
const MIN_PDF = 20

function readWidths(): Widths {
  try {
    const w = JSON.parse(localStorage.getItem(WIDTHS_KEY) ?? 'null') as Partial<Widths> | null
    return { editor: Number(w?.editor) || DEFAULT_WIDTHS.editor, notes: Number(w?.notes) || DEFAULT_WIDTHS.notes }
  } catch {
    return DEFAULT_WIDTHS
  }
}

/** Séparateur vertical à glisser (ou flèches ← → au clavier ; double-clic : largeur par défaut). */
function Splitter({ label, onDrag, onStep, onReset }: {
  label: string; onDrag: (clientX: number) => void; onStep: (delta: number) => void; onReset: () => void
}) {
  return <div role="separator" aria-orientation="vertical" aria-label={label} tabIndex={0} title={`${label} — glisser, ou flèches ← → ; double-clic : par défaut`}
    className="w-1.5 shrink-0 cursor-col-resize bg-slate-200 hover:bg-blue-400 focus:bg-blue-500 focus:outline-none"
    onPointerDown={e => {
      e.preventDefault()
      const el = e.currentTarget
      el.setPointerCapture(e.pointerId)
      const move = (ev: PointerEvent) => onDrag(ev.clientX)
      const up = () => { el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up) }
      el.addEventListener('pointermove', move)
      el.addEventListener('pointerup', up)
    }}
    onDoubleClick={onReset}
    onKeyDown={e => {
      if (e.key === 'ArrowLeft') { e.preventDefault(); onStep(-2) }
      if (e.key === 'ArrowRight') { e.preventDefault(); onStep(2) }
    }} />
}

function writeFlag(key: string, on: boolean) {
  try {
    localStorage.setItem(key, on ? 'on' : 'off')
  } catch {
    /* stockage indisponible : l'état reste en mémoire */
  }
}

export default function Reader() {
  const { slug = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const volume = params.get('volume')
  // Un changement de livre/tome ouvre un nouvel espace de lecture.
  const pane = params.get('pane')
  const paneOnly = pane === 'source' || pane === 'pdf' || pane === 'notes' ? pane : null
  return <ReaderBook key={`${slug}:${volume}:${paneOnly}`} slug={slug} volume={volume} requested={params.get('format')} paneOnly={paneOnly}
    initialNotes={params.get('notes') === '1'} onFormat={format => setParams(volume ? { format, volume } : { format })} />
}

function ReaderBook({ slug, volume, requested, initialNotes, onFormat, paneOnly }: {
  slug: string; volume: string | null; requested: string | null; initialNotes: boolean; onFormat: (f: string) => void
  /** Fenêtre détachée : un seul volet (source, PDF ou notes), lié à la fenêtre principale. */
  paneOnly: ReaderPane | null
}) {
  const { data: books, isLoading } = useLibrary()
  const qc = useQueryClient()
  const confirm = useConfirm()
  const location = useLocation()
  const navigate = useNavigate()
  const book = books?.find(b => b.slug === slug && (b.volume_dir ?? null) === volume)
  // Projet à tomes ouvert sans tome (lien du projet, ancien marque-page) : premier tome.
  const firstVolume = !book && volume === null ? books?.find(b => b.slug === slug && b.volume_dir) : undefined
  const [downloadInfo, setDownloadInfo] = useState('')
  const format = FORMATS.find(f => f === requested && book?.formats[f]) ?? FORMATS.find(f => book?.formats[f]) ?? null
  const fullPath = format ? book?.formats[format] ?? null : null
  const [view, setView] = useState<ReaderView>(initialNotes ? 'cote' : 'livre')
  const [notesMounted, setNotesMounted] = useState(initialNotes)
  const [scope, setScope] = useState<'book' | 'file'>('book')
  const [source, setSource] = useState('')
  const [dirty, setDirty] = useState(false)
  const [followSource, setFollowSource] = useState(true)
  const [bookPage, setBookPage] = useState(1)
  // Dernière page lue, par PDF : relue à l'ouverture, puis tenue à jour. Une fenêtre
  // détachée suit la page de la fenêtre principale.
  const positioned = useRef('')
  const positionFile = !paneOnly && fullPath && format !== 'epub' ? fileUrl(slug, fullPath) : ''
  useEffect(() => {
    if (!positionFile) return
    if (positioned.current !== positionFile) {
      positioned.current = positionFile
      const last = Number(readPosition(positionFile))
      if (last >= 1) setBookPage(last)
      return
    }
    writePosition(positionFile, String(bookPage))
  }, [positionFile, bookPage])
  const [filePage, setFilePage] = useState(1)
  const [filePdf, setFilePdf] = useState<{ source: string; format: string | null; url: string } | null>(null)
  const [revision, setRevision] = useState(0)
  const [outdated, setOutdated] = useState(false)
  // Panneau « Source LaTeX » à gauche, et compilation à l'enregistrement.
  const [editorOpen, setEditorOpen] = useState(() => readFlag(EDITOR_KEY, false))
  const [autoCompile, setAutoCompile] = useState(() => readFlag(AUTOCOMPILE_KEY, true))
  const [editorDirty, setEditorDirty] = useState(false)
  const [diskRevision, setDiskRevision] = useState(0)
  // Mode lecture (tablette) : le livre et ses notes, sans les outils LaTeX.
  const [readingMode, setReadingMode] = useState(() => readFlag(READING_MODE_KEY, isTouchScreen()))
  const reading = readingMode && !paneOnly
  const portrait = usePortrait()
  const area = useVisibleArea(reading)
  const [globalDirty, setGlobalDirty] = useState(false)
  const toggleEditor = () => setEditorOpen(v => { writeFlag(EDITOR_KEY, !v); return !v })
  const toggleAutoCompile = () => setAutoCompile(v => { writeFlag(AUTOCOMPILE_KEY, !v); return !v })
  // Volets détachés dans d'autres fenêtres (vu de la fenêtre principale), et brouillons
  // non enregistrés dans une autre fenêtre : on ne change pas de source sous leurs pieds.
  const [detached, setDetached] = useState<Record<ReaderPane, boolean>>({ source: false, pdf: false, notes: false })
  const [remoteBusy, setRemoteBusy] = useState(false)
  const busy = dirty || editorDirty || remoteBusy
  // Synchronisation PDF ⇄ source (SyncTeX) : clic ou sélection d'un côté → l'autre ;
  // défilement lié en option. Le côté que l'utilisateur manipule mène (pas de ping-pong).
  const [syncScroll, setSyncScroll] = useState(() => readFlag(SYNC_KEY, true))
  const toggleSyncScroll = () => setSyncScroll(v => { writeFlag(SYNC_KEY, !v); return !v })
  const [pdfReveal, setPdfReveal] = useState<PdfReveal | null>(null)
  const [editorReveal, setEditorReveal] = useState<{ line: number; select: boolean; nonce: number } | null>(null)
  const lastInput = useRef<{ side: '' | 'editor' | 'pdf'; at: number }>({ side: '', at: 0 })
  const touch = (side: 'editor' | 'pdf') => () => { lastInput.current = { side, at: Date.now() } }
  const leads = (side: 'editor' | 'pdf') => lastInput.current.side === side && Date.now() - lastInput.current.at < 2500
  const syncSeq = useRef(0)
  // Largeurs réglables des volets, mémorisées.
  const panes = useRef<HTMLDivElement>(null)
  const [widths, setWidthsState] = useState<Widths>(readWidths)
  const setWidths = (next: Widths) => {
    setWidthsState(next)
    try { localStorage.setItem(WIDTHS_KEY, JSON.stringify(next)) } catch { /* stockage indisponible */ }
  }
  const percentAt = (clientX: number) => {
    const r = panes.current?.getBoundingClientRect()
    return r && r.width > 0 ? ((clientX - r.left) / r.width) * 100 : null
  }
  const texQuery = useQuery({ queryKey: ['reader-tex', slug], queryFn: () => fetchTexFiles(slug) })
  const files = texQuery.data?.map(f => f.path).filter(p => !p.split('/').some(s => s.startsWith('__')) && (!volume || p.startsWith(`${volume}/`))) ?? []
  const pageMap = useQuery({ queryKey: ['reader-pages', slug, fullPath, revision], queryFn: () => fetchPageSources(slug, fullPath!), enabled: !!fullPath && format !== 'epub' })
  const page = scope === 'book' ? bookPage : filePage
  const candidates = scope === 'book' ? pageMap.data?.pages[page] ?? [] : source ? [source] : []
  const candidatesKey = candidates.join('\n')
  // Suivi automatique uniquement si la page a une seule source et si aucune note n'est en cours d'édition.
  useEffect(() => {
    if (scope !== 'book' || format === 'epub' || busy || !followSource) return
    const paths = candidatesKey ? candidatesKey.split('\n') : []
    // Le fichier ouvert figure sur la page (page partagée entre deux chapitres) : on le garde.
    if (paths.includes(source)) return
    if (paths.length === 1) setSource(paths[0]!)
    else setSource('')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookPage, candidatesKey, busy, scope, format, followSource])

  const changeSource = async (next: string) => {
    if (next === source) return
    if (busy && !(await confirm({ title: editorDirty ? 'Source LaTeX non enregistrée' : 'Notes non enregistrées', message: `Changer de source et abandonner les modifications ${editorDirty ? 'du fichier LaTeX' : 'de cette note'} ?`, confirmLabel: 'Abandonner et changer', danger: true }))) return
    setDirty(false); setEditorDirty(false); setFollowSource(false); setSource(next); setFilePage(1)
  }
  const chapter = useMutation({
    mutationFn: () => compileChapter(slug, { chapter: source, tome: volume ?? undefined, variant: format === 'liseuse' ? 'ereader' : 'standard' }),
    onSuccess: result => {
      if (result.success && result.pdf_url) {
        // Recompilation du même fichier (enregistrement) : on reste à la même page.
        const same = filePdf?.source === source && filePdf.format === format
        setFilePdf({ source, format, url: `${result.pdf_url}?v=${Date.now()}` }); if (!same) setFilePage(1); setOutdated(false)
      }
    },
  })
  // Compilation du livre entier après un enregistrement (mode « Livre complet ») ;
  // un enregistrement pendant une compilation en relance une à la fin. La version
  // recompilée est celle qu'on lit : liseuse, ou version du book.toml reconnue au
  // nom du PDF (« Titre (Enseignant).pdf »), sinon la version standard.
  const project = useQuery({ queryKey: ['project', slug], queryFn: () => fetchProject(slug), enabled: editorOpen })
  const readVersion = project.data?.versions?.find(v => fullPath?.endsWith(` (${v.label}).pdf`)) ?? null
  const bookVariant = format === 'liseuse' ? 'ereader' : readVersion?.name ?? 'standard'
  const again = useRef(false)
  const bookCompile = useMutation({
    mutationFn: () => compileProject(slug, { tome: volume ?? undefined, variant: bookVariant }),
    onSuccess: result => {
      if (result.success) {
        setOutdated(false)
        setRevision(n => n + 1)
        void qc.invalidateQueries({ queryKey: ['library'] })
      }
    },
    onSettled: () => {
      if (again.current) { again.current = false; bookCompile.mutate() }
    },
  })
  const saved = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ['tex-files', slug] })
    if (!autoCompile || format === 'epub') { setOutdated(true); return }
    if (scope === 'file') { chapter.mutate(); return }
    if (bookCompile.isPending) again.current = true
    else bookCompile.mutate()
  }, [autoCompile, format, scope, chapter, bookCompile, qc, slug])
  // Proposition de l'IA acceptée : la source a changé sur le disque (l'éditeur la relit),
  // la note aussi (consignes passées en « Traité ») ; on recompile comme à l'enregistrement.
  const [noteRevision, setNoteRevision] = useState(0)
  const [appliedInfo, setAppliedInfo] = useState('')
  const applied = (moved: number) => {
    setDiskRevision(n => n + 1)
    setNoteRevision(n => n + 1)
    setAppliedInfo(`Proposition acceptée${moved ? ` : ${moved} consigne(s) passée(s) en « Traité »` : ''}.${autoCompile && format !== 'epub' ? ' Recompilation…' : ''}`)
    saved()
  }
  const enterReading = async () => {
    if (editorDirty && !(await confirm({ title: 'Source LaTeX non enregistrée', message: 'Passer en mode lecture et abandonner les modifications du fichier LaTeX ?', confirmLabel: 'Abandonner et lire', danger: true }))) return
    setEditorDirty(false); setScope('book'); setReadingMode(true); writeFlag(READING_MODE_KEY, true)
  }
  const leaveReading = () => { setReadingMode(false); writeFlag(READING_MODE_KEY, false) }
  const leaveBook = async (e: React.MouseEvent) => {
    if (!dirty && !globalDirty) return
    e.preventDefault()
    if (await confirm({ title: 'Notes non enregistrées', message: 'Quitter le livre et abandonner les modifications de la note ?', confirmLabel: 'Abandonner et quitter', danger: true })) void navigate('/')
  }
  // --- Liaison entre fenêtres (volets détachés) ---------------------------------------
  // État partagé : page, source, portée, révisions du PDF, du fichier et de la note.
  const linkRef = useRef<ReturnType<typeof openReaderLink> | null>(null)
  const lastRemote = useRef('')
  // Fenêtre détachée : elle ne diffuse son état qu'après avoir reçu celui de la principale
  // (sinon, à l'ouverture, sa page 1 et sa source vide écraseraient la lecture en cours).
  const synced = useRef(!paneOnly)
  const shared = { bookPage, source, scope, revision, diskRevision, noteRevision }
  const sharedKey = JSON.stringify(shared)
  const onLink = useRef<(m: LinkMessage) => void>(() => undefined)
  onLink.current = (m: LinkMessage) => {
    const pane = m.pane as ReaderPane | undefined
    if (m.type === 'state') {
      const st = m.state as typeof shared
      lastRemote.current = JSON.stringify(st)
      synced.current = true
      setBookPage(st.bookPage); setScope(st.scope); setRevision(st.revision)
      setDiskRevision(st.diskRevision); setNoteRevision(st.noteRevision)
      if (st.source !== source && !(dirty || editorDirty)) setSource(st.source)
    } else if (m.type === 'hello' && pane) {
      if (!paneOnly) setDetached(d => ({ ...d, [pane]: true }))
      linkRef.current?.post({ type: 'state', state: shared })
    } else if (m.type === 'bye' && pane) {
      if (!paneOnly) setDetached(d => ({ ...d, [pane]: false }))
    } else if (m.type === 'ping') {
      if (paneOnly) linkRef.current?.post({ type: 'hello', pane: paneOnly })
    } else if (m.type === 'close' && pane && pane === paneOnly) {
      window.close()
    } else if (m.type === 'busy') {
      setRemoteBusy(!!m.busy)
    } else if (m.type === 'pdfReveal') {
      const r = m.reveal as PdfReveal
      setBookPage(r.page); setPdfReveal(r)
    } else if (m.type === 'editorReveal') {
      setEditorReveal(m.reveal as { line: number; select: boolean; nonce: number })
    }
  }
  useEffect(() => {
    const link = openReaderLink(`${slug}:${volume ?? ''}`, m => onLink.current(m))
    linkRef.current = link
    if (paneOnly) {
      link.post({ type: 'hello', pane: paneOnly })
      const bye = () => link.post({ type: 'bye', pane: paneOnly })
      window.addEventListener('pagehide', bye)
      return () => { bye(); window.removeEventListener('pagehide', bye); link.close(); linkRef.current = null }
    }
    link.post({ type: 'ping' })
    return () => { link.close(); linkRef.current = null }
  }, [slug, volume, paneOnly])
  useEffect(() => {
    if (!synced.current || sharedKey === lastRemote.current) return
    linkRef.current?.post({ type: 'state', state: JSON.parse(sharedKey) as typeof shared })
  }, [sharedKey])
  useEffect(() => { linkRef.current?.post({ type: 'busy', busy: dirty || editorDirty }) }, [dirty, editorDirty])

  if (isLoading) return <LoadingBlock />
  if (firstVolume?.volume_dir) {
    const query = new URLSearchParams(location.search)
    query.set('volume', firstVolume.volume_dir)
    return <Navigate replace to={`${location.pathname}?${query.toString()}`} />
  }
  if (!book) return <p className="p-8 text-red-700">Livre introuvable : {slug}</p>
  const currentFileUrl = filePdf?.source === source && filePdf.format === format ? filePdf.url : null
  const pageLabel = format === 'epub' ? 'EPUB' : `PDF ${scope === 'file' ? 'du fichier' : 'du livre'}, page ${page}`
  const canUseSource = !!source && format !== 'epub'
  const canSync = scope === 'book' && !!fullPath && format !== 'epub'
  // Source → PDF : la page et la boîte de la ligne, centrées (et encadrées si `mark`).
  const showInPdf = async (line: number, mark: boolean) => {
    if (!canSync || !source) return
    const seq = ++syncSeq.current
    const box = await synctexView(slug, fullPath!, source, line).catch(() => null)
    if (!box?.found || seq !== syncSeq.current) return
    if (box.page !== bookPage) setBookPage(box.page)
    const reveal = { page: box.page, x: box.x, y: box.y, w: box.w, h: box.h, mark, nonce: Date.now() }
    setPdfReveal(reveal)
    linkRef.current?.post({ type: 'pdfReveal', reveal })
  }
  // PDF → source : le fichier et la ligne sous le point ; `select` sélectionne la ligne.
  const showInSource = async (page: number, x: number, y: number, select: boolean) => {
    if (!canSync) return
    const seq = ++syncSeq.current
    const hit = await synctexEdit(slug, fullPath!, page, x, y).catch(() => null)
    if (!hit?.found || seq !== syncSeq.current) return
    if (hit.path !== source) {
      if (!select) return  // au défilement, on ne change pas de fichier
      if (busy && !(await confirm({ title: 'Source LaTeX non enregistrée', message: `Ouvrir ${hit.path} et abandonner les modifications en cours ?`, confirmLabel: 'Abandonner et ouvrir', danger: true }))) return
      setDirty(false); setEditorDirty(false); setSource(hit.path)
      if (!editorOpen && !detached.source && !paneOnly) toggleEditor()
    }
    const reveal = { line: hit.line, select, nonce: Date.now() }
    setEditorReveal(reveal)
    linkRef.current?.post({ type: 'editorReveal', reveal })
  }
  // Volets visibles dans cette fenêtre.
  const visEditor = reading ? false : paneOnly ? paneOnly === 'source' : editorOpen && !detached.source
  const visPdf = reading ? view !== 'notes' : paneOnly ? paneOnly === 'pdf' : view !== 'notes' && !detached.pdf
  const visNotes = reading ? view !== 'livre' : paneOnly ? paneOnly === 'notes' : notesMounted && view !== 'livre' && !detached.notes
  // Portrait : les notes en panneau sur le bas de la page, au lieu d'une colonne trop étroite.
  const sheet = reading && portrait && visNotes && visPdf
  const sourceSomewhere = visEditor || (!paneOnly && detached.source) || paneOnly === 'source'
  const editorLine = scope === 'book' && source ? pageMap.data?.lines?.[bookPage]?.[source] : undefined
  const compiling = bookCompile.isPending || chapter.isPending
  const compileStatus = compiling
    ? <p role="status" className="bg-blue-50 px-3 py-1 text-xs text-blue-800">{scope === 'file' ? 'Compilation du fichier…' : `Compilation du livre${readVersion ? ` (version ${readVersion.label})` : ''}… le PDF sera rechargé à la même page.`}</p>
    : bookCompile.data && !bookCompile.data.success
      ? <details className="bg-red-50 px-3 py-1 text-xs text-red-700"><summary>Échec de la compilation du livre</summary><pre className="max-h-40 overflow-auto whitespace-pre-wrap">{bookCompile.data.log_tail}</pre></details>
      : bookCompile.isError
        ? <p role="alert" className="bg-red-50 px-3 py-1 text-xs text-red-700">{aiError(bookCompile.error)}</p>
        : bookCompile.data?.success
          ? <p role="status" className="bg-green-50 px-3 py-1 text-xs text-green-800">Livre recompilé en {Math.round(bookCompile.data.duration_seconds)} s.</p>
          : null

  const detachParams = { format, volume }
  const reattach = (pane: ReaderPane) => {
    if (paneOnly) { linkRef.current?.post({ type: 'bye', pane }); window.close() }
    else { linkRef.current?.post({ type: 'close', pane }); setDetached(d => ({ ...d, [pane]: false })) }
  }
  const PANES: ReaderPane[] = ['source', 'pdf', 'notes']
  // Petit bouton d'en-tête de volet : détacher (fenêtre principale) ou rattacher (fenêtre détachée).
  const paneButton = (pane: ReaderPane) => reading ? null : paneOnly
    ? <button type="button" onClick={() => reattach(pane)} title="Rattacher : rendre ce volet à la fenêtre principale"
        className="rounded px-1.5 py-0.5 text-xs hover:bg-slate-100">↩</button>
    : <button type="button" onClick={() => { detachPane(pane, slug, detachParams); if (pane === 'notes') setNotesMounted(true) }}
        title="Détacher : ouvrir ce volet dans une fenêtre à part (autre écran)" className="rounded px-1.5 py-0.5 text-xs hover:bg-slate-100">⧉</button>
  const barButton = 'min-h-10 shrink-0 rounded border border-slate-300 px-3 hover:bg-slate-100'
  return <div className={reading ? 'fixed inset-x-0 z-40 flex flex-col bg-white' : 'flex flex-1 min-h-0 flex-col'}
    style={reading ? { top: area?.top ?? 0, height: area?.height ?? '100dvh' } : undefined}>
    {reading && <div className="flex shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-3 py-1.5 text-sm">
      <Link to="/" onClick={e => void leaveBook(e)} className={`${barButton} flex items-center`}>← Livres</Link>
      <h1 className="min-w-0 flex-1 truncate font-semibold text-slate-900">{book.title}</h1>
      <select aria-label="Format" value={format ?? ''} onChange={e => onFormat(e.target.value)} className="min-h-10 rounded border border-slate-300 px-1">
        {FORMATS.filter(f => book.formats[f]).map(f => <option key={f} value={f}>{FORMAT_LABELS[f]}</option>)}
      </select>
      <button type="button" onClick={leaveReading} className={barButton} title="Revenir au lecteur complet : source LaTeX, compilation">🛠️ Outils</button>
      <button type="button" onClick={() => { setNotesMounted(true); setView(view === 'livre' ? 'cote' : 'livre') }}
        className="min-h-10 min-w-28 shrink-0 rounded bg-blue-700 px-4 font-semibold text-white">{view === 'livre' ? '📝 Notes' : '📖 Livre'}</button>
    </div>}
    {paneOnly && <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-3 py-1.5 text-sm">
      <span className="font-semibold">{PANE_LABELS[paneOnly]}</span>
      <span className="truncate text-slate-500">{book.title}{source && paneOnly !== 'pdf' ? ` — ${source}` : ''}</span>
      <span className="ml-auto text-xs text-slate-400">Volet détaché, lié à la fenêtre principale (↩ pour le rattacher)</span>
    </div>}
    {!paneOnly && !reading && <>
    <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 text-sm">
      <Link to="/" className="text-blue-600 hover:underline">← Bibliothèque</Link>
      <h1 className="font-semibold text-slate-900">{book.title}</h1>
      <div className="flex rounded border border-slate-300 overflow-hidden">{FORMATS.map(f => <button key={f} type="button" disabled={!book.formats[f]} onClick={() => onFormat(f)} className={`px-3 py-1 disabled:opacity-30 ${f === format ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}>{FORMAT_LABELS[f]}</button>)}</div>
      <button type="button" onClick={() => void enterReading()} title="Le livre et ses notes en plein écran, sans les outils LaTeX (tablette)"
        className="ml-auto rounded border border-slate-300 px-3 py-1 hover:bg-slate-100">📱 Mode lecture</button>
      <button type="button" onClick={toggleEditor} aria-pressed={editorOpen} title="Afficher ou replier le source LaTeX à gauche"
        className={`rounded border border-slate-300 px-3 py-1 ${editorOpen ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}>✏️ Source LaTeX</button>
      <div className="flex rounded border border-slate-300 overflow-hidden">{VIEWS.map(([v, label]) => <button key={v} type="button" onClick={() => { setView(v); if (v !== 'livre') setNotesMounted(true) }} className={`px-3 py-1 ${view === v ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}>{label}</button>)}</div>
      {fullPath && (inDesktopApp
        ? <button type="button" className="text-blue-600 hover:underline" title="Copier le fichier dans Téléchargements"
            onClick={() => { setDownloadInfo('Téléchargement…'); saveDownload(slug, fullPath).then(name => setDownloadInfo(`Enregistré dans Téléchargements : ${name}`), e => setDownloadInfo(aiError(e))) }}>Télécharger</button>
        : <a href={fileUrl(slug, fullPath)} download className="text-blue-600">Télécharger</a>)}
      {downloadInfo && <span role="status" className="text-xs text-slate-600">{downloadInfo}</span>}
      {PANES.filter(pane => detached[pane]).map(pane => <button key={pane} type="button" onClick={() => reattach(pane)} title="Volet ouvert dans une autre fenêtre : le ramener ici"
        className="rounded border border-blue-300 bg-blue-50 px-2 py-1 text-xs text-blue-800">↩ Rattacher : {PANE_LABELS[pane]}</button>)}
      <Link to={`/projects/${slug}`} className="text-blue-600">Ouvrir le projet</Link>
    </div>
    {format !== 'epub' && <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-slate-50 px-4 py-2 text-sm">
      <label>Lecture <select value={scope} onChange={e => setScope(e.target.value as 'book' | 'file')} className="rounded border border-slate-300 p-1"><option value="book">Livre complet</option><option value="file">Fichier LaTeX par fichier</option></select></label>
      <label className="min-w-0">Source / notes <select value={source} onChange={e => void changeSource(e.target.value)} className="max-w-md rounded border border-slate-300 p-1">
        <option value="">{scope === 'file' ? 'Choisir un fichier LaTeX' : 'Notes globales du livre'}</option>
        {files.map(f => <option key={f} value={f}>{f}</option>)}
        {source && !files.includes(source) && <option value={source}>{source}</option>}
      </select></label>
      {scope === 'file' && <button type="button" disabled={!source || chapter.isPending} onClick={() => chapter.mutate()} className="rounded bg-slate-900 text-white px-3 py-1 disabled:opacity-40">{chapter.isPending ? 'Compilation…' : 'Compiler ce fichier'}</button>}
      {scope === 'file' && source && <>
        <button type="button" disabled={files.indexOf(source) <= 0} onClick={() => void changeSource(files[files.indexOf(source) - 1]!)}>← Fichier</button>
        <button type="button" disabled={files.indexOf(source) >= files.length - 1} onClick={() => void changeSource(files[files.indexOf(source) + 1]!)}>Fichier →</button>
      </>}
      {sourceSomewhere && canSync && <label className="flex items-center gap-1 text-xs" title="Faire défiler ensemble le PDF et la source (le côté que vous manipulez mène). Un clic ou une sélection d'un côté montre toujours l'équivalent de l'autre.">
        <input type="checkbox" checked={syncScroll} onChange={toggleSyncScroll} /> Défilement lié
      </label>}
      {sourceSomewhere && <label className="flex items-center gap-1 text-xs" title={scope === 'file' ? 'Recompiler ce fichier seul à chaque enregistrement' : 'Recompiler le livre à chaque enregistrement, puis recharger le PDF à la même page'}>
        <input type="checkbox" checked={autoCompile} onChange={toggleAutoCompile} /> Compiler à l'enregistrement
      </label>}
      {scope === 'book' && <span className="text-xs text-slate-500">{pageMap.isPending ? 'Recherche des sources…' : !pageMap.data?.available ? 'SyncTeX absent : choisissez la source ou compilez à nouveau le livre.' : candidates.length > 1 ? 'Plusieurs sources sur cette page : choisissez le fichier à annoter.' : candidates.length === 0 ? 'Source inconnue sur cette page : sélection manuelle.' : 'Source détectée par SyncTeX.'}</span>}
      {scope === 'book' && candidates.length > 1 && <div className="w-full flex flex-wrap gap-2">{candidates.map(p => <button key={p} type="button" className="text-xs text-blue-700 underline" onClick={() => void changeSource(p)}>{p}</button>)}</div>}
      {dirty && scope === 'book' && !candidates.includes(source) && <p className="w-full text-xs text-amber-800">La note en cours reste liée à {source}. Enregistrez-la pour reprendre le suivi de la page.</p>}
    </div>}
    </>}
    {appliedInfo && <p role="status" className="flex items-center bg-green-50 px-4 py-2 text-sm text-green-800">{appliedInfo}
      <button type="button" className="ml-auto text-xs underline" onClick={() => setAppliedInfo('')}>Masquer</button></p>}
    {outdated && <p role="status" className="bg-amber-50 px-4 py-2 text-sm text-amber-800">Source modifiée : recompilez le fichier ou le livre depuis le projet pour actualiser le PDF.</p>}
    {(chapter.isError || (chapter.data && !chapter.data.success)) && <pre role="alert" className="max-h-40 overflow-auto bg-red-50 p-3 text-xs text-red-700">{chapter.isError ? aiError(chapter.error) : chapter.data?.log_tail}</pre>}
    {texQuery.isError && <p role="alert" className="p-2 text-red-700">{aiError(texQuery.error)}</p>}
    <div ref={panes} className="relative flex min-h-0 flex-1">
      {visEditor && <section aria-label="Source LaTeX" onPointerDownCapture={touch('editor')} onWheelCapture={touch('editor')} onKeyDownCapture={touch('editor')} className={`min-h-0 min-w-0 ${visPdf ? 'shrink-0' : 'flex-1'}`}
        style={visPdf ? { width: `${widths.editor}%` } : undefined}>
        {source
          ? <ReaderSourceEditor key={source} slug={slug} path={source} line={canSync && syncScroll ? undefined : editorLine} reloadKey={diskRevision}
              onDirty={setEditorDirty} onSaved={saved} onClose={paneOnly ? undefined : toggleEditor} status={compileStatus} reveal={editorReveal} tools={paneButton('source')}
              onCursorLine={line => { if (leads('editor')) void showInPdf(line, true) }}
              onViewLine={line => { if (syncScroll && leads('editor')) void showInPdf(line, false) }} />
          : <div className="flex h-full flex-col bg-white">
              <div className="flex items-center border-b border-slate-200 px-3 py-1.5 text-xs text-slate-500">Source LaTeX
                <span className="ml-auto">{paneButton('source')}</span>
                {!paneOnly && <button type="button" onClick={toggleEditor} aria-label="Replier la source" className="rounded px-2 py-1 hover:bg-slate-100">⟨</button>}</div>
              <p className="p-4 text-sm text-slate-600">{candidates.length > 1 ? 'Plusieurs fichiers sur cette page : choisissez-en un dans « Source / notes » (ou cliquez sur son nom ci-dessus).' : 'Choisissez le fichier à modifier dans « Source / notes ».'}</p>
            </div>}
      </section>}
      {visEditor && visPdf && <Splitter label="Largeur de la source LaTeX"
        onDrag={x => { const p = percentAt(x); if (p != null) setWidths({ ...widths, editor: Math.max(MIN_PANE, Math.min(p, 100 - MIN_PDF - (visNotes ? widths.notes : 0))) }) }}
        onStep={d => setWidths({ ...widths, editor: Math.max(MIN_PANE, Math.min(widths.editor + d, 100 - MIN_PDF - (visNotes ? widths.notes : 0))) })}
        onReset={() => setWidths({ ...widths, editor: DEFAULT_WIDTHS.editor })} />}
      <div onPointerDownCapture={touch('pdf')} onWheelCapture={touch('pdf')} onKeyDownCapture={touch('pdf')} className={`min-h-0 min-w-0 bg-slate-100 ${visPdf ? 'flex-1' : 'hidden'}`}>
        {format === 'epub' && fullPath ? <Suspense fallback={<LoadingBlock />}><EpubReader key={fullPath} url={fileUrl(slug, fullPath)} reading={reading} /></Suspense> : <>
          <div className={`h-full ${scope === 'file' ? 'hidden' : ''}`}>{fullPath ? <ReadingPdf key={`${fullPath}:${revision}`} url={fileUrl(slug, fullPath)} onSystemOpen={inDesktopApp ? () => void openPdf(slug, fullPath) : undefined} page={bookPage} onPage={p => { setBookPage(p); if (!dirty) setFollowSource(true) }}
            reveal={pdfReveal} tools={paneButton('pdf')} reading={reading}
            onPoint={canSync && !reading ? (page, x, y) => void showInSource(page, x, y, true) : undefined}
            onViewCenter={canSync && !reading ? (page, x, y) => { if (syncScroll && sourceSomewhere && leads('pdf')) void showInSource(page, x, y, false) } : undefined} /> : <p className="p-8">Aucun PDF compilé. Compilez le livre depuis le projet.</p>}</div>
          <div className={`h-full ${scope === 'book' ? 'hidden' : ''}`}>{currentFileUrl ? <ReadingPdf key={currentFileUrl} url={currentFileUrl} page={filePage} onPage={setFilePage} /> : <p className="p-8 text-slate-600">Sélectionnez une source, puis cliquez sur « Compiler ce fichier ». Son PDF sera affiché avec ses propres notes.</p>}</div>
        </>}
      </div>
      {visNotes && visPdf && !sheet && <Splitter label="Largeur des notes"
        onDrag={x => { const p = percentAt(x); if (p != null) setWidths({ ...widths, notes: Math.max(MIN_PANE, Math.min(100 - p, 100 - MIN_PDF - (visEditor ? widths.editor : 0))) }) }}
        onStep={d => setWidths({ ...widths, notes: Math.max(MIN_PANE, Math.min(widths.notes - d, 100 - MIN_PDF - (visEditor ? widths.editor : 0))) })}
        onReset={() => setWidths({ ...widths, notes: DEFAULT_WIDTHS.notes })} />}
      {(notesMounted || paneOnly === 'notes') && <aside className={`min-h-0 min-w-0 ${!visNotes ? 'hidden' : sheet ? 'absolute inset-x-0 bottom-0 z-30 h-[55%] border-t-2 border-slate-300 bg-white shadow-2xl' : visPdf ? 'shrink-0' : 'flex-1'}`}
        style={visNotes && visPdf && !sheet ? { width: `${widths.notes}%` } : undefined}>
        <div className="flex h-full min-h-0 flex-col">
        <div className="flex items-center border-b border-slate-200 bg-white px-3 py-1 text-xs text-slate-500">Notes de lecture
          {reading && format !== 'epub' && <select aria-label="Note affichée" value={source} onChange={e => void changeSource(e.target.value)} className="ml-3 min-h-9 min-w-0 flex-1 rounded border border-slate-300 px-1">
            <option value="">{candidates.length > 1 ? 'Notes globales (plusieurs chapitres sur cette page)' : 'Notes globales du livre'}</option>
            {[...new Set([...candidates, ...(source ? [source] : [])])].map(f => <option key={f} value={f}>{f}</option>)}
          </select>}
          {reading && <button type="button" onClick={() => setView(visPdf ? 'notes' : 'cote')} className="ml-2 min-h-9 rounded border border-slate-300 px-2">{visPdf ? '⤢ Agrandir' : '⤡ Réduire'}</button>}
          <span className="ml-auto">{paneButton('notes')}</span></div>
        <div className="min-h-0 flex-1">
        <div className={`h-full ${canUseSource ? 'hidden' : ''}`}><NotesPane slug={slug} quickNoteContext={pageLabel} autoSave={reading} onDirty={setGlobalDirty} /></div>
        {source && <div className={`h-full ${canUseSource ? '' : 'hidden'}`}><SourceNotesPane key={`${source}:${noteRevision}`} slug={slug} source={source} page={pageLabel} files={files} onDirty={setDirty} onApplied={applied} autoSave={reading} /></div>}
        </div>
        </div>
      </aside>}
    </div>
  </div>
}
