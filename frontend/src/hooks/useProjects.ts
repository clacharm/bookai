import { useQuery } from '@tanstack/react-query'
import { fetchProjects, type ProjectSummary } from '../lib/api'

export function useProjects() {
  return useQuery<ProjectSummary[]>({
    queryKey: ['projects'],
    queryFn: fetchProjects,
  })
}
