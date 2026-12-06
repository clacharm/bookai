import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { fetchAllowlist, putAllowlist } from '../lib/api'
import { useToast } from '../hooks/useToast'

/** A4 (v0.12) : éditeur de l'allowlist de termes techniques.
 *  Chaque terme ajouté ne sera plus jamais signalé par les correcteurs
 *  (latex-correct.toml, section [terms].allow). */
export default function AllowlistView() {
  const { slug } = useParams<{ slug: string }>()
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: ['allowlist', slug],
    queryFn: () => fetchAllowlist(slug!),
    enabled: !!slug,
  })

  const [terms, setTerms] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [dirty, setDirty] = useState(false)

  useEffect(() => {
    if (query.data && !dirty) setTerms(query.data.terms)
  }, [query.data, dirty])

  const toast = useToast()
  const mutation = useMutation({
    mutationFn: (t: string[]) => putAllowlist(slug!, t),
    onSuccess: (r) => {
      setDirty(false)
      qc.invalidateQueries({ queryKey: ['allowlist', slug] })
      toast.success(`Dictionnaire sauvegardé (${r.terms.length} termes)`)
    },
    onError: (e) => toast.error(`Sauvegarde échouée : ${(e as Error).message}`),
  })

  const addTerm = () => {
    const t = draft.trim()
    if (!t || terms.includes(t)) return
    setTerms((arr) => [...arr, t].sort((a, b) => a.localeCompare(b)))
    setDraft('')
    setDirty(true)
  }
  const removeTerm = (t: string) => {
    setTerms((arr) => arr.filter((x) => x !== t))
    setDirty(true)
  }

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-1">
        Dictionnaire technique
      </h1>
      <p className="text-sm text-slate-500 mb-5">
        Termes métier jamais signalés par les correcteurs (sensible à la
        casse). Stocké dans{' '}
        <code className="font-mono bg-slate-100 px-1 rounded">
          latex-correct.toml
        </code>
        {query.data && query.data.n_from_files > 0 && (
          <>
            {' '}
            — {query.data.n_from_files} terme(s) supplémentaires via
            fichiers externes (non éditables ici).
          </>
        )}
      </p>

      <div className="flex gap-2 mb-4">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') addTerm()
          }}
          placeholder="Ajouter un terme (ex : GEII, Nyquist, CoppeliaSim)…"
          className="flex-1 border border-slate-300 rounded px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={addTerm}
          disabled={!draft.trim()}
          className="px-4 py-2 rounded bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-40"
        >
          Ajouter
        </button>
      </div>

      {query.isLoading ? (
        <p className="text-slate-500">Chargement…</p>
      ) : terms.length === 0 ? (
        <p className="text-slate-400 italic mb-4">
          Aucun terme. Ajoute les noms propres et termes métier que les
          correcteurs signalent à tort.
        </p>
      ) : (
        <div className="flex flex-wrap gap-1.5 mb-5">
          {terms.map((t) => (
            <span
              key={t}
              className="inline-flex items-center gap-1 text-sm font-mono px-2 py-1 rounded bg-slate-100 border border-slate-200"
            >
              {t}
              <button
                type="button"
                onClick={() => removeTerm(t)}
                className="text-slate-400 hover:text-red-600 leading-none"
                title="Retirer ce terme"
                aria-label="Retirer ce terme"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}

      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => mutation.mutate(terms)}
          disabled={!dirty || mutation.isPending}
          className={
            'px-4 py-2 rounded text-sm font-medium ' +
            (!dirty || mutation.isPending
              ? 'bg-slate-200 text-slate-400'
              : 'bg-green-600 text-white hover:bg-green-700')
          }
        >
          {mutation.isPending ? 'Sauvegarde…' : '💾 Sauvegarder'}
        </button>
        {dirty && <span className="text-xs text-amber-600">modifications non sauvegardées</span>}
        {mutation.isSuccess && !dirty && (
          <span className="text-xs text-green-700">✓ sauvegardé</span>
        )}
        {mutation.isError && (
          <span className="text-xs text-red-600">
            Erreur : {(mutation.error as Error).message}
          </span>
        )}
      </div>
    </div>
  )
}
