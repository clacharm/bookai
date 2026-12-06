import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { fetchAppearance, putPalette } from '../lib/api'
import { useToast } from '../hooks/useToast'

/** L2 (v0.13) : apparence du livre — palette livre-couleur.sty (9 slots
 *  éditables avec aperçu) + fichiers .sty du projet et partagés. */
export default function AppearanceView() {
  const { slug } = useParams<{ slug: string }>()
  const qc = useQueryClient()
  const toast = useToast()
  const query = useQuery({
    queryKey: ['appearance', slug],
    queryFn: () => fetchAppearance(slug!),
    enabled: !!slug,
  })

  // Brouillon local des couleurs (name -> hex sans #)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [dirty, setDirty] = useState(false)

  useEffect(() => {
    if (query.data && !dirty) {
      setDraft(Object.fromEntries(query.data.palette.map((c) => [c.name, c.hex])))
    }
  }, [query.data, dirty])

  const mutation = useMutation({
    mutationFn: (colors: Record<string, string>) => putPalette(slug!, colors),
    onSuccess: () => {
      setDirty(false)
      qc.invalidateQueries({ queryKey: ['appearance', slug] })
      toast.success('Palette sauvegardée — recompiler pour voir le résultat')
    },
    onError: (e) => toast.error(`Sauvegarde échouée : ${(e as Error).message}`),
  })

  const setColor = (name: string, hexWithHash: string) => {
    setDraft((d) => ({ ...d, [name]: hexWithHash.replace('#', '').toUpperCase() }))
    setDirty(true)
  }

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-1">Apparence du livre</h1>
      <p className="text-sm text-slate-500 mb-5">
        Palette du livre (<code className="font-mono">livre-couleur.sty</code>,
        9 slots pilotant tout le style) et fichiers de style. Le style commun
        partagé ne se modifie jamais pour un livre : tout passe par la palette.
      </p>

      {query.isLoading && <p className="text-slate-500">Chargement…</p>}

      {query.data && query.data.palette_file === null && (
        <div className="rounded border border-amber-200 bg-amber-50 p-4 text-amber-800 text-sm mb-6">
          Ce livre n'a pas de <code className="font-mono">livre-couleur.sty</code>.
          Copier le gabarit depuis la bibliothèque partagée
          (<code className="font-mono">livre-couleur-template.sty</code>) pour
          activer la palette.
        </div>
      )}

      {query.data && query.data.palette.length > 0 && (
        <section className="mb-8">
          <h2 className="font-semibold text-slate-800 mb-3">🎨 Palette (9 slots)</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {query.data.palette.map((c) => (
              <label
                key={c.name}
                className="flex items-center gap-3 border border-slate-200 rounded px-3 py-2 bg-white cursor-pointer"
              >
                <input
                  type="color"
                  value={'#' + (draft[c.name] ?? c.hex)}
                  onChange={(e) => setColor(c.name, e.target.value)}
                  className="w-9 h-9 rounded cursor-pointer border-0 bg-transparent"
                />
                <span className="flex-1 min-w-0">
                  <span className="block font-mono text-sm">{c.name}</span>
                  <span className="block font-mono text-xs text-slate-400">
                    #{draft[c.name] ?? c.hex}
                  </span>
                </span>
              </label>
            ))}
          </div>
          <div className="flex items-center gap-3 mt-4">
            <button
              type="button"
              onClick={() => mutation.mutate(draft)}
              disabled={!dirty || mutation.isPending}
              className={
                'px-4 py-2 rounded text-sm font-medium ' +
                (!dirty || mutation.isPending
                  ? 'bg-slate-200 text-slate-400'
                  : 'bg-green-600 text-white hover:bg-green-700')
              }
            >
              {mutation.isPending ? 'Sauvegarde…' : '💾 Sauvegarder la palette'}
            </button>
            {dirty && (
              <button
                type="button"
                onClick={() => {
                  setDirty(false)
                  if (query.data) {
                    setDraft(
                      Object.fromEntries(query.data.palette.map((c) => [c.name, c.hex])),
                    )
                  }
                }}
                className="text-xs text-slate-500 hover:underline"
              >
                annuler les modifications
              </button>
            )}
          </div>
        </section>
      )}

      {query.data && (
        <section>
          <h2 className="font-semibold text-slate-800 mb-3">📄 Fichiers de style</h2>
          <ul className="space-y-1">
            {query.data.sty_files.map((f) => (
              <li
                key={f.source + f.path}
                className="flex items-center gap-3 border border-slate-200 rounded px-3 py-2 bg-white text-sm"
              >
                <span
                  className={
                    'text-[10px] px-1.5 py-0.5 rounded shrink-0 uppercase tracking-wide ' +
                    (f.source === 'project'
                      ? 'bg-blue-100 text-blue-700'
                      : 'bg-purple-100 text-purple-700')
                  }
                >
                  {f.source === 'project' ? 'livre' : 'partagé'}
                </span>
                <span className="flex-1 font-mono truncate">
                  {f.path}
                  {f.link_target && (
                    <span className="ml-2 text-xs text-slate-400 font-sans">→ lien vers _shared/{f.link_target}</span>
                  )}
                </span>
                {f.source === 'shared' || f.link_target ? (
                  <Link
                    to={`/shared?file=${encodeURIComponent(f.link_target ?? f.path)}`}
                    className="text-xs px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 shrink-0"
                    title={f.link_target ? 'Ce fichier est le style partagé : il s\'édite dans la bibliothèque _shared' : undefined}
                  >
                    {f.link_target ? '✏️ Éditer (partagé)' : 'Voir (partagé)'}
                  </Link>
                ) : (
                  <Link
                    to={`/projects/${slug}/edit?file=${encodeURIComponent(f.path)}`}
                    className="text-xs px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 shrink-0"
                    title="Ouvrir dans l'éditeur LaTeX (coloration, palette des commandes)"
                  >
                    ✏️ Éditer
                  </Link>
                )}
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-400 mt-3">
            💡 La version liseuse (option <code className="font-mono">ereader</code>{' '}
            du style commun) neutralise la palette : noir/gris, polices épaisses —
            bouton « 📱 Liseuse » sur la page projet.
          </p>
        </section>
      )}
    </div>
  )
}
