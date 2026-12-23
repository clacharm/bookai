import type { ChapterStatus, ProjectProgress, TomeProgress } from '../lib/api'

/** Du plus au moins avancé : ordre des parts, à partir de midi. */
const STATUSES: Array<{ key: ChapterStatus; label: string; color: string }> = [
  { key: 'relu', label: 'relu', color: '#008300' },
  { key: 'ecrit', label: 'écrit', color: '#2a78d6' },
  { key: 'squelette', label: 'squelette', color: '#eda100' },
  { key: 'vide', label: 'vide', color: '#cbd5e1' },
]

/** Part écrite ou relue ; 100 % seulement quand tout l'est, 0 % seulement quand rien ne l'est. */
function writtenPercent(p: ProjectProgress): number {
  const share = (p.ecrit + p.relu) * 100
  if (share <= 0) return 0
  return Math.max(1, share > 99.999 ? 100 : Math.min(99, Math.round(share)))
}

const isEstimated = (p: ProjectProgress) => p.tomes.some((t) => !t.declared)

const problemsOf = (p: ProjectProgress) =>
  p.tomes.flatMap((t) => t.problems.map((text) => (t.tome ? `${t.tome} — ${text}` : text)))

function describe(p: ProjectProgress): string {
  const counts = STATUSES.map(({ key, label }) => ({ label, n: p.tomes.reduce((acc, t) => acc + t[key], 0) }))
  const parts = counts.filter((c) => c.n > 0).map((c) => `${c.n} ${c.label}${c.n > 1 ? 's' : ''}`)
  const tomes = p.tomes.length > 1 ? ` (${p.tomes.length} tomes, à parts égales)` : ''
  const source = isEstimated(p) ? ' — estimé : specs/avancement.json absent ou illisible' : ''
  const problems = problemsOf(p)
  const warning = problems.length ? `\n⚠ specs/avancement.json à corriger : ${problems.join(' ; ')}` : ''
  return `Chapitres : ${parts.join(', ')}${tomes}${source}${warning}`
}

/** Camembert de l'avancement, avec la part rédigée en chiffres. */
export function ProgressPie({ progress, size = 28 }: { progress: ProjectProgress; size?: number }) {
  const r = 8
  const around = 2 * Math.PI * r
  const slices = STATUSES.map((s, i) => ({
    ...s,
    share: progress[s.key],
    start: STATUSES.slice(0, i).reduce((acc, { key }) => acc + progress[key], 0),
  })).filter((s) => s.share > 0.0005)
  const label = describe(progress)
  return (
    <span className="inline-flex items-center gap-1.5" title={label}>
      <svg width={size} height={size} viewBox="0 0 34 34" role="img" aria-label={label} className="shrink-0">
        <g transform="rotate(-90 17 17)" fill="none" strokeWidth={2 * r}>
          {slices.map((s) => (
            <circle
              key={s.key}
              cx="17"
              cy="17"
              r={r}
              stroke={s.color}
              strokeDasharray={`${s.share * around} ${around}`}
              strokeDashoffset={-s.start * around}
            />
          ))}
        </g>
        {slices.length > 1 &&
          slices.map((s) => {
            const angle = 2 * Math.PI * s.start
            return (
              <line key={s.key} x1="17" y1="17" x2={17 + 16.5 * Math.sin(angle)} y2={17 - 16.5 * Math.cos(angle)} stroke="white" strokeWidth="1.2" />
            )
          })}
      </svg>
      <span className="font-medium text-slate-700 tabular-nums">
        {isEstimated(progress) ? '≈ ' : ''}{writtenPercent(progress)} %
      </span>
      {problemsOf(progress).length > 0 && <span className="text-amber-600" aria-hidden="true">⚠</span>}
    </span>
  )
}

function Swatch({ color }: { color: string }) {
  return <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: color }} aria-hidden="true" />
}

export function ProgressLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
      <span className="text-slate-500">Avancement des chapitres :</span>
      {STATUSES.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-1.5">
          <Swatch color={s.color} /> {s.label}
        </span>
      ))}
      <span className="text-slate-500">% = écrit ou relu ; ≈ = estimé</span>
    </div>
  )
}

/** Camembert et nombre de chapitres par statut, tome par tome. */
export function ProgressTable({ progress }: { progress: ProjectProgress }) {
  const several = progress.tomes.length > 1
  const problems = problemsOf(progress)
  return (
    <div className="space-y-3 text-sm">
      <ProgressPie progress={progress} size={64} />
      <table className="w-full text-xs">
        <thead>
          <tr className="text-slate-500">
            <th className="text-left font-normal">{several ? 'Tome' : 'Chapitres'}</th>
            {STATUSES.map((s) => (
              <th key={s.key} className="px-1 text-right font-normal whitespace-nowrap">
                <Swatch color={s.color} /> {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {progress.tomes.map((t: TomeProgress) => (
            <tr key={t.tome} className="border-t border-slate-100">
              <td className="py-0.5 font-mono break-all">{t.tome}</td>
              {STATUSES.map((s) => (
                <td key={s.key} className="px-1 text-right tabular-nums">{t[s.key] || <span className="text-slate-300">0</span>}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {problems.length > 0 && (
        <div role="alert" className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">
          <p className="font-semibold">⚠ <code>specs/avancement.json</code> à corriger (entrées non comptées) :</p>
          <ul className="mt-1 list-disc pl-4">
            {problems.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </div>
      )}
      {isEstimated(progress) && (
        <p className="text-xs text-slate-500">
          Estimé d'après les .tex et le suivi. <code>bookai avancement init</code> crée <code>specs/avancement.json</code>, qui fait foi.
        </p>
      )}
    </div>
  )
}
