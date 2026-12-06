import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { searchProject, type SearchExt, type SearchHit } from '../lib/api'
import { Badge, Button, EmptyState, Kbd, LoadingBlock } from '../components/ui'

/** I4 (v0.16) : recherche plein texte dans les fichiers d'un projet.
 *  Route `/projects/:slug/search?q=…` ; options regex / casse / mot entier,
 *  extensions ; résultats groupés par fichier, chaque ligne ouvre l'éditeur
 *  (`/edit?file=…&line=N`) ou la vue Correction à cette ligne. */

const EXT_OPTIONS: Array<[SearchExt, string]> = [
  ['tex', '.tex'],
  ['md', '.md'],
  ['bib', '.bib'],
  ['sty', '.sty / .cls'],
  ['toml', '.toml'],
]

const PREF_KEY = 'bookai.search.prefs'

interface Prefs {
  regex: boolean
  case: boolean
  word: boolean
  exts: SearchExt[]
}

function readPrefs(): Prefs {
  try {
    const raw = localStorage.getItem(PREF_KEY)
    if (raw) return { regex: false, case: false, word: false, exts: ['tex'], ...(JSON.parse(raw) as Partial<Prefs>) }
  } catch {
    /* pas de stockage */
  }
  return { regex: false, case: false, word: false, exts: ['tex'] }
}

function Highlight({ hit }: { hit: SearchHit }): ReactNode {
  const before = hit.text.slice(0, hit.col)
  const match = hit.text.slice(hit.col, hit.end_col)
  const after = hit.text.slice(hit.end_col)
  return (
    <>
      <span className="text-slate-500">{before}</span>
      <mark className="bg-amber-200 text-slate-900 rounded px-0.5">{match}</mark>
      <span className="text-slate-500">{after}</span>
    </>
  )
}

