import type { ReactNode } from 'react'
import { Link } from 'react-router'

/** U3 (v0.16) : en-tête de page : lien retour, titre, sous-titre, actions. */

interface Props {
  title: ReactNode
  subtitle?: ReactNode
  /** Lien « ← … » au-dessus du titre. */
  back?: { to: string; label: string }
  actions?: ReactNode
  className?: string
}

export function PageHeader({ title, subtitle, back, actions, className = '' }: Props) {
  return (
    <header className={`mb-5 ${className}`}>
      {back && (
        <div className="mb-2 text-sm text-slate-500">
          <Link to={back.to} className="hover:underline">
            ← {back.label}
          </Link>
        </div>
      )}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold text-slate-900 leading-tight">{title}</h1>
          {subtitle && <div className="text-sm text-slate-500 mt-0.5">{subtitle}</div>}
        </div>
        {actions && <div className="flex items-center gap-2 flex-wrap shrink-0">{actions}</div>}
      </div>
    </header>
  )
}
