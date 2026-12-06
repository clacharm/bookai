import { useMemo, useState } from 'react'
import type { LatexCommand } from '../lib/api'
import { SNIPPETS, SNIPPET_CATEGORIES, type Snippet, type SnippetCategory } from '../lib/latexSnippets'

/** I8 (v0.16) : palette latérale de l'éditeur LaTeX.
 *
 *  Onglet « Style » : commandes et environnements définis par les styles du
 *  livre (`livre-commun.sty`, `livre-couleur.sty`, macros du `livre.tex`…),
 *  groupés par fichier puis par section du fichier. Onglets Maths, TikZ,
 *  Circuits, Graphiques (I8c) : bibliothèque d'extraits. Un clic insère
 *  l'extrait à la position du curseur. */

export type PaletteMode = 'style' | SnippetCategory

const MODE_KEY = 'bookai.latex.palette.mode'
const ALL_MODES: PaletteMode[] = ['style', 'maths', 'tikz', 'circuits', 'plots']

function initialMode(): PaletteMode {
  try {
    const fromUrl = new URLSearchParams(window.location.search).get('palette')
    if (fromUrl && (ALL_MODES as string[]).includes(fromUrl)) return fromUrl as PaletteMode
    const stored = localStorage.getItem(MODE_KEY)
    if (stored && (ALL_MODES as string[]).includes(stored)) return stored as PaletteMode
  } catch {
    /* pas de stockage */
  }
  return 'style'
}

interface Props {
  commands: LatexCommand[]
  files?: string[]
  loading?: boolean
  error?: string | null
  /** Insère un texte à la position du curseur (`$0` = curseur). */
  onInsertText: (text: string) => void
  onClose?: () => void
}

interface Group {
  file: string
  sections: Array<{ title: string; items: LatexCommand[] }>
}

function groupCommands(commands: LatexCommand[]): Group[] {
  const byFile = new Map<string, Map<string, LatexCommand[]>>()
  for (const c of commands) {
    if (!byFile.has(c.file)) byFile.set(c.file, new Map())
    const sections = byFile.get(c.file)!
    const key = c.section || ''
    if (!sections.has(key)) sections.set(key, [])
    sections.get(key)!.push(c)
  }
  return Array.from(byFile.entries()).map(([file, sections]) => ({
    file,
    sections: Array.from(sections.entries()).map(([title, items]) => ({ title, items })),
  }))
}

function groupSnippets(items: Snippet[]): Array<{ title: string; items: Snippet[] }> {
  const m = new Map<string, Snippet[]>()
  for (const s of items) {
    if (!m.has(s.section)) m.set(s.section, [])
    m.get(s.section)!.push(s)
  }
  return Array.from(m.entries()).map(([title, list]) => ({ title, items: list }))
}

function shortFile(file: string): string {
  return file.replace(/^_shared\//, '')
}

/** Signature compacte pour la liste : `\begin{pointcle}[…]` plutôt que la
 *  forme complète `\begin{pointcle}[…] … \end{pointcle}` (dans l'infobulle). */
function compactUsage(c: LatexCommand): string {
  if (c.kind !== 'environment') return c.usage
  return c.usage.replace(/ … \\end\{[^}]*\}$/, '')
}

