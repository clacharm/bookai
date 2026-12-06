import type { GitInfo } from '../lib/api'

export function GitBadge({ git }: { git: GitInfo }) {
  if (!git.initialized) {
    return (
      <span className="text-xs px-2 py-0.5 rounded bg-slate-200 text-slate-600">
        pas de dépôt git
      </span>
    )
  }
  const branch = git.branch ?? 'détachée'
  if (!git.has_commits) {
    return (
      <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">
        {branch} (aucun commit)
      </span>
    )
  }
  if (git.n_modified === 0) {
    return (
      <span className="text-xs px-2 py-0.5 rounded bg-green-100 text-green-700">
        {branch} ✓
      </span>
    )
  }
  return (
    <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-700">
      {branch} ({git.n_modified} modifs)
    </span>
  )
}
