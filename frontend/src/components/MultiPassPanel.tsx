import type { CorrectionModeId } from './CorrectionControls'
import { MODE_LABELS, PASS_SEQUENCE, type PassRunUi } from '../lib/passes'

interface Props {
  enabled: Record<CorrectionModeId, boolean>
  onToggle: (m: CorrectionModeId) => void
  onRun: () => void
  /** true si une session (passe ou simple) est en cours. */
  running: boolean
  passUi: PassRunUi | null
}

export function MultiPassPanel({ enabled, onToggle, onRun, running, passUi }: Props) {
  const selectedCount = PASS_SEQUENCE.filter((m) => enabled[m]).length

  const statusOf = (i: number): 'done' | 'running' | 'pending' => {
    if (!passUi) return 'pending'
    if (passUi.applied[i] !== null) return 'done'
    if (i === passUi.index) return 'running'
    return 'pending'
  }

  return (
    <div className="border-b border-slate-200 bg-slate-50 px-4 py-2.5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
        <span className="text-slate-500 font-medium">Passes successives :</span>
        {PASS_SEQUENCE.map((m, i) => (
          <span key={m} className="flex items-center gap-1.5">
            {i > 0 && <span className="text-slate-300">→</span>}
            <label className="flex items-center gap-1 cursor-pointer">
              <input
                type="checkbox"
                checked={enabled[m]}
                onChange={() => onToggle(m)}
                disabled={running}
              />
              <span>{MODE_LABELS[m]}</span>
            </label>
          </span>
        ))}
        <button
          type="button"
          onClick={onRun}
          disabled={running || selectedCount === 0}
          className={
            'ml-auto px-3 py-1.5 rounded font-medium ' +
            (running || selectedCount === 0
              ? 'bg-slate-200 text-slate-400'
              : 'bg-indigo-600 text-white hover:bg-indigo-700')
          }
          title="Enchaîne les passes cochées : chaque passe applique ses corrections puis la suivante relit le fichier corrigé."
        >
          ⏩ Lancer les passes ({selectedCount})
        </button>
      </div>

      {passUi && (
        <ol className="mt-2 space-y-0.5 text-xs">
          {passUi.modes.map((m, i) => {
            const st = statusOf(i)
            const icon = st === 'done' ? '✓' : st === 'running' ? '▶' : '·'
            const color =
              st === 'done'
                ? 'text-green-700'
                : st === 'running'
                  ? 'text-indigo-700 font-medium'
                  : 'text-slate-400'
            return (
              <li key={m} className={'flex items-center gap-2 ' + color}>
                <span className="w-3 text-center">{icon}</span>
                <span>
                  Passe {i + 1}/{passUi.modes.length} : {MODE_LABELS[m]}
                </span>
                {st === 'done' && (
                  <span className="text-slate-500">
                    — {passUi.applied[i]} correction(s)
                  </span>
                )}
                {st === 'running' && <span className="text-slate-500">— en cours…</span>}
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
