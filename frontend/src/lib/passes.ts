import type { CorrectionModeId } from '../components/CorrectionControls'

/** C4 (v0.10) : ordre fixe des passes successives. L'utilisateur choisit
 *  lesquelles inclure ; elles s'enchaînent dans cet ordre (chaque passe
 *  applique ses corrections au fichier avant la suivante). */
export const PASS_SEQUENCE: CorrectionModeId[] = [
  'orthographe',
  'style-leger',
  'reformulation',
]

export const MODE_LABELS: Record<CorrectionModeId, string> = {
  orthographe: 'Orthographe & grammaire',
  'style-leger': 'Style léger',
  reformulation: 'Reformulation',
}

export interface PassRunUi {
  modes: CorrectionModeId[]
  index: number
  /** Nombre de corrections appliquées par passe (null = pas encore terminée). */
  applied: (number | null)[]
}
