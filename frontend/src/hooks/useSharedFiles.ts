import { useQuery } from '@tanstack/react-query'
import { fetchSharedFiles, type TexFileInfo } from '../lib/api'

export function useSharedFiles() {
  return useQuery<TexFileInfo[]>({
    queryKey: ['shared-files'],
    queryFn: fetchSharedFiles,
  })
}
