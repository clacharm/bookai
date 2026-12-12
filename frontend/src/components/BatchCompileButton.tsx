import axios from 'axios'
import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { compileProject, openPdf, type CompileResponse, type CompileVariant } from '../lib/api'

/** Un livre à compiler : un projet, ou un tome d'un projet multi-volume. */
export interface CompileTarget {
  slug: string
  tome?: string | null
  /** « Tome 2 », titre du livre… */
  label: string
}

interface Outcome {
  target: CompileTarget
  result?: CompileResponse
  error?: string
}

const VARIANTS: Array<[CompileVariant, string, string, string]> = [
  ['standard', '🔨 PDF', 'bg-slate-900 hover:bg-slate-700', 'PDF standard de chaque livre'],
  ['ereader', '📱 Liseuse', 'bg-slate-600 hover:bg-slate-500', 'Version liseuse de chaque livre (noir et blanc, polices épaisses)'],
  ['epub', '📖 EPUB', 'bg-emerald-700 hover:bg-emerald-600', 'EPUB de chaque livre : plusieurs minutes par livre'],
]

/**
 * Compilation d'une collection : chaque livre (ou tome) à la suite, un seul à la fois
 * (le serveur refuse deux compilations simultanées d'un même projet, et la machine aussi).
 */
export function BatchCompileButton({ targets, what }: { targets: CompileTarget[]; what: string }) {
  const qc = useQueryClient()
  const [running, setRunning] = useState<{ variant: CompileVariant; index: number } | null>(null)
  const [outcomes, setOutcomes] = useState<Outcome[]>([])
  const stop = useRef(false)

  async function run(variant: CompileVariant) {
    stop.current = false
    setOutcomes([])
    const done: Outcome[] = []
    try {
      for (const [index, target] of targets.entries()) {
        if (stop.current) break
        setRunning({ variant, index })
        let outcome: Outcome
        try {
          const req = { variant, ...(target.tome ? { tome: target.tome } : {}) }
          outcome = { target, result: await compileProject(target.slug, req) }
        } catch (e) {
          outcome = { target, error: errorDetail(e) }
        }
        done.push(outcome)
        setOutcomes([...done])
      }
    } finally {
      setRunning(null)
      for (const slug of new Set(targets.map((t) => t.slug))) qc.invalidateQueries({ queryKey: ['project', slug] })
      qc.invalidateQueries({ queryKey: ['library'] })
    }
  }

  const failed = outcomes.filter((o) => o.error || !o.result?.success).length
  return (
    <div className="space-y-2">
      <div className="flex gap-2">
        {VARIANTS.map(([variant, label, colors, title]) => (
          <button
            key={variant}
            type="button"
            disabled={running !== null || targets.length === 0}
            onClick={() => void run(variant)}
            title={`${title} : ${what}`}
            className={
              'flex-1 inline-flex items-center justify-center gap-1.5 px-2 py-2 rounded font-medium text-sm text-white whitespace-nowrap ' +
              (running !== null || targets.length === 0 ? 'bg-slate-300 text-slate-500 cursor-not-allowed' : colors)
            }
          >
            {label}
          </button>
        ))}
      </div>
      <p className="text-xs text-slate-500">
        Compile {what} : {targets.length} livre{targets.length > 1 ? 's' : ''}, l'un après l'autre.
      </p>
      {running && (
        <div className="flex items-center justify-between gap-2 text-sm text-slate-700">
          <span>
            {running.index + 1}/{targets.length} : {targets[running.index]?.label}…
          </span>
          <button
            type="button"
            onClick={() => (stop.current = true)}
            className="text-xs px-2 py-1 rounded border border-slate-300 hover:bg-slate-100"
            title="S'arrêter après le livre en cours"
          >
            ■ Arrêter
          </button>
        </div>
      )}
      {outcomes.length > 0 && (
        <div
          className={
            'rounded border p-3 text-sm space-y-1 ' +
            (failed ? 'border-red-300 bg-red-50 text-red-800' : 'border-green-300 bg-green-50 text-green-800')
          }
        >
          {!running && (
            <div className="font-medium">
              {failed ? `${failed} livre(s) en erreur sur ${outcomes.length}` : `${outcomes.length} livre(s) compilé(s)`}
              {outcomes.length < targets.length && ' (arrêté avant la fin)'}
            </div>
          )}
          <ul className="space-y-0.5">
            {outcomes.map(({ target, result, error }) => (
              <li key={`${target.slug}#${target.tome ?? ''}`} className="text-xs">
                {result?.success ? '✓' : '✗'} {target.label}
                {result && ` (${result.duration_seconds.toFixed(0)} s)`}
                {error && ` : ${error}`}
                {result?.pdf_path && (
                  <button
                    type="button"
                    className="ml-2 underline hover:no-underline"
                    onClick={() => void openPdf(target.slug, result.pdf_path as string)}
                  >
                    📄 ouvrir
                  </button>
                )}
                {result && !result.success && result.log_tail && (
                  <details className="mt-0.5">
                    <summary className="cursor-pointer">journal</summary>
                    <pre className="whitespace-pre-wrap font-mono max-h-32 overflow-y-auto">{result.log_tail}</pre>
                  </details>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function errorDetail(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string') return detail
  }
  return error instanceof Error ? error.message : String(error)
}
