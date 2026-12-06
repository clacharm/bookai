import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import {
  compileDocument,
  fetchDocuments,
  inDesktopApp,
  openPdf,
  runProjectTask,
  type CompileResponse,
  type DocumentInfo,
  type DocumentOutput,
  type TaskResponse,
} from '../lib/api'
import { LoadingBlock } from '../components/ui'

/** Projets « recueil de documents » : supports de cours autonomes, en plusieurs
 *  versions (étudiant / enseignant), décrits dans [documents] du book.toml. */
export default function DocumentsView() {
  const { slug } = useParams<{ slug: string }>()
  const qc = useQueryClient()
  const [filter, setFilter] = useState('')
  const [lastLog, setLastLog] = useState<{ title: string; result: CompileResponse | TaskResponse } | null>(null)

  const query = useQuery({
    queryKey: ['documents', slug],
    queryFn: () => fetchDocuments(slug!),
    enabled: !!slug,
  })

  const compile = useMutation({
    mutationFn: ({ doc, out }: { doc: DocumentInfo; out: DocumentOutput }) =>
      compileDocument(slug!, doc.path, out.name),
    onSuccess: (result, { doc, out }) => {
      setLastLog({ title: `${doc.path}${out.label ? ` — ${out.label}` : ''}`, result })
      qc.invalidateQueries({ queryKey: ['documents', slug] })
    },
  })

  const task = useMutation({
    mutationFn: (name: string) => runProjectTask(slug!, name),
    onSuccess: (result, name) => {
      setLastLog({ title: `Tâche « ${name} »`, result })
      qc.invalidateQueries({ queryKey: ['documents', slug] })
    },
  })

  const groups = useMemo(() => {
    const docs = (query.data?.documents ?? []).filter((d) =>
      d.path.toLowerCase().includes(filter.toLowerCase()),
    )
    const map = new Map<string, DocumentInfo[]>()
    for (const d of docs) map.set(d.group, [...(map.get(d.group) ?? []), d])
    return [...map.entries()]
  }, [query.data, filter])

  if (query.isLoading) return <LoadingBlock text="Chargement des documents…" />
  if (query.isError) return <div className="p-8 text-red-600">Erreur : {(query.error as Error).message}</div>
  const data = query.data!

  const outputs = data.documents.flatMap((d) => d.outputs)
  const fresh = outputs.filter((o) => o.up_to_date).length
  const busyKey = compile.isPending ? `${compile.variables?.doc.path}|${compile.variables?.out.name}` : null

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug?.replaceAll('~', '/')}
        </Link>
      </div>

      <header className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900">Documents</h1>
        {!data.enabled ? (
          <p className="text-sm text-slate-500 mt-1">
            Ce projet ne déclare pas de section <code>[documents]</code> dans son book.toml.
          </p>
        ) : (
          <p className="text-sm text-slate-500 mt-1">
            {data.documents.length} documents · {outputs.length} PDF attendus · {fresh} à jour
            {data.variants.length > 0 && <> · versions : {data.variants.map((v) => v.label).join(', ')}</>}
          </p>
        )}
      </header>

      {data.tasks.length > 0 && (
        <section className="mb-6 bg-white rounded-lg border border-slate-200 p-4">
          <h2 className="font-semibold mb-2 text-sm">Tâches du projet</h2>
          <div className="flex flex-wrap gap-2">
            {data.tasks.map((name) => (
              <button
                key={name}
                type="button"
                disabled={task.isPending || compile.isPending}
                onClick={() => task.mutate(name)}
                className="px-3 py-1.5 rounded bg-slate-800 text-white text-sm hover:bg-slate-600 disabled:bg-slate-300"
              >
                {task.isPending && task.variables === name ? `${name}…` : `▶ ${name}`}
              </button>
            ))}
          </div>
        </section>
      )}

      {lastLog && <ResultPanel title={lastLog.title} result={lastLog.result} slug={slug!} />}
      {(compile.isError || task.isError) && (
        <div className="mb-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          Erreur : {(compile.error ?? task.error)?.message}
        </div>
      )}

      {data.enabled && (
        <input
          type="search"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filtrer (ex. UE2, TD, M3.1)…"
          className="mb-4 w-full rounded border border-slate-300 px-3 py-2 text-sm"
        />
      )}

      <div className="space-y-3">
        {groups.map(([group, docs]) => (
          <details key={group} open={groups.length <= 3 || filter !== ''} className="bg-white rounded-lg border border-slate-200">
            <summary className="cursor-pointer px-4 py-2 font-medium text-slate-800">
              📁 {group === '.' ? 'racine' : group}
              <span className="ml-2 text-xs font-normal text-slate-500">{docs.length} document(s)</span>
            </summary>
            <ul className="divide-y divide-slate-100">
              {docs.map((doc) => (
                <li key={doc.path} className="px-4 py-2 flex flex-wrap items-center gap-3">
                  <span className="flex-1 min-w-[12rem] font-mono text-sm text-slate-700 truncate" title={doc.path}>
                    {doc.path.split('/').pop()}
                  </span>
                  {doc.outputs.map((out) => {
                    const key = `${doc.path}|${out.name}`
                    return (
                      <span key={key} className="inline-flex items-center gap-1 text-xs">
                        <StatusDot out={out} />
                        <button
                          type="button"
                          disabled={compile.isPending || task.isPending}
                          onClick={() => compile.mutate({ doc, out })}
                          className="px-2 py-1 rounded border border-slate-300 hover:bg-slate-100 disabled:opacity-50"
                        >
                          {busyKey === key ? 'Compilation…' : `🔨 ${out.label ?? 'PDF'}`}
                        </button>
                        {out.exists && (
                          <a
                            href={`/api/projects/${slug}/files/${encodeURIComponent(out.pdf_path)}/raw`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => {
                              if (inDesktopApp) {
                                e.preventDefault()
                                if (slug && out.pdf_path) void openPdf(slug, out.pdf_path)
                              }
                            }}
                            className="underline hover:no-underline"
                          >
                            📄
                          </a>
                        )}
                      </span>
                    )
                  })}
                </li>
              ))}
            </ul>
          </details>
        ))}
      </div>
    </div>
  )
}

