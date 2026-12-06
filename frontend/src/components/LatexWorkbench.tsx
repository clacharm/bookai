import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { LatexEditor, type LatexEditorHandle, type SpellStatus } from './LatexEditor'
import { CommandPalette } from './CommandPalette'
import { EditorPreview } from './EditorPreview'
import type { LatexContext } from '../lib/latexContext'
import { macrosFromCommands } from '../lib/katexPreview'
import { InsertMenu } from './InsertMenu'
import { CODE_DEFINERS } from '../lib/latexStructure'
import { useLatexCommands } from '../hooks/useLatexCommands'
import { useToast } from '../hooks/useToast'
import { fetchAllowlist, putAllowlist, spellcheckText, type SpellEngine } from '../lib/api'

/** I8 (v0.16) : éditeur LaTeX + palette des commandes du style, côte à côte.
 *  `slug` charge les commandes du livre ; `shared` celles de `_shared/` (page
 *  Bibliothèque partagée). La palette se replie, l'état est mémorisé. */

interface Props {
  value: string
  onChange: (value: string) => void
  /** Ctrl-S / Cmd-S. */
  onSave?: () => void
  slug?: string
  shared?: boolean
  readOnly?: boolean
  autoFocus?: boolean
  className?: string
  /** I8b : chemin (relatif au livre) du `.tex` édité → vérification
   *  orthographique en ligne du texte hors LaTeX. Absent = pas de vérification. */
  spellcheckPath?: string
  /** I4 : ligne (1-based) à afficher à l'ouverture (lien depuis la recherche). */
  initialLine?: number
  /** Contrôle en direct des accolades, \begin/\end et formules (fichiers .tex). */
  checkStructure?: boolean
  /** Volet étroit (lecteur) : barre d'outils sans l'aide, palette repliée par défaut
   *  (préférence distincte de celle de l'éditeur pleine page). */
  compact?: boolean
  /** Synchronisation avec le PDF (voir LatexEditor). */
  onCursorLine?: (line: number) => void
  onViewLine?: (line: number) => void
  /** Ligne à montrer (synchronisation) ; `nonce` permet de redemander la même ligne. */
  reveal?: { line: number; select: boolean; nonce: number } | null
}

const PALETTE_KEY = 'bookai.latex.palette'
const SPELL_KEY = 'bookai.latex.spell'
const ENGINE_KEY = 'bookai.latex.spell.engine'
const PREVIEW_KEY = 'bookai.latex.preview'

function readEngine(): SpellEngine {
  try {
    return localStorage.getItem(ENGINE_KEY) === 'languagetool' ? 'languagetool' : 'hunspell'
  } catch {
    return 'hunspell'
  }
}

function readPref(key: string): boolean {
  try {
    return localStorage.getItem(key) !== 'off'
  } catch {
    return true
  }
}

/** Préférence désactivée par défaut (seul « on » l'active). */
function readFlagOff(key: string): boolean {
  try {
    return localStorage.getItem(key) === 'on'
  } catch {
    return false
  }
}

function writePref(key: string, on: boolean) {
  try {
    localStorage.setItem(key, on ? 'on' : 'off')
  } catch {
    /* stockage indisponible : on garde l'état en mémoire */
  }
}

function spellLabel(s: SpellStatus): string {
  switch (s.state) {
    case 'running':
      return 'vérification…'
    case 'ok':
      return s.n === 0 ? 'aucune faute' : `${s.n} faute${s.n > 1 ? 's' : ''}`
    case 'error':
      return s.message
    default:
      return ''
  }
}

