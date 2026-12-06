import { useMutation, useQueryClient } from '@tanstack/react-query'
import { snapshotProject, type SnapshotResponse } from '../lib/api'
import { useToast } from '../hooks/useToast'

/**
 * Bouton « Snapshot Git » : commit l'ensemble des modifications du projet en
 * un clic, puis rafraichit le badge Git (invalidation de la query projet).
 */
export function SnapshotButton({ slug }: { slug: string }) {
  const qc = useQueryClient()
  const toast = useToast()
  const mutation = useMutation<SnapshotResponse, Error>({
    mutationFn: () => snapshotProject(slug),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['project', slug] })
      if (r.status === 'clean') toast.info('Rien à committer (arbre propre)')
      else toast.success(`Snapshot Git ${r.commit} créé`)
    },
    onError: (e) => toast.error(`Snapshot échoué : ${e.message}`),
  })

  const result = mutation.data
  let feedback: string | null = null
  if (mutation.isError) feedback = `Erreur : ${mutation.error.message}`
  else if (result?.status === 'clean') feedback = 'Rien à committer (arbre propre)'
  else if (result?.status === 'ok') feedback = `✓ Snapshot ${result.commit}`

  return (
    <div>
      <button
        type="button"
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending}
        className="w-full px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center disabled:opacity-50"
      >
        {mutation.isPending ? 'Snapshot…' : '📸 Snapshot Git'}
      </button>
      {feedback && (
        <p
          className={
            'text-xs mt-1 ' +
            (mutation.isError ? 'text-red-600' : 'text-slate-500')
          }
        >
          {feedback}
        </p>
      )}
    </div>
  )
}
