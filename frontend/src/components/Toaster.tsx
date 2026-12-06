import { useCallback, useMemo, useRef, useState } from 'react'
import { ToastContext, type ToastApi, type ToastKind } from '../hooks/useToast'

/** U4 (v0.12) : systeme de toasts minimal, sans dependance externe.
 *  Usage : const toast = useToast(); toast.success('Sauvegardé'). */

interface Toast {
  id: number
  kind: ToastKind
  text: string
}

const KIND_STYLE: Record<ToastKind, string> = {
  success: 'bg-green-600 text-white',
  error: 'bg-red-600 text-white',
  info: 'bg-slate-800 text-white',
  warning: 'bg-amber-500 text-white',
}

const KIND_ICON: Record<ToastKind, string> = {
  success: '✓',
  error: '✕',
  info: 'ⓘ',
  warning: '⚠',
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(1)

  const push = useCallback((kind: ToastKind, text: string) => {
    const id = nextId.current++
    setToasts((arr) => [...arr, { id, kind, text }])
    // Les erreurs restent plus longtemps a l'ecran.
    window.setTimeout(
      () => setToasts((arr) => arr.filter((t) => t.id !== id)),
      kind === 'error' ? 6000 : kind === 'warning' ? 4500 : 3000,
    )
  }, [])

  const api = useMemo<ToastApi>(
    () => ({
      success: (t) => push('success', t),
      error: (t) => push('error', t),
      info: (t) => push('info', t),
      warning: (t) => push('warning', t),
    }),
    [push],
  )

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2 max-w-sm" aria-live="polite" aria-atomic="false">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={
              'flex items-start gap-2 px-3 py-2 rounded shadow-lg text-sm ui-toast-in ' +
              KIND_STYLE[t.kind]
            }
            role={t.kind === 'error' ? 'alert' : 'status'}
          >
            <span className="font-bold">{KIND_ICON[t.kind]}</span>
            <span className="break-words">{t.text}</span>
            <button
              type="button"
              className="ml-auto opacity-70 hover:opacity-100"
              aria-label="Fermer"
              onClick={() =>
                setToasts((arr) => arr.filter((x) => x.id !== t.id))
              }
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
