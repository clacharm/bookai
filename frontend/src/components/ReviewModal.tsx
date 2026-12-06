import { useEffect, useState } from 'react'
import { MOD_KEY } from '../lib/platform'

export interface PendingSuggestion {
  session_id: string
  paragraph_start: number
  paragraph_end: number
  paragraph_text: string
  original: string
  replacements: string[]
  message: string
  provider: string
}

export interface PendingDecision {
  sessionId: string
  suggestion: PendingSuggestion
  /** Decision provisoire prise au fil de la session. */
  action: 'accept' | 'reject' | 'ignore'
  /** Si accept : index de la suggestion choisie. */
  index?: number
  /** Si accept : texte personnalise (prioritaire sur index). */
  customText?: string
  /** Desactivee dans la modale par l'utilisateur (sera "skip" a l'apply). */
  disabled?: boolean
}

interface Props {
  pending: PendingDecision[]
  open: boolean
  onClose: () => void
  onValidate: (final: PendingDecision[]) => void
}

export function ReviewModal({ pending, open, onClose, onValidate }: Props) {
  const [items, setItems] = useState<PendingDecision[]>(pending)

  // Re-initialise quand la liste source change (nouvelle session).
  useEffect(() => {
    setItems(pending)
  }, [pending])

  // F6 : Cmd+Enter (macOS) / Ctrl+Enter valide et applique ; Echap ferme.
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        const hasEnabled = items.some(
          (it) => it.action === 'accept' && !it.disabled,
        )
        if (hasEnabled) onValidate(items)
      } else if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, items, onValidate, onClose])

  if (!open) return null

  const toggleDisabled = (i: number) => {
    setItems((arr) =>
      arr.map((it, idx) => (idx === i ? { ...it, disabled: !it.disabled } : it)),
    )
  }
  const setIndex = (i: number, newIndex: number) => {
    setItems((arr) =>
      arr.map((it, idx) =>
        idx === i
          ? { ...it, index: newIndex, customText: undefined }
          : it,
      ),
    )
  }
  const setCustom = (i: number, text: string) => {
    setItems((arr) =>
      arr.map((it, idx) => (idx === i ? { ...it, customText: text } : it)),
    )
  }
  const disableAll = () =>
    setItems((arr) => arr.map((it) => ({ ...it, disabled: true })))
  const enableAll = () =>
    setItems((arr) => arr.map((it) => ({ ...it, disabled: false })))
  // C4b : accepter / rejeter en masse tous les accepts d'un paragraphe.
  const setGroupDisabled = (para: number, disabled: boolean) =>
    setItems((arr) =>
      arr.map((it) =>
        it.action === 'accept' && it.suggestion.paragraph_start === para
          ? { ...it, disabled }
          : it,
      ),
    )

  const accepts = items.filter((it) => it.action === 'accept')
  const enabled = accepts.filter((it) => !it.disabled)
  // C4b : regroupe les accepts par paragraphe (ordonnés par position).
  const groups = (() => {
    const map = new Map<number, PendingDecision[]>()
    for (const it of accepts) {
      const k = it.suggestion.paragraph_start
      const bucket = map.get(k)
      if (bucket) bucket.push(it)
      else map.set(k, [it])
    }
    return [...map.entries()].sort((a, b) => a[0] - b[0])
  })()

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg w-full max-w-4xl max-h-[90vh] flex flex-col shadow-xl">
        <div className="px-4 py-3 border-b flex items-center justify-between">
          <h2 className="text-lg font-bold">Réviser et appliquer</h2>
          <div className="flex gap-2 text-xs">
            <button
              type="button"
              onClick={enableAll}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded"
            >
              Tout activer
            </button>
            <button
              type="button"
              onClick={disableAll}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded"
            >
              Tout désactiver
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          <p className="text-sm text-slate-600">
            {enabled.length} correction(s) à appliquer sur {accepts.length},
            réparties sur {groups.length} paragraphe(s). Accepter / rejeter par
            paragraphe ou éditer chaque replacement.
          </p>
          {groups.map(([para, groupItems]) => {
            const groupEnabled = groupItems.filter((it) => !it.disabled).length
            return (
              <div key={para} className="border border-slate-200 rounded">
                <div className="flex items-center justify-between px-3 py-1.5 bg-slate-50 border-b border-slate-200 text-xs">
                  <span className="font-medium text-slate-600">
                    ¶ {para}{' '}
                    <span className="text-slate-400">
                      ({groupItems.length} suggestion{groupItems.length > 1 ? 's' : ''}
                      {groupEnabled < groupItems.length
                        ? `, ${groupEnabled} active${groupEnabled > 1 ? 's' : ''}`
                        : ''}
                      )
                    </span>
                  </span>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => setGroupDisabled(para, false)}
                      className="px-2 py-0.5 rounded bg-green-100 hover:bg-green-200 text-green-800"
                      title="Activer toutes les corrections de ce paragraphe"
                    >
                      ✓ tout
                    </button>
                    <button
                      type="button"
                      onClick={() => setGroupDisabled(para, true)}
                      className="px-2 py-0.5 rounded bg-slate-100 hover:bg-red-100 text-slate-600 hover:text-red-700"
                      title="Désactiver toutes les corrections de ce paragraphe"
                    >
                      ✗ tout
                    </button>
                  </div>
                </div>
                <div className="p-2 space-y-2">
                  {groupItems.map((it) => {
                    const realIdx = items.indexOf(it)
                    const currentText =
                      it.customText ??
                      it.suggestion.replacements[it.index ?? 0] ??
                      ''
                    return (
                      <div
                        key={it.sessionId}
                        className={
                          'border rounded p-3 ' +
                          (it.disabled
                            ? 'bg-slate-50 opacity-50 border-slate-200'
                            : 'bg-white border-slate-300')
                        }
                      >
                        <div className="flex items-start gap-3">
                          <input
                            type="checkbox"
                            checked={!it.disabled}
                            onChange={() => toggleDisabled(realIdx)}
                            className="mt-1"
                            aria-label="Activer cette correction"
                          />
                          <div className="flex-1 min-w-0">
                            <div className="text-xs text-slate-400 mb-1">
                              {it.suggestion.provider}
                            </div>
                            <div className="font-mono text-sm flex flex-wrap items-center gap-2">
                              <span className="bg-red-100 line-through px-1 rounded">
                                {it.suggestion.original}
                              </span>
                              <span>→</span>
                              <input
                                type="text"
                                value={currentText}
                                onChange={(e) => setCustom(realIdx, e.target.value)}
                                disabled={it.disabled}
                                className="bg-green-50 px-2 py-0.5 rounded border border-green-200 font-mono text-sm w-64 disabled:opacity-50"
                              />
                            </div>
                            {it.suggestion.replacements.length > 1 && (
                              <div className="text-xs mt-1">
                                Autres suggestions :{' '}
                                {it.suggestion.replacements.map((r, ri) => (
                                  <button
                                    key={ri}
                                    type="button"
                                    onClick={() => setIndex(realIdx, ri)}
                                    disabled={it.disabled}
                                    className={
                                      'mr-1 px-1.5 py-0.5 rounded border text-xs ' +
                                      (currentText === r
                                        ? 'bg-green-100 border-green-300 font-bold'
                                        : 'bg-white border-slate-200 hover:bg-slate-50') +
                                      (it.disabled
                                        ? ' opacity-50 cursor-not-allowed'
                                        : '')
                                    }
                                  >
                                    [{ri + 1}] {r}
                                  </button>
                                ))}
                              </div>
                            )}
                            <div className="text-xs text-slate-500 mt-1 truncate">
                              {it.suggestion.message}
                            </div>
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}
          {accepts.length === 0 && (
            <p className="text-sm text-slate-500 italic">
              Aucune correction acceptée. Rien à appliquer.
            </p>
          )}
        </div>

        <div className="px-4 py-3 border-t flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1.5 rounded bg-slate-100 hover:bg-slate-200"
          >
            Annuler
          </button>
          <button
            type="button"
            onClick={() => onValidate(items)}
            disabled={enabled.length === 0}
            className={
              'px-4 py-1.5 rounded text-white font-medium ' +
              (enabled.length === 0
                ? 'bg-slate-300 cursor-not-allowed'
                : 'bg-green-600 hover:bg-green-700')
            }
          >
            💾 Valider et appliquer ({enabled.length})
            <kbd className="ml-2 text-[10px] opacity-80 font-mono">{MOD_KEY}+Entrée</kbd>
          </button>
        </div>
      </div>
    </div>
  )
}
