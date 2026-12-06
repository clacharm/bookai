import { useEffect, useRef, useState } from 'react'
import { buildCompileStreamWsUrl, type CompileStreamMsg } from '../lib/ws'

interface Props {
  slug: string
  tome?: string
  /** Si fourni, change a chaque clic sur le bouton compile parent.
   *  Sert de declencheur : a chaque nouvelle valeur, on relance un stream. */
  trigger?: number
  onDone?: (success: boolean, returnCode: number) => void
}

type Status = 'idle' | 'running' | 'ok' | 'failed' | 'error'

export function CompileLogs({ slug, tome, trigger, onDone }: Props) {
  const [status, setStatus] = useState<Status>('idle')
  const [lines, setLines] = useState<string[]>([])
  const [header, setHeader] = useState<string | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)
  const [returnCode, setReturnCode] = useState<number | null>(null)
  const scrollerRef = useRef<HTMLPreElement>(null)
  const wsRef = useRef<WebSocket | null>(null)

  // (re)lance un stream a chaque changement de `trigger`. trigger undefined =
  // pas d'auto-run, on n'affiche rien tant que le parent ne demande pas.
  useEffect(() => {
    if (trigger === undefined) return
    let cancelled = false

    setStatus('running')
    setLines([])
    setHeader(null)
    setErrMsg(null)
    setReturnCode(null)

    const url = buildCompileStreamWsUrl({ slug, tome })
    const ws = new WebSocket(url)
    wsRef.current = ws

    ws.onmessage = (ev) => {
      if (cancelled) return
      let msg: CompileStreamMsg
      try {
        msg = JSON.parse(ev.data) as CompileStreamMsg
      } catch {
        return
      }
      if (msg.type === 'started') {
        setHeader(`${msg.command}   (cwd: ${msg.workdir})`)
      } else if (msg.type === 'line') {
        setLines((prev) => [...prev, msg.text])
      } else if (msg.type === 'done') {
        setStatus(msg.success ? 'ok' : 'failed')
        setReturnCode(msg.return_code)
        onDone?.(msg.success, msg.return_code)
      } else if (msg.type === 'error') {
        setStatus('error')
        setErrMsg(msg.message)
      }
    }

    ws.onerror = () => {
      if (cancelled) return
      setStatus('error')
      setErrMsg('Erreur WebSocket (backend coupé ?)')
    }

    return () => {
      cancelled = true
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close()
      }
    }
    // onDone est intentionnellement hors deps : le parent peut le redefinir a
    // chaque render sans qu'on veuille relancer le stream pour ca.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, tome, trigger])

  // autoscroll vers le bas a chaque nouvelle ligne
  useEffect(() => {
    if (scrollerRef.current) {
      scrollerRef.current.scrollTop = scrollerRef.current.scrollHeight
    }
  }, [lines.length])

  if (trigger === undefined) return null

  const badge =
    status === 'running'
      ? { label: 'Compilation…', cls: 'bg-amber-100 text-amber-800 border-amber-300' }
      : status === 'ok'
        ? { label: `OK (exit ${returnCode})`, cls: 'bg-green-100 text-green-800 border-green-300' }
        : status === 'failed'
          ? { label: `Echec (exit ${returnCode})`, cls: 'bg-red-100 text-red-800 border-red-300' }
          : status === 'error'
            ? { label: 'Erreur', cls: 'bg-red-100 text-red-800 border-red-300' }
            : { label: 'Inactif', cls: 'bg-slate-100 text-slate-600 border-slate-300' }

  return (
    <div className="border rounded bg-slate-50">
      <div className="flex items-center justify-between px-3 py-2 border-b bg-white">
        <div className="text-sm font-medium text-slate-700">Logs compilation</div>
        <span className={`text-xs px-2 py-0.5 rounded border ${badge.cls}`}>{badge.label}</span>
      </div>
      {header && (
        <div className="px-3 py-1 text-xs font-mono text-slate-500 border-b bg-slate-100 truncate">
          {header}
        </div>
      )}
      {errMsg && (
        <div className="px-3 py-2 text-sm text-red-700 bg-red-50 border-b border-red-200">
          {errMsg}
        </div>
      )}
      <pre
        ref={scrollerRef}
        className="text-xs font-mono whitespace-pre-wrap px-3 py-2 max-h-64 overflow-y-auto text-slate-700"
      >
        {lines.length === 0 ? (status === 'running' ? '(attente sortie latexmk…)' : '') : lines.join('\n')}
      </pre>
    </div>
  )
}
