import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import {
  fetchReferences,
  fetchStyle,
  fetchTerminology,
  fetchTodos,
  type FileStyle,
  type RefIssue,
} from '../lib/api'

type Tab = 'references' | 'todos' | 'terminology' | 'style'
type Kind = RefIssue['kind']

const ALL_KINDS: Kind[] = [
  'broken-ref',
  'missing-figure',
  'missing-citation',
  'orphan-label',
  'uncited-entry',
]

const KIND_LABELS: Record<Kind, { label: string; cls: string }> = {
  'broken-ref': { label: 'réf. cassée', cls: 'bg-red-100 text-red-700' },
  'orphan-label': { label: 'label orphelin', cls: 'bg-amber-100 text-amber-700' },
  'missing-citation': { label: 'citation sans bib', cls: 'bg-red-100 text-red-700' },
  'uncited-entry': { label: 'bib jamais citée', cls: 'bg-slate-100 text-slate-600' },
  'missing-figure': { label: 'figure manquante', cls: 'bg-red-100 text-red-700' },
}

/** U1 : liste des problèmes de références, filtrable par type et groupée
 *  par fichier (701 items à plat sur un vrai livre = inutilisable). */
function RefIssuesList({
  issues,
  activeKinds,
  onToggleKind,
  slug,
}: {
  issues: RefIssue[]
  activeKinds: Set<Kind>
  onToggleKind: (k: Kind) => void
  slug: string
}) {
  const countsByKind = useMemo(() => {
    const m = new Map<Kind, number>()
    for (const it of issues) m.set(it.kind, (m.get(it.kind) ?? 0) + 1)
    return m
  }, [issues])

  const grouped = useMemo(() => {
    const m = new Map<string, RefIssue[]>()
    for (const it of issues) {
      if (!activeKinds.has(it.kind)) continue
      const arr = m.get(it.file)
      if (arr) arr.push(it)
      else m.set(it.file, [it])
    }
    return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  }, [issues, activeKinds])

  const nShown = grouped.reduce((acc, [, arr]) => acc + arr.length, 0)

  return (
    <div>
      {/* Chips de filtre par type, avec compteur */}
      <div className="flex flex-wrap gap-1.5 mb-4">
        {ALL_KINDS.filter((k) => (countsByKind.get(k) ?? 0) > 0).map((k) => {
          const active = activeKinds.has(k)
          return (
            <button
              key={k}
              type="button"
              onClick={() => onToggleKind(k)}
              className={
                'text-xs px-2.5 py-1 rounded-full border transition ' +
                (active
                  ? KIND_LABELS[k].cls + ' border-transparent font-medium'
                  : 'bg-white text-slate-400 border-slate-200 line-through')
              }
              title={active ? 'Cliquer pour masquer' : 'Cliquer pour afficher'}
            >
              {KIND_LABELS[k].label} ({countsByKind.get(k)})
            </button>
          )
        })}
        <span className="text-xs text-slate-400 self-center ml-1">
          {nShown} affiché(s)
        </span>
      </div>

      {/* Groupes par fichier */}
      <div className="space-y-4">
        {grouped.map(([file, items]) => (
          <div key={file}>
            <h3 className="font-mono text-xs text-slate-500 mb-1.5 sticky top-0 bg-slate-50/90 backdrop-blur py-1">
              {file}{' '}
              <span className="text-slate-400">({items.length})</span>
            </h3>
            <ul className="space-y-1">
              {items.map((it, i) => (
                <li
                  key={i}
                  className="flex items-center gap-3 border border-slate-200 rounded px-3 py-1.5 bg-white text-sm"
                >
                  <span
                    className={
                      'text-xs px-1.5 py-0.5 rounded shrink-0 ' +
                      KIND_LABELS[it.kind].cls
                    }
                  >
                    {KIND_LABELS[it.kind].label}
                  </span>
                  <span className="font-mono text-xs text-slate-400 shrink-0 w-10 text-right">
                    :{it.line}
                  </span>
                  <span className="flex-1 min-w-0 truncate">{it.message}</span>
                  <FixLink slug={slug} file={it.file} line={it.line} />
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  )
}

/** Lien « ouvrir dans la vue correction au bon endroit » (A2). */
function FixLink({ slug, file, line }: { slug: string; file: string; line: number }) {
  return (
    <Link
      to={`/projects/${slug}/correct?file=${encodeURIComponent(file)}&line=${line}`}
      className="text-xs text-blue-600 hover:underline whitespace-nowrap"
      title="Ouvrir la vue correction sur cette ligne"
    >
      → corriger
    </Link>
  )
}

export default function AnalysisView() {
  const { slug } = useParams<{ slug: string }>()
  const [tab, setTab] = useState<Tab>('references')
  // U1 : filtres par type de probleme (tous actifs par defaut)
  const [activeKinds, setActiveKinds] = useState<Set<Kind>>(
    () => new Set(ALL_KINDS),
  )
  const toggleKind = (k: Kind) =>
    setActiveKinds((prev) => {
      const next = new Set(prev)
      if (next.has(k)) next.delete(k)
      else next.add(k)
      return next
    })

  const refsQ = useQuery({
    queryKey: ['analyze-refs', slug],
    queryFn: () => fetchReferences(slug!),
    enabled: !!slug,
  })
  const todosQ = useQuery({
    queryKey: ['analyze-todos', slug],
    queryFn: () => fetchTodos(slug!),
    enabled: !!slug,
  })
  const termQ = useQuery({
    queryKey: ['analyze-term', slug],
    queryFn: () => fetchTerminology(slug!),
    enabled: !!slug && tab === 'terminology', // plus lourd : a la demande
  })
  const styleQ = useQuery({
    queryKey: ['analyze-style', slug],
    queryFn: () => fetchStyle(slug!),
    enabled: !!slug && tab === 'style', // C6, a la demande
  })

  // M6 : le badge rouge ne compte que les vraies erreurs (les labels
  // orphelins / entrees bib non citees sont des infos, souvent volontaires).
  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: 'references', label: 'Références', badge: refsQ.data?.n_errors },
    { id: 'todos', label: 'TODO', badge: todosQ.data?.n_todos },
    { id: 'terminology', label: 'Terminologie' },
    { id: 'style', label: 'Style & lisibilité' },
  ]

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-1">Analyses</h1>
      <p className="text-sm text-slate-500 mb-5">
        Vérifications statiques du projet — chaque problème ouvre la vue
        correction au bon endroit.
      </p>

      <div className="flex gap-1 border-b border-slate-200 mb-5">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={
              'px-4 py-2 text-sm rounded-t border-b-2 -mb-px transition ' +
              (tab === t.id
                ? 'border-blue-600 text-blue-700 font-medium bg-blue-50/50'
                : 'border-transparent text-slate-500 hover:text-slate-800')
            }
          >
            {t.label}
            {t.badge !== undefined && t.badge > 0 && (
              <span className="ml-1.5 text-xs px-1.5 py-0.5 rounded-full bg-red-100 text-red-700">
                {t.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {tab === 'references' && (
        <section>
          {refsQ.isLoading && <p className="text-slate-500">Analyse…</p>}
          {refsQ.isError && (
            <p className="text-red-600">Erreur : {(refsQ.error as Error).message}</p>
          )}
          {refsQ.data && (
            <>
              <p className="text-sm text-slate-600 mb-3">
                {refsQ.data.n_labels} labels · {refsQ.data.n_refs} références ·{' '}
                {refsQ.data.n_citations} citations · {refsQ.data.n_bib_entries}{' '}
                entrées bib · {refsQ.data.n_graphics} figures —{' '}
                <strong
                  className={refsQ.data.n_errors ? 'text-red-700' : 'text-green-700'}
                >
                  {refsQ.data.n_errors} erreur(s)
                </strong>
                {refsQ.data.n_issues > refsQ.data.n_errors && (
                  <span className="text-slate-500">
                    {' '}
                    + {refsQ.data.n_issues - refsQ.data.n_errors} info(s)
                  </span>
                )}
              </p>
              {refsQ.data.n_issues === 0 ? (
                <p className="text-green-700">
                  Toutes les références sont cohérentes. 🎉
                </p>
              ) : (
                <RefIssuesList
                  issues={refsQ.data.issues}
                  activeKinds={activeKinds}
                  onToggleKind={toggleKind}
                  slug={slug!}
                />
              )}
            </>
          )}
        </section>
      )}

      {tab === 'todos' && (
        <section>
          {todosQ.isLoading && <p className="text-slate-500">Scan…</p>}
          {todosQ.data && todosQ.data.n_todos === 0 && (
            <p className="text-green-700">Aucun TODO/FIXME en attente. 🎉</p>
          )}
          {todosQ.data && todosQ.data.n_todos > 0 && (
            <ul className="space-y-1.5">
              {todosQ.data.todos.map((t, i) => (
                <li
                  key={i}
                  className="flex items-center gap-3 border border-slate-200 rounded px-3 py-2 bg-white text-sm"
                >
                  <span
                    className={
                      'text-xs px-1.5 py-0.5 rounded shrink-0 ' +
                      (t.tag === 'FIXME'
                        ? 'bg-red-100 text-red-700'
                        : 'bg-amber-100 text-amber-700')
                    }
                  >
                    {t.tag}
                  </span>
                  <span className="font-mono text-xs text-slate-400 shrink-0">
                    {t.file}:{t.line}
                  </span>
                  <span className="flex-1 min-w-0 truncate">{t.text || '(sans description)'}</span>
                  <FixLink slug={slug!} file={t.file} line={t.line} />
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {tab === 'terminology' && (
        <section>
          {termQ.isLoading && (
            <p className="text-slate-500">
              Analyse plein-livre (parse LaTeX, peut prendre quelques secondes)…
            </p>
          )}
          {termQ.data && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div>
                <h2 className="font-semibold mb-2 text-sm">
                  ⚠ Variantes de casse ({termQ.data.case_variants.length})
                </h2>
                {termQ.data.case_variants.length === 0 ? (
                  <p className="text-sm text-green-700">Casse cohérente.</p>
                ) : (
                  <ul className="space-y-1.5 text-sm">
                    {termQ.data.case_variants.map((cv, i) => (
                      <li key={i} className="border border-amber-200 bg-amber-50 rounded px-3 py-2">
                        {cv.variants.map(([form, n], j) => (
                          <span key={j}>
                            {j > 0 && <span className="text-slate-400"> vs </span>}
                            <span className="font-mono">{form}</span>
                            <span className="text-slate-500"> ({n}×)</span>
                          </span>
                        ))}
                      </li>
                    ))}
                  </ul>
                )}
                <h2 className="font-semibold mb-2 mt-5 text-sm">
                  ⚠ Acronymes jamais définis ({termQ.data.undefined_acronyms.length})
                </h2>
                <div className="flex flex-wrap gap-1.5">
                  {termQ.data.undefined_acronyms.map((a) => (
                    <span
                      key={a}
                      className="text-xs font-mono px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-700"
                    >
                      {a}
                    </span>
                  ))}
                </div>
              </div>
              <div>
                <h2 className="font-semibold mb-2 text-sm">Acronymes les plus fréquents</h2>
                <ul className="text-sm space-y-0.5">
                  {termQ.data.top_acronyms.slice(0, 15).map(([a, n]) => (
                    <li key={a} className="flex justify-between border-b border-slate-100 py-0.5">
                      <span className="font-mono">{a}</span>
                      <span className="text-slate-500">{n}×</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      )}

      {tab === 'style' && (
        <section>
          {styleQ.isLoading && (
            <p className="text-slate-500">Analyse du style par chapitre…</p>
          )}
          {styleQ.isError && (
            <p className="text-red-600">Erreur : {(styleQ.error as Error).message}</p>
          )}
          {styleQ.data && (
            <>
              <p className="text-sm text-slate-600 mb-3">
                {styleQ.data.n_files} fichier(s) analysé(s) ·{' '}
                {styleQ.data.n_repetitions_total} répétition(s) rapprochée(s).
                <span className="text-slate-400">
                  {' '}
                  Lisibilité : Flesch FR heuristique (élevé = facile).
                </span>
              </p>
              <div className="space-y-3">
                {styleQ.data.files.map((f) => (
                  <FileStyleCard key={f.file} f={f} slug={slug!} />
                ))}
              </div>
            </>
          )}
        </section>
      )}
    </div>
  )
}

/** C6 : carte de style d'un fichier (métriques + détails dépliables). */
function FileStyleCard({ f, slug }: { f: FileStyle; slug: string }) {
  const readabilityCls =
    f.readability === null
      ? 'text-slate-400'
      : f.readability >= 60
        ? 'text-green-700'
        : f.readability >= 40
          ? 'text-amber-700'
          : 'text-red-700'
  const hasDetails = f.overused.length > 0 || f.repetitions.length > 0
  return (
    <details className="border border-slate-200 rounded bg-white">
      <summary className="px-3 py-2 cursor-pointer flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <span className="font-mono text-xs flex-1 min-w-0 truncate">{f.file}</span>
        <span className="text-slate-500">{f.n_words.toLocaleString('fr-FR')} mots</span>
        <span className="text-slate-500" title="Longueur moyenne des phrases (mots)">
          ⌀ {f.avg_sentence_words} mots/phrase
        </span>
        <span
          className={f.pct_long_sentences > 15 ? 'text-amber-700' : 'text-slate-500'}
          title="Pourcentage de phrases de plus de 30 mots"
        >
          {f.pct_long_sentences}% longues
        </span>
        <span className={readabilityCls} title="Lisibilité Flesch FR (0-100, élevé = facile)">
          {f.readability === null ? '—' : `lisibilité ${f.readability}`}
        </span>
        {f.repetitions.length > 0 && (
          <span className="text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-700">
            {f.repetitions.length} répét.
          </span>
        )}
      </summary>
      {hasDetails && (
        <div className="px-3 pb-3 pt-1 border-t border-slate-100 space-y-3">
          {f.overused.length > 0 && (
            <div>
              <div className="text-xs font-medium text-slate-500 mb-1">
                Mots surutilisés (densité / 1000 mots)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {f.overused.map((o) => (
                  <span
                    key={o.word}
                    className="text-xs font-mono px-2 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-800"
                    title={`${o.count} occurrences`}
                  >
                    {o.word} ({o.per_1000})
                  </span>
                ))}
              </div>
            </div>
          )}
          {f.repetitions.length > 0 && (
            <div>
              <div className="text-xs font-medium text-slate-500 mb-1">
                Répétitions rapprochées (même mot à ≤ 12 mots d'écart)
              </div>
              <ul className="space-y-1">
                {f.repetitions.slice(0, 25).map((r, i) => (
                  <li key={i} className="flex items-center gap-3 text-sm">
                    <span className="font-mono text-xs text-slate-400 w-12 text-right shrink-0">
                      :{r.line}
                    </span>
                    <span className="flex-1 min-w-0">
                      « <span className="font-medium">{r.word}</span> » répété à{' '}
                      {r.distance} mot(s) d'écart
                    </span>
                    <FixLink slug={slug} file={f.file} line={r.line} />
                  </li>
                ))}
                {f.repetitions.length > 25 && (
                  <li className="text-xs text-slate-400">
                    … et {f.repetitions.length - 25} autres
                  </li>
                )}
              </ul>
            </div>
          )}
        </div>
      )}
    </details>
  )
}
