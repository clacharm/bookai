import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { fetchSpecs, type SpecEntry } from '../lib/api'

/** L3 (v0.13) : documents de pilotage du livre rangés par type.
 *  - source=project → ouvre l'éditeur Docs du projet (?file=specs/...)
 *  - source=shared  → ouvre la bibliothèque _shared
 *  Le noyau imposé manquant est signalé en rouge. */
export default function SpecsView() {
  const { slug } = useParams<{ slug: string }>()
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['specs', slug],
    queryFn: () => fetchSpecs(slug!),
    enabled: !!slug,
  })

  const entryLink = (e: SpecEntry) =>
    e.source === 'project'
      ? `/projects/${slug}/docs?file=${encodeURIComponent(e.file)}`
      : `/shared?file=${encodeURIComponent(e.file)}`

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-1">Specs du livre</h1>
      <p className="text-sm text-slate-500 mb-5">
        Documents de pilotage rangés par type — spécifications partagées
        (héritées de <code className="font-mono">_shared</code>) et documents
        propres au livre.
      </p>

      {isLoading && <p className="text-slate-500">Chargement…</p>}
      {isError && (
        <p className="text-red-600">Erreur : {(error as Error).message}</p>
      )}

      {data && data.missing_required.length > 0 && (
        <div className="mb-5 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          ⚠ Noyau imposé incomplet — manquant dans{' '}
          <code className="font-mono">specs/</code> :{' '}
          {data.missing_required.join(', ')}
        </div>
      )}

      {data && (data.levels ?? []).length > 0 && (
        <section className="mb-6">
          <h2 className="font-semibold text-slate-800 mb-1">🧭 Consignes en cascade</h2>
          <p className="text-xs text-slate-500 mb-2">
            Chaque niveau s'ajoute aux précédents : <code className="font-mono">_shared</code> →
            collection → sous-collection → livre → tome. Liste complète :{' '}
            <code className="font-mono">bookai consignes</code>.
          </p>
          <div className="space-y-2">
            {(data.levels ?? []).map((lv) => (
              <div key={lv.kind + lv.directory} className="rounded border border-amber-200 bg-amber-50/50 px-3 py-2">
                <div className="flex items-baseline gap-2 text-sm">
                  <span className="text-[10px] px-1.5 py-0.5 rounded uppercase tracking-wide bg-amber-100 text-amber-800">
                    {lv.kind}
                  </span>
                  <span className="font-medium text-slate-800">{lv.label}</span>
                  <span className="font-mono text-xs text-slate-400">{lv.directory}/</span>
                </div>
                {lv.files.length === 0 && <p className="mt-1 text-xs text-slate-400">aucune consigne</p>}
                <ul className="mt-1 space-y-1">
                  {lv.files.map((f) => (
                    <li key={f.path} className="text-sm">
                      {f.project_file ? (
                        <Link
                          to={`/projects/${slug}/docs?file=${encodeURIComponent(f.project_file)}`}
                          className="font-mono text-xs text-blue-700 hover:underline"
                        >
                          {f.project_file}
                        </Link>
                      ) : (
                        <details>
                          <summary className="cursor-pointer font-mono text-xs text-slate-700">{f.path}</summary>
                          <pre className="mt-1 max-h-96 overflow-auto whitespace-pre-wrap rounded bg-white p-2 text-xs text-slate-700">
                            {f.content}
                          </pre>
                        </details>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}

      {data && (
        <div className="space-y-6">
          {data.categories.map((cat) => (
            <section key={cat.id}>
              <h2 className="font-semibold text-slate-800 mb-2">{cat.title}</h2>
              <ul className="space-y-1">
                {cat.entries.map((e) => (
                  <li
                    key={e.source + e.file}
                    className={
                      'flex items-center gap-3 border rounded px-3 py-2 text-sm ' +
                      (e.exists
                        ? 'bg-white border-slate-200'
                        : e.required
                          ? 'bg-red-50 border-red-200'
                          : 'bg-slate-50 border-slate-200 opacity-70')
                    }
                  >
                    <span
                      className={
                        'text-[10px] px-1.5 py-0.5 rounded shrink-0 uppercase tracking-wide ' +
                        (e.source === 'project'
                          ? 'bg-blue-100 text-blue-700'
                          : 'bg-purple-100 text-purple-700')
                      }
                    >
                      {e.source === 'project' ? 'livre' : 'partagé'}
                    </span>
                    <span className="flex-1 min-w-0 truncate">
                      {e.label}
                      {e.required && (
                        <span className="ml-1.5 text-[10px] text-slate-400">
                          (noyau imposé)
                        </span>
                      )}
                    </span>
                    <span className="font-mono text-xs text-slate-400 shrink-0 hidden sm:inline">
                      {e.file}
                    </span>
                    {e.exists ? (
                      <Link
                        to={entryLink(e)}
                        className="text-xs px-2.5 py-1 rounded bg-blue-600 text-white hover:bg-blue-700 shrink-0"
                      >
                        Ouvrir
                      </Link>
                    ) : (
                      <span
                        className={
                          'text-xs px-2 py-1 rounded shrink-0 ' +
                          (e.required
                            ? 'bg-red-100 text-red-700 font-medium'
                            : 'bg-slate-100 text-slate-400')
                        }
                      >
                        {e.required ? '✕ manquant' : 'absent'}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
