import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useProjects } from '../hooks/useProjects'
import { ProjectCard } from '../components/ProjectCard'
import { Button, EmptyState, SkeletonCard } from '../components/ui'
import { groupProjects, slugToPath, type ProjectSummary } from '../lib/api'

/** U3 (v0.16) : dashboard des projets avec recherche (`?q=`), filtres par
 *  type et état Git, tri. `/` met le focus dans la recherche. */

type TypeFilter = 'all' | 'single-book' | 'collection'
type GitFilter = 'all' | 'dirty' | 'unsynced' | 'no-remote' | 'clean'
type Sort = 'name' | 'dirty' | 'tex'

const TYPE_OPTIONS: Array<[TypeFilter, string]> = [
  ['all', 'Tous'],
  ['single-book', '📖 Mono-livre'],
  ['collection', '📚 Collections'],
]

const GIT_OPTIONS: Array<[GitFilter, string, string]> = [
  ['all', 'Tous', ''],
  ['dirty', 'Modifs non commitées', 'Fichiers modifiés depuis le dernier commit'],
  ['unsynced', 'À pousser / récupérer', 'Commits locaux non poussés ou distants non récupérés'],
  ['no-remote', 'Sans distant', 'Aucun dépôt distant : pas de sauvegarde ailleurs'],
  ['clean', 'Propres et synchronisés', ''],
]

function matches(p: ProjectSummary, q: string): boolean {
  if (!q) return true
  return [p.name, p.slug, slugToPath(p.slug), p.group ?? '', p.language].join(' ').toLocaleLowerCase('fr').includes(q)
}

function gitMatches(p: ProjectSummary, f: GitFilter): boolean {
  switch (f) {
    case 'all':
      return true
    case 'dirty':
      return p.git_dirty > 0
    case 'unsynced':
      return Boolean(p.git_ahead || p.git_behind)
    case 'no-remote':
      return p.git_branch !== null && !p.git_has_remote
    case 'clean':
      return p.git_branch !== null && p.git_dirty === 0 && !p.git_ahead && !p.git_behind && Boolean(p.git_has_remote)
  }
}

function HeaderActions() {
  return (
    <div className="flex gap-2 flex-wrap">
      <Button to="/shared" title="Styles, images et ressources partagés par tous les livres">
        📚 Bibliothèque _shared
      </Button>
      <Button to="/socle" title="Dépôt de la racine des livres : _shared, _ressources, projets.tsv">
        🗄️ Socle
      </Button>
      <Button to="/new" variant="primary">
        🆕 Nouveau projet
      </Button>
    </div>
  )
}

