import { useQuery } from '@tanstack/react-query'
import {
  fetchLatexCommands,
  fetchSharedLatexCommands,
  type LatexCommandsResponse,
} from '../lib/api'

/** I8 (v0.16) : commandes et environnements définis par le style, pour la
 *  palette et l'autocomplétion de l'éditeur LaTeX. `shared` = styles de
 *  `_shared/` seulement (bibliothèque partagée) ; sinon ceux du livre `slug`. */
export function useLatexCommands(slug?: string, shared = false) {
  return useQuery<LatexCommandsResponse>({
    queryKey: ['latex-commands', shared ? '_shared' : slug],
    queryFn: () => (shared ? fetchSharedLatexCommands() : fetchLatexCommands(slug!)),
    enabled: shared || !!slug,
    staleTime: 60_000,
  })
}
