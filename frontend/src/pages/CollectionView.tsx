import { Link, useParams } from 'react-router'
import { BookCover } from '../components/BookCover'
import { BatchCompileButton, type CompileTarget } from '../components/BatchCompileButton'
import { ReadLinks } from '../components/ReadLinks'
import { Card, EmptyState, LoadingBlock, PageHeader } from '../components/ui'
import { useLibrary } from '../hooks/useLibrary'
import { useProjects } from '../hooks/useProjects'
import {
  collectionUrl,
  groupByCollection,
  slugToPath,
  type BookCard,
  type CollectionGroup,
  type ProjectSummary,
} from '../lib/api'

/** Livres de la bibliothèque d'un projet (un par tome pour un projet multi-volume), dans l'ordre des tomes. */
function booksOf(books: BookCard[] | undefined, slug: string): BookCard[] {
  return (books ?? []).filter((b) => b.slug === slug).sort((a, b) => (a.volume ?? 0) - (b.volume ?? 0))
}

/** Ce que compile la collection : chaque tome de chaque livre, dans l'ordre de la collection. */
function targetsOf(projects: ProjectSummary[], books: BookCard[] | undefined): CompileTarget[] {
  return projects.flatMap((p) => {
    const own = booksOf(books, p.slug)
    if (own.length === 0) return [{ slug: p.slug, label: p.name }]
    return own.map((b) =>
      b.volume_dir
        ? { slug: p.slug, tome: b.volume_dir, label: `${p.name} · ${b.volume_label ?? b.volume_dir}` }
        : { slug: p.slug, label: b.title },
    )
  })
}

/** Mode collection : les livres d'une collection (ou les sous-collections d'une collection mère), à lire, ouvrir et compiler ensemble. */
export default function CollectionView() {
  const { name = '' } = useParams<{ name: string }>()
  const { data: projects, isLoading } = useProjects()
  const { data: books } = useLibrary()

  if (isLoading) return <LoadingBlock />
  const { collections } = groupByCollection(projects ?? [])
  const top = collections.find((c) => c.name === name)
  const parent = top ? null : collections.find((c) => c.children.some((child) => child.name === name))
  const group: CollectionGroup | undefined = top ?? parent?.children.find((c) => c.name === name)

  if (!group) {
    return (
      <div className="p-6">
        <EmptyState icon="📚" title={`Collection introuvable : ${name}`} description="Aucun projet ne déclare cette collection." />
      </div>
    )
  }

  const sections: CollectionGroup[] = group.children.length > 0 ? group.children : [group]
  const allProjects = [...group.projects, ...group.children.flatMap((c) => c.projects)]
  const targets = targetsOf(allProjects, books)
  const nBooks = targets.length

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <PageHeader
        back={parent ? { to: collectionUrl(parent.name), label: parent.name } : { to: '/projects', label: 'Tous les projets' }}
        title={<>📚 {group.name}</>}
        subtitle={
          group.children.length > 0
            ? `${group.children.length} sous-collections · ${allProjects.length} projets · ${nBooks} livres`
            : `${allProjects.length} projet${allProjects.length > 1 ? 's' : ''} · ${nBooks} livre${nBooks > 1 ? 's' : ''}`
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {group.projects.length > 0 && group.children.length > 0 && (
            <CollectionSection title="Hors sous-collection" projects={group.projects} books={books} />
          )}
          {sections.map((section) => (
            <CollectionSection
              key={section.name}
              title={section === group ? null : section.name}
              link={section === group ? undefined : collectionUrl(section.name)}
              projects={section.projects}
              books={books}
            />
          ))}
        </div>

        <aside className="space-y-4">
          <Card title="Compiler la collection">
            <BatchCompileButton targets={targets} what={`toute la collection « ${group.name} »`} />
          </Card>
        </aside>
      </div>
    </div>
  )
}

function CollectionSection({
  title,
  link,
  projects,
  books,
}: {
  title: string | null
  link?: string
  projects: ProjectSummary[]
  books: BookCard[] | undefined
}) {
  return (
    <section className="space-y-3">
      {title && (
        <h2 className="text-lg font-semibold text-slate-700">
          {link ? (
            <Link to={link} className="hover:underline">
              📚 {title} →
            </Link>
          ) : (
            title
          )}
        </h2>
      )}
      {projects.map((p) => (
        <ProjectBooks key={p.slug} project={p} books={booksOf(books, p.slug)} />
      ))}
    </section>
  )
}

function ProjectBooks({ project, books }: { project: ProjectSummary; books: BookCard[] }) {
  return (
    <Card
      title={
        <Link to={`/projects/${project.slug}`} className="hover:underline">
          {project.name}
        </Link>
      }
      actions={
        <Link to={`/projects/${project.slug}`} className="text-xs text-blue-600 hover:underline">
          Ouvrir le projet →
        </Link>
      }
    >
      <p className="-mt-1 mb-3 text-xs text-slate-500 font-mono">{slugToPath(project.slug)}</p>
      {books.length === 0 ? (
        <p className="text-sm text-slate-500">Pas encore de livre dans la bibliothèque.</p>
      ) : (
        <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {books.map((b) => (
            <li key={b.id} className="flex gap-3">
              <BookCover book={b} className="aspect-[3/4] w-14 shrink-0 rounded-sm shadow" />
              <div className="min-w-0">
                <div className="text-sm font-medium text-slate-800 truncate" title={b.title}>
                  {b.volume_label ? `${b.volume_label} · ` : ''}
                  {b.title}
                </div>
                <ReadLinks book={b} compact />
                {b.volume_dir && (
                  <Link
                    to={`/projects/${project.slug}/volumes/${b.volume_dir}`}
                    className="mt-1 inline-block text-xs text-blue-600 hover:underline"
                  >
                    Entrer dans le tome →
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
