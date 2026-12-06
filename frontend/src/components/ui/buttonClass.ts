/** U1 (v0.16) : classes CSS du bouton (partagées avec les liens stylés en bouton). */

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'dark' | 'success'
export type ButtonSize = 'xs' | 'sm' | 'md'

const VARIANT: Record<ButtonVariant, string> = {
  primary: 'bg-blue-600 text-white hover:bg-blue-700 disabled:bg-blue-600/50',
  secondary: 'bg-slate-100 text-slate-800 hover:bg-slate-200 border border-transparent disabled:text-slate-400 disabled:hover:bg-slate-100',
  ghost: 'bg-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-800',
  danger: 'bg-red-50 text-red-700 border border-red-200 hover:bg-red-100',
  dark: 'bg-slate-900 text-white hover:bg-slate-700',
  success: 'bg-green-600 text-white hover:bg-green-700',
}

const SIZE: Record<ButtonSize, string> = {
  xs: 'text-xs px-2 py-0.5 gap-1',
  sm: 'text-sm px-3 py-1.5 gap-1.5',
  md: 'text-sm px-4 py-2 gap-2 font-medium',
}

const BASE =
  'inline-flex items-center justify-center rounded whitespace-nowrap transition-colors duration-150 ' +
  'disabled:cursor-not-allowed disabled:opacity-70 select-none'

export function buttonClass(variant: ButtonVariant = 'secondary', size: ButtonSize = 'sm', extra = '', block = false): string {
  return [BASE, VARIANT[variant], SIZE[size], block ? 'w-full' : '', extra].filter(Boolean).join(' ')
}
