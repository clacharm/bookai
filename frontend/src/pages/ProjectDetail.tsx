import { Link, useParams } from 'react-router'
import { BookCover } from '../components/BookCover'
import { KeywordsEditor } from '../components/KeywordsEditor'
import { useLibrary } from '../hooks/useLibrary'
import { FORMAT_LABELS, openPdf, readUrl, type BookCard, type BookFormat } from '../lib/api'
import { useProject } from '../hooks/useProject'
import { useTexFiles } from '../hooks/useTexFiles'
import { GitBadge } from '../components/GitBadge'
import { GitLink } from '../components/GitLink'
import { CompileButton } from '../components/CompileButton'
import { SnapshotButton } from '../components/SnapshotButton'
import { SendToBooksButton } from '../components/SendToBooksButton'
import { TexFilesList } from '../components/TexFilesList'
import type { VolumeInfo } from '../lib/api'
import { Button, Card, LoadingBlock, PageHeader } from '../components/ui'

export default function ProjectDetail() {
  const { slug } = useParams<{ slug: string }>()
  const { data: project, isLoading, isError, error, refetch } = useProject(slug)
  const { data: books } = useLibrary()
  // Un projet à tomes donne un livre par tome : chacun s'ouvre avec son `volume`.
  const projectBooks = books?.filter((b) => b.slug === slug) ?? []
  const book = projectBooks[0]

  if (isLoading) {
    return <LoadingBlock />
  }
  if (isError) {
    return (
      <div className="p-8 text-red-600">
        Erreur : {(error as Error).message}
        <p className="mt-2">
          <Link to="/projects" className="text-blue-600 hover:underline">
            ← Retour au dashboard
          </Link>
        </p>
      </div>
    )
  }
  if (!project) return null

  const isCollection = project.mode === 'multi-volume'

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <PageHeader
        back={{ to: '/projects', label: 'Tous les projets' }}
        title={project.name}
        subtitle={
          <>
            <span className="font-mono">{project.slug}</span>
            <span className="block text-xs text-slate-400 font-mono mt-0.5">{project.root}</span>
          </>
        }
        actions={
          <>
            {!isCollection && book && (
              <SendToBooksButton
                id={book.id}
                title={book.title}
                disabled={!book.formats.pdf}
                className="px-2 py-1 text-xs"
              />
            )}
            <Button size="xs" onClick={() => refetch()} title="Relire book.toml, l'état Git et les fichiers">
              ↻ Rafraîchir
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Colonne gauche : metadonnées */}
        <div className="lg:col-span-2 space-y-6">
          <Card title="Mots-clés">
            <KeywordsEditor slug={project.slug} />
          </Card>

          <Card title="Métadonnées">
            <dl className="text-sm space-y-1.5">
              <div className="flex gap-2">
                <dt className="w-32 text-slate-500">Type</dt>
                <dd>
                  {project.type}
                  {isCollection && ` (${project.volumes.length} volumes)`}
                </dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-32 text-slate-500">Langue</dt>
                <dd>{project.language}</dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-32 text-slate-500">Main LaTeX</dt>
                <dd className="font-mono text-xs">{project.main}</dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-32 text-slate-500">Fichiers .tex</dt>
                <dd>{project.n_tex}</dd>
              </div>
              <div className="flex gap-2 items-center">
                <dt className="w-32 text-slate-500">Git</dt>
                <dd>
                  <GitBadge git={project.git} />
                </dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-32 text-slate-500">Dernière compil</dt>
                <dd className="text-xs">
                  {project.compile.last_log ? (
                    <>
                      <span className="font-mono">{project.compile.last_log}</span>
                      {project.compile.last_modified && (
                        <span className="text-slate-400 ml-2">
                          ({new Date(project.compile.last_modified).toLocaleString('fr-FR')})
                        </span>
                      )}
                    </>
                  ) : (
                    <span className="text-slate-400">aucune</span>
                  )}
                </dd>
              </div>
            </dl>
          </Card>

          {isCollection ? (
            <Card title="Volumes" actions={<span className="text-xs text-slate-500">{project.volumes.length} tomes</span>}>
              <ul className="space-y-2">
                {project.volumes.map((v: VolumeInfo) => {
                  // Main du tome : <tome>/<nom du main du book.toml> (meme
                  // convention que le backend compile/correct).
                  const mainName = project.main.split('/').pop()
                  const volumeMain = mainName ? `${v.name}/${mainName}` : null
                  return (
                    <li
                      key={v.name}
                      className={
                        'flex items-center gap-3 px-4 py-3 rounded border transition ' +
                        (v.present
                          ? 'bg-white border-slate-200 hover:border-blue-400'
                          : 'bg-slate-50 border-slate-200 text-slate-400')
                      }
                    >
                      <Link
                        to={`/projects/${project.slug}/volumes/${v.name}`}
                        className={
                          'flex-1 min-w-0 ' + (v.present ? '' : 'cursor-not-allowed')
                        }
                        onClick={(e) => {
                          if (!v.present) e.preventDefault()
                        }}
                      >
                        <div className="font-mono text-sm">{v.name}</div>
                        <div className="text-xs text-slate-500">
                          {v.tex_count} fichiers .tex
                          {!v.present && ' · répertoire manquant'}
                        </div>
                      </Link>
                      {v.present && volumeMain && (
                        <Link
                          to={`/projects/${project.slug}/correct?file=${encodeURIComponent(volumeMain)}`}
                          className="text-xs px-3 py-1.5 rounded bg-blue-600 text-white hover:bg-blue-700 shrink-0"
                          title={`Corriger ${volumeMain}`}
                        >
                          Corriger
                        </Link>
                      )}
                      {v.present && (
                        <Link
                          to={`/projects/${project.slug}/volumes/${v.name}`}
                          className="text-xs text-blue-600 shrink-0 hover:underline"
                        >
                          Entrer →
                        </Link>
                      )}
                    </li>
                  )
                })}
              </ul>
            </Card>
          ) : (
            <MonoBookFilesSection slug={project.slug} mainPath={project.main} />
          )}

          <Card title="book.toml">
            <pre className="text-xs font-mono bg-slate-50 p-3 rounded overflow-x-auto max-h-96 overflow-y-auto">
              {project.book_toml_raw}
            </pre>
          </Card>
        </div>

        {/* Colonne droite : actions */}
        <aside className="space-y-4">
          {book && (
            <Card title="Lire">
              <div className="flex gap-4">
                <BookCover book={book} className="aspect-[3/4] w-24 shrink-0 rounded-sm shadow" />
                {projectBooks.length > 1 ? (
                  <ul className="flex flex-col gap-2 text-sm">
                    {projectBooks.map((b) => (
                      <li key={b.id}>
                        <span className="block text-slate-700">{b.volume_label ?? b.volume_dir}</span>
                        <ReadLinks book={b} compact />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <ReadLinks book={book} />
                )}
              </div>
            </Card>
          )}
          <Card title="Actions">
            <div className="space-y-3">
              <Link
                to={`/projects/${project.slug}/dashboard`}
                className="block px-3 py-2 rounded bg-slate-900 text-white text-sm text-center hover:bg-slate-700"
              >
                📊 Dashboard
              </Link>
              <GitLink slug={project.slug} git={project.git} />
              {project.documents_enabled && (
                <Link
                  to={`/projects/${project.slug}/documents`}
                  className="block px-3 py-2 rounded bg-emerald-700 text-white text-sm text-center hover:bg-emerald-600"
                >
                  📚 Documents (versions étudiant / enseignant)
                </Link>
              )}
              {!isCollection && (
                <Link
                  to={`/projects/${project.slug}/correct?file=${encodeURIComponent(project.main)}`}
                  className="block px-4 py-2 rounded bg-blue-600 text-white font-medium hover:bg-blue-700 text-center"
                >
                  Corriger {project.main}
                </Link>
              )}
              {isCollection && (
                <p className="text-xs text-slate-500">
                  Collection : bouton « Corriger » sur chaque tome ci-contre,
                  ou entrer dans un tome pour toutes ses actions.
                </p>
              )}
              <CompileButton
                slug={project.slug}
                versions={project.versions ?? []}
                translations={project.translations ?? []}
              />
              {(project.pdf || (project.translations ?? []).length > 0) && (
                <div className="rounded border border-slate-200 p-2 text-sm space-y-1" aria-label="PDF du livre">
                  {project.pdf && (
                    <button type="button" className="underline hover:no-underline" onClick={() => void openPdf(project.slug, project.pdf as string)}>
                      📄 {project.pdf}
                    </button>
                  )}
                  {(project.translations ?? []).map((t) => (
                    <div key={t.lang} className="flex flex-wrap items-center gap-2">
                      {t.pdf && t.pdf_exists ? (
                        <button type="button" className="underline hover:no-underline" onClick={() => void openPdf(project.slug, t.pdf as string)}>
                          📄 {t.pdf}
                        </button>
                      ) : (
                        <span className="text-slate-500">📄 {t.pdf ?? t.main} (à compiler)</span>
                      )}
                      <span className="text-xs text-slate-500">
                        {t.translated}/{t.total} traduits{t.models.length ? ` · ${t.models.join(', ')}` : ''}
                        {t.updated ? ` · ${t.updated}` : ''}
                      </span>
                      <Link
                        to={`/projects/${project.slug}/translate/compare?lang=${encodeURIComponent(t.lang)}`}
                        className="text-xs underline"
                      >
                        Comparer
                      </Link>
                    </div>
                  ))}
                </div>
              )}
              <SnapshotButton slug={project.slug} />
              <Link
                to={`/projects/${project.slug}/decisions`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                ⚙ Décisions persistées
              </Link>
              <Link
                to={`/projects/${project.slug}/docs`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                📚 Documentation
              </Link>
              <Link
                to={`/projects/${project.slug}/audit`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🔍 Audit TeXtidote
              </Link>
              <Link
                to={`/projects/${project.slug}/analyze`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🧭 Analyses (réfs, TODO, termes)
              </Link>
              <Link
                to={`/projects/${project.slug}/allowlist`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                📖 Dictionnaire technique
              </Link>
              <Link
                to={`/projects/${project.slug}/specs`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🗂 Specs du livre
              </Link>
              <Link
                to={`/projects/${project.slug}/appearance`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🎨 Apparence (palette, .sty)
              </Link>
            </div>
          </Card>
        </aside>
      </div>
    </div>
  )
}

function MonoBookFilesSection({ slug, mainPath }: { slug: string; mainPath: string }) {
  const { data: files, isLoading } = useTexFiles(slug)
  return (
    <Card title="Fichiers .tex" actions={files && files.length > 0 ? <span className="text-xs text-slate-500">{files.length} fichiers</span> : undefined}>
      {isLoading ? (
        <LoadingBlock className="py-2" />
      ) : files && files.length > 0 ? (
        <TexFilesList slug={slug} files={files} mainPath={mainPath} />
      ) : (
        <p className="text-sm text-slate-500">Aucun fichier .tex.</p>
      )}
    </Card>
  )
}

/** Boutons de lecture d'un livre ou d'un tome (le tome passe dans `?volume=`). */
function ReadLinks({ book, compact = false }: { book: BookCard; compact?: boolean }) {
  const pill = compact ? 'px-2 py-0.5 text-xs' : 'px-3 py-1.5 text-sm'
  return (
    <div className={compact ? 'flex flex-wrap gap-1 mt-0.5' : 'flex flex-col gap-2'}>
      {(['pdf', 'liseuse', 'epub'] as BookFormat[]).map((f) =>
        book.formats[f] ? (
          <Link
            key={f}
            to={readUrl(book, f)}
            title={book.formats[f] ?? undefined}
            className={`${pill} rounded bg-slate-900 text-white text-center hover:bg-slate-700`}
          >
            {compact ? '' : '📖 '}{FORMAT_LABELS[f]}
          </Link>
        ) : compact ? null : (
          <span key={f} className={`${pill} rounded bg-slate-100 text-slate-400 text-center`}>
            {FORMAT_LABELS[f]} — à compiler
          </span>
        ),
      )}
      {compact && !Object.values(book.formats).some(Boolean) && <span className="text-xs text-slate-400">à compiler</span>}
      <Link
        to={`${readUrl(book)}${book.volume_dir ? '&' : '?'}notes=1`}
        title="Notes de lecture : idées et améliorations, pour l'auteur et les IA"
        className={`${pill} rounded bg-amber-100 text-amber-900 text-center hover:bg-amber-200`}
      >
        📝 {compact ? 'Notes' : 'Notes de lecture'}
      </Link>
    </div>
  )
}
