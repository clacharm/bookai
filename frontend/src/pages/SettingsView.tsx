import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { fetchGitAuth, fetchUserSettings, saveUserSettings, type AuthStatus, type GitSettings } from '../lib/api'
import { LoadingBlock } from '../components/ui'
import { AISettingsPanel } from '../components/AISettingsPanel'
import { UpdatePanel } from '../components/UpdatePanel'

/** Réglages de bookai propres à l'utilisateur (~/.config/bookai/settings.toml). */
export default function SettingsView() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['user-settings'], queryFn: fetchUserSettings })
  const auth = useQuery({ queryKey: ['git-auth'], queryFn: fetchGitAuth })
  const [git, setGit] = useState<GitSettings | null>(null)
  useEffect(() => {
    if (query.data) setGit(query.data.git)
  }, [query.data])

  const save = useMutation({
    mutationFn: (g: GitSettings) => saveUserSettings({ git: g }),
    onSuccess: (s) => {
      qc.setQueryData(['user-settings'], s)
      qc.invalidateQueries({ queryKey: ['git-auth'] })
    },
  })

  if (query.isLoading || !git) return <LoadingBlock text="Chargement des réglages…" />
  const set = <K extends keyof GitSettings>(key: K, value: GitSettings[K]) => setGit({ ...git, [key]: value })
  const text = (key: keyof GitSettings, label: string, placeholder = '') => (
    <label className="block">
      <span className="text-xs text-slate-600">{label}</span>
      <input
        value={String(git[key])}
        onChange={(e) => set(key, e.target.value as never)}
        placeholder={placeholder}
        className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-sm"
      />
    </label>
  )

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to="/projects" className="hover:underline">← Projets</Link>
      </div>
      <h1 className="text-2xl font-bold text-slate-900 mb-6">⚙️ Réglages</h1>

      <UpdatePanel />

      <section className="bg-white rounded-lg border border-slate-200 p-5 space-y-4">
        <h2 className="font-semibold">Git — hébergement des dépôts</h2>
        <p className="text-xs text-slate-500">
          Valeurs par défaut pour créer le dépôt distant d'un projet. Chaque projet peut les surcharger dans la section
          <code> [git]</code> de son book.toml (vue Git du projet).
        </p>

        <div className="grid grid-cols-2 gap-4">
          <label className="block">
            <span className="text-xs text-slate-600">Hébergeur par défaut</span>
            <select value={git.provider} onChange={(e) => set('provider', e.target.value as GitSettings['provider'])} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-sm">
              <option value="github">GitHub</option>
              <option value="gitlab">GitLab</option>
            </select>
          </label>
          <label className="block">
            <span className="text-xs text-slate-600">Visibilité par défaut</span>
            <select value={git.visibility} onChange={(e) => set('visibility', e.target.value as GitSettings['visibility'])} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-sm">
              <option value="private">privé</option>
              <option value="internal">interne (GitLab)</option>
              <option value="public">public</option>
            </select>
          </label>
        </div>

        <fieldset className="grid grid-cols-2 gap-4 border-t border-slate-100 pt-4">
          <legend className="text-sm font-medium mb-2">GitHub</legend>
          {text('github_owner', 'Compte ou organisation', 'ex. clacharm')}
          <AuthBadge status={auth.data?.github} loading={auth.isLoading} hint="gh auth login" />
        </fieldset>

        <fieldset className="grid grid-cols-2 gap-4 border-t border-slate-100 pt-4">
          <legend className="text-sm font-medium mb-2">GitLab</legend>
          {text('gitlab_host', 'Adresse du serveur', 'ex. forge.univ-lyon1.fr')}
          {text('gitlab_namespace', 'Utilisateur ou groupe', 'ex. c.lacharmoise')}
          <AuthBadge status={auth.data?.gitlab} loading={auth.isLoading} hint={`glab auth login --hostname ${git.gitlab_host}`} />
        </fieldset>

        <fieldset className="grid grid-cols-3 gap-4 border-t border-slate-100 pt-4">
          <legend className="text-sm font-medium mb-2">Nommage des dépôts proposés</legend>
          {text('prefix_book', 'Préfixe des livres', 'livre-')}
          {text('prefix_pedagogy', 'Préfixe pédagogique', 'peda-')}
          {text('pedagogy_root', 'Dossier pédagogique', 'Pedagogie')}
          <p className="col-span-3 text-xs text-slate-500">
            Exemples : <code>{git.prefix_book}vhdlia_livre_ia</code>, <code>{git.prefix_pedagogy}but-geii-cyber_but2_api</code>.
          </p>
        </fieldset>

        <div className="flex items-center gap-3 border-t border-slate-100 pt-4">
          <button type="button" disabled={save.isPending} onClick={() => save.mutate(git)} className="px-4 py-2 rounded bg-slate-900 text-white text-sm font-medium hover:bg-slate-700 disabled:bg-slate-300">
            {save.isPending ? 'Enregistrement…' : 'Enregistrer'}
          </button>
          {save.isSuccess && <span className="text-sm text-green-700">✓ Réglages enregistrés</span>}
          {save.isError && <span className="text-sm text-red-600">{(save.error as Error).message}</span>}
        </div>
      </section>
      <AISettingsPanel />
    </div>
  )
}

function AuthBadge({ status, loading, hint }: { status?: AuthStatus; loading: boolean; hint: string }) {
  if (loading) return <p className="text-xs text-slate-400 self-end">Vérification de la connexion…</p>
  if (!status) return null
  return (
    <p className={'text-xs self-end ' + (status.logged_in ? 'text-green-700' : 'text-amber-700')}>
      {status.logged_in ? `✓ connecté${status.account ? ` (${status.account})` : ''}` : `✗ non connecté — dans un terminal : ${hint}`}
    </p>
  )
}
