import { useEffect, useState } from 'react'
import { Button } from './ui'
import { aiError } from '../lib/readingApi'
import { estimateOne, plainText, retranslateOne, saveUnit, usd, type UnitRow } from '../lib/translationApi'

/** Modèle proposé dans les listes : conseillés (Claude), ceux que la clé donne, celui du profil. */
export interface ModelOption {
  id: string
  label: string
  price: string
}

export interface ReviewProps {
  slug: string
  lang: string
  file: string
  profileId: string
  model: string
  /** Tarifs saisis pour le modèle de la page (modèle hors barème). */
  prices: { input_price?: number; output_price?: number }
  options: ModelOption[]
  sourceLang: string
  sites: Record<string, { label: string; url: string }>
  onChanged: () => void
}

/** Actions sur un paragraphe : corriger, relu / à revoir, nouvelle proposition de l'IA (modèle au choix,
 *  coût estimé avant l'envoi), sites de traduction. Partagé par la liste et la lecture côte à côte. */
export function UnitRowView(props: ReviewProps & { row: UnitRow; onSaved: () => void }) {
  const { row, slug, lang, file } = props
  const [text, setText] = useState(row.translation ?? row.proposal ?? '')
  const [instruction, setInstruction] = useState('')
  const [model, setModel] = useState(props.model)
  const [cost, setCost] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => setText(row.translation ?? row.proposal ?? ''), [row.translation, row.proposal])
  useEffect(() => setModel(props.model), [props.model])
  useEffect(() => setCost(null), [model, instruction])

  const save = async (status: string, translation: string | null) => {
    setBusy(true)
    try {
      const r = await saveUnit(slug, lang, file, { key: row.key, translation, status })
      setNote(r.warning || 'Enregistré')
      props.onSaved()
    } catch (e) {
      setNote(aiError(e))
    } finally {
      setBusy(false)
    }
  }
  const ask = async () => {
    setBusy(true)
    try {
      const body = {
        lang,
        profile_id: props.profileId,
        model,
        ...(model === props.model ? props.prices : {}),
        file,
        key: row.key,
        instruction,
      }
      if (cost === null) {
        const e = await estimateOne(slug, body)
        setCost(e.local ? 'gratuit (local)' : `environ ${usd(e.usd)}`)
        return
      }
      const r = await retranslateOne(slug, body)
      setText(r.latex)
      setCost(null)
      setNote(`Proposition de ${r.model} : relisez puis enregistrez`)
    } catch (e) {
      setNote(aiError(e))
    } finally {
      setBusy(false)
    }
  }
  const tone =
    row.status === 'relu' ? 'border-green-300' : row.status === 'a-revoir' ? 'border-amber-300' : 'border-slate-200'
  return (
    <div className={`grid grid-cols-1 md:grid-cols-2 gap-2 p-2 rounded border ${tone}`}>
      <pre className="text-xs whitespace-pre-wrap font-mono text-slate-700">{row.source}</pre>
      <div>
        {row.reason && !row.translation && (
          <p className="text-xs text-amber-800 bg-amber-50 rounded px-1 mb-1">
            Proposition de l'IA écartée : {row.reason}. Corrigez-la ci-dessous puis « Relu ✓ ».
          </p>
        )}
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={Math.min(14, Math.max(3, Math.ceil(row.source.length / 90)))}
          className="w-full text-xs font-mono border rounded p-1"
          placeholder="Pas encore traduit"
        />
        <div className="flex flex-wrap items-center gap-1 mt-1">
          <Button size="xs" variant="success" disabled={busy || !text} onClick={() => save('relu', text)}>
            Relu ✓
          </Button>
          <Button size="xs" disabled={busy || !row.translation} onClick={() => save('a-revoir', null)}>
            À revoir
          </Button>
          <input
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Consigne pour l'IA (ex. plus concis)"
            className="text-xs border rounded px-1 py-0.5 flex-1 min-w-40"
          />
          <select
            value={model}
            onChange={(e) => setModel(e.target.value)}
            aria-label="Modèle pour ce paragraphe"
            className="text-xs border rounded px-1 py-0.5 max-w-40"
          >
            {props.options.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
          <Button size="xs" disabled={busy || !props.profileId || !model} onClick={ask}>
            {cost === null ? '↻ IA : estimer' : `Envoyer (${cost})`}
          </Button>
          {Object.entries(props.sites).map(([id, s]) => (
            <a
              key={id}
              className="text-xs underline text-slate-500"
              target="_blank"
              rel="noreferrer"
              title={`Ouvrir ce paragraphe dans ${s.label}, puis coller la traduction ici`}
              href={
                s.url.replace('{src}', props.sourceLang).replace('{dst}', lang) +
                encodeURIComponent(plainText(row.masked))
              }
            >
              {s.label}
            </a>
          ))}
          {row.model && <span className="text-[10px] text-slate-400 ml-auto">traduit par {row.model}</span>}
        </div>
        {cost !== null && (
          <p className="text-xs text-amber-700 mt-1">
            Estimation avec {props.options.find((o) => o.id === model)?.label ?? model} : {cost}. « Envoyer » confirme.
          </p>
        )}
        {note && <p className="text-xs text-slate-600 mt-1">{note}</p>}
      </div>
    </div>
  )
}
