import axios from 'axios'
import { useState } from 'react'
import { useCompile } from '../hooks/useCompile'
import { inDesktopApp, openPdf } from '../lib/api'
import type { CompileResponse, CompileVariant, EpubCheckReport, TranslationInfo, VersionInfo } from '../lib/api'

interface Props {
  slug: string
  tome?: string
  onResult?: (r: CompileResponse) => void
  /** Autres versions du document ([[latex.versions]] : enseignant…) ; vide : boutons grisés */
  versions?: VersionInfo[]
  /** Traductions du livre dans le projet : case « avec les traductions » pour le PDF standard. */
  translations?: TranslationInfo[]
}

const SANS_VERSION =
  'Pas d\'autre version pour ce livre. Pour en ajouter une (ex. enseignant, avec les corrigés), ' +
  'déclarer dans book.toml : [[latex.versions]] name = "enseignant", label = "Enseignant", ' +
  'preamble = "\\PassOptionsToPackage{corrections}{livre-fascicule}"'

export function CompileButton({ slug, tome, onResult, versions = [], translations = [] }: Props) {
  const compile = useCompile()
  const [withTranslations, setWithTranslations] = useState(false)
  const [lastResult, setLastResult] = useState<CompileResponse | null>(null)
  const [lastVariant, setLastVariant] = useState<CompileVariant>('standard')

  async function run(variant: CompileVariant) {
    setLastVariant(variant)
    try {
      const req = { tome, variant, translations: variant === 'standard' && withTranslations }
      const result = await compile.mutateAsync({ slug, req })
      setLastResult(result)
      onResult?.(result)
    } catch {
      // useMutation a déjà mis l'erreur dans compile.error
    }
  }

  const pending = compile.isPending
  const [allRunning, setAllRunning] = useState(false)
  const busy = pending || allRunning

  /** Toutes les versions : la version standard (étudiant), puis chaque version déclarée. */
  async function runAll() {
    setAllRunning(true)
    try {
      for (const v of ['standard', ...versions.map((x) => x.name)]) {
        await run(v)
      }
    } finally {
      setAllRunning(false)
    }
  }
  const versionBtn = (enabled: boolean) =>
    'flex-1 inline-flex items-center justify-center gap-2 px-3 py-2 rounded font-medium ' +
    (!enabled || busy
      ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
      : 'bg-indigo-700 text-white hover:bg-indigo-600')
  const labelOf = (v: CompileVariant) =>
    v === 'ereader' ? 'liseuse ' : versions.find((x) => x.name === v) ? `${versions.find((x) => x.name === v)!.label} ` : ''

  return (
    <div className="space-y-2">
      {/* L1 (v0.13) : deux cibles — PDF standard et liseuse (option ereader
          de livre-commun.sty : palette N&B, polices epaisses). */}
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => run('standard')}
          className={
            'flex-1 inline-flex items-center justify-center gap-2 px-3 py-2 rounded font-medium ' +
            (busy
              ? 'bg-slate-300 text-slate-500 cursor-not-allowed'
              : 'bg-slate-900 text-white hover:bg-slate-700')
          }
        >
          {pending && lastVariant === 'standard'
            ? 'Compilation…'
            : `🔨 PDF${tome ? ` ${tome}` : ''}`}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => run('ereader')}
          title="Version liseuse : noir & blanc, polices épaisses (option ereader du style)"
          className={
            'flex-1 inline-flex items-center justify-center gap-2 px-3 py-2 rounded font-medium ' +
            (busy
              ? 'bg-slate-300 text-slate-500 cursor-not-allowed'
              : 'bg-slate-600 text-white hover:bg-slate-500')
          }
        >
          {pending && lastVariant === 'ereader' ? 'Compilation…' : '📱 Liseuse'}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => run('epub')}
          title="EPUB 3 (tex4ebook) validé par EPUBCheck — plusieurs minutes pour un gros livre"
          className={
            'flex-1 inline-flex items-center justify-center gap-2 px-3 py-2 rounded font-medium ' +
            (busy
              ? 'bg-slate-300 text-slate-500 cursor-not-allowed'
              : 'bg-emerald-700 text-white hover:bg-emerald-600')
          }
        >
          {pending && lastVariant === 'epub' ? 'Export EPUB…' : '📖 EPUB'}
        </button>
      </div>
      {translations.length > 0 && (
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <input type="checkbox" checked={withTranslations} onChange={(e) => setWithTranslations(e.target.checked)} />
          🔨 PDF : compiler aussi les traductions ({translations.map((t) => `${t.main.replace(/\.tex$/, '.pdf')}`).join(', ')})
        </label>
      )}
      <div className="flex gap-2">
        {versions.length > 0 ? (
          versions.map((v) => (
            <button
              key={v.name}
              type="button"
              disabled={busy}
              onClick={() => run(v.name)}
              title={`Version « ${v.label} » du document (book.toml, [[latex.versions]])`}
              className={versionBtn(true)}
            >
              {pending && lastVariant === v.name ? 'Compilation…' : `🎓 ${v.label}`}
            </button>
          ))
        ) : (
          <button type="button" disabled title={SANS_VERSION} className={versionBtn(false)}>
            🎓 Version enseignant
          </button>
        )}
        <button
          type="button"
          disabled={busy || versions.length === 0}
          onClick={runAll}
          title={
            versions.length === 0
              ? SANS_VERSION
              : `Compiler à la suite la version standard puis : ${versions.map((v) => v.label).join(', ')}`
          }
          className={versionBtn(versions.length > 0)}
        >
          {allRunning ? 'Compilation des versions…' : '⇉ Toutes les versions'}
        </button>
      </div>
      {pending && lastVariant === 'epub' && (
        <p className="text-xs text-slate-500">
          Conversion tex4ebook en cours : compter 2 à 5 minutes pour un livre complet.
        </p>
      )}

      {compile.isError && (
        <div className="text-sm text-red-600">
          Erreur : {errorDetail(compile.error)}
        </div>
      )}

      {lastResult && (
        <div
          className={
            'rounded border p-3 text-sm ' +
            (lastResult.success
              ? 'border-green-300 bg-green-50 text-green-800'
              : 'border-red-300 bg-red-50 text-red-800')
          }
        >
          <div className="font-medium">
            {lastVariant === 'epub'
              ? epubTitle(lastResult)
              : lastResult.success
                ? `Compilation ${labelOf(lastVariant)}OK (${lastResult.duration_seconds.toFixed(1)}s)`
                : `Compilation avec erreurs (exit ${lastResult.return_code}, ${lastResult.duration_seconds.toFixed(1)}s)` +
                  (lastResult.pdf_path ? ' — PDF produit malgré tout' : '')}
          </div>
          {lastResult.epub_path && (
            <a
              href={`/api/projects/${slug}/files/${encodeURIComponent(lastResult.epub_path)}/raw`}
              download
              className="text-xs underline hover:no-underline"
            >
              📖 Télécharger {lastResult.epub_path}
            </a>
          )}
          {lastResult.epubcheck && <EpubCheckDetails report={lastResult.epubcheck} />}
          {lastResult.pdf_path && (
            <a
              href={`/api/projects/${slug}/files/${encodeURIComponent(lastResult.pdf_path)}/raw`}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => {
                if (inDesktopApp) {
                  e.preventDefault()
                  void openPdf(slug, lastResult.pdf_path as string)
                }
              }}
              className="text-xs underline hover:no-underline"
            >
              📄 Ouvrir {lastResult.pdf_path}
            </a>
          )}
          {lastResult.translations?.map((t) => (
            <div key={t.lang} className="text-xs mt-1">
              {t.success ? '✓' : '✗'} Traduction {t.lang} :{' '}
              {t.pdf_path ? (
                <button type="button" className="underline hover:no-underline" onClick={() => void openPdf(slug, t.pdf_path as string)}>
                  📄 {t.pdf_path}
                </button>
              ) : (
                t.log_tail
              )}
              {!t.success && t.log_tail && t.pdf_path && (
                <pre className="mt-1 whitespace-pre-wrap font-mono max-h-32 overflow-y-auto">{t.log_tail}</pre>
              )}
            </div>
          ))}
          {!lastResult.success && lastResult.log_tail && !lastResult.epubcheck && (
            <pre className="mt-2 text-xs whitespace-pre-wrap font-mono max-h-48 overflow-y-auto">
              {lastResult.log_tail}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}

/** Message du backend (FastAPI `detail`, ex. 409 « compilation déjà en cours ») plutôt que le libellé HTTP d'axios. */
function errorDetail(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string') return detail
  }
  return error instanceof Error ? error.message : String(error)
}

function epubTitle(r: CompileResponse): string {
  const duree = `${r.duration_seconds.toFixed(0)}s`
  if (!r.epub_path) return `Aucun EPUB produit (exit ${r.return_code}, ${duree})`
  const c = r.epubcheck
  if (!c) return `EPUB produit (${duree}) — EPUBCheck non exécuté (JAR ou Java introuvable)`
  if (c.valid) {
    return `EPUB valide (${duree})` + (c.warnings ? ` — ${c.warnings} avertissement(s)` : '')
  }
  return `EPUB produit avec ${c.fatals + c.errors} erreur(s) EPUBCheck (${duree})`
}

function EpubCheckDetails({ report }: { report: EpubCheckReport }) {
  if (report.messages.length === 0) return null
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-xs">
        EPUBCheck : {report.fatals} fatale(s), {report.errors} erreur(s), {report.warnings} avertissement(s)
      </summary>
      <ul className="mt-1 max-h-48 overflow-y-auto space-y-1 text-xs font-mono">
        {report.messages.slice(0, 100).map((m, i) => (
          <li key={i}>
            <span className={m.severity === 'WARNING' ? 'text-amber-700' : 'text-red-700'}>{m.severity}</span>{' '}
            {m.id} {m.location && <span className="text-slate-500">{m.location}</span>} — {m.message}
          </li>
        ))}
      </ul>
    </details>
  )
}
