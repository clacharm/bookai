import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge, Kbd } from './ui'
import { wordDiff } from '../lib/wordDiff'

interface SuggestionData {
  paragraph_text: string
  original: string
  replacements: string[]
  message: string
  provider: string
}

export type Decision =
  | { type: 'accept'; index: number }
  | { type: 'reject' }
  | { type: 'ignore' }
  | { type: 'edit'; text: string }
  | { type: 'quit' }

interface Props {
  suggestion: SuggestionData | null
  /** progression "5 / 348" */
  progress?: { current: number; total: number }
  status?: string
  stats?: {
    accepted: number
    rejected: number
    ignored: number
    applied: number
  } | null
  errorMsg?: string | null
  onDecision: (d: Decision) => void
  /** Lot 2 : navigation et historique */
  historyMode?: boolean
  historyDecision?: 'accept' | 'reject' | 'ignore' | 'pending'
  onPrevious?: () => void
  onNext?: () => void
  canGoPrevious?: boolean
  canGoNext?: boolean
  historyPosition?: number
  historyTotal?: number
  /** Lot 4 : badge "auto-recompile a X/N" */
  autoRecompileBadge?: { current: number; every: number } | null
  /** v0.9 (F2) : autres providers ayant commente le meme paragraphe
   *  dans la session courante (hors le provider de cette suggestion). */
  otherProviders?: string[]
  /** M7 (v0.12) : texte LLM en cours de generation (streaming). Affiche
   *  pendant l'attente, avant l'arrivee de la suggestion. */
  llmStream?: string
  /** U2 (v0.16) : texte du source autour du paragraphe (contexte étendu). */
  context?: { before: string; after: string }
  /** U2 (v0.16) : compteurs de la session en cours, dérivés de l'historique. */
  sessionStats?: { accepted: number; rejected: number; ignored: number; elapsedSec: number }
  /** U2 (v0.16) : incrémenté par le parent (touche `e`) pour ouvrir l'édition. */
  editRequest?: number
}

const CONTEXT_KEY = 'bookai.correction.context'

function readContextPref(): boolean {
  try {
    return localStorage.getItem(CONTEXT_KEY) === '1'
  } catch {
    return false
  }
}

