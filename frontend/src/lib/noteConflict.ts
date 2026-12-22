import axios from 'axios'

/** La note a changé sur le disque depuis son ouverture (autre appareil, IA…).
 *  `accept` prend acte de cette version : l'enregistrement suivant passera. */
export class NoteConflict extends Error {
  constructor(readonly content: string, readonly accept: () => void) {
    super('La note a été modifiée ailleurs depuis son ouverture')
  }
}

/** Chargement et enregistrement d'une note en suivant sa version, pour ne jamais
 *  écraser une version qu'on n'a pas lue. Un objet par document ouvert. */
export function versionedNote(
  fetch: () => Promise<{ content: string; version: string }>,
  write: (content: string, baseVersion: string) => Promise<{ version: string }>,
) {
  let version = ''
  return {
    load: async () => {
      const note = await fetch()
      version = note.version
      return note.content
    },
    save: async (content: string) => {
      try {
        version = (await write(content, version)).version
      } catch (e) {
        const detail: unknown = axios.isAxiosError(e) && e.response?.status === 409 ? e.response.data?.detail : null
        if (detail && typeof detail === 'object' && 'version' in detail && 'content' in detail) {
          const disk = detail as { version: string; content: string }
          throw new NoteConflict(disk.content, () => { version = disk.version })
        }
        throw e
      }
    },
  }
}

/** Version du disque, plus les lignes ajoutées ici (absentes de `base` et de `theirs`),
 *  placées en tête de « À traiter », ou à la fin sans cette section. */
export function mergeNotes(base: string, mine: string, theirs: string): string {
  const known = new Set([...base.split('\n'), ...theirs.split('\n')])
  const added: string[] = []
  let gap = false
  for (const line of mine.split('\n')) {
    if (line.trim() && !known.has(line)) {
      if (gap && added.length) added.push('')
      added.push(line)
      gap = false
    } else gap = true
  }
  if (!added.length) return theirs
  const block = added.join('\n')
  const heading = /^##[ \t]+À traiter[ \t]*$/m.exec(theirs)
  if (!heading) return `${theirs.replace(/\n*$/, '')}\n\n${block}\n`
  const at = heading.index + heading[0].length
  return `${theirs.slice(0, at)}\n\n${block}\n${theirs.slice(at).replace(/^\n(?!\n)/, '\n\n')}`
}
