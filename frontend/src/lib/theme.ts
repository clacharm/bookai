import { useCallback, useEffect, useState } from 'react'

/** U1 (v0.16) : thème clair / sombre / système.
 *
 *  La préférence est mémorisée dans `localStorage` (`bookai.theme`) ; le
 *  thème résolu est posé sur `<html data-theme="light|dark">` et toute la
 *  feuille de style en découle (voir `index.css`). `index.html` applique la
 *  préférence avant le premier rendu pour éviter l'éclair blanc. */

export type ThemePref = 'system' | 'light' | 'dark'
export type ResolvedTheme = 'light' | 'dark'

export const THEME_KEY = 'bookai.theme'
const EVENT = 'bookai:theme'

export const THEME_LABELS: Record<ThemePref, string> = {
  system: 'Thème : comme le système',
  light: 'Thème : clair',
  dark: 'Thème : sombre',
}

export function getThemePref(): ThemePref {
  try {
    const v = localStorage.getItem(THEME_KEY)
    if (v === 'light' || v === 'dark' || v === 'system') return v
  } catch {
    /* pas de stockage */
  }
  return 'system'
}

function systemTheme(): ResolvedTheme {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function resolveTheme(pref: ThemePref): ResolvedTheme {
  return pref === 'system' ? systemTheme() : pref
}

export function applyTheme(pref: ThemePref): ResolvedTheme {
  const resolved = resolveTheme(pref)
  document.documentElement.dataset.theme = resolved
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { pref, resolved } }))
  return resolved
}

export function setThemePref(pref: ThemePref): void {
  try {
    if (pref === 'system') localStorage.removeItem(THEME_KEY)
    else localStorage.setItem(THEME_KEY, pref)
  } catch {
    /* pas de stockage */
  }
  applyTheme(pref)
}

const CYCLE: ThemePref[] = ['system', 'light', 'dark']
export function nextThemePref(pref: ThemePref): ThemePref {
  return CYCLE[(CYCLE.indexOf(pref) + 1) % CYCLE.length] ?? 'system'
}

export function useTheme() {
  const [pref, setPrefState] = useState<ThemePref>(getThemePref)
  const [resolved, setResolved] = useState<ResolvedTheme>(() => resolveTheme(getThemePref()))

  useEffect(() => {
    applyTheme(getThemePref())
    const onEvent = (e: Event) => {
      const d = (e as CustomEvent<{ pref: ThemePref; resolved: ResolvedTheme }>).detail
      setPrefState(d.pref)
      setResolved(d.resolved)
    }
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onMedia = () => {
      if (getThemePref() === 'system') applyTheme('system')
    }
    window.addEventListener(EVENT, onEvent)
    mq.addEventListener('change', onMedia)
    return () => {
      window.removeEventListener(EVENT, onEvent)
      mq.removeEventListener('change', onMedia)
    }
  }, [])

  const setPref = useCallback((p: ThemePref) => setThemePref(p), [])
  const cycle = useCallback(() => setThemePref(nextThemePref(getThemePref())), [])

  return { pref, resolved, setPref, cycle }
}
