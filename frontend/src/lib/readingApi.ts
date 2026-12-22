import axios from 'axios'
import { api } from './api'

export interface AIProfile {
  id: string
  label: string
  provider: 'anthropic' | 'openai' | 'ollama' | 'compatible'
  model: string
  base_url: string
  input_price: number | null
  output_price: number | null
  max_output_tokens: number
  context_tokens: number
  key_set?: boolean
}
export interface ReviewRequest { path: string; profile_id: string; context_paths: string[] }
export interface Estimate {
  input_tokens: number
  max_output_tokens: number
  estimated_usd: number
  local: boolean
  fingerprint: string
  files: string[]
  /** Consignes de la section « À traiter » de la note, numérotées à partir de 1. */
  items?: string[]
}
export interface AIReview {
  id: string
  path: string
  original: string
  content: string
  summary: string
  diff: string
  usage: Record<string, number>
  estimate: Estimate
  status: 'pending' | 'accepted' | 'rejected'
  /** Profil IA utilisé (copie au moment de la demande). */
  profile?: { id: string; label: string; model: string }
  /** Consignes envoyées et numéros de celles que l'IA dit avoir traitées. */
  items?: string[]
  handled?: number[]
  /** Dialogue affiché : demande, réponses de l'IA, relances de l'auteur. */
  turns?: { role: 'user' | 'assistant'; text: string }[]
}
export const aiError = (e: unknown) => {
  if (axios.isAxiosError(e)) {
    const detail: unknown = e.response?.data?.detail
    return typeof detail === 'string' ? detail : e.message
  }
  return e instanceof Error ? e.message : 'Une erreur est survenue'
}
export const fetchAISettings = async (): Promise<{ profiles: AIProfile[] }> => (await api.get('/settings/ai')).data
export const saveAISettings = async (profiles: AIProfile[]) => (await api.put('/settings/ai', { profiles })).data
export const saveAIKey = async (id: string, value: string) => api.put(`/settings/ai/${id}/key`, { value })
/** Modèle proposé par un fournisseur (limites et tarifs quand ils sont connus). */
export interface AIModelInfo {
  id: string
  label: string
  context_tokens: number | null
  max_output_tokens: number | null
  input_price: number | null
  output_price: number | null
  prices_date: string | null
}
/** Adresse de chaque fournisseur quand le profil n'en indique pas (même table que le serveur). */
export const DEFAULT_BASE_URLS: Partial<Record<AIProfile['provider'], string>> = {
  anthropic: 'https://api.anthropic.com',
  openai: 'https://api.openai.com/v1',
  ollama: 'http://127.0.0.1:11434',
}
export const listAIModels = async (body: { provider: AIProfile['provider']; base_url: string; profile_id: string; key?: string }): Promise<{ models: AIModelInfo[] }> =>
  (await api.post('/settings/ai/models', body, { timeout: 30000 })).data
const base = (slug: string) => `/projects/${slug}/reading`
export const fetchSourceNote = async (slug: string, path: string): Promise<{ path: string; content: string; version: string }> =>
  (await api.get(`${base(slug)}/note`, { params: { path } })).data
export const writeSourceNote = async (slug: string, path: string, content: string, baseVersion: string): Promise<{ version: string }> =>
  (await api.put(`${base(slug)}/note`, { path, content, base_version: baseVersion })).data
/** Source → PDF : page et boîte (points, depuis le haut gauche) d'une ligne. */
export const synctexView = async (slug: string, pdf: string, path: string, line: number): Promise<{ found: boolean; page: number; x: number; y: number; w: number; h: number }> =>
  (await api.get(`${base(slug)}/synctex/view`, { params: { pdf, path, line } })).data
/** PDF → source : fichier et ligne sous un point de la page (points, depuis le haut gauche). */
export const synctexEdit = async (slug: string, pdf: string, page: number, x: number, y: number): Promise<{ found: boolean; path: string; line: number }> =>
  (await api.get(`${base(slug)}/synctex/edit`, { params: { pdf, page, x, y } })).data
/** Sources de chaque page physique (SyncTeX), et première ligne de chacune sur la page. */
export const fetchPageSources = async (slug: string, pdf: string): Promise<{ pages: Record<number, string[]>; lines?: Record<number, Record<string, number>>; available: boolean }> =>
  (await api.get(`${base(slug)}/page-sources`, { params: { pdf } })).data
export const estimateReview = async (slug: string, body: ReviewRequest): Promise<Estimate> =>
  (await api.post(`${base(slug)}/estimate`, body)).data
export const proposeReview = async (slug: string, body: ReviewRequest, fingerprint: string): Promise<AIReview> =>
  (await api.post(`${base(slug)}/propose`, { ...body, fingerprint }, { timeout: 650000 })).data
export const fetchReviews = async (slug: string): Promise<AIReview[]> => (await api.get(`${base(slug)}/reviews`)).data
export const decideReview = async (slug: string, id: string, accept: boolean): Promise<{ status: string; path: string; moved: number }> =>
  (await api.post(`${base(slug)}/reviews/${id}`, { accept })).data
/** Relance : sans `fingerprint`, estimation seule ; avec, envoi au modèle (proposition mise à jour). */
export const estimateFollowUp = async (slug: string, id: string, message: string): Promise<Estimate> =>
  (await api.post(`${base(slug)}/reviews/${id}/followup`, { message })).data
export const sendFollowUp = async (slug: string, id: string, message: string, fingerprint: string): Promise<AIReview> =>
  (await api.post(`${base(slug)}/reviews/${id}/followup`, { message, fingerprint }, { timeout: 650000 })).data
