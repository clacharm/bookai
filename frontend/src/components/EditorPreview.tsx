import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import 'katex/dist/katex.min.css'
import { previewTikz, type TikzPreviewResponse } from '../lib/api'
import type { LatexContext } from '../lib/latexContext'
import { renderMath } from '../lib/katexPreview'
import { Button, Spinner } from './ui'

/** I8d (v0.16) : panneau d'aperçu flottant de l'éditeur.
 *
 *  - curseur dans une formule : rendu KaTeX en direct (indicatif : siunitx
 *    et macros du livre sont approximés) ;
 *  - curseur dans un `tikzpicture` / `circuitikz` : figure compilée avec le
 *    préambule du livre (bouton « Compiler », ou automatique 1,5 s après la
 *    dernière frappe), SVG mis en cache côté serveur. */

interface Props {
  context: LatexContext | null
  slug?: string
  /** Fichier .tex édité (relatif au projet) : choisit le préambule. */
  path?: string
  macros: Record<string, string>
  onClose: () => void
}

const AUTO_KEY = 'bookai.latex.preview.tikz.auto'

function readAuto(): boolean {
  try {
    return localStorage.getItem(AUTO_KEY) === 'on'
  } catch {
    return false
  }
}

function MathPreview({ context, macros }: { context: LatexContext; macros: Record<string, string> }) {
  const render = useMemo(() => renderMath(context.code, context.display, macros), [context.code, context.display, macros])
  return (
    <>
      <div className="px-3 py-2 overflow-auto max-h-[40vh] min-h-[3rem] flex items-center text-[#1e293b] bg-[#ffffff] rounded-b">
        {render.html ? (
          <div className="w-full" dangerouslySetInnerHTML={{ __html: render.html }} />
        ) : (
          <span className="text-xs text-slate-400">(formule vide)</span>
        )}
      </div>
      {render.error && (
        <div className="px-3 py-1 text-[11px] text-red-700 bg-red-50 border-t border-red-200 font-mono break-words" title={render.error}>
          {render.error}
        </div>
      )}
    </>
  )
}

