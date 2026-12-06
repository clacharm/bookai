import { useQuery } from '@tanstack/react-query'
import { fetchTexFiles, type TexFileInfo } from '../lib/api'

export function useTexFiles(slug: string | undefined, dir: string = '') {
  return useQuery<TexFileInfo[]>({
    queryKey: ['tex-files', slug, dir],
    queryFn: () => fetchTexFiles(slug!, dir),
    enabled: !!slug,
  })
}
