import { THEME_LABELS, nextThemePref, useTheme, type ThemePref } from '../../lib/theme'
import { MonitorIcon, MoonIcon, SunIcon } from './Icons'

const ICONS: Record<ThemePref, () => React.JSX.Element> = {
  system: () => <MonitorIcon />,
  light: () => <SunIcon />,
  dark: () => <MoonIcon />,
}

/** U1 (v0.16) : bouton de la barre d'en-tête qui fait tourner
 *  système → clair → sombre. */
export function ThemeToggle({ className = '' }: { className?: string }) {
  const { pref, cycle } = useTheme()
  return (
    <button
      type="button"
      onClick={cycle}
      className={`h-6 w-6 inline-flex items-center justify-center rounded opacity-80 hover:opacity-100 hover:bg-white/10 transition-colors ${className}`}
      title={`${THEME_LABELS[pref]} — cliquer : ${THEME_LABELS[nextThemePref(pref)].replace('Thème : ', '')}`}
      aria-label={THEME_LABELS[pref]}
    >
      {ICONS[pref]()}
    </button>
  )
}
