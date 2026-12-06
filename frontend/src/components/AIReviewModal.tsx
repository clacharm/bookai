import { useState } from 'react'
import { Link } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Modal } from './ui/Modal'
import { aiError, decideReview, estimateFollowUp, estimateReview, fetchAISettings, fetchReviews, proposeReview, sendFollowUp, type AIReview, type Estimate } from '../lib/readingApi'

export function AIReviewModal({ slug, source, files, onClose, onApplied }: {
  slug: string; source: string; files: string[]; onClose: () => void
  /** Proposition acceptée : la source a changé (recompiler) et `moved` consignes sont passées en « Traité ». */
  onApplied: (moved: number) => void
}) {
  const qc = useQueryClient()
  const profiles = useQuery({ queryKey: ['ai-settings'], queryFn: fetchAISettings })
  const history = useQuery({ queryKey: ['ai-reviews', slug], queryFn: () => fetchReviews(slug) })
  const [profileId, setProfileId] = useState('')
  const [context, setContext] = useState<string[]>([])
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  const [review, setReview] = useState<AIReview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [comparison, setComparison] = useState<'diff' | 'sources'>('diff')
  // Relance : message de l'auteur, puis estimation du coût avant l'envoi.
  const [message, setMessage] = useState('')
  const [followEstimate, setFollowEstimate] = useState<Estimate | null>(null)
  const selected = profileId || profiles.data?.profiles[0]?.id || ''
  // Même chemin que reading.note_path côté serveur.
  const notePath = `specs/notes-sources/${source}.md`
  const body = { path: source, profile_id: selected, context_paths: context }
  const run = async (task: () => Promise<void>) => {
    setBusy(true); setError('')
    try { await task() } catch (e) { setError(aiError(e)); setEstimate(null) } finally { setBusy(false) }
  }
  const close = () => { if (!busy) onClose() }
  const decide = (accept: boolean) => void run(async () => {
    if (!review) return
    const result = await decideReview(slug, review.id, accept)
    await qc.invalidateQueries({ queryKey: ['ai-reviews', slug] })
    if (accept) { onApplied(result.moved); onClose() } else { setReview(null); setEstimate(null) }
  })

  return <Modal open onClose={close} title="Demander une révision à l’IA" size="full" dismissOnBackdrop={!busy}
    description={source} footer={<>
      <button type="button" disabled={busy} onClick={close} className="rounded bg-slate-100 px-3 py-2">{review ? 'Conserver pour plus tard' : 'Fermer'}</button>
      {review?.status === 'pending' && <><button type="button" disabled={busy} onClick={() => decide(false)} className="rounded bg-red-100 px-3 py-2 text-red-800">Refuser</button>
        <button type="button" disabled={busy || review.original === review.content} onClick={() => decide(true)} className="rounded bg-green-700 text-white px-3 py-2 disabled:opacity-50">Accepter et modifier la source</button></>}
    </>}>
    <div className="space-y-4 text-sm">
      {error && <p role="alert" className="rounded bg-red-50 p-3 text-red-700">{error}</p>}
      {profiles.isError && <p role="alert">{aiError(profiles.error)}</p>}
      {busy && <p role="status">Traitement en cours… La génération peut prendre plusieurs minutes. La source reste inchangée.</p>}
      {!review ? <>
        <div className="flex items-center gap-3">
          <label>Modèle <select disabled={busy} value={selected} onChange={e => { setProfileId(e.target.value); setEstimate(null) }} className="rounded border border-slate-300 px-2 py-1">
            {profiles.data?.profiles.map(p => <option key={p.id} value={p.id}>{p.label} — {p.model || 'à configurer'}</option>)}
          </select></label>
          <Link to="/settings" className="text-blue-600 underline">Réglages des API et tarifs</Link>
        </div>
        <fieldset className="rounded border border-slate-200 p-2">
          <legend className="px-1">Fichiers envoyés ({2 + context.length})</legend>
          {/* Toujours transmis : la source à réviser et sa note (les consignes). */}
          {[[source, 'source à réviser'], [notePath, 'note de lecture : vos consignes']].map(([f, role]) => <label key={f} className="block font-mono text-xs" title="Toujours envoyé avec la demande">
            <input type="checkbox" checked disabled /> {f} <span className="font-sans text-slate-500">— {role}</span>
          </label>)}
          {context.map(f => <label key={f} className="block font-mono text-xs">
            <input type="checkbox" disabled={busy} checked onChange={() => { setContext(context.filter(p => p !== f)); setEstimate(null) }} /> {f} <span className="font-sans text-slate-500">— contexte en lecture seule</span>
          </label>)}
        </fieldset>
        <details><summary className="cursor-pointer">Ajouter d’autres sources du projet comme contexte en lecture seule ({context.length}/12)</summary>
          <div className="max-h-40 overflow-auto border p-2">{files.filter(f => f !== source).map(f => <label key={f} className="block font-mono text-xs">
            <input type="checkbox" disabled={busy || (!context.includes(f) && context.length >= 12)} checked={context.includes(f)} onChange={e => { setContext(e.target.checked ? [...context, f] : context.filter(p => p !== f)); setEstimate(null) }} /> {f}
          </label>)}</div>
        </details>
        <button type="button" disabled={busy || !selected} onClick={() => void run(async () => setEstimate(await estimateReview(slug, body)))} className="rounded bg-slate-900 text-white px-3 py-2 disabled:opacity-50">Estimer avant l’envoi</button>
        {estimate && <div className="rounded border border-amber-200 bg-amber-50 p-3 space-y-2">
          <p>{estimate.local ? 'Ollama local : 0 $ de frais API.' : `Budget indicatif : ${estimate.estimated_usd.toFixed(4)} $ (USD), selon vos tarifs.`}</p>
          <p>Environ {estimate.input_tokens.toLocaleString('fr')} tokens d’entrée ; sortie limitée à {estimate.max_output_tokens.toLocaleString('fr')} tokens.
            Le décompte est approximatif ; la facturation du fournisseur fait foi.</p>
          <p>Fichiers transmis :</p><ul className="list-disc pl-5 font-mono text-xs">{estimate.files.map(f => <li key={f}>{f}</li>)}</ul>
          <button type="button" disabled={busy} className="rounded bg-blue-700 text-white px-3 py-2 disabled:opacity-50" onClick={() => void run(async () => {
            setReview(await proposeReview(slug, body, estimate.fingerprint))
            void qc.invalidateQueries({ queryKey: ['ai-reviews', slug] })
          })}>Envoyer à l’IA et préparer la comparaison</button>
        </div>}
        {history.data?.filter(r => r.path === source).map(r => <button key={r.id} disabled={busy} type="button" onClick={() => setReview(r)} className="block text-blue-600 underline">
          {r.status === 'pending' ? 'Reprendre une proposition en attente' : `Consulter une proposition ${r.status === 'accepted' ? 'acceptée' : 'refusée'}`} — {r.summary.slice(0, 100)}
        </button>)}
      </> : <div className="grid min-h-0 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section aria-label="Dialogue avec l’IA" className="flex min-h-0 flex-col gap-3">
          <ol className="max-h-[55vh] space-y-2 overflow-auto pr-1">
            {(review.turns ?? [{ role: 'assistant' as const, text: review.summary }]).map((t, i) => <li key={i}
              className={`whitespace-pre-wrap rounded-lg p-3 ${t.role === 'assistant' ? 'mr-6 border border-blue-200 bg-blue-50' : 'ml-6 bg-slate-100'}`}>
              <div className="mb-1 text-xs font-semibold text-slate-500">{t.role === 'assistant' ? `IA — ${review.profile?.label ?? ''}` : 'Vous'}</div>{t.text}
            </li>)}
          </ol>
          {!!review.items?.length && <div className="rounded border border-slate-200 p-2 text-xs">
            <div className="mb-1 font-semibold">Consignes (passeront en « Traité » si vous acceptez)</div>
            <ul className="space-y-1">{review.items.map((item, i) => {
              const done = review.handled?.includes(i + 1)
              return <li key={i} className={done ? 'text-green-800' : 'text-slate-500'}>{done ? '✓' : '○'} {i + 1}. {item.split('\n')[0]}</li>
            })}</ul>
          </div>}
          {review.status === 'pending' && 'turns' in review && <div className="space-y-2">
            <textarea value={message} disabled={busy} rows={3} placeholder="Répondre à l’IA : précisez, demandez autre chose… (le fichier entier sera reproposé)"
              onChange={e => { setMessage(e.target.value); setFollowEstimate(null) }} className="w-full rounded border border-slate-300 p-2" />
            {!followEstimate
              ? <button type="button" disabled={busy || !message.trim()} className="rounded bg-slate-900 px-3 py-2 text-white disabled:opacity-50"
                  onClick={() => void run(async () => setFollowEstimate(await estimateFollowUp(slug, review.id, message)))}>Estimer la relance</button>
              : <div className="flex flex-wrap items-center gap-3 rounded border border-amber-200 bg-amber-50 p-2">
                  <span>{followEstimate.local ? 'Ollama local : 0 $.' : `Environ ${followEstimate.estimated_usd.toFixed(4)} $`} — {followEstimate.input_tokens.toLocaleString('fr')} tokens d’entrée.</span>
                  <button type="button" disabled={busy} className="rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-50" onClick={() => void run(async () => {
                    setReview(await sendFollowUp(slug, review.id, message, followEstimate.fingerprint))
                    setMessage(''); setFollowEstimate(null)
                    void qc.invalidateQueries({ queryKey: ['ai-reviews', slug] })
                  })}>Envoyer</button>
                </div>}
          </div>}
        </section>
        <section aria-label="Proposition" className="min-h-0 space-y-2">
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => setComparison('diff')} className={comparison === 'diff' ? 'font-semibold' : 'text-blue-600 underline'}>Différences</button>
            <button type="button" onClick={() => setComparison('sources')} className={comparison === 'sources' ? 'font-semibold' : 'text-blue-600 underline'}>Sources côte à côte</button>
            <span className="ml-auto text-xs text-slate-500">Non compilée : la source sera recompilée après acceptation.</span>
          </div>
          {review.original === review.content && <p>Aucun changement proposé.</p>}
          {comparison === 'diff' ? <pre className="max-h-[60vh] overflow-auto border p-3 text-xs font-mono">{review.diff.split('\n').map((line, i) => <div key={i} className={line.startsWith('+') ? 'bg-green-100 text-green-900' : line.startsWith('-') ? 'bg-red-100 text-red-900' : ''}>{line || ' '}</div>)}</pre> :
            <div className="grid grid-cols-2 gap-3"><div><h3>Original</h3><pre className="max-h-[60vh] overflow-auto border p-3 text-xs">{review.original}</pre></div><div><h3>Proposition</h3><pre className="max-h-[60vh] overflow-auto border p-3 text-xs">{review.content}</pre></div></div>}
        </section>
      </div>}
    </div>
  </Modal>
}
