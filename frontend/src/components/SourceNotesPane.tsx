import { useCallback, useMemo, useState } from 'react'
import { MarkdownEditor } from './MarkdownEditor'
import { AIReviewModal } from './AIReviewModal'
import { versionedNote } from '../lib/noteConflict'
import { fetchSourceNote, writeSourceNote } from '../lib/readingApi'

export function SourceNotesPane({ slug, source, page, files, onDirty, onApplied, autoSave }: {
  slug: string; source: string; page: string; files: string[]; onDirty: (dirty: boolean) => void; onApplied: (moved: number) => void; autoSave?: boolean
}) {
  const [dirty, setDirty] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [aiOpen, setAIOpen] = useState(false)
  const note = useMemo(() => versionedNote(
    () => fetchSourceNote(slug, source),
    (content, version) => writeSourceNote(slug, source, content, version),
  ), [slug, source])
  const load = useCallback(async () => {
    const content = await note.load()
    setLoaded(true)
    return content
  }, [note])
  const changed = useCallback((value: boolean) => { setDirty(value); onDirty(value) }, [onDirty])
  return <div className="flex h-full min-h-0 flex-col">
    <div className="border-b bg-blue-50 p-2 text-sm flex flex-wrap items-center gap-2">
      <span className="font-mono break-all">{source}</span>
      <button type="button" disabled={dirty || !loaded} title={dirty ? 'Enregistrez vos notes avant la demande' : 'Envoyer les notes enregistrées et cette source'}
        className="ml-auto rounded bg-blue-700 px-3 py-1 text-white disabled:opacity-40" onClick={() => setAIOpen(true)}>Demander à l’IA</button>
      {dirty && <span className="w-full text-xs text-amber-800">Enregistrez les notes avant de demander la révision.</span>}
    </div>
    <div className="flex-1 min-h-0"><MarkdownEditor docKey={`${slug}:${source}`} load={load} save={note.save} autoSave={autoSave}
      title={`specs/notes-sources/${source}.md`} initialMode="texte" quickNote quickNoteContext={`[${page} ; source : ${source}]`} onDirtyChange={changed} /></div>
    {aiOpen && <AIReviewModal slug={slug} source={source} files={files} onClose={() => setAIOpen(false)} onApplied={onApplied} />}
  </div>
}
