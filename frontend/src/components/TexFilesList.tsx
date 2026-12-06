import { useState } from 'react'
import { Link } from 'react-router'
import {
  compileChapter,
  openPdf,
  type CompileVariant,
  type TexFileInfo,
} from '../lib/api'
import { useToast } from '../hooks/useToast'

interface Props {
  slug: string
  files: TexFileInfo[]
  /** Préfixe à retirer pour l'affichage (ex: "tome-1-origines/") */
  stripPrefix?: string
  /** Chemin du main file pour le surligner */
  mainPath?: string
  /** Tome (multi-volume) pour la compilation par chapitre */
  tome?: string
}

function fmtSize(n: number): string {
  if (n < 1024) return `${n} o`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} ko`
  return `${(n / 1024 / 1024).toFixed(1)} Mo`
}

export function TexFilesList({ slug, files, stripPrefix, mainPath, tome }: Props) {
  const toast = useToast()
  // L1 (v0.13) : compilation par chapitre (cle = path en cours, sinon null)
  const [compiling, setCompiling] = useState<string | null>(null)

  const runChapter = async (path: string, variant: CompileVariant) => {
    setCompiling(path)
    try {
      const r = await compileChapter(slug, { chapter: path, tome, variant })
      if (r.success) {
        toast.success(
          `Chapitre compilé${variant === 'ereader' ? ' (liseuse)' : ''} en ${r.duration_seconds.toFixed(1)}s`,
        )
        if (r.pdf_url) {
          const rel = new URL(r.pdf_url, window.location.origin).searchParams.get('path')
          if (rel) await openPdf(slug, rel)
          else window.open(r.pdf_url, '_blank', 'noopener')
        }
      } else {
        toast.error(`Compilation échouée (exit ${r.return_code})`)
      }
    } catch (e) {
      toast.error(`Erreur : ${(e as Error).message}`)
    } finally {
      setCompiling(null)
    }
  }

  if (files.length === 0) {
    return <p className="text-sm text-slate-500">Aucun fichier .tex.</p>
  }

  // Groupe par sous-répertoire pour lisibilité
  const grouped = new Map<string, TexFileInfo[]>()
  for (const f of files) {
    const rel = stripPrefix && f.path.startsWith(stripPrefix)
      ? f.path.slice(stripPrefix.length)
      : f.path
    const lastSlash = rel.lastIndexOf('/')
    const dir = lastSlash >= 0 ? rel.slice(0, lastSlash) : '(racine)'
    if (!grouped.has(dir)) grouped.set(dir, [])
    grouped.get(dir)!.push(f)
  }

  return (
    <div className="space-y-4">
      {Array.from(grouped.entries()).map(([dir, dirFiles]) => (
        <div key={dir}>
          <div className="text-xs uppercase tracking-wider text-slate-400 font-medium mb-1">
            {dir}
          </div>
          <ul className="space-y-1">
            {dirFiles.map((f) => {
              const isMain = f.path === mainPath
              const displayName = stripPrefix && f.path.startsWith(stripPrefix)
                ? f.path.slice(stripPrefix.length).split('/').pop()
                : f.path.split('/').pop()
              return (
                <li
                  key={f.path}
                  className={
                    'flex items-center justify-between gap-3 px-3 py-2 rounded border ' +
                    (isMain
                      ? 'bg-blue-50 border-blue-200'
                      : 'bg-white border-slate-200 hover:border-slate-400')
                  }
                >
                  <div className="flex-1 min-w-0">
                    <div className="font-mono text-sm truncate" title={f.path}>
                      {displayName}
                      {isMain && (
                        <span className="ml-2 text-xs bg-blue-200 text-blue-800 px-1.5 py-0.5 rounded">
                          main
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">
                      {fmtSize(f.size)} · {f.lines} lignes
                    </div>
                  </div>
                  {/* L1 : compilation rapide de ce chapitre, standard / liseuse */}
                  {!isMain && (
                    <span className="flex gap-1 shrink-0">
                      <button
                        type="button"
                        disabled={compiling !== null}
                        onClick={() => void runChapter(f.path, 'standard')}
                        title="Compiler ce chapitre seul (PDF standard)"
                        className="text-xs px-2 py-1.5 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40"
                      >
                        {compiling === f.path ? '⏳' : '📄'}
                      </button>
                      <button
                        type="button"
                        disabled={compiling !== null}
                        onClick={() => void runChapter(f.path, 'ereader')}
                        title="Compiler ce chapitre seul (version liseuse N&B)"
                        className="text-xs px-2 py-1.5 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-40"
                      >
                        📱
                      </button>
                    </span>
                  )}
                  <Link
                    to={`/projects/${slug}/edit?file=${encodeURIComponent(f.path)}`}
                    title="Ouvrir dans l'éditeur LaTeX (coloration, palette des commandes du style)"
                    className="text-xs px-2 py-1.5 rounded bg-slate-100 hover:bg-slate-200 shrink-0"
                  >
                    ✏️
                  </Link>
                  <Link
                    to={`/projects/${slug}/correct?file=${encodeURIComponent(f.path)}`}
                    className="text-xs px-3 py-1.5 rounded bg-blue-600 text-white hover:bg-blue-700 shrink-0"
                  >
                    Corriger
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </div>
  )
}
