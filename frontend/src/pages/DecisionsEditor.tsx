import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import {
  fetchDecisions,
  putDecisions,
  type DecisionEntry,
} from '../lib/api'
import { LoadingBlock } from '../components/ui'

/**
 * Editeur du fichier `.latex-correct/decisions.json` :
 * affiche les suggestions rejetees memorisees et les termes acceptes,
 * permet d'en supprimer/ajouter puis sauvegarde sur disque.
 */
export default function DecisionsEditor() {
  const { slug } = useParams<{ slug: string }>()
  const [ignored, setIgnored] = useState<DecisionEntry[]>([])
  const [acceptedTerms, setAcceptedTerms] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [statusMsg, setStatusMsg] = useState<string | null>(null)
  const [newTerm, setNewTerm] = useState('')

  useEffect(() => {
    if (!slug) return
    fetchDecisions(slug)
      .then((d) => {
        setIgnored(d.ignored)
        setAcceptedTerms(d.accepted_terms)
      })
      .catch((e: Error) => setErrorMsg(e.message))
      .finally(() => setLoading(false))
  }, [slug])

  const removeIgnored = (i: number) => {
    setIgnored((arr) => arr.filter((_, idx) => idx !== i))
  }
  const removeAcceptedTerm = (term: string) => {
    setAcceptedTerms((arr) => arr.filter((t) => t !== term))
  }
  const addAcceptedTerm = (term: string) => {
    const t = term.trim()
    if (t && !acceptedTerms.includes(t)) {
      setAcceptedTerms((arr) => [...arr, t])
    }
  }

  const save = async () => {
    if (!slug) return
    setSaving(true)
    setStatusMsg(null)
    try {
      const r = await putDecisions(slug, {
        ignored,
        accepted_terms: acceptedTerms,
      })
      setStatusMsg(
        `Sauvegarde : ${r.ignored_count} rejet(s), ${r.accepted_terms_count} terme(s) accepte(s).`,
      )
      setErrorMsg(null)
    } catch (e) {
      setErrorMsg((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <LoadingBlock />
  if (!slug) return null

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="text-sm text-slate-500">
        <Link to={`/projects/${slug}`} className="hover:underline">
          ← {slug}
        </Link>
      </div>
      <h1 className="text-2xl font-bold">Décisions persistées</h1>
      <p className="text-sm text-slate-600">
        Suggestions rejetees et termes acceptes memorises dans
        <code className="ml-1">.latex-correct/decisions.json</code>. Supprime
        une ligne pour qu'une suggestion soit a nouveau proposable.
      </p>

      {errorMsg && (
        <div className="rounded border border-red-300 bg-red-50 p-3 text-red-700 text-sm">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="rounded border border-green-300 bg-green-50 p-3 text-green-700 text-sm">
          {statusMsg}
        </div>
      )}

      <section className="bg-white rounded-lg border border-slate-200 p-5">
        <h2 className="font-semibold mb-3">
          Termes acceptes ({acceptedTerms.length})
        </h2>
        <div className="flex flex-wrap gap-2 mb-3">
          {acceptedTerms.map((t) => (
            <span
              key={t}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-blue-50 border border-blue-200 text-blue-700 text-xs"
            >
              <span className="font-mono">{t}</span>
              <button
                type="button"
                onClick={() => removeAcceptedTerm(t)}
                className="hover:text-red-600"
                aria-label={`Supprimer ${t}`}
              >
                ×
              </button>
            </span>
          ))}
          {acceptedTerms.length === 0 && (
            <span className="text-xs text-slate-500 italic">Aucun.</span>
          )}
        </div>
        <input
          type="text"
          placeholder="Ajouter un terme (Entree)"
          value={newTerm}
          onChange={(e) => setNewTerm(e.target.value)}
          className="border border-slate-300 rounded px-2 py-1 text-sm w-64"
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              addAcceptedTerm(newTerm)
              setNewTerm('')
            }
          }}
        />
      </section>

      <section className="bg-white rounded-lg border border-slate-200 p-5">
        <h2 className="font-semibold mb-3">
          Suggestions rejetees ({ignored.length})
        </h2>
        {ignored.length === 0 ? (
          <p className="text-sm text-slate-500">Aucune.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-xs text-slate-500 uppercase">
              <tr>
                <th className="text-left py-2">Original</th>
                <th className="text-left py-2">Suggestion rejetee</th>
                <th className="text-left py-2">Provider</th>
                <th className="text-left py-2">Date</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {ignored.map((d, i) => (
                <tr key={`${d.text_hash}-${i}`} className="border-t border-slate-200">
                  <td className="py-2 font-mono text-red-700">{d.original}</td>
                  <td className="py-2 font-mono text-green-700">{d.suggestion}</td>
                  <td className="py-2 text-slate-600">{d.provider}</td>
                  <td className="py-2 text-xs text-slate-500">{d.decided_at}</td>
                  <td className="py-2">
                    <button
                      type="button"
                      onClick={() => removeIgnored(i)}
                      className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-red-100 hover:text-red-700"
                      aria-label="Supprimer cette decision"
                    >
                      🗑
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={save}
          disabled={saving}
          className="px-4 py-2 rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {saving ? 'Sauvegarde…' : '💾 Sauvegarder'}
        </button>
      </div>
    </div>
  )
}
