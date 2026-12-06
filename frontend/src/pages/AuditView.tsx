import { useMutation } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router'
import { fetchAudit, type AuditResponse } from '../lib/api'

export default function AuditView() {
  const { slug } = useParams<{ slug: string }>()
  const [params] = useSearchParams()
  const file = params.get('file') ?? undefined

  const mutation = useMutation<AuditResponse, Error>({
    mutationFn: () => fetchAudit(slug!, file),
  })

  const res = mutation.data

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>

      <header className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Audit TeXtidote</h1>
          <p className="text-sm text-slate-500 mt-1">
            Analyse document-level (structure, style, grammaire) du fichier{' '}
            <span className="font-mono">{file ?? 'principal (book.toml)'}</span>.
          </p>
        </div>
        <button
          type="button"
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending}
          className={
            'px-4 py-2 rounded font-medium ' +
            (mutation.isPending
              ? 'bg-slate-200 text-slate-400'
              : 'bg-blue-600 text-white hover:bg-blue-700')
          }
        >
          {mutation.isPending ? 'Analyse…' : '🔍 Lancer l’audit'}
        </button>
      </header>

      {mutation.isPending && (
        <p className="text-slate-500">
          TeXtidote analyse le document (la JVM peut mettre quelques secondes
          à démarrer)…
        </p>
      )}

      {mutation.isError && (
        <div className="rounded border border-red-200 bg-red-50 p-4 text-red-700">
          Erreur : {mutation.error.message}
        </div>
      )}

      {res && !res.available && (
        <div className="rounded border border-amber-200 bg-amber-50 p-4 text-amber-800">
          <p className="font-medium">TeXtidote n’est pas disponible.</p>
          <p className="text-sm mt-1">{res.message}</p>
          <p className="text-sm mt-2">
            Installation :{' '}
            <code className="font-mono bg-amber-100 px-1 rounded">
              brew install textidote
            </code>{' '}
            (ou voir le dépôt TeXtidote).
          </p>
        </div>
      )}

      {res && res.available && (
        <section>
          <p className="text-sm text-slate-600 mb-3">
            {res.n_warnings === 0
              ? 'Aucun avertissement — le document est propre selon TeXtidote. 🎉'
              : `${res.n_warnings} avertissement(s) sur ${res.file}.`}
          </p>
          <ul className="space-y-2">
            {[...res.warnings]
              .sort((a, b) => a.line - b.line || a.column - b.column)
              .map((w, i) => (
                <li
                  key={i}
                  className="border border-slate-200 rounded p-3 bg-white"
                >
                  <div className="flex items-start gap-3">
                    <span className="font-mono text-xs text-slate-400 mt-0.5 shrink-0">
                      L{w.line}:C{w.column}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-slate-800">{w.message}</p>
                      {w.suggestions.length > 0 && (
                        <div className="text-xs mt-1 flex flex-wrap gap-1">
                          {w.suggestions.map((s, si) => (
                            <span
                              key={si}
                              className="bg-green-50 border border-green-200 text-green-800 px-1.5 py-0.5 rounded font-mono"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </li>
              ))}
          </ul>
        </section>
      )}

      {!res && !mutation.isPending && !mutation.isError && (
        <p className="text-slate-400 italic">
          Lance l’audit pour analyser la structure et le style du document.
        </p>
      )}
    </div>
  )
}
