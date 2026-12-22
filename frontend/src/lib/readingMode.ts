import { useEffect, useState } from 'react'

/** Mode lecture : écran tactile sans souris (iPad) par défaut, sinon le dernier choix. */
export const READING_MODE_KEY = 'bookai.reader.lecture'
export const isTouchScreen = () => window.matchMedia('(pointer: coarse)').matches

/** Écran plus haut que large : les notes passent en panneau par-dessus la page. */
export function usePortrait(): boolean {
  const [portrait, setPortrait] = useState(() => window.matchMedia('(orientation: portrait)').matches)
  useEffect(() => {
    const mq = window.matchMedia('(orientation: portrait)')
    const change = () => setPortrait(mq.matches)
    mq.addEventListener('change', change)
    return () => mq.removeEventListener('change', change)
  }, [])
  return portrait
}

/** Partie de l'écran que le clavier virtuel laisse visible (iPadOS ne redimensionne pas la
 *  page). Pendant un zoom à deux doigts, la dernière valeur est gardée. */
export function useVisibleArea(active: boolean): { top: number; height: number } | null {
  const [area, setArea] = useState<{ top: number; height: number } | null>(null)
  useEffect(() => {
    const vv = window.visualViewport
    if (!active || !vv) return
    const update = () => { if (vv.scale <= 1.01) setArea({ top: vv.offsetTop, height: vv.height }) }
    update()
    vv.addEventListener('resize', update)
    vv.addEventListener('scroll', update)
    return () => { vv.removeEventListener('resize', update); vv.removeEventListener('scroll', update) }
  }, [active])
  return active ? area : null
}

// Dernière page (PDF) ou position (EPUB) lue, par fichier, sur cet appareil.
const positionKey = (file: string) => `bookai.reader.position:${file}`
export function readPosition(file: string): string | null {
  try { return localStorage.getItem(positionKey(file)) } catch { return null }
}
export function writePosition(file: string, value: string) {
  try { localStorage.setItem(positionKey(file), value) } catch { /* stockage indisponible */ }
}

export interface TouchStart { x: number; y: number; at: number }
/** Balayage horizontal net d'un doigt : 1 page suivante, -1 précédente, 0 autre geste.
 *  Le bord gauche de l'écran est laissé au retour arrière de Safari. */
export function swipeDirection(start: TouchStart, x: number, y: number): -1 | 0 | 1 {
  const dx = x - start.x, dy = y - start.y
  if (start.x < 24 || Date.now() - start.at > 700) return 0
  if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 2) return 0
  return dx < 0 ? 1 : -1
}
