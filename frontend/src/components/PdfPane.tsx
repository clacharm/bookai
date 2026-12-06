import { useEffect, useState } from 'react'
import { CompileLogs } from './CompileLogs'

interface Props {
  url: string | null
  onRecompile?: () => void
  recompiling?: boolean
  /** v0.9 (F3) : si fourni, le bouton Recompile bascule en mode streaming
   *  via WebSocket et un panneau de logs apparait sous le PDF. */
  streamSlug?: string
  streamTome?: string
}

type PdfStatus = 'unknown' | 'loading' | 'available' | 'missing'

export function PdfPane({ url, onRecompile, recompiling, streamSlug, streamTome }: Props) {
  const [key, setKey] = useState(0)
  const [status, setStatus] = useState<PdfStatus>('unknown')
  const [streamTrigger, setStreamTrigger] = useState<number | undefined>(undefined)
  const [streamRunning, setStreamRunning] = useState(false)

  const useStream = !!streamSlug

  // Verifie l'existence du PDF via HEAD avant de l'afficher.
  // Evite l'affichage du viewer browser sur une URL en 404 qui rend mal.
  useEffect(() => {
    if (!url) {
      setStatus('missing')
      return
    }
    setStatus('loading')
    let cancelled = false
    fetch(url, { method: 'HEAD' })
      .then((r) => {
        if (cancelled) return
        setStatus(r.ok ? 'available' : 'missing')
      })
      .catch(() => {
        if (!cancelled) setStatus('missing')
      })
    return () => {
      cancelled = true
    }
  }, [url, key])

  function handleClick() {
    if (useStream) {
      setStreamRunning(true)
      setStreamTrigger((t) => (t === undefined ? 1 : t + 1))
      // notifie le parent (pour stats) mais sans declencher sa mutation
      onRecompile?.()
    } else {
      onRecompile?.()
      setKey((k) => k + 1)
    }
  }

  const buttonDisabled = useStream ? streamRunning : !!recompiling
  const buttonLabel =
    useStream && streamRunning ? 'Compilation…' : recompiling ? 'Compilation…' : 'Recompile'

  return (
    <div className="h-full min-h-0 flex flex-col bg-slate-100">
      <div className="px-3 py-2 text-xs font-medium text-slate-600 border-b border-slate-200 bg-white flex items-center justify-between shrink-0">
        <span>Rendu PDF</span>
        {(onRecompile || useStream) && (
          <button
            type="button"
            disabled={buttonDisabled}
            onClick={handleClick}
            className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 disabled:opacity-50"
          >
            {buttonLabel}
          </button>
        )}
      </div>
      <div className="flex-1 min-h-0 overflow-hidden">
        {status === 'available' && url && (
          <embed key={key} src={url} type="application/pdf" className="w-full h-full" />
        )}
        {status === 'loading' && (
          <div className="p-6 text-slate-400 text-sm italic">
            Chargement du PDF…
          </div>
        )}
        {status === 'missing' && (
          <div className="p-6 text-slate-500 text-sm space-y-2">
            <p>
              <strong>Aucun PDF disponible.</strong>
            </p>
            <p className="text-xs">
              Le fichier <code>{url ?? '(aucun)'}</code> n'existe pas encore
              sur disque.
            </p>
            <p className="text-xs">
              Cliquer sur <strong>Recompile</strong> en haut à droite pour le
              générer. La compilation peut prendre quelques secondes à
              quelques dizaines de secondes selon la taille du livre.
            </p>
          </div>
        )}
      </div>
      {useStream && (
        <div className="border-t border-slate-200 p-2 bg-white shrink-0 max-h-72 overflow-y-auto">
          <CompileLogs
            slug={streamSlug!}
            tome={streamTome}
            trigger={streamTrigger}
            onDone={(success) => {
              setStreamRunning(false)
              // a la fin d'un stream reussi, on rafraichit le PDF
              if (success) setKey((k) => k + 1)
            }}
          />
        </div>
      )}
    </div>
  )
}
