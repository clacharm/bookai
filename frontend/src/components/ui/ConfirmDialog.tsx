import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { ConfirmContext, type ConfirmFn, type ConfirmOptions } from '../../hooks/useConfirm'
import { Button } from './Button'
import { Modal } from './Modal'

/** U4 (v0.16) : confirmation modale remplaçant `window.confirm`.
 *
 *  Usage : `const confirm = useConfirm()` puis
 *  `if (await confirm({ title: 'Supprimer la note ?', danger: true })) …`.
 *  Entrée valide, Échap annule, le focus est sur « Annuler » par défaut
 *  (sur « Confirmer » si `danger` est faux). */

interface Pending {
  opts: ConfirmOptions
  resolve: (ok: boolean) => void
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null)
  const pendingRef = useRef<Pending | null>(null)

  const confirm = useCallback<ConfirmFn>((opts) => {
    // Une seule confirmation à la fois : la précédente est annulée.
    pendingRef.current?.resolve(false)
    return new Promise<boolean>((resolve) => {
      const p = { opts, resolve }
      pendingRef.current = p
      setPending(p)
    })
  }, [])

  const settle = useCallback((ok: boolean) => {
    pendingRef.current?.resolve(ok)
    pendingRef.current = null
    setPending(null)
  }, [])

  const value = useMemo(() => confirm, [confirm])
  const opts = pending?.opts
  const danger = opts?.danger ?? false

  return (
    <ConfirmContext.Provider value={value}>
      {children}
      <Modal
        open={pending !== null}
        onClose={() => settle(false)}
        title={opts?.title}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => settle(false)} autoFocus={danger}>
              {opts?.cancelLabel ?? 'Annuler'}
            </Button>
            <Button
              variant={danger ? 'danger' : 'primary'}
              onClick={() => settle(true)}
              autoFocus={!danger}
              onKeyDown={(e) => {
                if (e.key === 'Enter') settle(true)
              }}
            >
              {opts?.confirmLabel ?? 'Confirmer'}
            </Button>
          </>
        }
      >
        {opts?.message && <div className="text-sm text-slate-700">{opts.message}</div>}
      </Modal>
    </ConfirmContext.Provider>
  )
}
