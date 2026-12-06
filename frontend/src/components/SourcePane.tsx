import { useEffect, useMemo, useRef, useState } from 'react'
import { LatexWorkbench } from './LatexWorkbench'

/** Marque visuelle pour une suggestion detectee dans le source (Lot 3 v0.5.2). */
export interface SuggestionMark {
  /** Offset absolu du paragraph_start dans le source */
  offset: number
  /** Longueur du paragraphe (zone visuelle) */
  length: number
  /** Decision prise sur cette suggestion */
  decision: 'pending' | 'accept' | 'reject' | 'ignore'
  /** Index dans l'historique pour navigation */
  index: number
}

interface Props {
  source: string
  /** Offset absolu du paragraphe en cours dans le source (highlight ligne) */
  paragraphStart?: number
  /** Longueur du paragraphe dans le source */
  paragraphLen?: number
  /** Offset absolu du segment fautif dans le source (highlight precis) */
  errorStart?: number
  /** Longueur du segment fautif */
  errorLen?: number
  /** Compat retro : ancien prop = paragraphStart */
  highlightStart?: number
  /** Compat retro */
  highlightLen?: number
  editable?: boolean
  onSave?: (newContent: string) => Promise<void> | void
  saving?: boolean
  /** v0.5.2 (Lot 3) : toutes les suggestions detectees a souligner dans le source */
  allSuggestions?: SuggestionMark[]
  /** Callback quand on clique sur une ligne contenant une suggestion */
  onSuggestionClick?: (index: number) => void
  /** v0.5.3 : true si une session de correction est en cours.
   *  Sert a afficher un warning : sauvegarder maintenant tue la session. */
  sessionRunning?: boolean
  /** U3 (v0.12) : callback quand l'utilisateur demande la reformulation de
   *  la selection courante (bouton flottant). */
  onReformulateSelection?: (text: string) => void
  /** I8 (v0.16) : slug du livre, pour la palette des commandes du style en édition. */
  slug?: string
  /** I8b : chemin du fichier édité (relatif au livre), pour l'orthographe en ligne. */
  file?: string
}

interface LineMeta {
  text: string
  /** Offset absolu du debut de cette ligne dans le source */
  offset: number
  /** True si cette ligne contient au moins une portion du paragraphe en cours */
  inParagraph: boolean
  /** True si cette ligne contient l'erreur exacte */
  hasError: boolean
  /** Col debut de l'erreur dans cette ligne (-1 si pas d'erreur) */
  errCol: number
  /** Col fin de l'erreur dans cette ligne (-1 si pas d'erreur) */
  errEndCol: number
}

function buildLineMetas(
  source: string,
  paraStart: number | undefined,
  paraLen: number | undefined,
  errStart: number | undefined,
  errLen: number | undefined,
): LineMeta[] {
  const lines = source.split('\n')
  const metas: LineMeta[] = []
  let offset = 0
  const paraEnd =
    paraStart !== undefined && paraLen !== undefined ? paraStart + paraLen : undefined
  const errEnd =
    errStart !== undefined && errLen !== undefined ? errStart + errLen : undefined

  for (const line of lines) {
    const lineEnd = offset + line.length
    const inParagraph =
      paraStart !== undefined &&
      paraEnd !== undefined &&
      lineEnd >= paraStart &&
      offset <= paraEnd

    let hasError = false
    let errCol = -1
    let errEndCol = -1
    if (
      errStart !== undefined &&
      errEnd !== undefined &&
      offset <= errEnd &&
      lineEnd >= errStart
    ) {
      hasError = true
      errCol = Math.max(0, errStart - offset)
      errEndCol = Math.min(line.length, errEnd - offset)
    }

    metas.push({
      text: line,
      offset,
      inParagraph,
      hasError,
      errCol,
      errEndCol,
    })
    offset = lineEnd + 1 // +1 pour le \n
  }
  return metas
}

