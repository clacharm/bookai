/** U4 (v0.16) : indicateur d'activité (SVG, `animate-spin`). */

interface Props {
  size?: 'xs' | 'sm' | 'md' | 'lg'
  className?: string
  /** Texte pour les lecteurs d'écran. */
  label?: string
}

const SIZE = { xs: 'h-3 w-3', sm: 'h-4 w-4', md: 'h-6 w-6', lg: 'h-8 w-8' }

export function Spinner({ size = 'sm', className = '', label = 'Chargement' }: Props) {
  return (
    <svg
      className={`animate-spin ${SIZE[size]} ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      role="status"
      aria-label={label}
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
      <path className="opacity-80" fill="currentColor" d="M4 12a8 8 0 0 1 8-8v3a5 5 0 0 0-5 5H4z" />
    </svg>
  )
}

/** Bloc « Chargement… » centré, pour une page ou un panneau entier. */
export function LoadingBlock({ text = 'Chargement…', className = 'p-8' }: { text?: string; className?: string }) {
  return (
    <div className={`flex items-center gap-2 text-slate-500 text-sm ui-fade-in ${className}`}>
      <Spinner size="sm" />
      <span>{text}</span>
    </div>
  )
}
