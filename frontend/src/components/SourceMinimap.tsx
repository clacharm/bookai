interface SuggestionMark {
  /** Offset absolu dans le source */
  offset: number
  /** Decision prise : pending = en cours, accept/reject/ignore = traite */
  decision: 'pending' | 'accept' | 'reject' | 'ignore'
  /** Index dans l'historique (pour jump) */
  index: number
}

interface Props {
  source: string
  marks: SuggestionMark[]
  /** Offset du mark actuellement affiche (highlight blue) */
  currentOffset?: number
  /** Callback quand l'utilisateur clique sur un mark */
  onMarkClick?: (index: number) => void
}

/**
 * Mini-map verticale dans la marge du SourcePane : marques visuelles de
 * toutes les fautes detectees au cours de la session. Couleurs :
 *  - rouge   : pending (en attente de decision)
 *  - vert    : accepted
 *  - orange  : rejected
 *  - gris    : ignored
 * Le clic sur un mark declenche un saut en mode lecture seule sur
 * l'item d'historique correspondant.
 */
export function SourceMinimap({ source, marks, currentOffset, onMarkClick }: Props) {
  const totalLines = source.split('\n').length || 1

  return (
    <div className="w-3 h-full bg-slate-100 border-l border-slate-200 relative shrink-0">
      {marks.map((m) => {
        const lineNum = source.slice(0, m.offset).split('\n').length
        const topPct = ((lineNum - 1) / totalLines) * 100
        const color =
          m.decision === 'accept'
            ? 'bg-green-500'
            : m.decision === 'reject'
              ? 'bg-amber-500'
              : m.decision === 'ignore'
                ? 'bg-slate-400'
                : 'bg-red-500'
        const isCurrent =
          currentOffset !== undefined && Math.abs(m.offset - currentOffset) < 5
        return (
          <button
            key={m.index}
            type="button"
            onClick={() => onMarkClick?.(m.index)}
            className={
              'absolute w-full h-1.5 cursor-pointer hover:opacity-80 ' +
              color +
              (isCurrent ? ' ring-2 ring-blue-500' : '')
            }
            style={{ top: `${topPct}%` }}
            title={`Suggestion ${m.index + 1} (${m.decision})`}
          />
        )
      })}
    </div>
  )
}