function formatElapsed(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  if (m >= 60) {
    const h = Math.floor(m / 60)
    return `${h}:${String(m % 60).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

/** U2 : rendu coloré d'un diff mot à mot (suppressions barrées, insertions vertes). */
function DiffView({ from, to }: { from: string; to: string }) {
  const segments = useMemo(() => wordDiff(from, to), [from, to])
  return (
    <span className="whitespace-pre-wrap break-words">
      {segments.map((seg, i) =>
        seg.type === 'equal' ? (
          <span key={i}>{seg.text}</span>
        ) : seg.type === 'del' ? (
          <del key={i} className="bg-red-100 text-red-800 line-through decoration-red-400 rounded-sm px-0.5">
            {seg.text}
          </del>
        ) : (
          <ins key={i} className="bg-green-100 text-green-800 no-underline rounded-sm px-0.5">
            {seg.text}
          </ins>
        ),
      )}
    </span>
  )
}

function SessionCounters({ stats }: { stats: { accepted: number; rejected: number; ignored: number; elapsedSec: number } }) {
  return (
    <span className="flex items-center gap-1.5 text-[11px] font-normal tabular-nums" aria-label="Statistiques de la session">
      <span className="text-green-700" title="Corrections acceptées">
        ✓ {stats.accepted}
      </span>
      <span className="text-slate-300" aria-hidden="true">
        ·
      </span>
      <span className="text-amber-700" title="Suggestions rejetées (mémorisées)">
        ✗ {stats.rejected}
      </span>
      <span className="text-slate-300" aria-hidden="true">
        ·
      </span>
      <span className="text-slate-500" title="Suggestions ignorées">
        ⤼ {stats.ignored}
      </span>
      <span className="text-slate-300" aria-hidden="true">
        ·
      </span>
      <span className="text-slate-500 font-mono" title="Durée de la session">
        {formatElapsed(stats.elapsedSec)}
      </span>
    </span>
  )
}

export function CorrectionPane({
  suggestion,
  progress,
  status,
  stats,
  errorMsg,
  onDecision,
  historyMode = false,
  historyDecision = 'pending',
  onPrevious,
  onNext,
  canGoPrevious = false,
  canGoNext = false,
  historyPosition,
  historyTotal,
  autoRecompileBadge,
  otherProviders,
  llmStream,
  context,
  sessionStats,
  editRequest = 0,
}: Props) {
  const [editing, setEditing] = useState(false)
  const [editText, setEditText] = useState('')
  const [showContext, setShowContext] = useState<boolean>(readContextPref)
  // U2 : remplacement survolé (prévisualisation du diff) ; null = le premier.
  const [hoverIndex, setHoverIndex] = useState<number | null>(null)
  const editArea = useRef<HTMLTextAreaElement>(null)

  // U2 : touche `e` dans le parent → ouvre l'édition avec le texte original.
  const lastEditRequest = useRef(editRequest)
  useEffect(() => {
    if (editRequest === lastEditRequest.current) return
    lastEditRequest.current = editRequest
    if (!suggestion || historyMode) return
    setEditText(suggestion.original)
    setEditing(true)
  }, [editRequest, suggestion, historyMode])

  // Nouvelle suggestion : on quitte l'édition et le survol.
  useEffect(() => {
    setEditing(false)
    setHoverIndex(null)
  }, [suggestion])

  useEffect(() => {
    if (editing) editArea.current?.focus()
  }, [editing])

  const toggleContext = () => {
    setShowContext((v) => {
      try {
        localStorage.setItem(CONTEXT_KEY, v ? '0' : '1')
      } catch {
        /* pas de stockage */
      }
      return !v
    })
  }

  if (errorMsg) {
    return (
      <div className="h-full p-6 bg-white">
        <div className="rounded border border-red-300 bg-red-50 p-4 text-red-700">
          {errorMsg}
        </div>
      </div>
    )
  }

  if (stats) {
    const elapsed = sessionStats?.elapsedSec ?? 0
    const decided = stats.accepted + stats.rejected + stats.ignored
    const perMin = elapsed >= 5 ? (decided / (elapsed / 60)).toFixed(1) : null
    return (
      <div className="h-full p-6 bg-white space-y-4 ui-fade-in">
        <div className="text-lg font-semibold text-green-700">Session terminée</div>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone="success" title="Corrections acceptées">
            ✓ {stats.accepted} acceptée{stats.accepted > 1 ? 's' : ''}
          </Badge>
          <Badge tone="warning" title="Suggestions rejetées (mémorisées)">
            ✗ {stats.rejected} rejetée{stats.rejected > 1 ? 's' : ''}
          </Badge>
          <Badge tone="neutral" title="Suggestions ignorées">
            ⤼ {stats.ignored} ignorée{stats.ignored > 1 ? 's' : ''}
          </Badge>
        </div>
        <dl className="space-y-1.5 text-sm">
          <div className="flex gap-2">
            <dt className="w-32 text-slate-500">Écrites</dt>
            <dd className="font-medium">{stats.applied}</dd>
          </div>
          {elapsed > 0 && (
            <div className="flex gap-2">
              <dt className="w-32 text-slate-500">Durée</dt>
              <dd className="font-mono">{formatElapsed(elapsed)}</dd>
            </div>
          )}
          {perMin && (
            <div className="flex gap-2">
              <dt className="w-32 text-slate-500">Rythme</dt>
              <dd>
                {perMin} décision{Number(perMin) > 1 ? 's' : ''}/min
              </dd>
            </div>
          )}
        </dl>
      </div>
    )
  }

  if (!suggestion) {
    return (
      <div className="h-full p-6 bg-white text-slate-500 text-sm space-y-3 overflow-y-auto">
        <div>{status ?? 'Connexion…'}</div>
        {/* M7 : generation LLM visible au fil de l'eau */}
        {llmStream && (
          <div className="rounded border border-indigo-200 bg-indigo-50/60 p-3">
            <div className="text-xs font-medium text-indigo-700 mb-1.5">
              ✨ Le LLM génère…
            </div>
            <div className="text-sm text-slate-700 whitespace-pre-wrap break-words font-mono text-xs">
              {llmStream}
              <span className="animate-pulse">▍</span>
            </div>
          </div>
        )}
      </div>
    )
  }

  // U2 : decoupe le paragraphe autour de TOUTES les occurrences du segment
  // fautif (le serveur ne transmet pas l'offset exact ; n'en surligner
  // qu'une etait arbitraire et trompeur quand le mot apparait plusieurs fois).
  const parts: { text: string; hit: boolean }[] = []
  {
    const para = suggestion.paragraph_text
    const needle = suggestion.original
    if (needle && para.includes(needle)) {
      let pos = 0
      for (;;) {
        const i = para.indexOf(needle, pos)
        if (i < 0) break
        if (i > pos) parts.push({ text: para.slice(pos, i), hit: false })
        parts.push({ text: needle, hit: true })
        pos = i + needle.length
      }
      if (pos < para.length) parts.push({ text: para.slice(pos), hit: false })
    } else {
      parts.push({ text: para, hit: !needle ? false : true })
    }
  }
  const nHits = parts.filter((p) => p.hit).length
  const previewReplacement: string | null =
    (hoverIndex !== null ? suggestion.replacements[hoverIndex] : suggestion.replacements[0]) ?? null

  const decisionLabel: Record<'accept' | 'reject' | 'ignore' | 'pending', string> = {
    accept: 'acceptée',
    reject: 'rejetée',
    ignore: 'ignorée',
    pending: 'en attente',
  }

  return (
    <div className="h-full min-h-0 flex flex-col bg-white">
      <div className="px-3 py-2 text-xs font-medium text-slate-600 border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
        <span className="flex items-center gap-3">
          <span>Correction</span>
          {sessionStats && <SessionCounters stats={sessionStats} />}
        </span>
        <span className="flex items-center gap-2">
          {autoRecompileBadge && (
            <span
              className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 text-[10px] font-normal"
              title="Recompile automatique du PDF apres N corrections acceptees"
            >
              ↻ Auto-recompile {autoRecompileBadge.current}/
              {autoRecompileBadge.every}
            </span>
          )}
          {progress && (
            <span className="text-slate-400">
              {progress.current} / {progress.total}
            </span>
          )}
        </span>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden p-4 space-y-4">
        {/* Lot 2 : navigation Precedent / Suivant + indicateur position */}
        {(onPrevious || onNext) && (historyTotal ?? 0) > 0 && (
          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              onClick={onPrevious}
              disabled={!canGoPrevious}
              className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-30 disabled:cursor-not-allowed"
            >
              ← Précédent
            </button>
            <span className="text-slate-500">
              {historyPosition} / {historyTotal}
            </span>
            <button
              type="button"
              onClick={onNext}
              disabled={!canGoNext}
              className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-30 disabled:cursor-not-allowed"
            >
              Suivant →
            </button>
            {historyMode && (
              <span className="ml-auto px-2 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200">
                Lecture seule — décision {decisionLabel[historyDecision]}
              </span>
            )}
          </div>
        )}

        {/* U2 : contexte étendu (texte du source avant / après le paragraphe) */}
        {context && (
          <div className="flex items-center justify-between -mb-2">
            <button
              type="button"
              onClick={toggleContext}
              aria-expanded={showContext}
              className="text-[11px] text-slate-500 hover:text-slate-800 px-1 py-0.5 rounded hover:bg-slate-100"
              title="Afficher le texte du source autour du paragraphe"
            >
              Contexte {showContext ? '▴' : '▾'}
            </button>
          </div>
        )}
        {context && showContext && context.before && (
          <pre className="text-xs leading-relaxed text-slate-400 whitespace-pre-wrap break-words font-sans border-l-2 border-slate-200 pl-2 -mb-2 ui-fade-in">
            {context.before}
          </pre>
        )}
        <div className="text-sm leading-relaxed break-words whitespace-pre-wrap">
          {parts.map((part, pi) =>
            part.hit ? (
              /* Segment fautif : pastel rouge + soulignement ondule (style
                 correcteur) + tooltip au survol expliquant la raison. */
              <span
                key={pi}
                className="relative group bg-red-100 text-red-900 px-1 rounded underline decoration-red-400 decoration-wavy underline-offset-4 cursor-help"
              >
                {part.text}
                <span className="pointer-events-none absolute left-1/2 -translate-x-1/2 bottom-full mb-1.5 hidden group-hover:block z-10 w-max max-w-sm rounded bg-slate-800 text-white text-xs px-2.5 py-1.5 shadow-lg whitespace-normal">
                  <span className="font-semibold">{suggestion.provider}</span> —{' '}
                  {suggestion.message}
                  {suggestion.replacements[0] && (
                    <>
                      {' '}
                      <span className="text-green-300 font-mono">
                        → {suggestion.replacements[0]}
                      </span>
                    </>
                  )}
                </span>
              </span>
            ) : (
              <span key={pi}>{part.text}</span>
            ),
          )}
        </div>
        {context && showContext && context.after && (
          <pre className="text-xs leading-relaxed text-slate-400 whitespace-pre-wrap break-words font-sans border-l-2 border-slate-200 pl-2 -mt-2 ui-fade-in">
            {context.after}
          </pre>
        )}
        {nHits > 1 && (
          <p className="text-[11px] text-amber-700 -mt-2">
            ⚠ « {suggestion.original} » apparaît {nHits} fois dans ce
            paragraphe — la correction s'appliquera à l'occurrence détectée
            par le moteur.
          </p>
        )}

        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
          <div className="font-medium text-slate-700">
            {suggestion.provider} — {suggestion.message}
          </div>
          {otherProviders && otherProviders.length > 0 && (
            <div
              className="text-[10px] text-slate-500"
              title="Autres providers ayant aussi suggere une correction sur ce paragraphe dans la session en cours"
            >
              ⓘ Aussi sur ce paragraphe : {otherProviders.join(', ')}
            </div>
          )}
        </div>

        {/* U2 : diff mot à mot original → remplacement (premier, ou celui survolé) */}
        {!editing && previewReplacement !== null && previewReplacement !== '' && (
          <div className="rounded border border-slate-200 bg-white p-3 text-sm space-y-1">
            <div className="text-[11px] text-slate-500 flex items-center gap-2">
              <span>Avant → après</span>
              {hoverIndex !== null && hoverIndex > 0 && (
                <span className="text-slate-400">(suggestion {hoverIndex + 1})</span>
              )}
            </div>
            <div>
              <DiffView from={suggestion.original} to={previewReplacement} />
            </div>
          </div>
        )}

        {!editing && (
          <>
            <div className="space-y-1">
              <div className="text-xs text-slate-500">Suggestions :</div>
              {suggestion.replacements.length === 0 && (
                <div className="text-sm text-slate-500 italic">
                  (aucune suggestion automatique — utiliser Éditer)
                </div>
              )}
              {suggestion.replacements.slice(0, 9).map((r, i) => (
                <button
                  key={i}
                  type="button"
                  disabled={historyMode}
                  className={
                    'block w-full text-left px-3 py-2 rounded bg-white border border-slate-200 ' +
                    (historyMode
                      ? 'opacity-50 cursor-not-allowed'
                      : 'hover:border-green-400 hover:bg-green-50')
                  }
                  onClick={() => onDecision({ type: 'accept', index: i })}
                  onMouseEnter={() => setHoverIndex(i)}
                  onMouseLeave={() => setHoverIndex(null)}
                  onFocus={() => setHoverIndex(i)}
                  onBlur={() => setHoverIndex(null)}
                >
                  <span className="font-mono text-xs text-slate-400 mr-2">
                    [{i + 1}]
                  </span>
                  <span className="font-medium text-green-700">{r}</span>
                </button>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                disabled={historyMode}
                className={
                  'px-3 py-1.5 rounded text-xs ' +
                  (historyMode
                    ? 'bg-slate-100 text-slate-400 cursor-not-allowed'
                    : 'bg-slate-100 hover:bg-slate-200')
                }
                onClick={() => {
                  setEditText(suggestion.original)
                  setEditing(true)
                }}
              >
                Éditer
              </button>
              <button
                type="button"
                disabled={historyMode}
                className={
                  'px-3 py-1.5 rounded text-xs ' +
                  (historyMode
                    ? 'bg-amber-50 text-amber-300 border border-amber-100 cursor-not-allowed'
                    : 'bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100')
                }
                onClick={() => onDecision({ type: 'reject' })}
              >
                Rejeter (mémorisé)
              </button>
              <button
                type="button"
                disabled={historyMode}
                className={
                  'px-3 py-1.5 rounded text-xs ' +
                  (historyMode
                    ? 'bg-slate-50 text-slate-400 cursor-not-allowed'
                    : 'bg-slate-50 hover:bg-slate-100')
                }
                onClick={() => onDecision({ type: 'ignore' })}
              >
                Ignorer
              </button>
              <button
                type="button"
                disabled={historyMode}
                className={
                  'ml-auto px-3 py-1.5 rounded text-xs ' +
                  (historyMode
                    ? 'bg-slate-400 text-white cursor-not-allowed'
                    : 'bg-slate-900 text-white hover:bg-slate-700')
                }
                onClick={() => onDecision({ type: 'quit' })}
              >
                Quitter
              </button>
            </div>

            <div className="text-xs text-slate-400 pt-2 border-t border-slate-100 leading-6">
              Raccourcis : <Kbd>a</Kbd> accepter · <Kbd>1</Kbd>-<Kbd>9</Kbd> choisir · <Kbd>r</Kbd> rejeter ·{' '}
              <Kbd>i</Kbd> ignorer · <Kbd>e</Kbd> éditer · <Kbd>←</Kbd> <Kbd>→</Kbd> précédent / suivant ·{' '}
              <Kbd>q</Kbd> quitter · <Kbd>?</Kbd> aide
            </div>
          </>
        )}

        {editing && (
          <div className="space-y-2">
            <label className="text-xs text-slate-500">Votre correction :</label>
            <textarea
              ref={editArea}
              className="w-full border border-slate-300 rounded px-2 py-1 text-sm font-mono"
              rows={3}
              value={editText}
              onChange={(e) => setEditText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  e.preventDefault()
                  setEditing(false)
                } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                  e.preventDefault()
                  onDecision({ type: 'edit', text: editText })
                  setEditing(false)
                }
              }}
            />
            <div className="text-[11px] text-slate-400">
              <Kbd>Ctrl</Kbd>+<Kbd>↵</Kbd> appliquer · <Kbd>Échap</Kbd> annuler
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                className="px-3 py-1.5 rounded bg-green-600 text-white hover:bg-green-700 text-xs"
                onClick={() => {
                  onDecision({ type: 'edit', text: editText })
                  setEditing(false)
                }}
              >
                Appliquer mon édition
              </button>
              <button
                type="button"
                className="px-3 py-1.5 rounded bg-slate-100 hover:bg-slate-200 text-xs"
                onClick={() => setEditing(false)}
              >
                Annuler
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
