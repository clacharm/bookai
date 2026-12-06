import { useState } from 'react'
import { useLibrary, useBulkKeywords } from '../hooks/useLibrary'

/** Mots-clés d'un livre : pastilles à retirer, champ pour en ajouter (avec les mots-clés déjà utilisés). */
export function KeywordsEditor({ slug }: { slug: string }) {
  const { data: books } = useLibrary()
  const mutation = useBulkKeywords()
  const [text, setText] = useState('')
  const book = books?.find((b) => b.slug === slug)
  if (!book) return null
  const known = [...new Set((books ?? []).flatMap((b) => b.keywords))].sort((a, b) => a.localeCompare(b, 'fr'))

  const change = (add: string[], remove: string[]) => mutation.mutate({ slugs: [slug], add, remove })
  const addFromInput = () => {
    const words = text.split(',').map((w) => w.trim()).filter(Boolean)
    if (words.length === 0) return
    change(words, [])
    setText('')
  }

  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-1">
        {book.keywords.length === 0 && <span className="text-sm text-slate-400">Aucun mot-clé</span>}
        {book.keywords.map((k) => (
          <span key={k} className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-sm text-slate-700">
            {k}
            <button
              type="button"
              onClick={() => change([], [k])}
              title={`Retirer « ${k} »`}
              aria-label={`Retirer « ${k} »`}
              className="text-slate-400 hover:text-red-600"
            >
              ×
            </button>
          </span>
        ))}
      </div>
      <div className="flex gap-2">
        <input
          list="known-keywords"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && addFromInput()}
          placeholder="Ajouter un mot-clé (virgule pour plusieurs)"
          className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-sm"
        />
        <datalist id="known-keywords">
          {known.map((k) => (
            <option key={k} value={k} />
          ))}
        </datalist>
        <button type="button" onClick={addFromInput} className="rounded bg-slate-900 px-3 py-1 text-sm text-white hover:bg-slate-700">
          Ajouter
        </button>
      </div>
      {mutation.isError && <p className="mt-1 text-xs text-red-600">Échec de l'enregistrement</p>}
    </div>
  )
}
