/** Plateforme d'affichage : touche modificatrice à montrer dans les libellés
 *  de raccourcis (⌘ sur macOS, Ctrl ailleurs). Les gestionnaires de touches
 *  acceptent déjà les deux (`e.metaKey || e.ctrlKey`). */

export const isMac: boolean =
  typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)

/** Libellé de la touche modificatrice principale. */
export const MOD_KEY = isMac ? '⌘' : 'Ctrl'
