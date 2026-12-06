import { createContext, useContext } from 'react'

/** U4 (v0.12) : API des toasts (succes / erreur / info). */

export type ToastKind = 'success' | 'error' | 'info' | 'warning'

export interface ToastApi {
  success: (text: string) => void
  error: (text: string) => void
  info: (text: string) => void
  warning: (text: string) => void
}

export const ToastContext = createContext<ToastApi | null>(null)

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast doit être utilisé sous <ToastProvider>')
  return ctx
}
