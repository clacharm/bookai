import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'
import { Spinner } from './Spinner'
import { buttonClass, type ButtonSize, type ButtonVariant } from './buttonClass'

/** U1 (v0.16) : bouton du design system.
 *
 *  Variantes : `primary` (action principale, bleu), `secondary` (gris clair,
 *  l'immense majorité des boutons), `ghost` (sans fond), `danger` (rouge),
 *  `dark` (ardoise, actions « système » : lire, dashboard), `success` (vert).
 *  Avec `to`, rend un `<Link>` de react-router au même aspect. */

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  /** Affiche un spinner et désactive le bouton. */
  loading?: boolean
  /** Lien interne : rend un `<Link>`. */
  to?: string
  /** Pleine largeur (boutons empilés d'un panneau d'actions). */
  block?: boolean
  children?: ReactNode
}

export function Button({
  variant = 'secondary',
  size = 'sm',
  loading = false,
  to,
  block = false,
  className = '',
  children,
  disabled,
  type = 'button',
  ...rest
}: ButtonProps) {
  const cls = buttonClass(variant, size, className, block)
  if (to) {
    const { title } = rest
    return (
      <Link to={to} className={cls} title={title} aria-disabled={disabled || undefined}>
        {children}
      </Link>
    )
  }
  return (
    <button type={type} className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading && <Spinner size="xs" className="shrink-0" />}
      {children}
    </button>
  )
}
