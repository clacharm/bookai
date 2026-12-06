import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  compileProject,
  type CompileRequest,
  type CompileResponse,
} from '../lib/api'

interface CompileVars {
  slug: string
  req?: CompileRequest
}

export function useCompile() {
  const qc = useQueryClient()
  return useMutation<CompileResponse, Error, CompileVars>({
    mutationFn: ({ slug, req }) => compileProject(slug, req),
    onSuccess: (_data, vars) => {
      // Invalide le cache du projet pour recharger compile.last_log
      qc.invalidateQueries({ queryKey: ['project', vars.slug] })
      // Nouveaux livrables (PDF, liseuse, EPUB) à montrer dans la bibliothèque
      qc.invalidateQueries({ queryKey: ['library'] })
    },
  })
}
