import { useQuery } from '@tanstack/react-query'
import { fetchProject, type ProjectDetail } from '../lib/api'

export function useProject(slug: string | undefined) {
  return useQuery<ProjectDetail>({
    queryKey: ['project', slug],
    queryFn: () => fetchProject(slug!),
    enabled: !!slug,
  })
}