export function SourcePane({
  source,
  paragraphStart,
  paragraphLen,
  errorStart,
  errorLen,
  highlightStart,
  highlightLen,
  editable = false,
  onSave,
  saving = false,
  allSuggestions,
  onSuggestionClick,
  sessionRunning = false,
  onReformulateSelection,
  slug,
  file,
}: Props) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(source)
  const containerRef = useRef<HTMLDivElement>(null)
  // U3 : selection courante + position du bouton flottant « Reformuler »
  // (coordonnees relatives au conteneur scrollable).
  const [selAction, setSelAction] = useState<{
    text: string
    top: number
    left: number
  } | null>(null)

  const handleMouseUp = () => {
    if (!onReformulateSelection || editing) return
    const sel = window.getSelection()
    const text = sel?.toString().trim() ?? ''
    if (!text || !sel || sel.rangeCount === 0 || !containerRef.current) {
      setSelAction(null)
      return
    }
    // La selection doit etre contenue dans le panneau source.
    const range = sel.getRangeAt(0)
    if (!containerRef.current.contains(range.commonAncestorContainer)) {
      setSelAction(null)
      return
    }
    const rect = range.getBoundingClientRect()
    const cRect = containerRef.current.getBoundingClientRect()
    setSelAction({
      text,
      top: rect.top - cRect.top + containerRef.current.scrollTop - 34,
      left: Math.max(8, rect.left - cRect.left),
    })
  }

  // Compat retro : si highlightStart/Len fournis sans paragraphStart/Len, les utiliser
  const effectiveParaStart = paragraphStart ?? highlightStart
  const effectiveParaLen = paragraphLen ?? highlightLen

  useEffect(() => {
    if (!editing) setDraft(source)
  }, [source, editing])

  const metas = useMemo(
    () => buildLineMetas(source, effectiveParaStart, effectiveParaLen, errorStart, errorLen),
    [source, effectiveParaStart, effectiveParaLen, errorStart, errorLen],
  )

  // Lot 3 : map ligne (1-based) -> liste de suggestions qui couvrent cette ligne.
  // Permet d'appliquer une bordure colorée sur les lignes contenant une faute.
  const lineSuggestions = useMemo(() => {
    const map = new Map<number, SuggestionMark[]>()
    if (!allSuggestions || allSuggestions.length === 0) return map
    for (const sg of allSuggestions) {
      const startLine = source.slice(0, sg.offset).split('\n').length
      const endLine = source.slice(0, sg.offset + sg.length).split('\n').length
      for (let l = startLine; l <= endLine; l++) {
        const arr = map.get(l)
        if (arr) arr.push(sg)
        else map.set(l, [sg])
      }
    }
    return map
  }, [source, allSuggestions])

  // Ligne courante = celle qui contient le DEBUT du paragraphe (ou de l'erreur)
  const lineNo = useMemo(() => {
    if (errorStart !== undefined) {
      const idx = metas.findIndex((m) => m.hasError)
      if (idx >= 0) return idx + 1
    }
    if (effectiveParaStart !== undefined) {
      const idx = metas.findIndex((m) => m.inParagraph)
      if (idx >= 0) return idx + 1
    }
    return -1
  }, [metas, errorStart, effectiveParaStart])

  useEffect(() => {
    if (editing || lineNo < 0 || !containerRef.current) return
    const line = containerRef.current.querySelector<HTMLElement>(`[data-line="${lineNo}"]`)
    line?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [lineNo, editing])

  const draftLines = draft.split('\n')
  const draftChanged = draft !== source

  return (
    <div className="h-full min-h-0 flex flex-col bg-slate-50">
      <div className="px-3 py-2 text-xs font-medium text-slate-600 border-b border-slate-200 bg-white shrink-0 flex items-center justify-between gap-2">
        <span>
          Source LaTeX
          {editing && draftChanged && (
            <span className="ml-2 text-amber-600">● modifié</span>
          )}
          {lineNo > 0 && !editing && (
            <span className="text-slate-400"> — ligne {lineNo}</span>
          )}
          {editing && (
            <span className="text-slate-400"> — {draftLines.length} lignes</span>
          )}
        </span>
        {editable && !editing && (
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200"
          >
            Éditer
          </button>
        )}
        {editable && editing && sessionRunning && (
          <span className="text-xs text-amber-600">
            Sauvegarder pendant une correction = redemarrer la session
          </span>
        )}
        {editable && editing && (
          <span className="flex gap-2">
            <button
              type="button"
              disabled={!draftChanged || saving}
              onClick={() => onSave?.(draft)}
              className={
                'text-xs px-2 py-1 rounded ' +
                (!draftChanged || saving
                  ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                  : 'bg-green-600 text-white hover:bg-green-700')
              }
            >
              {saving ? 'Sauvegarde…' : 'Sauvegarder'}
            </button>
            <button
              type="button"
              onClick={() => {
                setDraft(source)
                setEditing(false)
              }}
              disabled={saving}
              className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-50"
            >
              Annuler
            </button>
          </span>
        )}
      </div>

      {editing ? (
        <div className="flex-1 min-h-0">
          <LatexWorkbench
            value={draft}
            onChange={setDraft}
            onSave={draftChanged && !saving ? () => void onSave?.(draft) : undefined}
            slug={slug}
            spellcheckPath={file}
            autoFocus
          />
        </div>
      ) : (
        <div
          ref={containerRef}
          className="relative flex-1 min-h-0 overflow-y-auto overflow-x-auto font-mono text-xs"
          onMouseUp={handleMouseUp}
        >
          {/* U3 : bouton flottant au-dessus de la selection */}
          {selAction && (
            <button
              type="button"
              className="absolute z-20 px-2 py-1 rounded shadow-lg bg-indigo-600 text-white text-xs font-sans hover:bg-indigo-700"
              style={{ top: selAction.top, left: selAction.left }}
              // mousedown plutot que click : ne pas laisser le mouseup
              // suivant effacer la selection avant le declenchement.
              onMouseDown={(e) => {
                e.preventDefault()
                onReformulateSelection?.(selAction.text)
                setSelAction(null)
              }}
            >
              ✨ Reformuler la sélection
            </button>
          )}
          {metas.map((m, i) => {
            const lineNum = i + 1
            const sgs = lineSuggestions.get(lineNum) ?? []

            // Choix de la couleur de bordure gauche selon les suggestions
            // de la ligne. Priorite : pending > reject > accept > ignore.
            let sgBorder = ''
            if (sgs.length > 0) {
              if (sgs.some((s) => s.decision === 'pending')) {
                sgBorder = 'border-l-4 border-l-yellow-400'
              } else if (sgs.some((s) => s.decision === 'reject')) {
                sgBorder = 'border-l-4 border-l-amber-400'
              } else if (sgs.some((s) => s.decision === 'accept')) {
                sgBorder = 'border-l-4 border-l-green-400'
              } else {
                sgBorder = 'border-l-4 border-l-slate-300'
              }
            }

            const rowClass =
              'flex gap-3 px-2 ' +
              (m.inParagraph ? 'bg-amber-50 ' : '') +
              sgBorder +
              (sgs.length > 0 ? ' cursor-pointer hover:bg-yellow-50' : '')

            // Rendu de la ligne avec highlight precis de l'erreur si presente
            let lineContent
            if (m.hasError && m.errCol >= 0 && m.errEndCol > m.errCol) {
              const before = m.text.slice(0, m.errCol)
              const mid = m.text.slice(m.errCol, m.errEndCol)
              const after = m.text.slice(m.errEndCol)
              lineContent = (
                <span className="whitespace-pre">
                  {before}
                  <span className="bg-red-300 text-red-900 font-semibold rounded px-0.5">
                    {mid}
                  </span>
                  {after}
                </span>
              )
            } else if (sgs.length > 0 && sgs.some((s) => s.decision === 'pending')) {
              // Souligne pointille jaune pour suggestion pending sans erreur exacte.
              lineContent = (
                <span className="whitespace-pre underline decoration-yellow-500 decoration-dotted underline-offset-2">
                  {m.text || ' '}
                </span>
              )
            } else {
              lineContent = (
                <span className="whitespace-pre">{m.text || ' '}</span>
              )
            }

            const firstSg = sgs[0]
            const handleClick =
              firstSg && onSuggestionClick
                ? () => {
                    // UX : si l'utilisateur est en train de selectionner du
                    // texte (copier un extrait LaTeX), ne pas voler le clic
                    // pour naviguer vers la suggestion.
                    if (window.getSelection()?.toString()) return
                    onSuggestionClick(firstSg.index)
                  }
                : undefined
            const title =
              sgs.length > 0
                ? `${sgs.length} suggestion(s) — clic pour ouvrir`
                : undefined

            return (
              <div
                key={i}
                data-line={lineNum}
                className={rowClass}
                onClick={handleClick}
                title={title}
              >
                <span className="text-slate-400 select-none w-10 text-right shrink-0">
                  {lineNum}
                </span>
                {lineContent}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
