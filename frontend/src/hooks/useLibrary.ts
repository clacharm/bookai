import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { bulkKeywords, exportToBooks, fetchHealth, fetchLibrary, putKeywords, type BookCard } from '../lib/api'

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

/** Vrai si le backend tourne sous macOS : l'envoi vers Livres y est possible. */
export function useBooksExportAvailable(): boolean {
  const { data } = useQuery({ queryKey: ['health'], queryFn: fetchHealth, staleTime: Infinity })
  return data?.books_export ?? false
}
