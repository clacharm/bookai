/** U3 (v0.12) : modale de reformulation d'une sélection.
 *  Affiche l'original et la proposition LLM côte à côte ; le remplacement
 *  passe par la sauvegarde source normale (diff Git + reload session). */

export interface ReformulateState {
  original: string
  status: 'loading' | 'done' | 'error'
  proposal?: string
  message?: string
}

interface Props {
  state: ReformulateState
  modelLabel: string
  onReplace: () => void
  onRetry: () => void
  onClose: () => void
}

export function ReformulateModal({ state, modelLabel, onReplace, onRetry, onClose }: Props) {
  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg w-full max-w-3xl max-h-[85vh] flex flex-col shadow-xl">
        <div className="px-4 py-3 border-b flex items-center justify-between">
          <h2 className="text-lg font-bold">✨ Reformuler la sélection</h2>
          <span className="text-xs text-slate-400 font-mono">{modelLabel}</span>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          <div>
            <div className="text-xs font-medium text-slate-500 mb-1">Original</div>
            <div className="text-sm border border-slate-200 rounded p-3 bg-slate-50 whitespace-pre-wrap break-words">
              {state.original}
            </div>
          </div>

          {state.status === 'loading' && (
            <div className="text-sm text-slate-500 flex items-center gap-2">
              <span className="animate-pulse">⏳</span> Le LLM local reformule…
            </div>
          )}

          {state.status === 'error' && (
            <div className="text-sm rounded border border-amber-300 bg-amber-50 text-amber-800 p-3">
              {state.message}
            </div>
          )}

          {state.status === 'done' && state.proposal && (
            <div>
              <div className="text-xs font-medium text-green-700 mb-1">Proposition</div>
              <div className="text-sm border border-green-200 rounded p-3 bg-green-50 whitespace-pre-wrap break-words">
                {state.proposal}
              </div>
            </div>
          )}
        </div>

        <div className="px-4 py-3 border-t flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1.5 rounded bg-slate-100 hover:bg-slate-200 text-sm"
          >
            Annuler
          </button>
          {(state.status === 'done' || state.status === 'error') && (
            <button
              type="button"
              onClick={onRetry}
              className="px-3 py-1.5 rounded bg-indigo-100 text-indigo-700 hover:bg-indigo-200 text-sm"
              title="Relancer la génération (résultat différent possible)"
            >
              ↻ Régénérer
            </button>
          )}
          <button
            type="button"
            onClick={onReplace}
            disabled={state.status !== 'done'}
            className={
              'px-4 py-1.5 rounded text-white text-sm font-medium ' +
              (state.status !== 'done'
                ? 'bg-slate-300 cursor-not-allowed'
                : 'bg-green-600 hover:bg-green-700')
            }
          >
            💾 Remplacer dans le source
          </button>
        </div>
      </div>
    </div>
  )
}
