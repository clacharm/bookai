import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router'
import {
  compileChapter,
  fetchFileRaw,
  fetchOllamaModels,
  pdfUrl,
  reformulateText,
  resetDecisions,
  writeFileRaw,
} from '../lib/api'
import { buildCorrectWsUrl, type ClientMsg, type ServerMsg } from '../lib/ws'
import { useCompile } from '../hooks/useCompile'
import { useToast } from '../hooks/useToast'
import { useConfirm } from '../components/ui'
import { SourcePane, type SuggestionMark } from '../components/SourcePane'
import { CorrectionPane, type Decision } from '../components/CorrectionPane'
import { PdfPane } from '../components/PdfPane'
import {
  CorrectionControls,
  type CorrectionModeId,
  type RunningMode,
} from '../components/CorrectionControls'
import { SourceMinimap } from '../components/SourceMinimap'
import { MultiPassPanel } from '../components/MultiPassPanel'
import {
  ReformulateModal,
  type ReformulateState,
} from '../components/ReformulateModal'
import { PASS_SEQUENCE, type PassRunUi } from '../lib/passes'
import {
  ReviewModal,
  type PendingDecision,
} from '../components/ReviewModal'

interface SuggestionState {
  /** v0.5.4 : identifiant de la suggestion pour le mode batch. */
  session_id: string
  paragraph_start: number
  paragraph_end: number
  paragraph_text: string
  original: string
  replacements: string[]
  message: string
  provider: string
}

export interface HistoryItem {
  suggestion: SuggestionState
  decision: 'accept' | 'reject' | 'ignore' | 'pending'
  acceptedIndex?: number
}

