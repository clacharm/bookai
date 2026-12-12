import { useMutation } from '@tanstack/react-query'
import type { AxiosError } from 'axios'
import { checkUpdate, installUpdate, type UpdateStatus } from '../lib/api'

const KIND_LABEL: Record<string, string> = {
  macos: 'application macOS',
  rpm: 'paquet rpm (dnf)',
  deb: 'paquet deb (apt)',
  appimage: 'AppImage',
  source: 'lancé depuis les sources',
  unknown: 'installation non reconnue',
}

/** Le message du serveur (detail) plutôt que « Request failed with status code 409 ». */
function message(err: unknown): string {
  const e = err as AxiosError<{ detail?: string }>
  return e.response?.data?.detail ?? e.message ?? 'erreur'
}

/** Recherche d'une version plus récente (releases GitHub) et installation depuis l'application. */
export function UpdatePanel() {
  const check = useMutation({ mutationFn: checkUpdate })
  const install = useMutation({ mutationFn: installUpdate })
  const status: UpdateStatus | undefined = check.data

  return (
    <section className="bg-white rounded-lg border border-slate-200 p-5 space-y-3 mb-6">
      <h2 className="font-semibold">Mise à jour</h2>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={check.isPending || install.isPending}
          onClick={() => check.mutate()}
          className="px-4 py-2 rounded bg-slate-900 text-white text-sm font-medium hover:bg-slate-700 disabled:bg-slate-300"
        >
          {check.isPending ? 'Recherche…' : 'Rechercher une mise à jour'}
        </button>
        {status && (
          <span className="text-sm text-slate-600">
            Version installée : <strong>{status.current}</strong> ({KIND_LABEL[status.kind] ?? status.kind})
          </span>
        )}
      </div>

      {check.isError && <p className="text-sm text-red-600">{message(check.error)}</p>}
      {status?.error && <p className="text-sm text-red-600">{status.error}</p>}
      {status && !status.error && !status.newer && (
        <p className="text-sm text-green-700">
          ✓ bookai est à jour{status.latest ? ` (dernière version publiée : ${status.latest})` : ''}.
          {status.reason ? ` ${status.reason}.` : ''}
        </p>
      )}
      {status?.newer && (
        <div className="rounded border border-amber-300 bg-amber-50 p-3 space-y-2">
          <p className="text-sm">
            Version <strong>{status.latest}</strong> disponible.{' '}
            {status.html_url && (
              <a href={status.html_url} target="_blank" rel="noreferrer" className="text-sky-700 hover:underline">
                Notes de version
              </a>
            )}
          </p>
          {status.notes && (
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap text-xs text-slate-700">{status.notes}</pre>
          )}
          {status.can_install ? (
            <>
              {status.reason && <p className="text-sm text-slate-600">{status.reason}.</p>}
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  disabled={install.isPending || install.isSuccess}
                  onClick={() => install.mutate()}
                  className="px-4 py-2 rounded bg-amber-600 text-white text-sm font-medium hover:bg-amber-700 disabled:bg-slate-300"
                >
                  {install.isPending
                    ? 'Téléchargement et installation…'
                    : `Installer la version ${status.install_version ?? status.latest}`}
                </button>
                <span className="text-xs text-slate-500">
                  {status.kind === 'rpm' || status.kind === 'deb'
                    ? 'Le mot de passe administrateur sera demandé, puis bookai redémarrera.'
                    : 'bookai se fermera, sera remplacé puis redémarrera.'}
                </span>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-600">Installation automatique impossible : {status.reason}.</p>
          )}
          {install.isError && <p className="text-sm text-red-600">{message(install.error)}</p>}
          {install.data && <p className="text-sm text-green-700">✓ {install.data.message}</p>}
        </div>
      )}
    </section>
  )
}
