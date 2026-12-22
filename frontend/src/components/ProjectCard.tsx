import { Link } from 'react-router'
import { ProgressPie } from './ProgressPie'
import { slugToPath, type ProjectSummary } from '../lib/api'

interface ProjectCardProps {
  project: ProjectSummary
}

function syncBadge(p: ProjectSummary) {
  if (p.git_branch === null) return null
  if (!p.git_has_remote) {
    return <span className="text-xs px-2 py-0.5 rounded bg-red-50 text-red-700" title="Aucun dépôt distant : pas de sauvegarde hors de ce Mac">sans distant</span>
  }
  if (p.git_ahead || p.git_behind) {
    return (
      <span className="text-xs px-2 py-0.5 rounded bg-red-50 text-red-700" title="Local et distant ne sont pas synchronisés">
        {p.git_ahead ? `↑ ${p.git_ahead} à pousser` : ''}
        {p.git_ahead && p.git_behind ? ' · ' : ''}
        {p.git_behind ? `↓ ${p.git_behind} à récupérer` : ''}
      </span>
    )
  }
  return null
}

function gitBadge(p: ProjectSummary) {
  if (p.git_branch === null) {
    return <span className="text-xs px-2 py-0.5 rounded bg-slate-200 text-slate-600">no-git</span>
  }
  if (p.git_dirty === 0) {
    return <span className="text-xs px-2 py-0.5 rounded bg-green-100 text-green-700">{p.git_branch} ✓</span>
  }
  return (
    <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-700">
      {p.git_branch} ({p.git_dirty} modifs)
    </span>
  )
}

export function ProjectCard({ project }: ProjectCardProps) {
  const isCollection = project.type === 'collection'
  return (
    <Link
      to={`/projects/${project.slug}`}
      className="block bg-white rounded-lg border border-slate-200 p-4 hover:border-slate-400 hover:shadow-sm transition"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-slate-900 truncate" title={project.name}>
            {project.name}
          </h3>
          <p className="text-xs text-slate-500 font-mono truncate">{slugToPath(project.slug)}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          {gitBadge(project)}
          {syncBadge(project)}
        </div>
      </div>

      <div className="mt-3 flex items-center gap-3 text-xs text-slate-600">
        <span className={isCollection ? 'text-blue-700 font-medium' : ''}>
          {isCollection ? `📚 ${project.n_volumes} tomes` : '📖 mono-livre'}
        </span>
        <span>·</span>
        <span>{project.n_tex} fichiers .tex</span>
        <span>·</span>
        <span>{project.language}</span>
        {project.progress && <span className="ml-auto"><ProgressPie progress={project.progress} /></span>}
      </div>
    </Link>
  )
}
