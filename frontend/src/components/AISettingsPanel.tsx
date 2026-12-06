import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { aiError, DEFAULT_BASE_URLS, fetchAISettings, listAIModels, saveAIKey, saveAISettings, type AIModelInfo, type AIProfile } from '../lib/readingApi'

const field = 'mt-1 w-full rounded border border-slate-300 px-2 py-1 text-sm'
// Bornes des champs (et du serveur) : une limite plus large annoncée par l'API est ramenée dedans.
const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v))
const GENERIC_LABELS = new Set(['', 'Claude', 'OpenAI / Codex', 'Ollama local', 'Nouveau modèle'])
const fmtTokens = (n: number | null) => n == null ? '' : n >= 1000000 ? `${n / 1000000} M` : `${Math.round(n / 1000)} K`

export function AISettingsPanel() {
  const query = useQuery({ queryKey: ['ai-settings'], queryFn: fetchAISettings })
  if (query.isPending) return <p className="p-5">Chargement des profils IA…</p>
  if (query.isError) return <p role="alert">{aiError(query.error)}</p>
  return <AISettingsForm initial={query.data.profiles} />
}

function AISettingsForm({ initial }: { initial: AIProfile[] }) {
  const qc = useQueryClient()
  const [profiles, setProfiles] = useState(initial)
  const [keys, setKeys] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  // Modèles chargés depuis l'API du fournisseur, par profil.
  const [models, setModels] = useState<Record<string, { list?: AIModelInfo[]; loading?: boolean; error?: string; note?: string }>>({})
  const loadModels = async (p: AIProfile) => {
    setModels(m => ({ ...m, [p.id]: { loading: true } }))
    try {
      const { models: list } = await listAIModels({ provider: p.provider, base_url: p.base_url, profile_id: p.id, key: keys[p.id] || undefined })
      setModels(m => ({ ...m, [p.id]: { list, note: list.length ? undefined : 'Aucun modèle renvoyé par le fournisseur.' } }))
    } catch (e) {
      setModels(m => ({ ...m, [p.id]: { error: aiError(e) } }))
    }
  }
  const chooseModel = (p: AIProfile, id: string) => {
    const info = models[p.id]?.list?.find(m => m.id === id)
    if (!info) { update(p.id, { model: id }); return }
    const changes: Partial<AIProfile> = { model: info.id }
    if (GENERIC_LABELS.has(p.label) || models[p.id]?.list?.some(m => m.label === p.label)) changes.label = info.label || info.id
    if (info.context_tokens) changes.context_tokens = clamp(info.context_tokens, 4096, 2000000)
    if (info.max_output_tokens) changes.max_output_tokens = clamp(info.max_output_tokens, 1024, 65536)
    if (info.input_price != null) changes.input_price = info.input_price
    if (info.output_price != null) changes.output_price = info.output_price
    update(p.id, changes)
    const notes = [
      info.context_tokens ? `contexte ${fmtTokens(info.context_tokens)}` : null,
      info.max_output_tokens ? `sortie ${fmtTokens(info.max_output_tokens)}${info.max_output_tokens > 65536 ? ' (ramenée à 64 K, maximum de bookai)' : ''}` : null,
      info.prices_date ? `tarifs publics au ${info.prices_date.split('-').reverse().join('/')}, à vérifier` : (p.provider !== 'ollama' ? 'tarifs à saisir (non publiés par l’API)' : null),
    ].filter(Boolean)
    setModels(m => ({ ...m, [p.id]: { ...m[p.id], note: notes.length ? `Pré-rempli : ${notes.join(' ; ')}.` : undefined } }))
  }
  const update = (id: string, changes: Partial<AIProfile>) => {
    setProfiles(prev => prev.map(p => p.id === id ? { ...p, ...changes } : p))
    setMessage('')
  }
  const save = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      await saveAISettings(profiles)
      for (const [id, key] of Object.entries(keys)) {
        if (profiles.some(p => p.id === id)) await saveAIKey(id, key)
      }
      setKeys({})
      const saved = await fetchAISettings()
      setProfiles(saved.profiles)
      qc.setQueryData(['ai-settings'], saved)
      setMessage('Profils et clés enregistrés')
    } catch (e) { setError(aiError(e)) } finally { setBusy(false) }
  }
  return <section className="mt-6 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
    <h2 className="font-semibold">IA — révision des notes de lecture</h2>
    <p className="text-sm text-slate-600">Un profil par modèle. Saisissez son identifiant API exact et ses tarifs en dollars par million de tokens.
      « Charger les modèles » interroge le fournisseur et pré-remplit l’identifiant, le contexte et la sortie (Claude), et les tarifs publics connus de Claude.
      L’estimation utilise vos tarifs, sans actualisation automatique. Ollama utilise un serveur local et ne facture pas d’API.</p>
    <p className="text-xs text-slate-500">Les clés sont conservées dans ~/.config/bookai/ai-secrets.toml, accessible à votre compte uniquement.
      Les variables ANTHROPIC_API_KEY et OPENAI_API_KEY sont aussi reconnues. Une clé vide efface la clé enregistrée du profil.</p>
    {profiles.map(p => <fieldset key={p.id} disabled={busy} className="rounded border border-slate-200 p-3 grid grid-cols-2 gap-3">
      <legend className="px-2 font-medium">{p.label}</legend>
      <label>Nom<input className={field} value={p.label} onChange={e => update(p.id, { label: e.target.value })} /></label>
      <label>Fournisseur<select className={field} value={p.provider} onChange={e => { const provider = e.target.value as AIProfile['provider']; update(p.id, { provider, base_url: DEFAULT_BASE_URLS[provider] ?? '' }); setModels(m => ({ ...m, [p.id]: {} })) }}>
        <option value="anthropic">Claude / Anthropic</option><option value="openai">OpenAI / Codex (Responses)</option>
        <option value="ollama">Ollama local</option><option value="compatible">Compatible OpenAI (Chat Completions)</option>
      </select></label>
      <div>
        <label>Identifiant du modèle<input className={field} list={`modeles-${p.id}`} value={p.model} placeholder="Identifiant fourni par votre API" onChange={e => chooseModel(p, e.target.value)} /></label>
        <datalist id={`modeles-${p.id}`}>{models[p.id]?.list?.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}</datalist>
        <div className="mt-1 flex items-center gap-2 text-xs">
          <button type="button" className="rounded bg-slate-100 px-2 py-1 hover:bg-slate-200" disabled={models[p.id]?.loading}
            title="Interroge l'API du fournisseur avec la clé du profil (ou celle saisie ci-dessous)" onClick={() => void loadModels(p)}>
            {models[p.id]?.loading ? 'Chargement…' : '↻ Charger les modèles'}
          </button>
          {!!models[p.id]?.list?.length && <select aria-label="Modèles disponibles" className="min-w-0 flex-1 rounded border border-slate-300 px-1 py-0.5" value=""
            onChange={e => chooseModel(p, e.target.value)}>
            <option value="">Choisir parmi {models[p.id]!.list!.length} modèles…</option>
            {models[p.id]!.list!.map(m => <option key={m.id} value={m.id}>{m.label !== m.id ? `${m.label} — ${m.id}` : m.id}{m.context_tokens ? ` (${fmtTokens(m.context_tokens)})` : ''}</option>)}
          </select>}
        </div>
        {models[p.id]?.error && <p role="alert" className="mt-1 text-xs text-red-700">{models[p.id]!.error}</p>}
        {models[p.id]?.note && <p role="status" className="mt-1 text-xs text-slate-600">{models[p.id]!.note}</p>}
      </div>
      <label>Adresse API<input className={field} value={p.base_url} placeholder={p.provider === 'ollama' ? 'http://127.0.0.1:11434' : p.provider === 'anthropic' ? 'https://api.anthropic.com' : 'https://api.openai.com/v1'} onChange={e => update(p.id, { base_url: e.target.value })} /></label>
      {p.provider !== 'ollama' && <>
        <label>Entrée ($ / million)<input type="number" min="0" step="any" className={field} value={p.input_price ?? ''} onChange={e => update(p.id, { input_price: e.target.value === '' ? null : Number(e.target.value) })} /></label>
        <label>Sortie ($ / million)<input type="number" min="0" step="any" className={field} value={p.output_price ?? ''} onChange={e => update(p.id, { output_price: e.target.value === '' ? null : Number(e.target.value) })} /></label>
        <label className="col-span-2">Clé API {p.key_set ? '(déjà configurée)' : '(manquante)'}<input type="password" autoComplete="new-password" className={field} value={keys[p.id] ?? ''} placeholder="Laisser intact pour conserver la clé" onChange={e => setKeys({ ...keys, [p.id]: e.target.value })} /></label>
      </>}
      <label>Tokens de sortie maximum<input type="number" min="1024" max="65536" className={field} value={p.max_output_tokens} onChange={e => update(p.id, { max_output_tokens: Number(e.target.value) })} /></label>
      <label>Fenêtre de contexte (tokens)<input type="number" min="4096" max="2000000" className={field} value={p.context_tokens} onChange={e => update(p.id, { context_tokens: Number(e.target.value) })} /></label>
      <button type="button" className="text-sm text-red-700 justify-self-start" onClick={() => setProfiles(profiles.filter(other => other.id !== p.id))}>Supprimer ce profil</button>
    </fieldset>)}
    <div className="flex items-center gap-3">
      <button type="button" disabled={busy} className="rounded bg-slate-100 px-3 py-2 text-sm" onClick={() => setProfiles([...profiles, { id: crypto.randomUUID(), label: 'Nouveau modèle', provider: 'anthropic', model: '', base_url: DEFAULT_BASE_URLS.anthropic ?? '', input_price: null, output_price: null, max_output_tokens: 16384, context_tokens: 131072 }])}>＋ Modèle</button>
      <button type="button" disabled={busy} className="rounded bg-slate-900 text-white px-3 py-2 text-sm disabled:opacity-50" onClick={() => void save()}>{busy ? 'Enregistrement…' : 'Enregistrer les réglages IA'}</button>
    </div>
    {message && <p role="status" className="text-sm text-green-700">{message}</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </section>
}
