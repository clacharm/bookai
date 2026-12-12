import { Link } from 'react-router'
import { FORMAT_LABELS, readUrl, type BookCard, type BookFormat } from '../lib/api'

/** Boutons de lecture d'un livre ou d'un tome (le tome passe dans `?volume=`). */
export function ReadLinks({ book, compact = false }: { book: BookCard; compact?: boolean }) {
  const pill = compact ? 'px-2 py-0.5 text-xs' : 'px-3 py-1.5 text-sm'
  return (
    <div className={compact ? 'flex flex-wrap gap-1 mt-0.5' : 'flex flex-col gap-2'}>
      {(['pdf', 'liseuse', 'epub'] as BookFormat[]).map((f) =>
        book.formats[f] ? (
          <Link
            key={f}
            to={readUrl(book, f)}
            title={book.formats[f] ?? undefined}
            className={`${pill} rounded bg-slate-900 text-white text-center hover:bg-slate-700`}
          >
            {compact ? '' : '📖 '}{FORMAT_LABELS[f]}
          </Link>
        ) : compact ? null : (
          <span key={f} className={`${pill} rounded bg-slate-100 text-slate-400 text-center`}>
            {FORMAT_LABELS[f]} — à compiler
          </span>
        ),
      )}
      {compact && !Object.values(book.formats).some(Boolean) && <span className="text-xs text-slate-400">à compiler</span>}
      <Link
        to={`${readUrl(book)}${book.volume_dir ? '&' : '?'}notes=1`}
        title="Notes de lecture : idées et améliorations, pour l'auteur et les IA"
        className={`${pill} rounded bg-amber-100 text-amber-900 text-center hover:bg-amber-200`}
      >
        📝 {compact ? 'Notes' : 'Notes de lecture'}
      </Link>
    </div>
  )
}