function StatusDot({ out }: { out: DocumentOutput }) {
  if (!out.exists) return <span title="PDF absent" className="text-slate-400">○</span>
  if (out.up_to_date) return <span title="PDF à jour" className="text-green-600">●</span>
  return <span title="Source modifiée depuis le PDF" className="text-amber-500">●</span>
}

function ResultPanel({ title, result, slug }: { title: string; result: CompileResponse | TaskResponse; slug: string }) {
  const pdf = 'pdf_path' in result ? result.pdf_path : null
  return (
    <div
      className={
        'mb-4 rounded border p-3 text-sm ' +
        (result.success ? 'border-green-300 bg-green-50 text-green-800' : 'border-red-300 bg-red-50 text-red-800')
      }
    >
      <div className="font-medium">
        {title} : {result.success ? 'OK' : `échec (exit ${result.return_code})`} ({result.duration_seconds.toFixed(1)}s)
      </div>
      {pdf && (
        <a
          href={`/api/projects/${slug}/files/${encodeURIComponent(pdf)}/raw`}
          target="_blank"
          rel="noreferrer"
          onClick={(e) => {
            if (inDesktopApp) {
              e.preventDefault()
              void openPdf(slug, pdf)
            }
          }}
          className="text-xs underline hover:no-underline"
        >
          📄 Ouvrir {pdf}
        </a>
      )}
      {(!result.success || !('pdf_path' in result)) && result.log_tail && (
        <pre className="mt-2 text-xs whitespace-pre-wrap font-mono max-h-48 overflow-y-auto">{result.log_tail}</pre>
      )}
    </div>
  )
}
