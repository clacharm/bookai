import { api } from './api'
import type { AIModelInfo, AIProfile } from './readingApi'

/** Traduction d'un projet (routes /api/projects/:slug/translation…). */

export interface ProviderLinks {
  label: string
  keys?: string
  pricing?: string
  models?: string
  download?: string
}
export interface SuggestedClaude {
  model: string
  label: string
  note: string
  fallbacks: string[]
  input_price: number | null
  output_price: number | null
  prices_date: string
}
export interface TranslationModels {
  profiles: (AIProfile & { key_set: boolean })[]
  providers: Record<string, ProviderLinks>
  claude: SuggestedClaude[]
  local: { model: string; label: string; size_gb: number; link: string }[]
  sites: Record<string, { label: string; url: string }>
}
export interface FileProgress {
  file: string
  units: number
  words: number
  done: number
  ia: number
  relu: number
  a_revoir: number
}
export interface TranslationStatus {
  lang: string
  source_lang: string
  files: FileProgress[]
  glossary: string
  style: string
  spent_usd: number
  /** livre-fr.tex et livre-fr.pdf, à côté du document principal original. */
  main: string
  pdf: string
  pdf_exists: boolean
  original_pdf: string
  /** Marque des paragraphes pas encore traduits. */
  untranslated: Untranslated
  /** Ancienne copie séparée <slug>-<langue> (plus mise à jour), s'il en reste une. */
  old_copy: string | null
  running: boolean
  /** Tâche de fond de cette langue (en cours ou juste finie), sinon null. */
  job: Partial<RunResult> | null
  /** Dernière exécution enregistrée (derniere-execution.json), sinon null. */
  last_run: RunResult | null
}
export type Untranslated = 'couleur' | 'marge' | 'aucun'
export interface TranslationEstimate {
  units: number
  words: number
  batches: number
  input_tokens: number
  output_tokens: number
  usd: number
  local: boolean
  files: string[]
}
/** Estimation d'un modèle dans le comparatif (``error`` : modèle sans tarif connu, par exemple). */
export interface EstimateRow extends Partial<TranslationEstimate> {
  model: string
  label: string
  current: boolean
  chosen: boolean
  error?: string
}
/** Profil choisi et, au besoin, un autre modèle (même clé). */
export interface ModelChoice {
  profile_id: string
  model?: string | null
}
export interface RunEvent {
  lot: number
  model: string | null
  refused_by: string[]
  translated: number
  /** « lot 16 : refusé par Claude Fable 5.2 → traduit par Claude Sonnet 5.5 » */
  text: string
}
/** Avancement puis bilan d'une exécution (tâche en cours, ou dernière exécution enregistrée). */
export interface RunResult {
  translated: number
  invalid: number
  missing: number
  usd: number
  batches: number
  stopped: string
  refusals: string[]
  problems: string[]
  state: 'en cours' | 'terminé' | 'arrêté' | 'erreur'
  started: string
  ended: string
  model: string
  current_model: string
  batch: number
  total_batches: number
  events: RunEvent[]
  tally: Record<string, number>
  models: string[]
  error?: string
}
export interface UnitRow {
  key: string
  source: string
  masked: string
  translation: string | null
  status: string | null
  model: string | null
  /** Proposition écartée (le LaTeX ne compilerait pas) et sa raison : paragraphe « à revoir ». */
  reason?: string | null
  proposal?: string | null
}
export interface BuildResult {
  main: string
  pdf: string
  files: number
  translated: number
  missing: number
  kept: string[]
  warnings: string[]
  /** null : non compilé (compile: false). */
  compiled: boolean | null
  log_tail: string
  duration_seconds: number
}
export interface CompareSection {
  label: string
  number: string
  page: string
  title: string
  /** Destination nommée hyperref (chapter.1, section.1.2…). */
  anchor: string
}
export interface CompareSide {
  main: string
  pdf: string
  exists: boolean
  sections: CompareSection[]
}

const LONG = { timeout: 60 * 60 * 1000 }

/** Montant en dollars, plus précis sous 0,10 $. */
export const usd = (n: number) => `${n.toFixed(n < 0.1 ? 4 : 2)} $`

/** Plafond proposé : l'estimation + 20 %, arrondie au centime supérieur. */
export const ceilingFor = (estimate: number) => Math.ceil(estimate * 1.2 * 100) / 100

export const fetchTranslationModels = async (): Promise<TranslationModels> =>
  (await api.get('/translation/models')).data
export const fetchTranslationStatus = async (slug: string, lang: string): Promise<TranslationStatus> =>
  (await api.get(`/projects/${slug}/translation`, { params: { lang } })).data
export const saveGlossary = async (slug: string, lang: string, text: string) =>
  api.put(`/projects/${slug}/translation/glossary`, { text }, { params: { lang } })
export const saveStyle = async (slug: string, lang: string, text: string) =>
  api.put(`/projects/${slug}/translation/style`, { text }, { params: { lang } })
