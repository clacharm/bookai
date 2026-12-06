import type { HTMLAttributes, ReactNode } from 'react'

/** U1 (v0.16) : carte / panneau (fond surface, bordure fine, coins arrondis). */

interface CardProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  /** Titre affiché en tête, avec `actions` à droite. */
  title?: ReactNode
  actions?: ReactNode
  /** Rembourrage : `md` (p-5, défaut), `sm` (p-3), `none`. */
  padding?: 'none' | 'sm' | 'md'
  as?: 'section' | 'div' | 'article'
  children?: ReactNode
}

const PAD = { none: '', sm: 'p-3', md: 'p-5' }

export function Card({ title, actions, padding = 'md', as = 'section', className = '', children, ...rest }: CardProps) {
  const Tag = as
  return (
    <Tag className={`bg-white rounded-lg border border-slate-200 ${PAD[padding]} ${className}`} {...rest}>
      {(title || actions) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title && <h2 className="font-semibold text-slate-800">{title}</h2>}
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </div>
      )}
      {children}
    </Tag>
  )
}
