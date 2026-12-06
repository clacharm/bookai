import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { fetchDashboard } from '../lib/api'

/** Dashboard projet (spec §28) : état complet du livre en un écran.
 *  Chaque carte renvoie vers l'outil concerné. */
export default function DashboardProjectView() {
  const { slug } = useParams<{ slug: string }>()
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['dashboard', slug],
    queryFn: () => fetchDashboard(slug!),
    enabled: !!slug,
  })

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-1">
        📊 Dashboard {data ? `— ${data.name}` : ''}
      </h1>
      {data && (
        <p className="text-sm text-slate-500 mb-6">
          {data.type}
          {data.n_volumes > 0 && ` · ${data.n_volumes} tomes`} ·{' '}
          {data.n_tex} fichiers .tex
        </p>
      )}

      {isLoading && (
        <p className="text-slate-500">
          Agrégation des analyses (rapide si déjà en cache)…
        </p>
      )}
      {isError && <p className="text-red-600">Erreur : {(error as Error).message}</p>}

      {data && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
          <Card
            title="Rédaction"
            value={`${data.n_words.toLocaleString('fr-FR')} mots`}
            sub={`${data.n_chapters} chapitres`}
            to={`/projects/${slug}`}
            tone="neutral"
          />
          <Card
            title="Git"
            value={data.git_branch ?? 'pas de dépôt'}
            sub={
              data.git_n_modified === 0
                ? 'arbre propre ✓'
                : `${data.git_n_modified} fichier(s) modifié(s)`
            }
            to={`/projects/${slug}`}
            tone={data.git_n_modified === 0 ? 'good' : 'warn'}
          />
          <Card
            title="Dernière compilation"
            value={data.last_compile_log ? data.last_compile_log : 'aucune'}
            sub={
              data.last_compile_at
                ? new Date(data.last_compile_at).toLocaleString('fr-FR')
                : '—'
            }
            to={`/projects/${slug}`}
            tone={data.last_compile_log ? 'neutral' : 'warn'}
          />
          <Card
            title="Références cassées"
            value={String(data.n_broken_refs)}
            sub={`${data.n_missing_figures} figures manquantes · ${data.n_orphan_labels} labels orphelins`}
            to={`/projects/${slug}/analyze`}
            tone={data.n_ref_errors === 0 ? 'good' : 'bad'}
          />
          <Card
            title="TODO / FIXME"
            value={String(data.n_todos)}
            sub="dans les sources"
            to={`/projects/${slug}/analyze`}
            tone={data.n_todos === 0 ? 'good' : 'warn'}
          />
          <Card
            title="Répétitions"
            value={String(data.n_repetitions)}
            sub="rapprochées (style)"
            to={`/projects/${slug}/analyze`}
            tone={data.n_repetitions === 0 ? 'good' : 'neutral'}
          />
          <Card
            title="Décisions mémorisées"
            value={String(data.n_decisions_ignored)}
            sub={`rejets · ${data.n_accepted_terms} termes acceptés`}
            to={`/projects/${slug}/decisions`}
            tone="neutral"
          />
          <Card
            title="Dictionnaire"
            value={`${data.n_accepted_terms} termes`}
            sub="jamais corrigés"
            to={`/projects/${slug}/allowlist`}
            tone="neutral"
          />
        </div>
      )}
    </div>
  )
}

const TONES = {
  good: 'border-green-200 bg-green-50',
  warn: 'border-amber-200 bg-amber-50',
  bad: 'border-red-200 bg-red-50',
  neutral: 'border-slate-200 bg-white',
} as const

function Card({
  title,
  value,
  sub,
  to,
  tone,
}: {
  title: string
  value: string
  sub: string
  to: string
  tone: keyof typeof TONES
}) {
  return (
    <Link
      to={to}
      className={`block rounded-lg border p-4 hover:shadow transition ${TONES[tone]}`}
    >
      <div className="text-xs uppercase tracking-wide text-slate-500">{title}</div>
      <div className="text-xl font-bold text-slate-900 mt-1 truncate" title={value}>
        {value}
      </div>
      <div className="text-xs text-slate-500 mt-0.5 truncate">{sub}</div>
    </Link>
  )
}
