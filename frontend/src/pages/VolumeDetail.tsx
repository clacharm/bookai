import { Link, useParams } from 'react-router'
import { useProject } from '../hooks/useProject'
import { useTexFiles } from '../hooks/useTexFiles'
import { TexFilesList } from '../components/TexFilesList'
import { CompileButton } from '../components/CompileButton'
import { SnapshotButton } from '../components/SnapshotButton'
import { Card, LoadingBlock } from '../components/ui'
import { BookCover } from '../components/BookCover'
import { ReadLinks } from '../components/ReadLinks'
import { useLibrary } from '../hooks/useLibrary'

export default function VolumeDetail() {
  const { slug, volume } = useParams<{ slug: string; volume: string }>()
  const { data: project } = useProject(slug)
  const { data: files, isLoading, isError, error } = useTexFiles(slug, volume)
  const { data: books } = useLibrary()
  const book = books?.find((b) => b.slug === slug && b.volume_dir === volume)

  if (!slug || !volume) {
    return <div className="p-8 text-red-600">Paramètres manquants.</div>
  }

  if (isLoading) {
    return <LoadingBlock />
  }
  if (isError) {
    return (
      <div className="p-8 text-red-600">Erreur : {(error as Error).message}</div>
    )
  }

  // Main de CE volume : le backend (compile/correct) resout le main d'un
  // tome comme <tome>/<nom du main du book.toml> — meme convention ici.
  const mainName = project?.main ? project.main.split('/').pop() : undefined
  const volumeMain = mainName ? `${volume}/${mainName}` : undefined
  const isThisVolumeMain = project?.main?.startsWith(`${volume}/`)
    ? project.main
    : volumeMain

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {project?.name ?? slug}
        </Link>
      </div>

      <header className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900">
          {book ? (
            <>
              {book.volume_label && <span className="text-slate-500">{book.volume_label} · </span>}
              {book.title}
            </>
          ) : (
            <span className="font-mono">{volume}</span>
          )}
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          {files?.length ?? 0} fichier(s) .tex
          {volumeMain && (
            <span className="text-slate-400"> · main : {volumeMain}</span>
          )}
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <section className="bg-white rounded-lg border border-slate-200 p-5">
            <h2 className="font-semibold mb-3">Fichiers .tex</h2>
            {files && (
              <TexFilesList
                slug={slug}
                files={files}
                stripPrefix={`${volume}/`}
                mainPath={isThisVolumeMain}
                tome={volume}
              />
            )}
          </section>
        </div>

        {/* Meme panneau d'actions que la racine projet, scope sur ce tome. */}
        <aside className="space-y-4">
          {book && (
            <Card title={`Lire${book.volume_label ? ` — ${book.volume_label}` : ''}`}>
              <div className="flex gap-4">
                <BookCover book={book} className="aspect-[3/4] w-24 shrink-0 rounded-sm shadow" />
                <ReadLinks book={book} />
              </div>
            </Card>
          )}
          <section className="bg-white rounded-lg border border-slate-200 p-5">
            <h2 className="font-semibold mb-3">Actions — {volume}</h2>
            <div className="space-y-3">
              {volumeMain && (
                <Link
                  to={`/projects/${slug}/correct?file=${encodeURIComponent(volumeMain)}`}
                  className="block px-4 py-2 rounded bg-blue-600 text-white font-medium hover:bg-blue-700 text-center"
                >
                  Corriger ce tome
                </Link>
              )}
              <p className="text-xs text-slate-500">
                Ou corriger chapitre par chapitre via la liste ci-contre.
              </p>
              <CompileButton slug={slug} tome={volume} />
            </div>
          </section>

          <section className="bg-white rounded-lg border border-slate-200 p-5">
            <h2 className="font-semibold mb-3">Projet</h2>
            <div className="space-y-3">
              <Link
                to={`/projects/${slug}/dashboard`}
                className="block px-3 py-2 rounded bg-slate-900 text-white text-sm text-center hover:bg-slate-700"
              >
                📊 Dashboard
              </Link>
              <SnapshotButton slug={slug} />
              <Link
                to={`/projects/${slug}/analyze`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🧭 Analyses (réfs, TODO, termes)
              </Link>
              <Link
                to={`/projects/${slug}/specs`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🗂 Specs du livre
              </Link>
              <Link
                to={`/projects/${slug}/appearance`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                🎨 Apparence (palette, .sty)
              </Link>
              <Link
                to={`/projects/${slug}/allowlist`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                📖 Dictionnaire technique
              </Link>
              <Link
                to={`/projects/${slug}/decisions`}
                className="block px-3 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm text-center"
              >
                ⚙ Décisions persistées
              </Link>
            </div>
          </section>
        </aside>
      </div>
    </div>
  )
}
