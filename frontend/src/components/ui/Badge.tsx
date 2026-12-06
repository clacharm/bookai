import type { ReactNode } from 'react'

/** U1 (v0.16) : pastille d'état. */

export type BadgeTone = 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'accent'

const TONE: Record<BadgeTone, string> = {
  neutral: 'bg-slate-200 text-slate-600',
  success: 'bg-green-100 text-green-700',
  warning: 'bg-amber-100 text-amber-700',
  danger: 'bg-red-50 text-red-700',
  info: 'bg-blue-50 text-blue-700',
  accent: 'bg-purple-100 text-purple-700',
}

interface Props {
  tone?: BadgeTone
  title?: string
  className?: string
  /** Point coloré devant le texte. */
  dot?: boolean
  children: ReactNode
}

export function Badge({ tone = 'neutral', title, className = '', dot = false, children }: Props) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded whitespace-nowrap ${TONE[tone]} ${className}`}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" aria-hidden="true" />}
      {children}
    </span>
  )
}