export default function CorrectionView() {
  const { slug } = useParams<{ slug: string }>()
  const toast = useToast()
  const confirm = useConfirm()
  const [params] = useSearchParams()
  const file = params.get('file') ?? ''
  // Pre-remplir les controls depuis les query params si presents
  const initialProviders = (params.get('providers') ?? 'languagetool')
    .split(',')
    .filter(Boolean)
  const initialPicky = params.get('picky') === 'true'
  const modeParam = params.get('mode')
  const initialMode: CorrectionModeId =
    modeParam === 'style-leger' || modeParam === 'reformulation'
      ? modeParam
      : 'orthographe'

  // Source
  const [source, setSource] = useState<string>('')
  const [saving, setSaving] = useState(false)

  // A2 (v0.12) : deep-link ?line=N depuis les pages Analyses/Audit. Quand
  // aucune suggestion n'est affichee, on surligne et scrolle cette ligne.
  const lineParam = params.get('line')
  const deepLink = useMemo(() => {
    if (!lineParam || !source) return null
    const n = Number.parseInt(lineParam, 10)
    if (!Number.isFinite(n) || n < 1) return null
    const lines = source.split('\n')
    if (n > lines.length) return null
    let offset = 0
    for (let i = 0; i < n - 1; i++) offset += (lines[i]?.length ?? 0) + 1
    return { start: offset, len: Math.max(1, lines[n - 1]?.length ?? 1) }
  }, [lineParam, source])

  // Controls
  const [selectedProviders, setSelectedProviders] = useState<string[]>(initialProviders)
  const [correctionMode, setCorrectionMode] = useState<CorrectionModeId>(initialMode)
  // C3 : config LLM + providers signales morts par le serveur.
  const [llmModel, setLlmModel] = useState('')
  const [llmBaseUrl, setLlmBaseUrl] = useState('')
  const [deadProviders, setDeadProviders] = useState<string[]>([])
  // A4 : modeles Ollama installes (pour le dropdown des controles). Charge
  // seulement quand le provider LLM local est selectionne.
  const ollamaQ = useQuery({
    queryKey: ['ollama-models', llmBaseUrl],
    queryFn: () => fetchOllamaModels(llmBaseUrl.trim() || undefined),
    enabled: selectedProviders.includes('local-llm'),
    staleTime: 60_000,
    retry: 0,
  })
  const availableModels = ollamaQ.data?.available ? ollamaQ.data.models : null

  // U3 : reformulation d'une selection du panneau source.
  const [reformulateState, setReformulateState] = useState<ReformulateState | null>(null)

  // M7 : texte LLM en cours de generation (streaming).
  const [llmStream, setLlmStream] = useState('')

  // C4 : passes successives (multi-mode). enabledPasses = passes cochées ;
  // passUi = avancement affiché ; passRunRef = file de passes lue dans le
  // handler 'done' (ref pour éviter la stale closure).
  const [enabledPasses, setEnabledPasses] = useState<
    Record<CorrectionModeId, boolean>
  >({ orthographe: true, 'style-leger': false, reformulation: false })
  const [passUi, setPassUi] = useState<PassRunUi | null>(null)
  const passRunRef = useRef<{
    modes: CorrectionModeId[]
    index: number
    applied: number[]
  } | null>(null)
  const [picky, setPicky] = useState(initialPicky)
  const [scope, setScope] = useState<'all' | 'paragraph-range'>('all')
  const [startParagraph, setStartParagraph] = useState(0)
  const [endParagraph, setEndParagraph] = useState(-1)

  // WS state
  const [running, setRunning] = useState<RunningMode>(false)
  const [suggestion, setSuggestion] = useState<SuggestionState | null>(null)
  const [stats, setStats] = useState<
    { accepted: number; rejected: number; ignored: number; applied: number } | null
  >(null)
  const [progress, setProgress] = useState<{ current: number; total: number } | null>(
    null,
  )
  const [status, setStatus] = useState<string>(
    'Configurer les options et cliquer « Lancer ».',
  )
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  // Lot 2 : historique local des suggestions + curseur de navigation.
  // cursor = -1 => on regarde la suggestion ACTUELLE (live).
  // cursor >= 0 => on regarde history[cursor] en lecture seule.
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [historyCursor, setHistoryCursor] = useState<number>(-1)

  // U2 (v0.16) : chronomètre de session (démarre avec une session interactive,
  // figé à la fin) et demande d'édition par la touche `e`.
  const [sessionStartedAt, setSessionStartedAt] = useState<number | null>(null)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [editRequest, setEditRequest] = useState(0)

  // Lot 4 : recompile auto apres N corrections acceptees.
  const [autoRecompile, setAutoRecompile] = useState(false)
  const [recompileEvery, setRecompileEvery] = useState(10)
  const acceptedSinceLastCompile = useRef(0)
  // Etat miroir pour l'affichage du badge (refs ne re-rendent pas).
  const [acceptedCount, setAcceptedCount] = useState(0)

  // v0.5.4 : decisions en attente (mode batch). Chaque accept (y compris
  // edit) est ajoute ici. L'utilisateur peut reviser puis appliquer en
  // ouvrant la modale ReviewModal. Le serveur ne fait `apply` qu'apres
  // reception du `apply_batch`.
  const [pendingDecisions, setPendingDecisions] = useState<PendingDecision[]>([])
  const [reviewOpen, setReviewOpen] = useState(false)

  const wsRef = useRef<WebSocket | null>(null)
  // Ref vers handleRecompile pour eviter une dep circulaire dans sendDecision.
  const handleRecompileRef = useRef<() => void>(() => {})

  // Charge le source au montage
  useEffect(() => {
    if (!slug || !file) return
    fetchFileRaw(slug, file)
      .then(setSource)
      .catch((e: Error) => setErrorMsg(`Erreur chargement source : ${e.message}`))
  }, [slug, file])

  const handleSaveSource = useCallback(
    async (newContent: string) => {
      if (!slug || !file) return
      setSaving(true)
      try {
        await writeFileRaw(slug, file, newContent)
        setSource(newContent)
        toast.success('Source sauvegardé')
        // v0.9 (F1) : si une session tourne, on demande au serveur de
        // recharger le source sans perdre les controls (providers, scope,
        // picky). Le serveur flush ce qui a deja ete accepte (mode legacy)
        // puis redemarre iter_suggestions sur le nouveau contenu. Le client
        // reset son etat de suggestions mais conserve les controls.
        const ws = wsRef.current
        if (running !== false && ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'reload_source' } as ClientMsg))
          setSuggestion(null)
          setHistory([])
          setHistoryCursor(-1)
          setPendingDecisions([])
          setStatus('Source rechargé, session redémarrée…')
        }
      } catch (e) {
        setErrorMsg(`Erreur sauvegarde : ${(e as Error).message}`)
        toast.error(`Erreur sauvegarde : ${(e as Error).message}`)
      } finally {
        setSaving(false)
      }
    },
    [slug, file, running, toast],
  )

  // U3 : reformulation de la selection — appel LLM puis modale de validation.
  const handleReformulateSelection = useCallback(
    async (text: string) => {
      if (!slug) return
      setReformulateState({ original: text, status: 'loading' })
      try {
        const r = await reformulateText(
          slug,
          text,
          llmModel.trim() || undefined,
          llmBaseUrl.trim() || undefined,
        )
        if (r.ok && r.proposal) {
          setReformulateState({ original: text, status: 'done', proposal: r.proposal })
        } else {
          setReformulateState({
            original: text,
            status: 'error',
            message: r.message ?? 'Proposition refusée.',
          })
        }
      } catch (e) {
        setReformulateState({
          original: text,
          status: 'error',
          message: (e as Error).message,
        })
      }
    },
    [slug, llmModel, llmBaseUrl],
  )

  const handleReplaceReformulated = useCallback(() => {
    if (!reformulateState?.proposal) return
    const { original, proposal } = reformulateState
    const occurrences = source.split(original).length - 1
    if (occurrences !== 1) {
      setReformulateState({
        original,
        status: 'error',
        proposal,
        message:
          occurrences === 0
            ? 'Sélection introuvable dans le source (modifié entre-temps ?).'
            : `Sélection présente ${occurrences} fois — étendre la sélection pour la rendre unique.`,
      })
      return
    }
    void handleSaveSource(source.replace(original, proposal))
    setReformulateState(null)
  }, [reformulateState, source, handleSaveSource])

  /**
   * v0.5.3 : flush mid-session des corrections acceptees.
   * Le serveur applique puis ferme la session ; on recharge le source.
   */
  const handleSaveNow = useCallback(() => {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) return
    ws.send(JSON.stringify({ type: 'save_now' } as ClientMsg))
  }, [])

  /**
   * Lance une session WebSocket de correction.
   * Mode 'interactive' = serveur attend une decision pour chaque suggestion.
   * Mode 'prescan' = serveur envoie toutes les suggestions sans interaction.
   */
  const startSession = useCallback(
    (mode: 'interactive' | 'prescan', modeOverride?: CorrectionModeId) => {
      if (!slug || !file) return
      const effectiveMode = modeOverride ?? correctionMode
      // Reset etat de session
      setSuggestion(null)
      setStats(null)
      setErrorMsg(null)
      setProgress(null)
      setHistory([])
      setHistoryCursor(-1)
      setPendingDecisions([])
      setReviewOpen(false)
      setDeadProviders([])
      setLlmStream('')
      acceptedSinceLastCompile.current = 0
      setAcceptedCount(0)
      setStatus(mode === 'prescan' ? 'Analyse en cours…' : 'Connexion…')

      const url = buildCorrectWsUrl({
        slug,
        file,
        providers: selectedProviders.join(','),
        mode: effectiveMode,
        picky,
        llmModel: llmModel.trim() || undefined,
        llmBaseUrl: llmBaseUrl.trim() || undefined,
        startParagraph: scope === 'paragraph-range' ? startParagraph : undefined,
        endParagraph: scope === 'paragraph-range' ? endParagraph : undefined,
        prescan: mode === 'prescan',
      })
      const ws = new WebSocket(url)
      wsRef.current = ws
      setRunning(mode)

      ws.onopen = () =>
        setStatus(
          mode === 'prescan'
            ? 'Connecté, scan complet en cours…'
            : 'Connecté, attente de la première suggestion…',
        )
      ws.onmessage = (ev) => {
        const msg: ServerMsg = JSON.parse(ev.data)
        if (msg.type === 'ready') {
          setProgress({ current: 0, total: msg.n_paragraphs })
          setStatus(
            mode === 'prescan'
              ? `Analyse de ${msg.n_paragraphs} paragraphes…`
              : `${msg.n_paragraphs} paragraphes à analyser`,
          )
        } else if (msg.type === 'progress') {
          // v0.9.1 : avancement de l'analyse independant des suggestions.
          // Permet d'animer le compteur meme sur des paragraphes silencieux.
          setProgress({ current: msg.current, total: msg.total })
        } else if (msg.type === 'provider_status') {
          // C3 : un provider a ete desactive en cours de session (ex. Ollama
          // injoignable). On cumule pour l'indicateur des controles.
          setDeadProviders((prev) =>
            Array.from(new Set([...prev, ...msg.dead])),
          )
        } else if (msg.type === 'llm_chunk') {
          // M7 : generation LLM au fil de l'eau (borne pour eviter un state
          // geant sur les tres longs paragraphes).
          setLlmStream((prev) => (prev + msg.text).slice(-1500))
        } else if (msg.type === 'suggestion') {
          setLlmStream('') // M7 : la suggestion est arrivee, fin du stream
          const newSugg: SuggestionState = {
            session_id: msg.session_id,
            paragraph_start: msg.paragraph_start,
            paragraph_end: msg.paragraph_end,
            paragraph_text: msg.paragraph_text,
            original: msg.original,
            replacements: msg.replacements,
            message: msg.message,
            provider: msg.provider,
          }
          // Pousse dans l'historique en "pending"
          setHistory((h) => [...h, { suggestion: newSugg, decision: 'pending' }])
          if (mode === 'interactive') {
            // En mode interactif on affiche la suggestion courante.
            setSuggestion(newSugg)
            setHistoryCursor(-1)
          }
          // En mode prescan : on accumule, on n'affiche aucune suggestion
          // active (le panneau central reste en mode "scan").
        } else if (msg.type === 'done') {
          setStats(msg.stats)
          setSuggestion(null)
          setRunning(false)
          setReviewOpen(false)
          if (mode === 'prescan') {
            setStatus(
              `Analyse terminée — ${msg.stats.ignored} suggestion(s) détectée(s). Lance « Lancer la correction » pour les traiter.`,
            )
          } else {
            const applied = msg.stats.applied
            setStatus(`Session terminée — ${applied} correction(s) écrite(s).`)
            // Recharge le source apres ecriture.
            if (applied > 0 && slug && file) {
              fetchFileRaw(slug, file)
                .then(setSource)
                .catch((e: Error) =>
                  setErrorMsg(`Erreur rechargement source : ${e.message}`),
                )
            }
            // C4 : si une file de passes est active, enchaine la suivante.
            const pr = passRunRef.current
            if (pr) {
              const doneIndex = pr.index
              pr.applied[doneIndex] = applied
              setPassUi((ui) =>
                ui
                  ? {
                      ...ui,
                      applied: ui.applied.map((a, i) =>
                        i === doneIndex ? applied : a,
                      ),
                    }
                  : ui,
              )
              const next = doneIndex + 1
              if (next < pr.modes.length) {
                pr.index = next
                setPassUi((ui) => (ui ? { ...ui, index: next } : ui))
                const nextMode = pr.modes[next]
                setStatus(
                  `Passe ${doneIndex + 1} terminée. Passe ${next + 1}/${pr.modes.length}…`,
                )
                // Petit delai : laisse le WS precedent se fermer proprement.
                window.setTimeout(
                  () => startSessionRef.current('interactive', nextMode),
                  250,
                )
              } else {
                const total = pr.applied.reduce((a, b) => a + b, 0)
                passRunRef.current = null
                setStatus(
                  `Passes terminées — ${total} correction(s) sur ${pr.modes.length} passe(s).`,
                )
              }
            }
          }
        } else if (msg.type === 'await_batch') {
          // v0.5.4 : le serveur a fini d'iterer ; il attend apply_batch.
          // On ouvre la modale de revision automatiquement s'il y a des
          // accepts a appliquer.
          setSuggestion(null)
          setPendingDecisions((arr) => {
            if (arr.filter((it) => it.action === 'accept').length > 0) {
              setReviewOpen(true)
              setStatus('Analyse terminée. Réviser les corrections avant écriture.')
            } else {
              // Rien a appliquer : on envoie immediatement un apply_batch vide
              // pour que le serveur ferme proprement.
              const ws = wsRef.current
              if (ws && ws.readyState === WebSocket.OPEN) {
                ws.send(
                  JSON.stringify({ type: 'apply_batch', decisions: [] }),
                )
              }
              setStatus('Analyse terminée — aucune correction acceptée.')
            }
            return arr
          })
        } else if (msg.type === 'saved') {
          // v0.5.3 : flush mid-session. La session est fermee cote serveur.
          setStatus(
            `${msg.applied} correction(s) ecrite(s). Re-lancer pour continuer.`,
          )
          setSuggestion(null)
          setRunning(false)
          // Recharge le source depuis le disque (les positions ont change).
          if (slug && file) {
            fetchFileRaw(slug, file)
              .then(setSource)
              .catch((e: Error) =>
                setErrorMsg(`Erreur rechargement source : ${e.message}`),
              )
          }
        } else if (msg.type === 'error') {
          setErrorMsg(msg.message)
          setRunning(false)
        }
      }
      ws.onerror = () => {
        setErrorMsg('Erreur de connexion WebSocket')
        setRunning(false)
      }
      ws.onclose = () => {
        setRunning(false)
      }
    },
    [slug, file, selectedProviders, correctionMode, llmModel, llmBaseUrl, picky, scope, startParagraph, endParagraph],
  )

  // C4 : ref miroir pour relancer la passe suivante depuis le handler 'done'
  // sans capturer une version perimee de startSession.
  const startSessionRef = useRef(startSession)
  startSessionRef.current = startSession

  const clearPasses = useCallback(() => {
    passRunRef.current = null
    setPassUi(null)
  }, [])

  const startCorrection = useCallback(() => {
    clearPasses()
    startSession('interactive')
  }, [startSession, clearPasses])
  const startPrescan = useCallback(() => {
    clearPasses()
    startSession('prescan')
  }, [startSession, clearPasses])

  // C4 : enchaine les passes cochees dans l'ordre de PASS_SEQUENCE.
  const startPasses = useCallback(() => {
    if (!slug || !file) return
    const modes = PASS_SEQUENCE.filter((m) => enabledPasses[m])
    if (modes.length === 0) return
    passRunRef.current = { modes, index: 0, applied: modes.map(() => 0) }
    setPassUi({ modes, index: 0, applied: modes.map(() => null) })
    startSession('interactive', modes[0])
  }, [slug, file, enabledPasses, startSession])

  const togglePass = useCallback((m: CorrectionModeId) => {
    setEnabledPasses((prev) => ({ ...prev, [m]: !prev[m] }))
  }, [])

  const handleResetDecisions = useCallback(async () => {
    if (!slug) return
    const ok = await confirm({
      title: 'Oublier les rejets ?',
      message: (
        <>
          Supprime <code>.latex-correct/decisions.json</code>. Les suggestions déjà rejetées pourront à nouveau
          apparaître.
        </>
      ),
      confirmLabel: 'Supprimer',
      danger: true,
    })
    if (!ok) return
    try {
      const r = await resetDecisions(slug)
      setStatus(
        r.status === 'ok'
          ? `Decisions effacees (${r.bytes_removed ?? 0} octets)`
          : 'Aucune decision a effacer',
      )
      setErrorMsg(null)
    } catch (e) {
      setErrorMsg(`Erreur reset : ${(e as Error).message}`)
    }
  }, [slug, confirm])

  const stopCorrection = useCallback(() => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'quit' } as ClientMsg))
    }
    ws?.close()
    setRunning(false)
  }, [])

  // Cleanup au demontage
  useEffect(() => {
    return () => {
      wsRef.current?.close()
    }
  }, [])

  const sendDecision = useCallback(
    (d: Decision) => {
      const ws = wsRef.current
      if (!ws || ws.readyState !== WebSocket.OPEN) return
      // Mode historique : on n'envoie rien au serveur (lecture seule).
      if (historyCursor >= 0) return

      // v0.5.4 : mode batch. On envoie une "decision" provisoire au serveur
      // (qui memorise sans appliquer) et on stocke localement la decision
      // pour la modale de revision finale.
      const currentSuggestion = suggestion
      if (d.type === 'quit') {
        const msg: ClientMsg = { type: 'quit' }
        ws.send(JSON.stringify(msg))
      } else if (currentSuggestion) {
        const sid = currentSuggestion.session_id
        if (d.type === 'accept') {
          const msg: ClientMsg = {
            type: 'decision',
            session_id: sid,
            decision: 'accept',
            index: d.index,
          }
          ws.send(JSON.stringify(msg))
          setPendingDecisions((arr) => [
            ...arr,
            {
              sessionId: sid,
              suggestion: currentSuggestion,
              action: 'accept',
              index: d.index,
            },
          ])
        } else if (d.type === 'edit') {
          const msg: ClientMsg = {
            type: 'decision',
            session_id: sid,
            decision: 'accept',
            text: d.text,
          }
          ws.send(JSON.stringify(msg))
          setPendingDecisions((arr) => [
            ...arr,
            {
              sessionId: sid,
              suggestion: currentSuggestion,
              action: 'accept',
              customText: d.text,
            },
          ])
        } else if (d.type === 'reject') {
          const msg: ClientMsg = {
            type: 'decision',
            session_id: sid,
            decision: 'reject',
          }
          ws.send(JSON.stringify(msg))
          setPendingDecisions((arr) => [
            ...arr,
            {
              sessionId: sid,
              suggestion: currentSuggestion,
              action: 'reject',
            },
          ])
        } else if (d.type === 'ignore') {
          const msg: ClientMsg = {
            type: 'decision',
            session_id: sid,
            decision: 'ignore',
          }
          ws.send(JSON.stringify(msg))
          // Pas memorise dans pendingDecisions (rien a appliquer).
        }
      }

      // v0.9.1 : progress.current vient maintenant du serveur (event
      // 'progress' emis a chaque paragraphe analyse). On ne le surcharge
      // plus avec `seen` (nombre de suggestions vues), qui etait moins
      // informatif sur de longs segments sans erreur.

      // Marque le dernier item de l'historique avec la decision prise.
      if (d.type === 'accept' || d.type === 'reject' || d.type === 'ignore') {
        setHistory((h) => {
          const last = h.length - 1
          const lastItem = h[last]
          if (!lastItem) return h
          const copy = [...h]
          copy[last] = {
            suggestion: lastItem.suggestion,
            decision:
              d.type === 'accept'
                ? 'accept'
                : d.type === 'reject'
                  ? 'reject'
                  : 'ignore',
            acceptedIndex: d.type === 'accept' ? d.index : undefined,
          }
          return copy
        })
      }

      // Lot 4 : compte les acceptes et declenche le recompile auto.
      // Note : en mode batch, "accepte" = decision provisoire ; le recompile
      // PDF n'a pas grand sens tant que le fichier n'est pas reecrit. On
      // garde quand meme la mecanique pour l'instant ; un futur lot pourra
      // declencher au moment de l'apply_batch.
      if (d.type === 'accept') {
        acceptedSinceLastCompile.current += 1
        if (
          autoRecompile &&
          acceptedSinceLastCompile.current >= recompileEvery
        ) {
          acceptedSinceLastCompile.current = 0
          setAcceptedCount(0)
          handleRecompileRef.current()
        } else {
          setAcceptedCount(acceptedSinceLastCompile.current)
        }
      }
    },
    [historyCursor, autoRecompile, recompileEvery, suggestion],
  )

  /** v0.5.4 : ouvre la modale de revision. */
  const openReview = useCallback(() => {
    setReviewOpen(true)
  }, [])

  /** v0.5.4 : envoie le batch final au serveur. */
  const handleValidate = useCallback((final: PendingDecision[]) => {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setReviewOpen(false)
      return
    }
    const msg: ClientMsg = {
      type: 'apply_batch',
      decisions: final.map((it) => ({
        session_id: it.sessionId,
        action: it.disabled
          ? 'skip'
          : it.action === 'accept'
            ? 'accept'
            : it.action === 'reject'
              ? 'reject'
              : 'skip',
        index: it.index,
        custom_text: it.customText,
      })),
    }
    ws.send(JSON.stringify(msg))
    setReviewOpen(false)
    setStatus('Application des corrections en cours…')
    // Le serveur enverra `done` (gere dans onmessage), puis fermera.
  }, [])

  // Navigation manuelle dans l'historique.
  const goPrevious = useCallback(() => {
    setHistoryCursor((c) => {
      // cursor = -1 (live) => recule sur history[length-2] si dispo
      // sinon on recule simplement de 1
      if (c === -1) return Math.max(0, history.length - 2)
      return Math.max(0, c - 1)
    })
  }, [history.length])

  const goNext = useCallback(() => {
    // Si on est en mode historique strict (< dernier), on avance dans l'historique.
    // Si on est sur le DERNIER item de l'historique et qu'on a une suggestion live,
    // on repasse en mode live.
    // Si on est deja live et que le WS tourne, "Suivant" = ignorer la suggestion.
    setHistoryCursor((c) => {
      if (c === -1) {
        // deja live => ignore la suggestion courante (delegue au sendDecision)
        return c
      }
      if (c >= history.length - 1) {
        return -1 // retour en mode live
      }
      return c + 1
    })
  }, [history.length])

  const handleNext = useCallback(() => {
    if (historyCursor === -1) {
      // mode live : "Suivant" = ignore la suggestion courante
      sendDecision({ type: 'ignore' })
    } else {
      goNext()
    }
  }, [historyCursor, goNext, sendDecision])

  // Suggestion affichee selon le mode (live ou historique).
  const displayedSuggestion: SuggestionState | null =
    historyCursor >= 0 ? history[historyCursor]?.suggestion ?? null : suggestion
  const displayedDecision: 'accept' | 'reject' | 'ignore' | 'pending' =
    historyCursor >= 0 ? history[historyCursor]?.decision ?? 'pending' : 'pending'
  const isHistoryMode = historyCursor >= 0

  const canGoPrevious = history.length > 0 && (historyCursor === -1 || historyCursor > 0)
  // canGoNext : on peut toujours avancer si on est en mode historique (jusqu'au live),
  // ou en mode live si on a une suggestion (ignore = suivant).
  const canGoNext = isHistoryMode
    ? historyCursor <= history.length - 1
    : Boolean(suggestion) && running === 'interactive'

  // Indice affiche : "3 / 12" => en historique on montre cursor+1,
  // en mode live on montre history.length (suggestion courante = derniere)
  const historyCursorDisplay = isHistoryMode ? historyCursor + 1 : history.length

  // Lot 1 : raccourcis clavier (a/r/i/q/1-9), uniquement quand une suggestion
  // est affichee et que le focus n'est pas dans un input/textarea.
  useEffect(() => {
    // Raccourcis clavier desactives en mode prescan (rien a valider).
    if (!suggestion || running !== 'interactive') return
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.metaKey || e.ctrlKey || e.altKey) return

      if (e.key === 'a') {
        sendDecision({ type: 'accept', index: 0 })
        e.preventDefault()
      } else if (e.key === 'r') {
        sendDecision({ type: 'reject' })
        e.preventDefault()
      } else if (e.key === 'i') {
        sendDecision({ type: 'ignore' })
        e.preventDefault()
      } else if (e.key === 'q') {
        stopCorrection()
        e.preventDefault()
      } else if (e.key === 'e') {
        // U2 : ouvre l'édition de la suggestion courante
        if (!isHistoryMode) {
          setEditRequest((n) => n + 1)
          e.preventDefault()
        }
      } else if (e.key === 'ArrowLeft') {
        if (canGoPrevious) {
          goPrevious()
          e.preventDefault()
        }
      } else if (e.key === 'ArrowRight') {
        // U2 : en mode historique seulement (en direct, → ignorerait la suggestion).
        if (isHistoryMode && canGoNext) {
          goNext()
          e.preventDefault()
        }
      } else if (/^[1-9]$/.test(e.key)) {
        const idx = parseInt(e.key, 10) - 1
        if (idx < suggestion.replacements.length) {
          sendDecision({ type: 'accept', index: idx })
          e.preventDefault()
        }
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [suggestion, running, sendDecision, stopCorrection, isHistoryMode, canGoPrevious, canGoNext, goPrevious, goNext])

  // U2 : chronomètre de session.
  useEffect(() => {
    if (running === 'interactive') {
      const t0 = Date.now()
      setSessionStartedAt(t0)
      setElapsedSec(0)
      const id = window.setInterval(() => setElapsedSec(Math.floor((Date.now() - t0) / 1000)), 1000)
      return () => window.clearInterval(id)
    }
    return undefined
  }, [running])

  // U2 : compteurs de la session dérivés de l'historique.
  const sessionStats = useMemo(() => {
    if (sessionStartedAt === null) return undefined
    let accepted = 0
    let rejected = 0
    let ignored = 0
    for (const h of history) {
      if (h.decision === 'accept') accepted++
      else if (h.decision === 'reject') rejected++
      else if (h.decision === 'ignore') ignored++
    }
    return { accepted, rejected, ignored, elapsedSec }
  }, [history, elapsedSec, sessionStartedAt])

  // U2 : contexte étendu (≈ 300 caractères de source avant / après le
  // paragraphe, coupés à une limite de ligne).
  const paragraphContext = useMemo(() => {
    if (!displayedSuggestion || !source) return undefined
    const CTX = 300
    const { paragraph_start: ps, paragraph_end: pe } = displayedSuggestion
    if (ps < 0 || pe > source.length || ps > pe) return undefined
    // Coupe à une limite de ligne quand elle laisse au moins la moitié de la
    // fenêtre ; sinon (ligne très longue) on coupe en plein texte avec « … ».
    let before = source.slice(Math.max(0, ps - CTX), ps)
    const nl = before.indexOf('\n')
    if (ps - CTX > 0) before = nl >= 0 && nl < CTX / 2 ? before.slice(nl + 1) : '…' + before
    let after = source.slice(pe, Math.min(source.length, pe + CTX))
    const nlAfter = after.lastIndexOf('\n')
    if (pe + CTX < source.length) after = nlAfter > CTX / 2 ? after.slice(0, nlAfter) : after + '…'
    before = before.trim()
    after = after.trim()
    if (before === '…') before = ''
    if (after === '…') after = ''
    if (!before && !after) return undefined
    return { before, after }
  }, [displayedSuggestion, source])

  const pdfRelPath = useMemo(
    () => (file ? file.replace(/\.tex$/, '.pdf') : null),
    [file],
  )
  const pdfMainUrl = slug && pdfRelPath ? pdfUrl(slug, pdfRelPath) : null

  // v0.9 : preview chapitre. Si chapterPreview est set, on l'affiche a la
  // place du PDF principal. Le bouton 'Preview ce chapitre' POST sur
  // /compile-chapter avec le .tex courant.
  const [chapterPreview, setChapterPreview] = useState<{
    url: string
    chapter: string
  } | null>(null)
  const [chapterCompiling, setChapterCompiling] = useState(false)
  const [chapterError, setChapterError] = useState<string | null>(null)

  const handlePreviewChapter = useCallback(async () => {
    if (!slug || !file) return
    setChapterCompiling(true)
    setChapterError(null)
    try {
      const r = await compileChapter(slug, { chapter: file })
      if (r.pdf_url) {
        // ?t=now pour casser le cache du <embed> sur le meme path
        setChapterPreview({ url: `${r.pdf_url}?t=${Date.now()}`, chapter: file })
      } else {
        setChapterError(
          `Echec compilation chapitre (exit ${r.return_code}). Logs :\n${r.log_tail}`,
        )
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e)
      setChapterError(msg)
    } finally {
      setChapterCompiling(false)
    }
  }, [slug, file])

  // a chaque changement de fichier, on quitte automatiquement le mode preview
  useEffect(() => {
    setChapterPreview(null)
    setChapterError(null)
  }, [file])

  const pdfFullUrl = chapterPreview?.url ?? pdfMainUrl

  const compile = useCompile()
  const handleRecompile = useCallback(() => {
    if (!slug) return
    compile.mutate({ slug })
  }, [compile, slug])

  // Lot 4 : garde handleRecompileRef a jour pour eviter la dep circulaire.
  useEffect(() => {
    handleRecompileRef.current = handleRecompile
  }, [handleRecompile])

  // v0.5.2 Lot 3 : toutes les suggestions detectees (pour soulignement source).
  const allSuggestions: SuggestionMark[] = useMemo(
    () =>
      history.map((h, i) => ({
        offset: h.suggestion.paragraph_start,
        length: h.suggestion.paragraph_end - h.suggestion.paragraph_start,
        decision: h.decision,
        index: i,
      })),
    [history],
  )

  if (!slug || !file) {
    return (
      <div className="p-8 text-red-600">
        Paramètres manquants : <code>slug</code> ou <code>file</code>.
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div className="px-4 py-2 border-b border-slate-200 bg-white flex items-center gap-3 text-sm shrink-0">
        <Link to={`/projects/${slug}`} className="text-blue-600 hover:underline">
          ← {slug}
        </Link>
        <span className="text-slate-400">/</span>
        <span className="font-mono">{file}</span>
        <div className="ml-auto flex items-center gap-2">
          {chapterPreview && (
            <>
              <span
                className="text-[11px] px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200"
                title={`PDF preview du chapitre ${chapterPreview.chapter}`}
              >
                📄 Preview chapitre
              </span>
              <button
                type="button"
                className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-slate-200"
                onClick={() => setChapterPreview(null)}
              >
                ↩ PDF complet
              </button>
            </>
          )}
          <button
            type="button"
            disabled={chapterCompiling || !file}
            onClick={handlePreviewChapter}
            className={
              'text-xs px-2 py-1 rounded ' +
              (chapterCompiling
                ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                : 'bg-blue-600 text-white hover:bg-blue-700')
            }
            title="Compile uniquement ce chapitre via un wrapper LaTeX (rapide)"
          >
            {chapterCompiling ? 'Compilation…' : '📄 Preview ce chapitre'}
          </button>
        </div>
      </div>
      {chapterError && (
        <div className="px-4 py-2 text-xs text-red-700 bg-red-50 border-b border-red-200 shrink-0 whitespace-pre-wrap font-mono max-h-32 overflow-y-auto">
          {chapterError}
        </div>
      )}

      <CorrectionControls
        selectedProviders={selectedProviders}
        onProvidersChange={setSelectedProviders}
        correctionMode={correctionMode}
        onCorrectionModeChange={setCorrectionMode}
        llmModel={llmModel}
        onLlmModelChange={setLlmModel}
        availableModels={availableModels}
        llmBaseUrl={llmBaseUrl}
        onLlmBaseUrlChange={setLlmBaseUrl}
        deadProviders={deadProviders}
        picky={picky}
        onPickyChange={setPicky}
        scope={scope}
        onScopeChange={setScope}
        startParagraph={startParagraph}
        onStartParagraphChange={setStartParagraph}
        endParagraph={endParagraph}
        onEndParagraphChange={setEndParagraph}
        running={running}
        onStart={startCorrection}
        onStartPrescan={startPrescan}
        onStop={stopCorrection}
        onSaveNow={handleSaveNow}
        onReview={openReview}
        pendingCount={pendingDecisions.filter((it) => it.action === 'accept').length}
        autoRecompile={autoRecompile}
        onAutoRecompileChange={setAutoRecompile}
        recompileEvery={recompileEvery}
        onRecompileEveryChange={setRecompileEvery}
        onResetDecisions={handleResetDecisions}
      />

      <MultiPassPanel
        enabled={enabledPasses}
        onToggle={togglePass}
        onRun={startPasses}
        running={running !== false}
        passUi={passUi}
      />

      <div className="flex-1 min-h-0 grid grid-cols-3 divide-x divide-slate-200 overflow-hidden">
        <div className="flex h-full min-h-0">
          <div className="flex-1 min-w-0">
            <SourcePane
              slug={slug}
              file={file}
              source={source}
              paragraphStart={
                displayedSuggestion?.paragraph_start ?? deepLink?.start
              }
              paragraphLen={
                displayedSuggestion
                  ? displayedSuggestion.paragraph_end -
                    displayedSuggestion.paragraph_start
                  : (deepLink?.len ?? 0)
              }
              errorStart={
                displayedSuggestion
                  ? displayedSuggestion.paragraph_start +
                    Math.max(
                      0,
                      displayedSuggestion.paragraph_text.indexOf(
                        displayedSuggestion.original,
                      ),
                    )
                  : undefined
              }
              errorLen={displayedSuggestion?.original.length}
              editable={true}
              sessionRunning={running !== false}
              onSave={handleSaveSource}
              onReformulateSelection={handleReformulateSelection}
              saving={saving}
              allSuggestions={allSuggestions}
              onSuggestionClick={(i) => setHistoryCursor(i)}
            />
          </div>
          <SourceMinimap
            source={source}
            marks={history.map((h, i) => ({
              offset: h.suggestion.paragraph_start,
              decision: h.decision,
              index: i,
            }))}
            currentOffset={displayedSuggestion?.paragraph_start}
            onMarkClick={(i) => setHistoryCursor(i)}
          />
        </div>
        <CorrectionPane
          suggestion={displayedSuggestion}
          progress={progress ? { current: progress.current, total: progress.total } : undefined}
          status={status}
          llmStream={llmStream || undefined}
          stats={stats}
          errorMsg={errorMsg}
          onDecision={sendDecision}
          historyMode={isHistoryMode}
          historyDecision={displayedDecision}
          onPrevious={goPrevious}
          onNext={handleNext}
          canGoPrevious={canGoPrevious}
          canGoNext={canGoNext}
          historyPosition={historyCursorDisplay}
          historyTotal={history.length}
          context={paragraphContext}
          sessionStats={sessionStats}
          editRequest={editRequest}
          autoRecompileBadge={
            autoRecompile && running === 'interactive'
              ? { current: acceptedCount, every: recompileEvery }
              : null
          }
          otherProviders={
            displayedSuggestion
              ? Array.from(
                  new Set(
                    history
                      .filter(
                        (h) =>
                          h.suggestion.paragraph_start ===
                            displayedSuggestion.paragraph_start &&
                          h.suggestion.paragraph_end ===
                            displayedSuggestion.paragraph_end &&
                          h.suggestion.provider !== displayedSuggestion.provider,
                      )
                      .map((h) => h.suggestion.provider),
                  ),
                )
              : undefined
          }
        />
        <PdfPane
          url={pdfFullUrl}
          onRecompile={handleRecompile}
          recompiling={compile.isPending}
          streamSlug={slug}
        />
      </div>

      <ReviewModal
        pending={pendingDecisions}
        open={reviewOpen}
        onClose={() => setReviewOpen(false)}
        onValidate={handleValidate}
      />

      {/* U3 : modale de reformulation de la selection */}
      {reformulateState && (
        <ReformulateModal
          state={reformulateState}
          modelLabel={llmModel.trim() || 'modèle par défaut'}
          onReplace={handleReplaceReformulated}
          onRetry={() => void handleReformulateSelection(reformulateState.original)}
          onClose={() => setReformulateState(null)}
        />
      )}
    </div>
  )
}