export default function Dashboard() {
  const { data: projects, isLoading, isError, error } = useProjects()
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
  const [type, setType] = useState<TypeFilter>('all')
  const [git, setGit] = useState<GitFilter>('all')
  const [sort, setSort] = useState<Sort>('name')
  const searchRef = useRef<HTMLInputElement>(null)

  const setQuery = (q: string) => {
    const next = new URLSearchParams(params)
    if (q) next.set('q', q)
    else next.delete('q')
    setParams(next, { replace: true })
  }

  // `/` : focus dans la recherche (hors champ de saisie), Échap : vide.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (e.key === '/' && tag !== 'INPUT' && tag !== 'TEXTAREA' && !e.ctrlKey && !e.metaKey) {
        e.preventDefault()
        searchRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const q = query.trim().toLocaleLowerCase('fr')
  const filtered = useMemo(() => {
    if (!projects) return []
    const list = projects.filter((p) => matches(p, q) && (type === 'all' || p.type === type) && gitMatches(p, git))
    const cmp: Record<Sort, (a: ProjectSummary, b: ProjectSummary) => number> = {
      name: (a, b) => a.name.localeCompare(b.name, 'fr'),
      dirty: (a, b) => b.git_dirty - a.git_dirty || (b.git_ahead ?? 0) - (a.git_ahead ?? 0) || a.name.localeCompare(b.name, 'fr'),
      tex: (a, b) => b.n_tex - a.n_tex || a.name.localeCompare(b.name, 'fr'),
    }
    return [...list].sort(cmp[sort])
  }, [projects, q, type, git, sort])

  const counts = useMemo(() => {
    const all = projects ?? []
    return {
      dirty: all.filter((p) => gitMatches(p, 'dirty')).length,
      unsynced: all.filter((p) => gitMatches(p, 'unsynced')).length,
      noRemote: all.filter((p) => gitMatches(p, 'no-remote')).length,
    }
  }, [projects])

  if (isLoading) {
    return (
      <div className="p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-2xl font-bold text-slate-900">Projets</h2>
          <HeaderActions />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonCard key={i} />
          ))}
        </div>
      </div>
    )
  }
  if (isError) {
    return (
      <div className="p-8 text-red-600">
        Erreur de chargement : {(error as Error).message}
        <p className="mt-2 text-sm text-slate-500">
          Vérifier que le backend bookai tourne : <code>bookai serve</code>
        </p>
      </div>
    )
  }
  if (!projects || projects.length === 0) {
    return (
      <div className="p-8">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-2xl font-bold text-slate-900">Aucun projet</h2>
          <HeaderActions />
        </div>
        <EmptyState
          icon="📂"
          title="Aucun projet trouvé"
          description={
            <>
              Aucun livre dans <code>~/Mes_Livres/</code>. Créer un projet ou vérifier le dossier racine dans les réglages.
            </>
          }
          action={
            <Button to="/new" variant="primary">
              🆕 Nouveau projet
            </Button>
          }
        />
      </div>
    )
  }

  const filtering = q !== '' || type !== 'all' || git !== 'all'
  const anyAlert = counts.dirty + counts.unsynced + counts.noRemote > 0

  return (
    <div className="p-6">
      <div className="mb-4 flex items-center justify-between gap-4 flex-wrap">
        <h2 className="text-2xl font-bold text-slate-900">
          {filtering ? `${filtered.length} / ${projects.length}` : projects.length} projets
        </h2>
        <HeaderActions />
      </div>

      {/* Barre de recherche et filtres */}
      <div className="mb-5 flex items-center gap-2 flex-wrap text-sm">
        <div className="relative">
          <input
            ref={searchRef}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                setQuery('')
                e.currentTarget.blur()
              }
            }}
            placeholder="Rechercher un projet… ( / )"
            aria-label="Rechercher un projet"
            className="w-72 max-w-full rounded border border-slate-300 bg-white pl-8 pr-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
          <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden="true">
            🔍
          </span>
        </div>

        <div className="flex rounded border border-slate-300 overflow-hidden" role="group" aria-label="Type de projet">
          {TYPE_OPTIONS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setType(k)}
              aria-pressed={type === k}
              className={
                'px-2.5 py-1.5 transition-colors ' +
                (type === k ? 'bg-slate-800 text-white' : 'bg-white text-slate-600 hover:bg-slate-100')
              }
            >
              {label}
            </button>
          ))}
        </div>

        <select
          value={git}
          onChange={(e) => setGit(e.target.value as GitFilter)}
          aria-label="Filtrer par état Git"
          className="rounded border border-slate-300 bg-white px-2 py-1.5"
        >
          {GIT_OPTIONS.map(([k, label, title]) => (
            <option key={k} value={k} title={title}>
              🌿 {label}
            </option>
          ))}
        </select>

        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as Sort)}
          aria-label="Trier"
          className="rounded border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="name">Tri : nom</option>
          <option value="dirty">Tri : modifs en attente</option>
          <option value="tex">Tri : taille (.tex)</option>
        </select>

        {filtering && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setQuery('')
              setType('all')
              setGit('all')
            }}
          >
            ✕ Effacer les filtres
          </Button>
        )}

        {anyAlert && !filtering && (
          <div className="ml-auto flex items-center gap-1.5 text-xs text-slate-500">
            {counts.dirty > 0 && (
              <button type="button" onClick={() => setGit('dirty')} className="px-2 py-0.5 rounded bg-amber-100 text-amber-700 hover:bg-amber-200">
                {counts.dirty} avec modifs
              </button>
            )}
            {counts.unsynced > 0 && (
              <button type="button" onClick={() => setGit('unsynced')} className="px-2 py-0.5 rounded bg-red-50 text-red-700 hover:bg-red-100">
                {counts.unsynced} à synchroniser
              </button>
            )}
            {counts.noRemote > 0 && (
              <button type="button" onClick={() => setGit('no-remote')} className="px-2 py-0.5 rounded bg-red-50 text-red-700 hover:bg-red-100">
                {counts.noRemote} sans distant
              </button>
            )}
          </div>
        )}
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon="🔎"
          title="Aucun projet ne correspond"
          description="Modifier la recherche ou retirer un filtre."
          action={
            <Button
              onClick={() => {
                setQuery('')
                setType('all')
                setGit('all')
              }}
            >
              Effacer les filtres
            </Button>
          }
        />
      ) : (
        <div className="space-y-8 ui-fade-in">
          {groupProjects(filtered).map(([group, items]) => (
            <section key={group ?? '__root__'}>
              {group !== null && (
                <h3 className="mb-3 text-lg font-semibold text-slate-700">
                  📁 {group}
                  <span className="ml-2 text-sm font-normal text-slate-500">
                    {items.length} projet{items.length > 1 ? 's' : ''}
                  </span>
                </h3>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {items.map((p) => (
                  <ProjectCard key={p.slug} project={p} />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