function TikzPreview({ context, slug, path }: { context: LatexContext; slug: string; path: string }) {
  const [auto, setAuto] = useState(readAuto)
  const [result, setResult] = useState<TikzPreviewResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [renderedCode, setRenderedCode] = useState<string | null>(null)
  const timer = useRef<number | null>(null)
  const inflight = useRef<string | null>(null)

  const compile = useCallback(
    async (code: string) => {
      if (inflight.current === code) return
      inflight.current = code
      setBusy(true)
      setError(null)
      try {
        const r = await previewTikz(slug, path, code)
        setResult(r)
        setRenderedCode(code)
      } catch (e) {
        const err = e as { response?: { data?: { detail?: string } }; message?: string }
        setError(err.response?.data?.detail ?? err.message ?? 'erreur')
      } finally {
        setBusy(false)
        inflight.current = null
      }
    },
    [slug, path],
  )

  // Mode automatique : recompile 1,5 s après la dernière modification du code.
  useEffect(() => {
    if (!auto || context.code === renderedCode) return
    if (timer.current) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => void compile(context.code), 1500)
    return () => {
      if (timer.current) window.clearTimeout(timer.current)
    }
  }, [auto, context.code, renderedCode, compile])

  const stale = renderedCode !== null && renderedCode !== context.code
  const toggleAuto = () => {
    const v = !auto
    setAuto(v)
    try {
      localStorage.setItem(AUTO_KEY, v ? 'on' : 'off')
    } catch {
      /* pas de stockage */
    }
  }

  return (
    <>
      <div className="px-2 py-1 flex items-center gap-2 text-[11px] border-b border-slate-200 bg-slate-50">
        <Button size="xs" variant="primary" loading={busy} onClick={() => void compile(context.code)} title="Compile la figure avec le préambule du livre (~2 s)">
          {renderedCode === null ? '▶ Compiler' : '↻ Recompiler'}
        </Button>
        <label className="flex items-center gap-1 cursor-pointer text-slate-600" title="Recompile automatiquement 1,5 s après la dernière frappe">
          <input type="checkbox" checked={auto} onChange={toggleAuto} /> auto
        </label>
        {result && !busy && (
          <span className="text-slate-400 ml-auto">
            {result.cached ? 'cache' : `${(result.duration_ms / 1000).toFixed(1)} s`} · {result.engine}
            {stale && <span className="ml-1 text-amber-600">· modifié depuis</span>}
          </span>
        )}
      </div>
      <div className="relative overflow-auto max-h-[45vh] min-h-[4rem] bg-[#ffffff] rounded-b flex items-center justify-center p-2">
        {busy && !result && (
          <span className="text-xs text-slate-500 flex items-center gap-2">
            <Spinner size="xs" /> compilation…
          </span>
        )}
        {!busy && !result && !error && (
          <span className="text-xs text-slate-400 text-center px-4">
            {context.env} : cliquer « Compiler » pour voir la figure avec les couleurs et le style du livre.
          </span>
        )}
        {result?.success && result.svg && (
          <div className={'max-w-full [&>svg]:max-w-full [&>svg]:h-auto no-dim ' + (stale ? 'opacity-60' : '')} dangerouslySetInnerHTML={{ __html: result.svg }} />
        )}
        {result?.success && !result.svg && result.png_base64 && (
          <img src={`data:image/png;base64,${result.png_base64}`} alt="Aperçu de la figure" className={'max-w-full no-dim ' + (stale ? 'opacity-60' : '')} />
        )}
        {busy && result && (
          <span className="absolute top-1 right-2 text-[10px] text-slate-500 flex items-center gap-1">
            <Spinner size="xs" /> compilation…
          </span>
        )}
      </div>
      {(error || (result && !result.success)) && (
        <pre className="px-3 py-2 text-[11px] text-red-700 bg-red-50 border-t border-red-200 font-mono whitespace-pre-wrap break-words max-h-40 overflow-auto">
          {error ?? result?.log_tail ?? 'Compilation échouée'}
        </pre>
      )}
    </>
  )
}

export function EditorPreview({ context, slug, path, macros, onClose }: Props) {
  if (!context) return null
  const tikzReady = context.kind === 'tikz' && !!slug && !!path
  return (
    <div
      className="absolute bottom-3 right-3 z-20 w-[min(34rem,calc(100%-1.5rem))] rounded border border-slate-300 bg-white shadow-[var(--shadow-pop)] text-sm ui-pop-in"
      role="region"
      aria-label="Aperçu"
    >
      <div className="px-2 py-1 flex items-center justify-between gap-2 text-[11px] text-slate-500 border-b border-slate-200 bg-slate-50 rounded-t">
        <span>
          👁 Aperçu ·{' '}
          {context.kind === 'math' ? (context.env ? `${context.env}` : context.display ? 'formule hors texte' : 'formule en ligne') : context.env}
          {context.kind === 'math' && (
            <span className="ml-1 text-slate-400" title="Rendu KaTeX : siunitx et macros du livre approximés ; la référence reste le PDF">
              (indicatif)
            </span>
          )}
        </span>
        <button type="button" onClick={onClose} aria-label="Masquer l'aperçu" title="Masquer l'aperçu (bouton 👁 pour le réactiver)" className="px-1 rounded hover:bg-slate-200 text-slate-500">
          ×
        </button>
      </div>
      {context.kind === 'math' && <MathPreview context={context} macros={macros} />}
      {context.kind === 'tikz' && tikzReady && <TikzPreview context={context} slug={slug!} path={path!} />}
      {context.kind === 'tikz' && !tikzReady && (
        <div className="px-3 py-2 text-xs text-slate-500">Aperçu TikZ disponible dans les fichiers d'un livre (préambule nécessaire).</div>
      )}
    </div>
  )
}
