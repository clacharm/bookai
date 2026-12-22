import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MarkdownEditor } from './MarkdownEditor'
import { useConfirm } from '../hooks/useConfirm'
import { versionedNote } from '../lib/noteConflict'
import { DEFAULT_NOTE, deleteNote, fetchNote, fetchNoteList, writeNote } from '../lib/api'

const LABELS: Record<string, string> = { [DEFAULT_NOTE]: 'Notes de lecture' }
const VALID_NAME = /^[\p{L}\p{N}_][\p{L}\p{N}_ -]{0,59}$/u

/** Volet de notes d'un livre : un onglet par document, création et suppression. */
export function NotesPane({ slug, quickNoteContext, autoSave, onDirty }: {
  slug: string; quickNoteContext?: string; autoSave?: boolean; onDirty?: (dirty: boolean) => void
}) {
  const qc = useQueryClient()
  const confirm = useConfirm()
  const [current, setCurrent] = useState(DEFAULT_NOTE)
  const [dirty, setDirty] = useState(false)
  useEffect(() => { onDirty?.(dirty) }, [dirty, onDirty])
  const [adding, setAdding] = useState(false)
  const [newName, setNewName] = useState('')
  const [nameError, setNameError] = useState<string | null>(null)

  const { data: notes } = useQuery({ queryKey: ['notes', slug], queryFn: () => fetchNoteList(slug) })
  const refresh = () => qc.invalidateQueries({ queryKey: ['notes', slug] })

  const note = useMemo(
    () =>
      versionedNote(
        () => fetchNote(slug, current),
        async (content, version) => {
          const written = await writeNote(slug, current, content, version)
          void refresh()
          return written
        },
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- refresh ne dépend que de slug
    [slug, current],
  )
  const remove = useMutation({
    mutationFn: (name: string) => deleteNote(slug, name),
    onSuccess: () => {
      setCurrent(DEFAULT_NOTE)
      void refresh()
    },
  })

  const discardPrompt = () =>
    confirm({
      title: 'Modifications non enregistrées',
      message: 'Des modifications de la note courante ne sont pas enregistrées. Changer de note quand même ?',
      confirmLabel: 'Changer sans enregistrer',
      danger: true,
    })

  const switchTo = async (name: string) => {
    if (name === current) return
    if (dirty && !(await discardPrompt())) return
    setDirty(false)
    setCurrent(name)
  }

  const create = async () => {
    const name = newName.trim()
    if (!VALID_NAME.test(name)) {
      setNameError('Lettres, chiffres, espace, - et _ (60 max.)')
      return
    }
    if (notes?.some((n) => n.name.toLocaleLowerCase('fr') === name.toLocaleLowerCase('fr'))) {
      setNameError('Ce nom existe déjà')
      return
    }
    setAdding(false)
    setNewName('')
    setNameError(null)
    if (dirty && !(await discardPrompt())) return
    setDirty(false)
    setCurrent(name) // le fichier est créé à la première sauvegarde (gabarit proposé)
  }

  const tabs = notes ?? [{ name: DEFAULT_NOTE, path: '', exists: false, modified: null }]
  const known = tabs.some((n) => n.name === current)
  const shown = known ? tabs : [...tabs, { name: current, path: '', exists: false, modified: null }]

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-slate-200 bg-slate-50 px-2 py-1 text-xs">
        {shown.map((n) => (
          <button
            key={n.name}
            type="button"
            onClick={() => switchTo(n.name)}
            title={n.exists ? n.path : 'Pas encore enregistrée'}
            className={`rounded px-2 py-1 ${
              n.name === current ? 'bg-slate-900 text-white' : `hover:bg-slate-200 ${n.exists ? '' : 'italic text-slate-500'}`
            }`}
          >
            {LABELS[n.name] ?? n.name}
          </button>
        ))}
        {adding ? (
          <span className="flex items-center gap-1">
            <input
              autoFocus
              value={newName}
              onChange={(e) => {
                setNewName(e.target.value)
                setNameError(null)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') create()
                if (e.key === 'Escape') setAdding(false)
              }}
              placeholder="Nom de la note"
              className="w-40 rounded border border-slate-300 px-2 py-0.5"
            />
            <button type="button" onClick={create} className="text-blue-600 hover:underline">
              Créer
            </button>
            {nameError && <span className="text-red-600">{nameError}</span>}
          </span>
        ) : (
          <button
            type="button"
            onClick={() => setAdding(true)}
            title="Nouvelle note"
            className="rounded px-2 py-1 text-slate-600 hover:bg-slate-200"
          >
            ＋
          </button>
        )}
        {current !== DEFAULT_NOTE && (
          <button
            type="button"
            title="Supprimer cette note"
            aria-label="Supprimer cette note"
            onClick={async () => {
              if (
                await confirm({
                  title: `Supprimer la note « ${current} » ?`,
                  message: 'Le fichier Markdown sera supprimé du projet.',
                  confirmLabel: 'Supprimer',
                  danger: true,
                })
              ) {
                setDirty(false)
                remove.mutate(current)
              }
            }}
            className="ml-auto rounded px-2 py-1 text-slate-500 hover:bg-red-100 hover:text-red-700"
          >
            🗑
          </button>
        )}
      </div>
      <div className="min-h-0 flex-1">
        <MarkdownEditor
          docKey={`${slug}:${current}`}
          load={note.load}
          save={note.save}
          autoSave={autoSave}
          title={current === DEFAULT_NOTE ? 'specs/notes-lecture.md' : `specs/notes/${current}.md`}
          initialMode="texte"
          quickNote
          quickNoteContext={quickNoteContext}
          onDirtyChange={setDirty}
        />
      </div>
    </div>
  )
}
