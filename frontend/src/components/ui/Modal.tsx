import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

/** U1 (v0.16) : fenêtre modale accessible.
 *
 *  Portail dans `document.body`, voile semi-transparent, fermeture par Échap
 *  et clic hors de la boîte, focus posé dans la boîte à l'ouverture et rendu
 *  à l'élément précédent à la fermeture, défilement de la page bloqué. */

export type ModalSize = 'sm' | 'md' | 'lg' | 'xl' | 'full'

const SIZE: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
  full: 'max-w-[95vw]',
}

interface Props {
  open: boolean
  onClose: () => void
  title?: ReactNode
  /** Sous-titre sous le titre. */
  description?: ReactNode
  size?: ModalSize
  footer?: ReactNode
  /** Désactive la fermeture par clic hors de la boîte (confirmation critique). */
  dismissOnBackdrop?: boolean
  /** Classe du corps (défaut : `p-4 overflow-y-auto`). */
  bodyClassName?: string
  children?: ReactNode
}

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'

export function Modal({
  open,
  onClose,
  title,
  description,
  size = 'md',
  footer,
  dismissOnBackdrop = true,
  bodyClassName = 'p-4 overflow-y-auto',
  children,
}: Props) {
  const box = useRef<HTMLDivElement>(null)
  const previous = useRef<Element | null>(null)

  useEffect(() => {
    if (!open) return
    previous.current = document.activeElement
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    // Focus : premier élément focusable (hors bouton de fermeture) sinon la boîte.
    const t = window.setTimeout(() => {
      const el = box.current
      if (!el) return
      const focusables = Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((f) => !f.dataset.modalClose)
      ;(focusables[0] ?? el).focus()
    }, 0)
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        onClose()
      } else if (e.key === 'Tab' && box.current) {
        // Piège de focus : Tab boucle dans la boîte.
        const focusables = Array.from(box.current.querySelectorAll<HTMLElement>(FOCUSABLE))
        if (focusables.length === 0) return
        const first = focusables[0]!
        const last = focusables[focusables.length - 1]!
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      window.clearTimeout(t)
      document.removeEventListener('keydown', onKey, true)
      document.body.style.overflow = prevOverflow
      const p = previous.current as HTMLElement | null
      if (p && typeof p.focus === 'function') p.focus()
    }
  }, [open, onClose])

  if (!open) return null

  return createPortal(
    <div
      className="fixed inset-0 z-[90] flex items-center justify-center p-4 bg-black/50 ui-fade-in"
      onMouseDown={(e) => {
        if (dismissOnBackdrop && e.target === e.currentTarget) onClose()
      }}
    >
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? 'ui-modal-title' : undefined}
        tabIndex={-1}
        className={`w-full ${SIZE[size]} max-h-[90vh] flex flex-col bg-white rounded-lg shadow-[var(--shadow-pop)] border border-slate-200 ui-pop-in outline-none`}
      >
        {(title || description) && (
          <div className="px-4 py-3 border-b border-slate-200 flex items-start justify-between gap-3 shrink-0">
            <div className="min-w-0">
              {title && (
                <h2 id="ui-modal-title" className="font-semibold text-slate-900">
                  {title}
                </h2>
              )}
              {description && <p className="text-xs text-slate-500 mt-0.5">{description}</p>}
            </div>
            <button
              type="button"
              onClick={onClose}
              data-modal-close="1"
              aria-label="Fermer"
              className="text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded px-1.5 leading-none text-lg -mr-1"
            >
              ×
            </button>
          </div>
        )}
        <div className={`min-h-0 ${bodyClassName}`}>{children}</div>
        {footer && <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-end gap-2 shrink-0">{footer}</div>}
      </div>
    </div>,
    document.body,
  )
}
