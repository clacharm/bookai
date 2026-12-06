import { createContext, useContext, type ReactNode } from 'react'

/** U4 (v0.16) : confirmation modale (voir `components/ui/ConfirmDialog.tsx`). */

export interface ConfirmOptions {
  title: ReactNode
  message?: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  /** Action destructrice : bouton rouge, focus initial sur Annuler. */
  danger?: boolean
}

export type ConfirmFn = (opts: ConfirmOptions) => Promise<boolean>

export const ConfirmContext = createContext<ConfirmFn | null>(null)

export function useConfirm(): ConfirmFn {
  const ctx = useContext(ConfirmContext)
  if (!ctx) throw new Error('useConfirm doit être utilisé sous <ConfirmProvider>')
  return ctx
}
