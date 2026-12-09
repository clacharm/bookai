import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import {
  fetchGitDiff,
  fetchGitLog,
  fetchGitStatus,
  fetchProjectGitSettings,
  fetchSocleRemoteNew,
  fetchSocleStatus,
  gitAction,
  gitCommit,
  gitCreateRemote,
  gitSetRemote,
  saveProjectGitSettings,
  socleClone,
  socleInventory,
  soclePullAll,
  socleUpdate,
  type GitResult,
  type GitStatus,
  type ProjectGitSettings,
  type ProjectOp,
  type RemoteCandidate,
  type SocleStatus,
} from '../lib/api'

const KIND_STYLE: Record<string, string> = {
  modifié: 'bg-amber-100 text-amber-800',
  nouveau: 'bg-green-100 text-green-800',
  ajouté: 'bg-green-100 text-green-800',
  supprimé: 'bg-red-100 text-red-800',
  renommé: 'bg-blue-100 text-blue-800',
  conflit: 'bg-red-600 text-white',
}

/**
 * Vue Git d'un projet (ouverte dans un onglet dédié depuis la fiche projet),
 * ou du socle (route `/socle`, sans slug) : le dépôt de la racine des livres.
 */
export default function GitView() {
  const { slug } = useParams<{ slug: string }>()
  const target = slug ?? null
  const isSocle = target === null
  const key = target ?? '~socle'
  const qc = useQueryClient()
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [focus, setFocus] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null)

  const status = useQuery({
    queryKey: ['git', key],
    queryFn: () => (isSocle ? fetchSocleStatus() : fetchGitStatus(target)),
  })
  const history = useQuery({
    queryKey: ['git-log', key],
    queryFn: () => fetchGitLog(target, 15),
    enabled: !!status.data?.has_commits,
  })
  const diff = useQuery({
    queryKey: ['git-diff', key, focus],
    queryFn: () => fetchGitDiff(target, focus!),
    enabled: !!focus,
  })

  const files = useMemo(() => status.data?.files ?? [], [status.data])
  // sélection par défaut : tous les fichiers ; on retire ceux qui ont disparu
  useEffect(() => {
    setSelected((prev) => {
      const paths = new Set(files.map((f) => f.path))
      const kept = new Set([...prev].filter((p) => paths.has(p)))
      return kept.size > 0 || prev.size > 0 ? kept : paths
    })
    if (focus && !files.some((f) => f.path === focus)) setFocus(null)
  }, [files, focus])

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['git', key] })
    qc.invalidateQueries({ queryKey: ['git-log', key] })
    qc.invalidateQueries({ queryKey: ['git-diff', key] })
    qc.invalidateQueries({ queryKey: ['projects'] })
  }
  const report = (r: GitResult, okText: string) => {
    setFeedback({ ok: r.success, text: r.success ? okText : r.output || 'Échec' })
    refresh()
  }

  const action = useMutation({
    mutationFn: (a: 'fetch' | 'pull' | 'push' | 'init') => gitAction(target, a),
    onSuccess: (r, a) =>
      report(r, { fetch: 'Dépôt distant consulté', pull: 'Modifications récupérées', push: 'Commits poussés', init: 'Dépôt initialisé' }[a]),
    onError: (e: Error) => setFeedback({ ok: false, text: e.message }),
  })
  const commit = useMutation({
    mutationFn: () => gitCommit(target, message, [...selected]),
    onSuccess: (hash) => {
      setFeedback({ ok: true, text: `Commit ${hash} créé (${selected.size} fichier(s))` })
      setMessage('')
      setSelected(new Set())
      refresh()
    },
    onError: (e: Error) => setFeedback({ ok: false, text: e.message }),
  })

  if (status.isLoading) return <div className="p-8 text-slate-500">Lecture du dépôt…</div>
  if (status.isError) return <div className="p-8 text-red-600">Erreur : {(status.error as Error).message}</div>
  const st = status.data!
  const busy = action.isPending || commit.isPending

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="mb-3 text-sm text-slate-500">
        <Link to={isSocle ? '/' : `/projects/${slug}`} className="hover:underline">
          ← {isSocle ? 'Projets' : slug?.replaceAll('~', '/')}
        </Link>
      </div>

      <header className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold text-slate-900">{isSocle ? '🗄️ Socle' : '🌿 Git'}</h1>
        {isSocle && <span className="font-mono text-sm text-slate-500">{(st as SocleStatus).books_root}</span>}
        {st.is_repo && (
          <>
            <span className="font-mono text-sm px-2 py-0.5 rounded bg-slate-100">{st.branch ?? '(détachée)'}</span>
            {st.upstream ? (
              <span className="text-sm text-slate-600">
                suit <span className="font-mono">{st.upstream}</span>
                {st.ahead > 0 && <span className="ml-2 text-amber-700">↑ {st.ahead} à pousser</span>}
                {st.behind > 0 && <span className="ml-2 text-blue-700">↓ {st.behind} à récupérer</span>}
                {st.ahead === 0 && st.behind === 0 && <span className="ml-2 text-green-700">✓ synchronisé</span>}
              </span>
            ) : (
              <span className="text-sm text-slate-500">{st.remote_url ? 'branche non suivie' : 'pas de dépôt distant'}</span>
            )}
            <div className="ml-auto flex gap-2">
              <ActionButton label="↻ Rafraîchir" onClick={refresh} disabled={busy} />
              {st.remote_url && (
                <>
                  <ActionButton label="⇣ Consulter" title="git fetch" onClick={() => action.mutate('fetch')} disabled={busy} />
                  <ActionButton label="↓ Récupérer" title="git pull --ff-only" onClick={() => action.mutate('pull')} disabled={busy || st.behind === 0} />
                  <ActionButton label="↑ Pousser" title="git push" primary onClick={() => action.mutate('push')} disabled={busy || (st.upstream !== null && st.ahead === 0)} />
                </>
              )}
            </div>
          </>
        )}
      </header>

      {feedback && (
        <div className={'mb-4 rounded border p-3 text-sm whitespace-pre-wrap ' + (feedback.ok ? 'border-green-300 bg-green-50 text-green-800' : 'border-red-300 bg-red-50 text-red-800')}>
          {feedback.text}
        </div>
      )}

      {!st.is_repo && isSocle ? (
        <div className="rounded border border-slate-200 bg-white p-6 text-slate-600 space-y-2">
          <p>
            La racine des livres <code>{(st as SocleStatus).books_root}</code> n'est pas un dépôt Git : pas de socle.
          </p>
          <p className="text-sm">
            Le socle versionne <code>_shared/</code>, <code>_ressources/</code> et l'inventaire <code>projets.tsv</code> ;
            son <code>.gitignore</code> (liste blanche <code>/*</code>, <code>!/_shared/</code>…) exclut tous les livres,
            qui ont chacun leur dépôt.
          </p>
        </div>
      ) : !st.is_repo ? (
        <div className="rounded border border-slate-200 bg-white p-6">
          <p className="mb-3 text-slate-600">Ce projet n'est pas encore un dépôt Git.</p>
          <ActionButton label="Initialiser Git (branche main)" primary onClick={() => action.mutate('init')} disabled={busy} />
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,22rem)_1fr] gap-4">
          <div className="space-y-4">
            <section className="bg-white rounded-lg border border-slate-200">
              <div className="flex items-center justify-between px-4 py-2 border-b border-slate-100">
                <h2 className="font-semibold text-sm">Modifications ({files.length})</h2>
                {files.length > 0 && (
                  <label className="text-xs text-slate-500 flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={selected.size === files.length}
                      onChange={(e) => setSelected(e.target.checked ? new Set(files.map((f) => f.path)) : new Set())}
                    />
                    tout
                  </label>
                )}
              </div>
              {files.length === 0 ? (
                <p className="px-4 py-3 text-sm text-slate-500">Rien à commiter : l'arbre de travail est propre.</p>
              ) : (
                <ul className="max-h-[50vh] overflow-y-auto divide-y divide-slate-50">
                  {files.map((f) => (
                    <li key={f.path} className={'flex items-center gap-2 px-3 py-1.5 text-sm ' + (focus === f.path ? 'bg-blue-50' : '')}>
                      <input
                        type="checkbox"
                        checked={selected.has(f.path)}
                        onChange={(e) => {
                          const next = new Set(selected)
                          if (e.target.checked) next.add(f.path)
                          else next.delete(f.path)
                          setSelected(next)
                        }}
                      />
                      <span className={'text-[10px] px-1.5 rounded ' + (KIND_STYLE[f.kind] ?? 'bg-slate-100')}>{f.kind}</span>
                      <button type="button" onClick={() => setFocus(f.path)} className="flex-1 truncate text-left font-mono hover:underline" title={f.path}>
                        {f.path}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {files.length > 0 && (
                <div className="p-3 border-t border-slate-100 space-y-2">
                  <textarea
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="Message de commit (ex. corrections orthographiques chapitre 3)"
                    rows={3}
                    className="w-full rounded border border-slate-300 px-2 py-1 text-sm"
                  />
                  <button
                    type="button"
                    disabled={busy || !message.trim() || selected.size === 0}
                    onClick={() => commit.mutate()}
                    className="w-full px-3 py-2 rounded bg-slate-900 text-white text-sm font-medium hover:bg-slate-700 disabled:bg-slate-300"
                  >
                    {commit.isPending ? 'Commit…' : `✔ Commiter ${selected.size} fichier(s)`}
                  </button>
                </div>
              )}
            </section>

            {isSocle ? (
              <>
                <SocleSyncPanel onDone={report} busy={busy} />
                <SoclePanel st={st as SocleStatus} onDone={report} busy={busy} />
              </>
            ) : (
              <>
                <RemotePanel slug={slug!} st={st} onDone={report} busy={busy} />
                <ProjectSettingsPanel slug={slug!} onSaved={refresh} />
              </>
            )}
          </div>

          <div className="space-y-4 min-w-0">
            <section className="bg-white rounded-lg border border-slate-200">
              <h2 className="px-4 py-2 border-b border-slate-100 font-semibold text-sm font-mono truncate">
                {focus ?? 'Cliquer sur un fichier pour voir ses modifications'}
              </h2>
              {focus && (
                <div className="max-h-[60vh] overflow-auto">
                  {diff.isLoading && <p className="p-4 text-sm text-slate-500">Calcul des différences…</p>}
                  {diff.isError && <p className="p-4 text-sm text-red-600">{(diff.error as Error).message}</p>}
                  {diff.data !== undefined && <DiffView text={diff.data} />}
                </div>
              )}
            </section>

            <section className="bg-white rounded-lg border border-slate-200">
              <h2 className="px-4 py-2 border-b border-slate-100 font-semibold text-sm">Historique</h2>
              {!st.has_commits ? (
                <p className="px-4 py-3 text-sm text-slate-500">Aucun commit pour l'instant.</p>
              ) : (
                <ul className="divide-y divide-slate-50 text-sm">
                  {(history.data ?? []).map((c) => (
                    <li key={c.hash} className="px-4 py-1.5 flex gap-3">
                      <span className="font-mono text-slate-500">{c.short}</span>
                      <span className="flex-1 truncate">{c.subject}</span>
                      <span className="text-xs text-slate-400 whitespace-nowrap">
                        {c.author} · {new Date(c.date).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  )
}

function ActionButton(props: { label: string; onClick: () => void; disabled?: boolean; primary?: boolean; title?: string }) {
  return (
    <button
      type="button"
      title={props.title}
      onClick={props.onClick}
      disabled={props.disabled}
      className={
        'px-3 py-1.5 rounded text-sm font-medium disabled:opacity-40 ' +
        (props.primary ? 'bg-emerald-700 text-white hover:bg-emerald-600' : 'bg-slate-100 hover:bg-slate-200')
      }
    >
      {props.label}
    </button>
  )
}

function DiffView({ text }: { text: string }) {
  return (
    <pre className="text-xs font-mono leading-5">
      {text.split('\n').map((line, i) => {
        let cls = 'px-4'
        if (line.startsWith('+') && !line.startsWith('+++')) cls += ' bg-green-50 text-green-900'
        else if (line.startsWith('-') && !line.startsWith('---')) cls += ' bg-red-50 text-red-900'
        else if (line.startsWith('@@')) cls += ' bg-blue-50 text-blue-800'
        else if (/^(diff|index|---|\+\+\+)/.test(line)) cls += ' text-slate-400'
        return (
          <div key={i} className={cls}>
            {line || ' '}
          </div>
        )
      })}
    </pre>
  )
}

function RemotePanel({ slug, st, onDone, busy }: { slug: string; st: GitStatus; onDone: (r: GitResult, ok: string) => void; busy: boolean }) {
  const [url, setUrl] = useState(st.remote_url)
  const [form, setForm] = useState({ provider: st.provider, owner: st.owner, name: st.suggested_repo_name, visibility: st.visibility })
  useEffect(() => setUrl(st.remote_url), [st.remote_url])
  const setRemote = useMutation({ mutationFn: () => gitSetRemote(slug, url), onSuccess: (r) => onDone(r, 'Adresse du dépôt distant enregistrée') })
  const create = useMutation({ mutationFn: () => gitCreateRemote(slug, form), onSuccess: (r) => onDone(r, 'Dépôt distant créé et poussé') })

  return (
    <section className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-sm">
      <h2 className="font-semibold">Dépôt distant (origin)</h2>
      <div className="flex gap-2">
        <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://github.com/compte/depot.git" className="flex-1 rounded border border-slate-300 px-2 py-1 font-mono text-xs" />
        <button type="button" disabled={busy || setRemote.isPending || !url.trim() || url === st.remote_url} onClick={() => setRemote.mutate()} className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40">
          Enregistrer
        </button>
      </div>
      {!st.remote_url && (
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <p className="text-xs text-slate-500">Ou créer le dépôt chez l'hébergeur (via gh / glab), puis pousser :</p>
          <div className="grid grid-cols-2 gap-2">
            <select value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value as GitStatus['provider'] })} className="rounded border border-slate-300 px-2 py-1">
              <option value="github">GitHub</option>
              <option value="gitlab">GitLab ({st.gitlab_host})</option>
            </select>
            <select value={form.visibility} onChange={(e) => setForm({ ...form, visibility: e.target.value as GitStatus['visibility'] })} className="rounded border border-slate-300 px-2 py-1">
              <option value="private">privé</option>
              <option value="internal">interne (GitLab)</option>
              <option value="public">public</option>
            </select>
            <input value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} placeholder="compte / espace" className="rounded border border-slate-300 px-2 py-1" />
            <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="nom du dépôt" className="rounded border border-slate-300 px-2 py-1 font-mono text-xs" />
          </div>
          <button type="button" disabled={busy || create.isPending || !form.owner || !form.name} onClick={() => create.mutate()} className="w-full px-3 py-2 rounded bg-emerald-700 text-white font-medium hover:bg-emerald-600 disabled:bg-slate-300">
            {create.isPending ? 'Création…' : `Créer ${form.owner}/${form.name}`}
          </button>
        </div>
      )}
    </section>
  )
}

function ProjectSettingsPanel({ slug, onSaved }: { slug: string; onSaved: () => void }) {
  const query = useQuery({ queryKey: ['git-settings', slug], queryFn: () => fetchProjectGitSettings(slug) })
  const [draft, setDraft] = useState<ProjectGitSettings | null>(null)
  useEffect(() => {
    if (query.data) setDraft(query.data)
  }, [query.data])
  const save = useMutation({
    mutationFn: (s: ProjectGitSettings) => saveProjectGitSettings(slug, s),
    onSuccess: (s) => {
      setDraft(s)
      onSaved()
    },
  })
  if (!draft) return null
  const field = (key: 'owner' | 'repo_name', placeholder: string) => (
    <input
      value={draft[key] ?? ''}
      onChange={(e) => setDraft({ ...draft, [key]: e.target.value || null })}
      placeholder={placeholder}
      className="rounded border border-slate-300 px-2 py-1"
    />
  )
  return (
    <details className="bg-white rounded-lg border border-slate-200 p-4 text-sm">
      <summary className="cursor-pointer font-semibold">Réglages Git de ce projet (book.toml)</summary>
      <p className="mt-2 mb-2 text-xs text-slate-500">
        Vide = réglage global de bookai (<Link to="/settings" className="underline">Réglages</Link>).
      </p>
      <div className="grid grid-cols-2 gap-2">
        <select value={draft.provider ?? ''} onChange={(e) => setDraft({ ...draft, provider: (e.target.value || null) as ProjectGitSettings['provider'] })} className="rounded border border-slate-300 px-2 py-1">
          <option value="">hébergeur : global</option>
          <option value="github">GitHub</option>
          <option value="gitlab">GitLab</option>
        </select>
        <select value={draft.visibility ?? ''} onChange={(e) => setDraft({ ...draft, visibility: (e.target.value || null) as ProjectGitSettings['visibility'] })} className="rounded border border-slate-300 px-2 py-1">
          <option value="">visibilité : globale</option>
          <option value="private">privé</option>
          <option value="internal">interne</option>
          <option value="public">public</option>
        </select>
        {field('owner', 'compte / espace : global')}
        {field('repo_name', 'nom du dépôt : proposé')}
      </div>
      <button type="button" disabled={save.isPending} onClick={() => save.mutate(draft)} className="mt-2 px-3 py-1.5 rounded bg-slate-100 hover:bg-slate-200">
        {save.isPending ? 'Enregistrement…' : 'Enregistrer dans book.toml'}
      </button>
      {save.isError && <p className="mt-1 text-xs text-red-600">{(save.error as Error).message}</p>}
    </details>
  )
}

function SoclePanel({ st, onDone, busy }: { st: SocleStatus; onDone: (r: GitResult, ok: string) => void; busy: boolean }) {
  const inventory = useMutation({ mutationFn: socleInventory, onSuccess: (r) => onDone(r, r.output) })
  const list = (title: string, paths: string[], tone: string, hint: string) =>
    paths.length > 0 && (
      <div className={'rounded border p-2 ' + tone}>
        <p className="font-medium">
          {title} ({paths.length})
        </p>
        <p className="text-xs opacity-80 mb-1">{hint}</p>
        <ul className="text-xs font-mono space-y-0.5">
          {paths.map((p) => (
            <li key={p}>
              <Link to={`/projects/${p.replaceAll('/', '~')}/git`} className="hover:underline">
                {p}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    )
  return (
    <section className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-sm">
      <h2 className="font-semibold">Inventaire des livres (projets.tsv)</h2>
      <p className="text-slate-600">
        {st.n_repos} dépôt(s) de projets, chacun exclu du socle. L'inventaire permet de tout recloner ailleurs
        (<code>_outils/restaurer.sh</code>).
      </p>
      <div className="flex items-center gap-2">
        <span className={st.inventory_stale ? 'text-amber-700' : 'text-green-700'}>
          {!st.inventory_exists ? '✗ absent' : st.inventory_stale ? '! à mettre à jour' : '✓ à jour'}
        </span>
        <button
          type="button"
          disabled={busy || inventory.isPending || !st.inventory_stale}
          onClick={() => inventory.mutate()}
          className="ml-auto px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40"
        >
          Mettre à jour
        </button>
      </div>
      {list('Non exclus du socle', st.not_excluded, 'border-red-300 bg-red-50 text-red-800', 'Le socle versionnerait ces projets : corriger son .gitignore.')}
      {list('Sans dépôt distant', st.without_remote, 'border-amber-300 bg-amber-50 text-amber-800', 'Non restaurables sur une autre machine.')}
      {list('Sans dépôt Git', st.without_repo, 'border-amber-300 bg-amber-50 text-amber-800', 'Initialiser Git puis créer le distant.')}
    </section>
  )
}

/** Liste de résultats par projet (clonage, pull). */
function OpsList({ ops }: { ops: ProjectOp[] }) {
  if (ops.length === 0) return null
  const failures = ops.filter((o) => !o.success).length
  return (
    <details className="text-xs" open={failures > 0}>
      <summary className="cursor-pointer text-slate-600">
        {ops.length} dépôt(s){failures > 0 ? `, ${failures} en échec` : ''}
      </summary>
      <ul className="mt-1 space-y-0.5 font-mono max-h-60 overflow-auto">
        {ops.map((o) => (
          <li key={o.path} className={o.success ? 'text-slate-700' : 'text-red-700'}>
            {o.success ? '✓' : '✗'} {o.path} <span className="opacity-70">: {o.output}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Un dépôt de l'hébergeur à récupérer : emplacement éditable + bouton. */
function CandidateRow({ c, busy, onClone }: { c: RemoteCandidate; busy: boolean; onClone: (url: string, path: string) => void }) {
  const [path, setPath] = useState(c.suggested_path)
  const exists = c.exists_locally && path === c.suggested_path
  return (
    <li className="flex flex-wrap items-center gap-2 py-1.5 border-t border-slate-100 first:border-t-0">
      <span className="font-mono text-xs font-medium">{c.name}</span>
      <span className="text-xs text-slate-500">{c.updated_at.slice(0, 10)}</span>
      <input
        value={path}
        onChange={(e) => setPath(e.target.value)}
        aria-label={`Emplacement de ${c.name}`}
        className="ml-auto w-72 max-w-full rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-xs"
      />
      <button
        type="button"
        disabled={busy || exists || !path.trim()}
        title={exists ? 'Un dossier existe déjà à cet emplacement' : `git clone ${c.url}`}
        onClick={() => onClone(c.url, path.trim())}
        className="px-2 py-1 rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40 text-xs"
      >
        ↓ Récupérer
      </button>
    </li>
  )
}

/**
 * Synchronisation multi-machines : mettre à jour les projets (socle + clonage
 * des projets de l'inventaire absents), tirer tous les dépôts, récupérer les
 * livres poussés chez l'hébergeur depuis une autre machine.
 */
function SocleSyncPanel({ onDone, busy }: { onDone: (r: GitResult, ok: string) => void; busy: boolean }) {
  const qc = useQueryClient()
  const [ops, setOps] = useState<ProjectOp[]>([])
  const remote = useQuery({ queryKey: ['socle-remote-new'], queryFn: fetchSocleRemoteNew, staleTime: 5 * 60 * 1000 })
  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ['git', '~socle'] })
    qc.invalidateQueries({ queryKey: ['projects'] })
    qc.invalidateQueries({ queryKey: ['socle-remote-new'] })
  }
  const update = useMutation({
    mutationFn: socleUpdate,
    onSuccess: (r) => {
      const relocated = r.relocated ?? []
      setOps([...r.remotes, ...relocated, ...r.restored])
      const n = r.restored.filter((o) => o.success).length
      const moved = r.remotes.filter((o) => o.success).length
      const ranged = relocated.filter((o) => o.success).length
      const socleText = r.socle ? (r.socle.success ? 'socle tiré' : `socle : ${r.socle.output}`) : 'socle sans branche suivie'
      onDone(
        { success: !r.socle || r.socle.success, output: r.socle?.output ?? '' },
        `${socleText} · ${n} projet(s) cloné(s)` +
          (moved > 0 ? ` · ${moved} distant(s) aligné(s) sur l'inventaire` : '') +
          (ranged > 0 ? ` · ${ranged} projet(s) rangé(s) dans leur dossier de série` : '') +
          ` · inventaire ${r.inventory_updated ? 'mis à jour' : 'inchangé'}`,
      )
      refreshAll()
    },
    onError: (e: Error) => onDone({ success: false, output: e.message }, ''),
  })
  const pullAll = useMutation({
    mutationFn: soclePullAll,
    onSuccess: (r) => {
      setOps(r)
      const updated = r.filter((o) => o.success && o.output.startsWith('mis à jour')).length
      const failed = r.filter((o) => !o.success).length
      onDone({ success: failed === 0, output: `${failed} dépôt(s) en échec` }, `${r.length} dépôt(s) consultés, ${updated} mis à jour`)
      refreshAll()
    },
    onError: (e: Error) => onDone({ success: false, output: e.message }, ''),
  })
  const clone = useMutation({
    mutationFn: ({ url, path }: { url: string; path: string }) => socleClone(url, path),
    onSuccess: (op) => {
      setOps([op])
      onDone({ success: op.success, output: op.output }, `${op.path} récupéré`)
      refreshAll()
    },
    onError: (e: Error) => onDone({ success: false, output: e.message }, ''),
  })
  const pending = busy || update.isPending || pullAll.isPending || clone.isPending
  const cands = remote.data?.candidates ?? []

  return (
    <section className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-sm">
      <h2 className="font-semibold">Synchroniser avec les autres machines</h2>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={pending}
          onClick={() => update.mutate()}
          title="git pull du socle, puis clone des projets de projets.tsv absents de ce disque, puis mise à jour de l'inventaire"
          className="px-3 py-1.5 rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40"
        >
          {update.isPending ? 'Mise à jour…' : '⟳ Mettre à jour les projets'}
        </button>
        <button
          type="button"
          disabled={pending}
          onClick={() => pullAll.mutate()}
          title="git pull --ff-only dans chaque dépôt de projet qui suit une branche distante"
          className="px-3 py-1.5 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40"
        >
          {pullAll.isPending ? 'Récupération…' : '↓ Tirer tous les dépôts'}
        </button>
      </div>
      <OpsList ops={ops} />

      <div className="pt-2 border-t border-slate-100">
        <div className="flex items-center gap-2">
          <h3 className="font-medium">
            Nouveaux dépôts chez l'hébergeur
            {remote.data && !remote.data.error && (
              <span className="ml-1 text-xs font-normal text-slate-500">
                ({remote.data.provider} · {remote.data.owner || 'compte connecté'})
              </span>
            )}
          </h3>
          <button
            type="button"
            onClick={() => void remote.refetch()}
            disabled={remote.isFetching}
            className="ml-auto shrink-0 whitespace-nowrap px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-xs disabled:opacity-40"
          >
            {remote.isFetching ? 'Recherche…' : '↻ Chercher'}
          </button>
        </div>
        <p className="text-xs text-slate-500 mt-0.5">
          Dépôts aux préfixes des réglages Git (livre-, peda-) absents de l'inventaire : livres poussés depuis une autre machine.
        </p>
        {remote.isLoading && <p className="text-xs text-slate-500 mt-2">Interrogation de l'hébergeur…</p>}
        {remote.isError && <p className="text-xs text-red-700 mt-2">{(remote.error as Error).message}</p>}
        {remote.data?.error && <p className="text-xs text-amber-700 mt-2">{remote.data.error}</p>}
        {remote.data && !remote.data.error && cands.length === 0 && <p className="text-xs text-green-700 mt-2">✓ Rien à récupérer.</p>}
        {cands.length > 0 && (
          <ul className="mt-2">
            {cands.map((c) => (
              <CandidateRow key={c.url} c={c} busy={pending} onClone={(url, path) => clone.mutate({ url, path })} />
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