export function LatexWorkbench({
  value,
  onChange,
  onSave,
  slug,
  shared = false,
  readOnly,
  autoFocus,
  initialLine,
  className,
  spellcheckPath,
  checkStructure = false,
  compact = false,
  onCursorLine,
  onViewLine,
  reveal,
}: Props) {
  const editorRef = useRef<LatexEditorHandle>(null)

  // I4 : positionnement initial (après création de la vue).
  useEffect(() => {
    if (!initialLine) return
    const t = window.setTimeout(() => editorRef.current?.goToLine(initialLine), 0)
    return () => window.clearTimeout(t)
  }, [initialLine])
  useEffect(() => {
    if (reveal) editorRef.current?.revealLine(reveal.line, reveal.select)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reveal?.nonce])
  const toast = useToast()
  const paletteKey = compact ? `${PALETTE_KEY}.compact` : PALETTE_KEY
  const [showPalette, setShowPalette] = useState(() => (compact ? readFlagOff(paletteKey) : readPref(paletteKey)))
  const [spellOn, setSpellOn] = useState(() => readPref(SPELL_KEY))
  const [engine, setEngine] = useState<SpellEngine>(readEngine)
  const [spellStatus, setSpellStatus] = useState<SpellStatus>({ state: 'idle' })
  const commandsQuery = useLatexCommands(slug, shared)
  const commands = commandsQuery.data?.commands ?? []
  // Environnements de code déclarés par le style (\lstnewenvironment, \newtcblisting…) :
  // leur contenu n'est pas soumis au contrôle des accolades.
  const structure = useMemo(
    () => (checkStructure
      ? new Set((commandsQuery.data?.commands ?? []).filter((c) => c.kind === 'environment' && CODE_DEFINERS.has(c.definer)).map((c) => c.name))
      : null),
    [checkStructure, commandsQuery.data],
  )
  const macros = useMemo(() => macrosFromCommands(commandsQuery.data?.commands ?? []), [commandsQuery.data])

  // I8d : aperçu (formule KaTeX / figure TikZ) sous le curseur.
  const [previewOn, setPreviewOn] = useState(() => readPref(PREVIEW_KEY))
  const [ctx, setCtx] = useState<LatexContext | null>(null)
  const togglePreview = () => {
    const v = !previewOn
    setPreviewOn(v)
    try {
      localStorage.setItem(PREVIEW_KEY, v ? 'on' : 'off')
    } catch {
      /* pas de stockage */
    }
  }

  const togglePalette = () => {
    setShowPalette((v) => {
      writePref(paletteKey, !v)
      return !v
    })
  }
  const toggleSpell = () => {
    setSpellOn((v) => {
      writePref(SPELL_KEY, !v)
      return !v
    })
  }

  const chooseEngine = (e: SpellEngine) => {
    setEngine(e)
    try {
      localStorage.setItem(ENGINE_KEY, e)
    } catch {
      /* stockage indisponible */
    }
  }

  const canSpell = !!slug && !!spellcheckPath && !readOnly
  const spellcheck = useMemo(
    () =>
      canSpell && spellOn
        ? (text: string) =>
            spellcheckText(slug!, spellcheckPath!, text, { engine }).then((r) => ({
              issues: r.issues,
              pending: r.pending ?? 0,
            }))
        : null,
    [canSpell, spellOn, slug, spellcheckPath, engine],
  )

  const allowWord = useCallback(
    async (word: string) => {
      if (!slug) return
      try {
        editorRef.current?.dismissWord(word)
        const cur = await fetchAllowlist(slug)
        await putAllowlist(slug, [...cur.terms, word])
        toast.success(`« ${word} » ajouté à l'allowlist du livre`)
        editorRef.current?.relint()
      } catch (e) {
        toast.error(`Allowlist : ${(e as Error).message}`)
      }
    },
    [slug, toast],
  )

  const insertText = useCallback((text: string) => {
    editorRef.current?.insertSnippet(text)
  }, [])

  return (
    <div className={'h-full min-h-0 flex flex-col ' + (className ?? '')}>
      <div className="px-3 py-1 border-b border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-[11px] text-slate-500 shrink-0">
        <span className={compact ? 'hidden' : ''}>
          <span className="font-mono">\</span> autocomplète ·{' '}
          <span className="font-mono">Ctrl-F</span> recherche
          {onSave && (
            <>
              {' '}
              · <span className="font-mono">Ctrl-S</span> enregistre
            </>
          )}
        </span>
        <span className={`flex flex-wrap items-center gap-2 ${compact ? 'ml-auto' : ''}`}>
          {!readOnly && <InsertMenu onInsertText={insertText} />}
          {canSpell && (
            <>
              {spellOn && spellStatus.state !== 'idle' && (
                <span
                  className={
                    spellStatus.state === 'error'
                      ? 'text-red-600 max-w-xs truncate'
                      : spellStatus.state === 'ok' && spellStatus.n > 0
                        ? 'text-red-600'
                        : 'text-slate-400'
                  }
                  title={spellStatus.state === 'error' ? spellStatus.message : undefined}
                >
                  {spellLabel(spellStatus)}
                </span>
              )}
              {spellOn && (
                <select
                  value={engine}
                  onChange={(e) => chooseEngine(e.target.value as SpellEngine)}
                  className="text-[11px] border border-slate-300 rounded px-1 py-0.5 bg-white text-slate-600"
                  title="Moteur : Hunspell = orthographe seule, quasi instantané ; LanguageTool = orthographe + grammaire + typographie, ~2 s par bloc de paragraphes"
                >
                  <option value="hunspell">Hunspell (rapide)</option>
                  <option value="languagetool">LanguageTool (grammaire)</option>
                </select>
              )}
              <button
                type="button"
                onClick={toggleSpell}
                className={
                  'px-2 py-0.5 rounded ' +
                  (spellOn ? 'bg-slate-800 text-white' : 'bg-white border border-slate-300 hover:bg-slate-100')
                }
                title="Vérification orthographique du texte hors LaTeX : soulignement, clic pour corriger"
              >
                🔤 Orthographe
              </button>
            </>
          )}
          <button
            type="button"
            onClick={togglePreview}
            className={
              'px-2 py-0.5 rounded ' +
              (previewOn ? 'bg-slate-800 text-white' : 'bg-white border border-slate-300 hover:bg-slate-100')
            }
            title="Aperçu sous le curseur : formule rendue par KaTeX, figure TikZ/circuit compilée avec le style du livre"
          >
            👁 Aperçu{previewOn && ctx ? (ctx.kind === 'math' ? ' ∑' : ' ✏️') : ''}
          </button>
          <button
            type="button"
            onClick={togglePalette}
            className={
              'px-2 py-0.5 rounded ' +
              (showPalette ? 'bg-slate-800 text-white' : 'bg-white border border-slate-300 hover:bg-slate-100')
            }
            title="Afficher / masquer la palette des commandes du style"
          >
            📚 Palette{commands.length > 0 ? ` (${commands.length})` : ''}
          </button>
        </span>
      </div>
      <div className="flex-1 min-h-0 flex">
        <div className="flex-1 min-w-0 min-h-0 relative">
          <LatexEditor
            ref={editorRef}
            value={value}
            onChange={onChange}
            onSave={onSave}
            readOnly={readOnly}
            commands={commands}
            autoFocus={autoFocus}
            spellcheck={spellcheck}
            onSpellStatus={setSpellStatus}
            onAllowWord={allowWord}
            onCursorContext={setCtx}
            structure={structure}
            onCursorLine={onCursorLine}
            onViewLine={onViewLine}
          />
          {previewOn && (
            <EditorPreview context={ctx} slug={shared ? undefined : slug} path={spellcheckPath} macros={macros} onClose={togglePreview} />
          )}
        </div>
        {showPalette && (
          <CommandPalette
            commands={commands}
            files={commandsQuery.data?.files}
            loading={commandsQuery.isLoading}
            error={commandsQuery.error ? (commandsQuery.error as Error).message : null}
            onInsertText={insertText}
            onClose={togglePalette}
          />
        )}
      </div>
    </div>
  )
}