export default function SearchView() {
  const { slug = '' } = useParams<{ slug: string }>()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const [draft, setDraft] = useState(q)
  const [prefs, setPrefs] = useState<Prefs>(readPrefs)
  const inputRef = useRef<HTMLInputElement>(null)
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())

  useEffect(() => {
    setDraft(q)
  }, [q])

  useEffect(() => {
    try {
      localStorage.setItem(PREF_KEY, JSON.stringify(prefs))
    } catch {
      /* pas de stockage */
    }
  }, [prefs])

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const submit = () => {
    const next = new URLSearchParams(params)
    if (draft.trim()) next.set('q', draft)
    else next.delete('q')
    setParams(next)
  }

  // `sty` couvre .sty et .cls côté API.
  const exts = useMemo<SearchExt[]>(() => {
    const out: SearchExt[] = []
    for (const e of prefs.exts) {
      out.push(e)
      if (e === 'sty') out.push('cls')
    }
    return out
  }, [prefs.exts])

  const query = useQuery({
    queryKey: ['search', slug, q, prefs.regex, prefs.case, prefs.word, exts.join(',')],
    queryFn: () => searchProject(slug, q, { regex: prefs.regex, case: prefs.case, word: prefs.word, exts }),
    enabled: Boolean(slug) && q.trim().length > 0 && exts.length > 0,
    staleTime: 30_000,
    retry: false,
  })

  const toggleExt = (e: SearchExt) =>
    setPrefs((p) => ({ ...p, exts: p.exts.includes(e) ? p.exts.filter((x) => x !== e) : [...p.exts, e] }))

  const toggleFile = (path: string) =>
    setCollapsed((s) => {
      const n = new Set(s)
      if (n.has(path)) n.delete(path)
      else n.add(path)
      return n
    })

  const res = query.data
  const errorMsg = query.error ? ((query.error as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? (query.error as Error).message) : null

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div className="px-4 py-3 border-b border-slate-200 bg-white shrink-0 space-y-2">
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <input
            ref={inputRef}
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={prefs.regex ? 'Expression régulière (Python)…' : 'Texte à chercher dans le livre…'}
            aria-label="Texte à chercher"
            className="flex-1 max-w-2xl rounded border border-slate-300 bg-white px-3 py-1.5 text-sm font-mono focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
          <Button type="submit" variant="primary" loading={query.isFetching}>
            🔎 Chercher
          </Button>
          {res && (
            <span className="text-xs text-slate-500">
              {res.n_hits} occurrence{res.n_hits > 1 ? 's' : ''} dans {res.n_files} fichier{res.n_files > 1 ? 's' : ''} ·{' '}
              {res.n_scanned} parcourus · {res.duration_ms} ms
              {res.truncated && (
                <Badge tone="warning" className="ml-2" title="Affiner la recherche pour voir le reste">
                  tronqué
                </Badge>
              )}
            </span>
          )}
        </form>
        <div className="flex items-center gap-4 flex-wrap text-xs text-slate-600">
          <label className="flex items-center gap-1.5 cursor-pointer" title="Interpréter la requête comme une expression régulière Python">
            <input type="checkbox" checked={prefs.regex} onChange={(e) => setPrefs((p) => ({ ...p, regex: e.target.checked }))} />
            <span className="font-mono">.*</span> Regex
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={prefs.case} onChange={(e) => setPrefs((p) => ({ ...p, case: e.target.checked }))} />
            <span className="font-mono">Aa</span> Casse
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer" title="Ne pas trouver « capteurs » pour « capteur »">
            <input type="checkbox" checked={prefs.word} onChange={(e) => setPrefs((p) => ({ ...p, word: e.target.checked }))} />
            <span className="font-mono">[ab]</span> Mot entier
          </label>
          <span className="text-slate-300">|</span>
          <span className="text-slate-400">Fichiers :</span>
          {EXT_OPTIONS.map(([e, label]) => (
            <label key={e} className="flex items-center gap-1 cursor-pointer">
              <input type="checkbox" checked={prefs.exts.includes(e)} onChange={() => toggleExt(e)} />
              <span className="font-mono">{label}</span>
            </label>
          ))}
          <span className="ml-auto text-slate-400">
            <Kbd>Entrée</Kbd> chercher · clic sur une ligne : ouvrir l'éditeur à cette ligne
          </span>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto">
        {!q.trim() && (
          <EmptyState
            icon="🔎"
            title="Chercher dans tout le livre"
            description="Un mot, une commande LaTeX (\\label{…}), une référence, un TODO… Les dossiers build/ et cachés sont ignorés."
          />
        )}
        {q.trim() && query.isLoading && <LoadingBlock text="Recherche…" />}
        {errorMsg && <div className="m-4 p-3 rounded border border-red-300 bg-red-50 text-red-700 text-sm">{errorMsg}</div>}
        {res && res.n_hits === 0 && (
          <EmptyState icon="🤷" title={`Rien pour « ${res.query} »`} description={`${res.n_scanned} fichiers parcourus. Essayer sans « mot entier », ou d'autres extensions.`} />
        )}
        {res && res.n_hits > 0 && (
          <div className="p-4 space-y-3 ui-fade-in">
            {res.files.map((f) => {
              const isTex = f.path.endsWith('.tex')
              const open = !collapsed.has(f.path)
              return (
                <section key={f.path} className="bg-white rounded-lg border border-slate-200 overflow-hidden">
                  <div className="px-3 py-1.5 flex items-center gap-2 bg-slate-50 border-b border-slate-200 text-sm">
                    <button
                      type="button"
                      onClick={() => toggleFile(f.path)}
                      className="text-slate-400 hover:text-slate-700 w-4 text-center"
                      aria-label={open ? 'Replier' : 'Déplier'}
                      aria-expanded={open}
                    >
                      {open ? '▾' : '▸'}
                    </button>
                    <span className="font-mono text-slate-800 truncate">{f.path}</span>
                    <Badge tone="neutral">{f.hits.length}</Badge>
                    <span className="ml-auto flex items-center gap-2 text-xs shrink-0">
                      <Link to={`/projects/${slug}/edit?file=${encodeURIComponent(f.path)}`} className="text-blue-600 hover:underline">
                        ✏️ Éditer
                      </Link>
                      {isTex && (
                        <Link to={`/projects/${slug}/correct?file=${encodeURIComponent(f.path)}`} className="text-blue-600 hover:underline">
                          ✓ Corriger
                        </Link>
                      )}
                    </span>
                  </div>
                  {open && (
                    <ul className="divide-y divide-slate-100 text-xs font-mono">
                      {f.hits.map((h, i) => (
                        <li key={i} className="flex items-stretch hover:bg-amber-50 group">
                          <Link
                            to={`/projects/${slug}/edit?file=${encodeURIComponent(f.path)}&line=${h.line}`}
                            className="flex-1 min-w-0 flex items-baseline gap-3 px-3 py-1"
                            title="Ouvrir dans l'éditeur à cette ligne"
                          >
                            <span className="w-10 shrink-0 text-right text-slate-400 select-none">{h.line}</span>
                            <span className="whitespace-pre-wrap break-words">
                              <Highlight hit={h} />
                            </span>
                          </Link>
                          {isTex && (
                            <Link
                              to={`/projects/${slug}/correct?file=${encodeURIComponent(f.path)}&line=${h.line}`}
                              className="px-2 self-center text-[10px] text-slate-400 opacity-0 group-hover:opacity-100 hover:text-blue-600 whitespace-nowrap"
                              title="Ouvrir dans la vue Correction à cette ligne"
                            >
                              ✓ corriger
                            </Link>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
