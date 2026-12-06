/** Icônes SVG inline (trait = couleur du texte). Indépendantes des polices
 *  emoji de la machine : sous WebKitGTK (Linux), certains emoji sortaient en
 *  glyphe monochrome gris ou en carré. */

type IconProps = { size?: number; className?: string }

function base(size: number, className: string) {
  return {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 2,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true,
    className,
  }
}

/** Clavier : aide des raccourcis. */
export function KeyboardIcon({ size = 16, className = '' }: IconProps) {
  return (
    <svg {...base(size, className)}>
      <rect x="2" y="5" width="20" height="14" rx="2" />
      <path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M6 13h.01M18 13h.01M9 13h6" />
    </svg>
  )
}

/** Soleil : thème clair. */
export function SunIcon({ size = 16, className = '' }: IconProps) {
  return (
    <svg {...base(size, className)}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  )
}

/** Lune : thème sombre. */
export function MoonIcon({ size = 16, className = '' }: IconProps) {
  return (
    <svg {...base(size, className)}>
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  )
}

/** Écran : thème du système. */
export function MonitorIcon({ size = 16, className = '' }: IconProps) {
  return (
    <svg {...base(size, className)}>
      <rect x="2" y="3" width="20" height="14" rx="2" />
      <path d="M8 21h8M12 17v4" />
    </svg>
  )
}
