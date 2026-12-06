import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { bulkKeywords, exportToBooks, fetchLibrary, putKeywords, type BookCard } from '../lib/api'

export function useLibrary() {
  return useQuery<BookCard[]>({ queryKey: ['library'], queryFn: fetchLibrary })
}

export function useSetKeywords(slug: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (keywords: string[]) => putKeywords(slug, keywords),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['library'] }),
  })
}

export function useBulkKeywords() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ slugs, add, remove }: { slugs: string[]; add: string[]; remove: string[] }) =>
      bulkKeywords(slugs, add, remove),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['library'] }),
  })
}

export function useExportToBooks() {
  return useMutation({
    mutationFn: ({ slugs, format }: { slugs: string[]; format: 'pdf' | 'liseuse' | 'epub' }) =>
      exportToBooks(slugs, format),
  })
}
