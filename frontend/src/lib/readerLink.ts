/** Liaison entre les fenêtres d'un même livre (volets détachés du lecteur).
 *
 *  Les fenêtres ont la même origine (le backend local) : les messages passent par
 *  BroadcastChannel et, en relais, par l'événement `storage` de localStorage (utile
 *  si deux vues web de l'application de bureau ne partagent pas le canal). Chaque
 *  message porte un identifiant : un message reçu deux fois n'est traité qu'une fois. */

export type ReaderPane = 'source' | 'pdf' | 'notes'

export interface LinkMessage {
  type: string
  [key: string]: unknown
}

interface Envelope { id: string; from: string; msg: LinkMessage }

/** Identifiant de cette fenêtre (les messages qu'elle émet ne lui reviennent pas). */
export const WINDOW_ID = Math.random().toString(36).slice(2)

export function openReaderLink(name: string, onMessage: (msg: LinkMessage) => void): { post: (msg: LinkMessage) => void; close: () => void } {
  const seen = new Set<string>()
  const key = `bookai.link.${name}`
  const receive = (env: Envelope | null) => {
    if (!env || env.from === WINDOW_ID || seen.has(env.id)) return
    seen.add(env.id)
    if (seen.size > 500) seen.delete(seen.values().next().value as string)
    onMessage(env.msg)
  }
  let channel: BroadcastChannel | null = null
  try {
    channel = new BroadcastChannel(key)
    channel.onmessage = e => receive(e.data as Envelope)
  } catch {
    channel = null
  }
  const onStorage = (e: StorageEvent) => {
    if (e.key !== key || !e.newValue) return
    try { receive(JSON.parse(e.newValue) as Envelope) } catch { /* message illisible */ }
  }
  window.addEventListener('storage', onStorage)
  return {
    post: (msg: LinkMessage) => {
      const env: Envelope = { id: `${WINDOW_ID}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, from: WINDOW_ID, msg }
      seen.add(env.id)
      try { channel?.postMessage(env) } catch { /* canal fermé */ }
      try { localStorage.setItem(key, JSON.stringify(env)) } catch { /* stockage indisponible */ }
    },
    close: () => {
      window.removeEventListener('storage', onStorage)
      channel?.close()
    },
  }
}

export const PANE_LABELS: Record<ReaderPane, string> = { source: 'Source LaTeX', pdf: 'PDF', notes: 'Notes' }

/** Ouvre un volet dans une fenêtre à part (fenêtre native dans l'application de bureau). */
export function detachPane(pane: ReaderPane, slug: string, params: Record<string, string | null | undefined>) {
  const q = new URLSearchParams()
  q.set('pane', pane)
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v)
  const url = `${window.location.origin}/library/${encodeURIComponent(slug)}/read?${q.toString()}`
  window.open(url, `bookai-${slug}-${pane}`, 'popup=yes,width=1000,height=900')
}