export function CommandPalette({ commands, files, loading, error, onInsertText, onClose }: Props) {
  const [mode, setModeState] = useState<PaletteMode>(initialMode)
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState<'all' | 'command' | 'environment'>('all')

  const setMode = (m: PaletteMode) => {
    setModeState(m)
    try {
      localStorage.setItem(MODE_KEY, m)
    } catch {
      /* pas de stockage */
    }
  }

  const q = query.trim().toLowerCase()

  const filteredCommands = useMemo(
    () =>
      commands.filter((c) => {
        if (kind !== 'all' && c.kind !== kind) return false
        if (!q) return true
        return c.name.toLowerCase().includes(q) || c.doc.toLowerCase().includes(q) || c.section.toLowerCase().includes(q)
      }),
    [commands, q, kind],
  )
  const commandGroups = useMemo(() => groupCommands(filteredCommands), [filteredCommands])

  const snippetGroups = useMemo(() => {
    if (mode === 'style') return []
    const items = SNIPPETS[mode].filter(
      (s) => !q || s.label.toLowerCase().includes(q) || s.doc.toLowerCase().includes(q) || s.section.toLowerCase().includes(q),
    )
    return groupSnippets(items)
  }, [mode, q])

  return (
    <aside className="w-72 shrink-0 h-full min-h-0 flex flex-col border-l border-slate-200 bg-white text-sm">
      <div className="px-3 py-2 border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
        <span className="font-medium text-slate-700">📚 Insérer</span>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="text-xs px-1.5 py-0.5 rounded hover:bg-slate-100 text-slate-500"
            title="Fermer la palette"
            aria-label="Fermer la palette"
          >
            ✕
          </button>
        )}
      </div>
      <div className="px-2 pt-2 flex flex-wrap gap-1 text-[11px] shrink-0">
        <button
          type="button"
          onClick={() => setMode('style')}
          className={'px-2 py-0.5 rounded ' + (mode === 'style' ? 'bg-slate-800 text-white' : 'bg-slate-100 hover:bg-slate-200 text-slate-600')}
          title="Commandes et environnements définis par le style du livre"
        >
          🎨 Style
        </button>
        {SNIPPET_CATEGORIES.map((c) => (
          <button
            key={c.key}
            type="button"
            onClick={() => setMode(c.key)}
            className={'px-2 py-0.5 rounded ' + (mode === c.key ? 'bg-slate-800 text-white' : 'bg-slate-100 hover:bg-slate-200 text-slate-600')}
            title={c.title}
          >
            {c.label}
          </button>
        ))}
      </div>
      <div className="px-3 py-2 border-b border-slate-100 space-y-1.5 shrink-0">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filtrer…"
          className="w-full text-xs px-2 py-1 border border-slate-300 rounded focus:outline-none focus:ring-1 focus:ring-blue-400"
        />
        {mode === 'style' && (
          <div className="flex gap-1 text-[11px]">
            {(
              [
                ['all', 'Tout'],
                ['command', '\\commandes'],
                ['environment', 'Environnements'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setKind(k)}
                className={
                  'px-2 py-0.5 rounded font-mono ' +
                  (kind === k ? 'bg-slate-600 text-white' : 'bg-slate-100 hover:bg-slate-200 text-slate-600')
                }
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto">
        {mode === 'style' && (
          <>
            {loading && <p className="p-3 text-xs text-slate-500">Analyse des styles…</p>}
            {error && <p className="m-3 p-2 text-xs rounded bg-red-50 text-red-700 border border-red-200">{error}</p>}
            {!loading && !error && commands.length === 0 && (
              <p className="p-3 text-xs text-slate-500">
                Aucune commande définie trouvée{files && files.length > 0 ? ` dans ${files.join(', ')}` : ''}.
              </p>
            )}
            {!loading && commands.length > 0 && filteredCommands.length === 0 && (
              <p className="p-3 text-xs text-slate-500">Rien ne correspond à « {query} ».</p>
            )}
            {commandGroups.map((g) => (
              <div key={g.file} className="border-b border-slate-100">
                <div
                  className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wider text-slate-400 font-medium font-mono truncate"
                  title={g.file}
                >
                  {shortFile(g.file)}
                </div>
                {g.sections.map((s) => (
                  <div key={s.title || '(sans section)'} className="pb-1">
                    {s.title && (
                      <div className="px-3 py-0.5 text-[11px] text-slate-500 truncate" title={s.title}>
                        {s.title}
                      </div>
                    )}
                    <ul>
                      {s.items.map((c) => (
                        <li key={`${c.kind}:${c.name}`}>
                          <button
                            type="button"
                            onClick={() => onInsertText(c.snippet)}
                            title={[c.usage, c.doc, `${c.file} l. ${c.line}`].filter(Boolean).join('\n')}
                            className="w-full text-left px-3 py-1 hover:bg-amber-50 flex items-baseline gap-2"
                          >
                            <span
                              className={
                                'text-[10px] shrink-0 w-7 text-center rounded px-1 ' +
                                (c.kind === 'environment' ? 'bg-purple-100 text-purple-700' : 'bg-blue-100 text-blue-700')
                              }
                            >
                              {c.kind === 'environment' ? 'env' : 'cmd'}
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="font-mono text-xs text-slate-800 break-all">{compactUsage(c)}</span>
                              {c.doc && <span className="block text-[11px] text-slate-500 truncate">{c.doc}</span>}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            ))}
          </>
        )}

        {mode !== 'style' && (
          <>
            {snippetGroups.length === 0 && <p className="p-3 text-xs text-slate-500">Rien ne correspond à « {query} ».</p>}
            {snippetGroups.map((g) => (
              <div key={g.title} className="border-b border-slate-100 pb-1">
                <div className="px-3 pt-2 pb-0.5 text-[10px] uppercase tracking-wider text-slate-400 font-medium">{g.title}</div>
                <ul>
                  {g.items.map((s) => (
                    <li key={s.label}>
                      <button
                        type="button"
                        onClick={() => onInsertText(s.snippet)}
                        title={s.doc + '\n\n' + s.snippet.replace('$0', '|')}
                        className="w-full text-left px-3 py-1 hover:bg-amber-50"
                      >
                        <span className="block text-xs text-slate-800">{s.label}</span>
                        <span className="block text-[11px] text-slate-500 truncate">{s.doc}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </>
        )}
      </div>
      <div className="px-3 py-1.5 border-t border-slate-100 text-[10px] text-slate-400 shrink-0">
        Clic : insère au curseur · <span className="font-mono">\</span> propose ces commandes dans l'éditeur
        {mode === 'circuits' && (
          <>
            {' '}
            · <span className="font-mono">to[</span> propose les composants
          </>
        )}
      </div>
    </aside>
  )
}