export const fetchLiveModels = async (profileId: string): Promise<{ models: AIModelInfo[] }> =>
  (await api.get(`/translation/profiles/${encodeURIComponent(profileId)}/models`)).data
export const estimateTranslation = async (
  slug: string,
  body: ModelChoice & { lang: string; files: string[] | null },
): Promise<TranslationEstimate & { model: string }> => (await api.post(`/projects/${slug}/translation/estimate`, body)).data
export const compareEstimates = async (
  slug: string,
  body: ModelChoice & { lang: string; files: string[] | null },
): Promise<{ estimates: EstimateRow[] }> =>
  (await api.post(`/projects/${slug}/translation/estimate/compare`, body, LONG)).data
export const startTranslation = async (
  slug: string,
  body: ModelChoice & { lang: string; files: string[] | null; max_usd: number; fallbacks: string[] },
): Promise<{ started: boolean }> =>
  (await api.post(`/projects/${slug}/translation/jobs`, { ...body, confirm: true })).data
export const stopTranslation = async (slug: string, lang: string) =>
  api.post(`/projects/${slug}/translation/job/stop`, null, { params: { lang } })
export const runTranslation = async (
  slug: string,
  body: ModelChoice & { lang: string; files: string[] | null; max_usd: number; fallbacks: string[] },
): Promise<RunResult> => (await api.post(`/projects/${slug}/translation/run`, { ...body, confirm: true }, LONG)).data
/** Ligne de la lecture côte à côte : un paragraphe (original | traduction) ou un passage commun (code, image). */
export type DocumentRow =
  | (UnitRow & { kind: 'unit'; source_html: string; translation_html: string | null })
  | { kind: 'static'; html: string }
export interface TranslationDocument {
  file: string
  title: string
  rows: DocumentRow[]
  previous: string | null
  next: string | null
}
export const fetchDocument = async (slug: string, lang: string, file: string): Promise<TranslationDocument> =>
  (await api.get(`/projects/${slug}/translation/document`, { params: { lang, file } })).data
export const fetchUnits = async (slug: string, lang: string, file: string): Promise<{ units: UnitRow[] }> =>
  (await api.get(`/projects/${slug}/translation/units`, { params: { lang, file } })).data
export const saveUnit = async (
  slug: string,
  lang: string,
  file: string,
  body: { key: string; translation: string | null; status: string },
): Promise<{ ok: boolean; warning: string }> =>
  (await api.put(`/projects/${slug}/translation/units`, body, { params: { lang, file } })).data
export const estimateOne = async (
  slug: string,
  body: ModelChoice & { lang: string; file: string; key: string; instruction: string },
): Promise<{ usd: number; local: boolean; input_tokens: number; output_tokens: number; model: string }> =>
  (await api.post(`/projects/${slug}/translation/unit/estimate`, body)).data
export const retranslateOne = async (
  slug: string,
  body: ModelChoice & { lang: string; file: string; key: string; instruction: string },
): Promise<{ latex: string; model: string }> =>
  (await api.post(`/projects/${slug}/translation/unit/retranslate`, { ...body, confirm: true }, LONG)).data
export const buildTranslation = async (
  slug: string,
  lang: string,
  options: { compile?: boolean; untranslated?: Untranslated } = {},
): Promise<BuildResult> => (await api.post(`/projects/${slug}/translation/build`, { lang, ...options }, LONG)).data
export const fetchCompare = async (
  slug: string,
  lang: string,
): Promise<{ lang: string; original: CompareSide; translated: CompareSide }> =>
  (await api.get(`/projects/${slug}/translation/compare`, { params: { lang } })).data

/** Texte lisible d'un paragraphe pour un site de traduction (codes retirés). */
export const plainText = (masked: string) => masked.replace(/<\/?[gx]\d+\/?>/g, ' ').replace(/\s+/g, ' ').trim()

/** Côté de la comparaison. */
export type Side = 'original' | 'translated'

/** Section présente dans les deux PDF (même \label), avec sa page physique (1 = première page) de chaque côté. */
export interface Anchor {
  label: string
  title: string
  original: number
  translated: number
}

/** Page de l'autre PDF qui correspond à `page` : même section, même avancée dans la section. */
export function matchPage(anchors: Anchor[], from: Side, page: number, otherTotal: number): number {
  const to: Side = from === 'original' ? 'translated' : 'original'
  let i = -1
  for (let k = 0; k < anchors.length; k++) if (anchors[k]![from] <= page) i = k
  if (i < 0) return Math.max(1, Math.min(page, otherTotal || page))
  const a = anchors[i]!
  const next = anchors[i + 1]
  let target = a[to] + (page - a[from])
  if (next && next[from] > a[from]) {
    const frac = (page - a[from]) / (next[from] - a[from])
    target = Math.round(a[to] + frac * (next[to] - a[to]))
  }
  return Math.max(1, otherTotal ? Math.min(target, otherTotal) : target)
}

