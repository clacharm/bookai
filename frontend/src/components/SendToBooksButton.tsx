import axios from 'axios'
import { useBooksExportAvailable, useExportToBooks } from '../hooks/useLibrary'
import { useToast } from '../hooks/useToast'

/** Envoie le PDF d'un livre (ou d'un tome : « slug#dossier ») dans l'app Livres, en un clic.
 *  N'apparaît que si le backend tourne sous macOS. */
export function SendToBooksButton({
  id,
  title,
  disabled = false,
  className = '',
}: {
  id: string
  title: string
  disabled?: boolean
  className?: string
}) {
  const available = useBooksExportAvailable()
  const exporter = useExportToBooks()
  const toast = useToast()
  if (!available) return null

  const send = () =>
    exporter.mutate(
      { slugs: [id], format: 'pdf' },
      {
        onSuccess: (r) => {
          if (r.exported.length === 0) {
            const reason = Object.values(r.skipped)[0] ?? 'pas de PDF compilé'
            toast.error(`« ${title} » non envoyé : ${reason}`)
            return
          }
          const notes: string[] = []
          const previous = Object.values(r.previous ?? {}).flat()
          if (previous.length > 0) notes.push(`supprimez l'ancienne copie dans Livres (${previous.join(', ')})`)
          if (r.stale.length > 0) notes.push('le PDF est plus ancien que les sources (à recompiler)')
          if (notes.length > 0) toast.warning(`« ${title} » envoyé dans Livres ; ${notes.join(' ; ')}`)
          else toast.success(`« ${title} » envoyé dans Livres`)
        },
        onError: (err) => {
          const detail = axios.isAxiosError(err) ? (err.response?.data?.detail ?? err.message) : String(err)
          toast.error(`Envoi vers Livres impossible : ${detail}`)
        },
      },
    )

  return (
    <button
      type="button"
      onClick={send}
      disabled={disabled || exporter.isPending}
      title={disabled ? 'Pas de PDF compilé' : `Envoyer le PDF de « ${title} » dans Livres`}
      aria-label={`Envoyer « ${title} » dans Livres`}
      className={`rounded border border-slate-300 px-1.5 py-0.5 text-[11px] text-slate-700 enabled:hover:bg-slate-100 disabled:opacity-30 ${className}`}
    >
      {exporter.isPending ? '…' : '📚'}
    </button>
  )
}
