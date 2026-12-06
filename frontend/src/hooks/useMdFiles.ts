import { useQuery } from '@tanstack/react-query'
import { fetchMdFiles, type TexFileInfo } from '../lib/api'

export function useMdFiles(slug: string | undefined, dir: string = '') {
  return useQuery<TexFileInfo[]>({
    queryKey: ['md-files', slug, dir],
    queryFn: () => fetchMdFiles(slug!, dir),
    enabled: !!slug,
  })
}
