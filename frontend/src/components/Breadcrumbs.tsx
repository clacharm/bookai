import { Link, useLocation } from 'react-router'
import { useProjects } from '../hooks/useProjects'
import { useProject } from '../hooks/useProject'
import { slugToPath } from '../lib/api'
import { PROJECT_SECTIONS } from '../lib/projectSections'

/** U3 (v0.16) : fil d'Ariane global + navigation entre les sections d'un
 *  projet, affichés sous la barre d'en-tête sur toutes les pages sauf la
 *  bibliothèque (page d'accueil, volontairement épurée). */

const STATIC_LABELS: Record<string, string> = {
  '/projects': 'Projets',
  '/new': 'Nouveau projet',
  '/shared': 'Bibliothèque _shared',
  '/socle': 'Socle',
  '/settings': 'Réglages',
}

interface Crumb {
  label: string
  to?: string
  mono?: boolean
}

function useCrumbs(pathname: string, search: string): { crumbs: Crumb[]; slug: string | null; section: string | null } {
  const segs = pathname.split('/').filter(Boolean)
  const { data: projects } = useProjects()
  const crumbs: Crumb[] = []
  let slug: string | null = null
  let section: string | null = null

  if (segs[0] === 'projects' && segs[1]) {
    slug = decodeURIComponent(segs[1])
    const name = projects?.find((p) => p.slug === slug)?.name ?? slugToPath(slug)
    crumbs.push({ label: 'Projets', to: '/projects' })
    crumbs.push({ label: name, to: `/projects/${segs[1]}` })
    const rest = segs.slice(2)
    section = rest[0] ?? ''
    if (rest[0] === 'volumes' && rest[1]) {
      crumbs.push({ label: `Tome ${decodeURIComponent(rest[1])}`, mono: true })
    } else if (rest[0]) {
      const sec = PROJECT_SECTIONS.find((s) => s.key === rest[0])
      const file = new URLSearchParams(search).get('file')
      crumbs.push({ label: sec?.label ?? rest[0] })
      if (file && (rest[0] === 'correct' || rest[0] === 'edit')) crumbs.push({ label: file, mono: true })
    }
  } else if (segs[0] === 'library' && segs[1]) {
    crumbs.push({ label: 'Bibliothèque', to: '/' })
    crumbs.push({ label: 'Lecture' })
  } else {
    const label = STATIC_LABELS['/' + (segs[0] ?? '')]
    if (label) {
      if (segs[0] !== 'projects') crumbs.push({ label: 'Projets', to: '/projects' })
      crumbs.push({ label })
    }
  }
  return { crumbs, slug, section }
}

function ProjectNav({ slug, active }: { slug: string; active: string }) {
  const { data: project } = useProject(slug)
  const main = project?.main
  const isCollection = project?.mode === 'multi-volume'
  return (
    <nav aria-label="Sections du projet" className="flex items-center gap-0.5 overflow-x-auto min-w-0 text-xs">
      {PROJECT_SECTIONS.filter((s) => !s.documentsOnly || project?.documents_enabled).map((s) => {
        // Collection : Corriger / Éditer se font tome par tome (pas de main unique).
        if (s.file && (isCollection || !main)) return null
        const to = `/projects/${encodeURIComponent(slug)}${s.path}${s.file && main ? `?file=${encodeURIComponent(main)}` : ''}`
        const isActive = s.key === active
        return (
          <Link
            key={s.key}
            to={to}
            title={s.title}
            aria-current={isActive ? 'page' : undefined}
            className={
              'px-2 py-1 rounded whitespace-nowrap transition-colors ' +
              (isActive ? 'bg-slate-200 text-slate-900 font-medium' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800')
            }
          >
            <span aria-hidden="true" className="mr-1">
              {s.icon}
            </span>
            {s.label}
          </Link>
        )
      })}
    </nav>
  )
}

export function Breadcrumbs() {
  const { pathname, search } = useLocation()
  const { crumbs, slug, section } = useCrumbs(pathname, search)
  if (pathname === '/' || crumbs.length === 0) return null
  return (
    <div className="border-b border-slate-200 bg-slate-50/90 backdrop-blur px-4 h-9 flex items-center gap-4 text-sm shrink-0">
      <ol className="flex items-center gap-1.5 min-w-0 shrink-0 max-w-[50%]" aria-label="Fil d'Ariane">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1
          const cls = (c.mono ? 'font-mono text-xs ' : '') + (last ? 'text-slate-800 font-medium' : 'text-slate-500')
          return (
            <li key={i} className="flex items-center gap-1.5 min-w-0">
              {i > 0 && (
                <span className="text-slate-300" aria-hidden="true">
                  ›
                </span>
              )}
              {c.to && !last ? (
                <Link to={c.to} className={`${cls} hover:underline truncate max-w-[14rem]`}>
                  {c.label}
                </Link>
              ) : (
                <span className={`${cls} truncate max-w-[18rem]`} aria-current={last ? 'page' : undefined}>
                  {c.label}
                </span>
              )}
            </li>
          )
        })}
      </ol>
      {slug && section !== null && (
        <div className="ml-auto min-w-0">
          <ProjectNav slug={slug} active={section} />
        </div>
      )}
    </div>
  )
}
