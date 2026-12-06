import { useEffect, useRef, useState } from 'react'
import { SNIPPETS, SNIPPET_CATEGORIES, type SnippetCategory } from '../lib/latexSnippets'

/** I8c (v0.16) : menu déroulant « Insérer ▾ » de la barre de l'éditeur —
 *  mêmes extraits que la palette (maths, TikZ, circuits, graphiques), pour
 *  insérer sans ouvrir le panneau latéral. */

interface Props {
  onInsertText: (text: string) => void
}

export function InsertMenu({ onInsertText }: Props) {
  const [open, setOpen] = useState(false)
  const [cat, setCat] = useState<SnippetCategory>('maths')
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const sections = new Map<string, typeof SNIPPETS.maths>()
  for (const s of SNIPPETS[cat]) {
    if (!sections.has(s.section)) sections.set(s.section, [])
    sections.get(s.section)!.push(s)
  }

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={
          'px-2 py-0.5 rounded ' + (open ? 'bg-slate-800 text-white' : 'bg-white border border-slate-300 hover:bg-slate-100')
        }
        title="Insérer une équation, un schéma TikZ, un circuit ou un graphique"
      >
        ➕ Insérer ▾
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-1 w-[26rem] max-h-[70vh] flex flex-col rounded border border-slate-300 bg-white shadow-xl text-xs">
          <div className="flex gap-1 p-1.5 border-b border-slate-200 shrink-0">
            {SNIPPET_CATEGORIES.map((c) => (
              <button
                key={c.key}
                type="button"
                onClick={() => setCat(c.key)}
                className={
                  'px-2 py-0.5 rounded ' + (cat === c.key ? 'bg-slate-800 text-white' : 'bg-slate-100 hover:bg-slate-200 text-slate-600')
                }
                title={c.title}
              >
                {c.label}
              </button>
            ))}
          </div>
          <div className="overflow-y-auto min-h-0">
            {Array.from(sections.entries()).map(([title, items]) => (
              <div key={title}>
                <div className="px-3 pt-2 pb-0.5 text-[10px] uppercase tracking-wider text-slate-400 font-medium">{title}</div>
                {items.map((s) => (
                  <button
                    key={s.label}
                    type="button"
                    onClick={() => {
                      onInsertText(s.snippet)
                      setOpen(false)
                    }}
                    title={s.snippet.replace('$0', '|')}
                    className="w-full text-left px-3 py-1 hover:bg-amber-50 flex items-baseline gap-2"
                  >
                    <span className="text-slate-800 shrink-0">{s.label}</span>
                    <span className="text-slate-400 truncate">{s.doc}</span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
