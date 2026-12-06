export type ServerMsg =
  | {
      type: 'ready'
      n_paragraphs: number
      total_paragraphs?: number
      scope?: { start: number; end: number }
      prescan?: boolean
    }
  | {
      type: 'suggestion'
      session_id: string
      paragraph_start: number
      paragraph_end: number
      paragraph_text: string
      original: string
      replacements: string[]
      message: string
      provider: string
    }
  | {
      type: 'done'
      stats: {
        accepted: number
        rejected: number
        ignored: number
        applied: number
      }
    }
  | { type: 'saved'; applied: number; accepted_so_far: number }
  | {
      type: 'await_batch'
      counts: { accepted: number; rejected: number; ignored: number }
    }
  | {
      /** v0.9 (F1) : la session a ete reconstruite sur le fichier disque
       *  apres une edition manuelle ; le client recommence a recevoir des
       *  ``suggestion``. ``flushed`` = nb de corrections deja ecrites avant
       *  reload (mode legacy uniquement). */
      type: 'reloaded'
      n_paragraphs: number
      total_paragraphs?: number
      flushed: number
    }
  | {
      /** v0.9.1 : event de progression emis par le serveur a chaque
       *  paragraphe analyse (meme silencieux). Permet d'animer un compteur
       *  cote client sans attendre une suggestion. */
      type: 'progress'
      current: number
      total: number
    }
  | {
      /** C3 (v0.10) : un ou plusieurs providers ont ete desactives en cours
       *  de session apres un echec (ex. Ollama injoignable). Le client
       *  affiche un indicateur. La liste est cumulative cote serveur. */
      type: 'provider_status'
      dead: string[]
    }
  | {
      /** M7 (v0.12) : fragment de texte genere par le LLM au fil de l'eau.
       *  Rend l'attente visible pendant la generation d'un paragraphe. */
      type: 'llm_chunk'
      text: string
    }
  | { type: 'error'; message: string }

/** v0.5.4 : decision provisoire envoyee au fil de la session. Le serveur
 *  memorise mais n'applique pas. L'application se fait via apply_batch. */
export interface DecisionMsg {
  type: 'decision'
  session_id: string
  decision: 'accept' | 'reject' | 'ignore'
  index?: number
  /** texte custom si l'utilisateur a edite la suggestion */
  text?: string
}

/** v0.5.4 : batch final envoye a la fin (ou via "Reviser et appliquer"). */
export interface ApplyBatchMsg {
  type: 'apply_batch'
  decisions: {
    session_id: string
    action: 'accept' | 'reject' | 'skip'
    index?: number
    custom_text?: string
  }[]
}

export type ClientMsg =
  | { type: 'accept'; index?: number }
  | { type: 'reject' }
  | { type: 'ignore' }
  | { type: 'edit'; text: string }
  | { type: 'quit' }
  | { type: 'save_now' }
  /** v0.9 (F1) : l'utilisateur a sauvegarde le source pendant la
   *  correction. Le serveur flush ce qui a ete accepte (mode legacy),
   *  reconstruit la session sur le contenu disque, et reprend
   *  ``iter_suggestions``. */
  | { type: 'reload_source' }
  | DecisionMsg
  | ApplyBatchMsg

/** C1/C2 (v0.10) : mode de correction piloté depuis la GUI. */
export type CorrectionModeId = 'orthographe' | 'style-leger' | 'reformulation'

export function buildCorrectWsUrl(opts: {
  slug: string
  file: string
  providers?: string
  mode?: CorrectionModeId
  picky?: boolean
  /** C3 : modèle Ollama (vide = défaut moteur). */
  llmModel?: string
  /** C3 : URL serveur Ollama (vide = défaut moteur). */
  llmBaseUrl?: string
  startParagraph?: number
  endParagraph?: number
  /** Mode pre-scan : le serveur envoie toutes les suggestions sans attendre de decision. */
  prescan?: boolean
}): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const params = new URLSearchParams()
  params.set('file', opts.file)
  if (opts.providers) params.set('providers', opts.providers)
  if (opts.mode && opts.mode !== 'orthographe') params.set('mode', opts.mode)
  if (opts.picky) params.set('picky', 'true')
  if (opts.llmModel) params.set('llm_model', opts.llmModel)
  if (opts.llmBaseUrl) params.set('llm_base_url', opts.llmBaseUrl)
  if (opts.startParagraph !== undefined && opts.startParagraph >= 0) {
    params.set('start_paragraph', String(opts.startParagraph))
  }
  if (opts.endParagraph !== undefined && opts.endParagraph >= 0) {
    params.set('end_paragraph', String(opts.endParagraph))
  }
  if (opts.prescan) params.set('prescan', 'true')
  return `${proto}://${window.location.host}/api/projects/${opts.slug}/correct?${params.toString()}`
}

// ---------------------------------------------------------------------------
// v0.9 (F3) : streaming compile latexmk
// ---------------------------------------------------------------------------

export type CompileStreamMsg =
  | { type: 'started'; command: string; workdir: string }
  | { type: 'line'; text: string }
  | { type: 'done'; return_code: number; success: boolean }
  | { type: 'error'; message: string }

export function buildCompileStreamWsUrl(opts: { slug: string; tome?: string }): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const params = new URLSearchParams()
  if (opts.tome) params.set('tome', opts.tome)
  const qs = params.toString()
  const suffix = qs ? `?${qs}` : ''
  return `${proto}://${window.location.host}/api/projects/${opts.slug}/compile/stream${suffix}`
}
