import type { ReactNode } from 'react'

/** U4 (v0.16) : état vide (liste sans élément, recherche sans résultat). */

interface Props {
  icon?: string
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
  className?: string
}

export function EmptyState({ icon = '📭', title, description, action, className = '' }: Props) {
  return (
    <div className={`text-center py-10 px-4 text-slate-500 ui-fade-in ${className}`}>
      <div className="text-3xl mb-2" aria-hidden="true">
        {icon}
      </div>
      <div className="font-medium text-slate-700">{title}</div>
      {description && <div className="text-sm mt-1 max-w-md mx-auto">{description}</div>}
      {action && <div className="mt-4 flex justify-center gap-2">{action}</div>}
    </div>
  )
}
