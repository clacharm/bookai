import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from 'react'
import { Compartment, EditorState, Prec } from '@codemirror/state'
import {
  EditorView,
  drawSelection,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
  rectangularSelection,
} from '@codemirror/view'
import {
  defaultKeymap,
  history,
  historyKeymap,
  indentWithTab,
} from '@codemirror/commands'
import {
  StreamLanguage,
  bracketMatching,
  defaultHighlightStyle,
  syntaxHighlighting,
} from '@codemirror/language'
import { stex } from '@codemirror/legacy-modes/mode/stex'
import { classHighlighter } from '@lezer/highlight'
import {
  autocompletion,
  closeBrackets,
  closeBracketsKeymap,
  completionKeymap,
  type Completion,
  type CompletionContext,
  type CompletionResult,
} from '@codemirror/autocomplete'
import { highlightSelectionMatches, search, searchKeymap } from '@codemirror/search'
import { forEachDiagnostic, lintGutter, lintKeymap, linter, setDiagnostics, type Diagnostic } from '@codemirror/lint'
import type { LatexCommand, SpellIssue } from '../lib/api'
import { CIRCUIT_COMPONENTS, completionSnippets } from '../lib/latexSnippets'
import { detectContext, type LatexContext } from '../lib/latexContext'
import { checkStructure } from '../lib/latexStructure'

/** I8 (v0.16) : éditeur LaTeX (CodeMirror 6) — coloration syntaxique,
 *  numéros de ligne, recherche (Ctrl-F), parenthèses/accolades fermées,
 *  autocomplétion sur `\` alimentée par les commandes du style, Ctrl-S. */

export interface LatexEditorHandle {
  /** Insère un extrait à la position du curseur (ou remplace la sélection)
   *  et place le curseur dans le premier argument / le corps. */
  insertSnippet: (snippet: string) => void
  focus: () => void
  /** Relance la vérification orthographique sans attendre une frappe. */
  relint: () => void
  /** Retire sur-le-champ les soulignements portant sur ce mot (allowlist). */
  dismissWord: (word: string) => void
  /** Place le curseur au début de la ligne (1-based) et la centre à l'écran. */
  goToLine: (line: number) => void
  /** Centre la ligne à l'écran ; `select` la sélectionne (sinon le curseur ne bouge pas). */
  revealLine: (line: number, select: boolean) => void
}

/** I8b : état de la vérification orthographique, pour la barre d'outils. */
export type SpellStatus =
  | { state: 'idle' }
  | { state: 'running' }
  | { state: 'ok'; n: number }
  | { state: 'error'; message: string }

interface Props {
  value: string
  onChange: (value: string) => void
  /** Ctrl-S / Cmd-S. */
  onSave?: () => void
  readOnly?: boolean
  /** Commandes du style : autocomplétion sur `\`. */
  commands?: LatexCommand[]
  className?: string
  autoFocus?: boolean
  /** I8d : contexte du curseur (formule, figure TikZ) pour l'aperçu, ou null. */
  onCursorContext?: (ctx: LatexContext | null) => void
  /** I8b : vérification orthographique du texte hors LaTeX. `null`/absent =
   *  désactivée. Appelée après 1,5 s sans frappe avec le document entier.
   *  `pending` > 0 : des suggestions arrivent encore, l'éditeur repasse. */
  spellcheck?: ((text: string) => Promise<{ issues: SpellIssue[]; pending: number }>) | null
  /** Contrôle de structure (accolades, \begin/\end, formules) en direct. `null`/absent
   *  = désactivé ; sinon, environnements de code du style dont le contenu est verbatim. */
  structure?: ReadonlySet<string> | null
  /** Curseur déplacé par l'utilisateur (éditeur actif) : ligne 1-based, après un court délai. */
  onCursorLine?: (line: number) => void
  /** Défilement : ligne au centre de la zone visible, après un court délai. */
  onViewLine?: (line: number) => void
  onSpellStatus?: (status: SpellStatus) => void
  /** Action « toujours accepter » sur une faute : ajoute le mot à l'allowlist. */
  onAllowWord?: (word: string) => Promise<void> | void
}

/** Commandes LaTeX usuelles proposées en complément de celles du style. */
const BUILTIN: Array<{ label: string; snippet: string; detail: string }> = [
  { label: '\\section', snippet: '\\section{}', detail: 'titre de section' },
  { label: '\\subsection', snippet: '\\subsection{}', detail: 'sous-section' },
  { label: '\\subsubsection', snippet: '\\subsubsection{}', detail: 'sous-sous-section' },
  { label: '\\chapter', snippet: '\\chapter{}', detail: 'chapitre' },
  { label: '\\textbf', snippet: '\\textbf{}', detail: 'gras' },
  { label: '\\emph', snippet: '\\emph{}', detail: 'emphase' },
  { label: '\\textit', snippet: '\\textit{}', detail: 'italique' },
  { label: '\\texttt', snippet: '\\texttt{}', detail: 'machine à écrire' },
  { label: '\\footnote', snippet: '\\footnote{}', detail: 'note de bas de page' },
  { label: '\\label', snippet: '\\label{}', detail: 'étiquette' },
  { label: '\\ref', snippet: '\\ref{}', detail: 'référence' },
  { label: '\\cite', snippet: '\\cite{}', detail: 'citation bibliographique' },
  { label: '\\url', snippet: '\\url{}', detail: 'adresse web' },
  { label: '\\item', snippet: '\\item ', detail: 'élément de liste' },
  { label: '\\includegraphics', snippet: '\\includegraphics[width=\\linewidth]{}', detail: 'image' },
  { label: '\\caption', snippet: '\\caption{}', detail: 'légende' },
  { label: '\\begin{itemize}', snippet: '\\begin{itemize}\n  \\item \n\\end{itemize}', detail: 'liste à puces' },
  { label: '\\begin{enumerate}', snippet: '\\begin{enumerate}\n  \\item \n\\end{enumerate}', detail: 'liste numérotée' },
  { label: '\\begin{figure}', snippet: '\\begin{figure}[htbp]\n  \\centering\n  \\includegraphics[width=0.8\\linewidth]{}\n  \\caption{}\n  \\label{fig:}\n\\end{figure}', detail: 'figure flottante' },
  { label: '\\begin{table}', snippet: '\\begin{table}[htbp]\n  \\centering\n  \\caption{}\n  \\label{tab:}\n  \\begin{tabular}{ll}\n    \\toprule\n     & \\\\\n    \\bottomrule\n  \\end{tabular}\n\\end{table}', detail: 'tableau flottant' },
  { label: '\\begin{quote}', snippet: '\\begin{quote}\n  \n\\end{quote}', detail: 'citation' },
]

/** Position du curseur dans un extrait inséré : marque `$0` si présente,
 *  sinon corps d'un environnement (ligne du milieu), sinon premier `{}` /
 *  `[]`, sinon fin. */
function cursorOffset(snippet: string): number {
  const nl = snippet.indexOf('\n')
  if (nl >= 0) {
    const secondLineEnd = snippet.indexOf('\n', nl + 1)
    return secondLineEnd >= 0 ? secondLineEnd : snippet.length
  }
  const brace = snippet.indexOf('{}')
  const bracket = snippet.indexOf('[]')
  const candidates = [brace, bracket].filter((i) => i >= 0)
  if (candidates.length === 0) return snippet.length
  return Math.min(...candidates) + 1
}

function insertAt(view: EditorView, from: number, to: number, snippet: string) {
  // Indente les lignes suivantes comme la ligne courante.
  const line = view.state.doc.lineAt(from)
  const indent = /^\s*/.exec(line.text)?.[0] ?? ''
  let text = snippet.replace(/\n/g, '\n' + indent)
  let offset: number
  const marker = text.indexOf('$0')
  if (marker >= 0) {
    text = text.slice(0, marker) + text.slice(marker + 2)
    offset = marker
  } else {
    offset = cursorOffset(text)
  }
  view.dispatch({
    changes: { from, to, insert: text },
    selection: { anchor: from + offset },
    scrollIntoView: true,
  })
  view.focus()
}

function completionSource(commands: LatexCommand[]) {
  return (ctx: CompletionContext): CompletionResult | null => {
    // I8c : composants circuitikz après « to[ ».
    const comp = ctx.matchBefore(/\bto\[[A-Za-z]*/)
    if (comp) {
      const from = comp.from + 3
      return {
        from,
        options: CIRCUIT_COMPONENTS.map((c) => ({ label: c.name, detail: c.doc, type: 'variable' })),
        validFor: /^[A-Za-z]*$/,
      }
    }
    const word = ctx.matchBefore(/\\[A-Za-z]*/)
    if (!word || (word.from === word.to && !ctx.explicit)) return null
    const options: Completion[] = []
    for (const c of commands) {
      const label = c.kind === 'environment' ? `\\begin{${c.name}}` : `\\${c.name}`
      options.push({
        label,
        detail: c.usage,
        info: [c.doc, c.section ? `§ ${c.section}` : '', c.file].filter(Boolean).join(' — '),
        type: c.kind === 'environment' ? 'class' : 'function',
        boost: 2,
        apply: (view, _c, from, to) => insertAt(view, from, to, c.snippet),
      })
    }
    const known = new Set(options.map((o) => o.label))
    // I8c : extraits maths / TikZ / circuits / graphiques.
    for (const s of completionSnippets()) {
      if (!s.completion || known.has(s.completion)) continue
      known.add(s.completion)
      options.push({
        label: s.completion,
        detail: s.label,
        info: s.doc,
        type: s.completion.startsWith('\\begin') ? 'class' : 'keyword',
        boost: 1,
        apply: (view, _c, from, to) => insertAt(view, from, to, s.snippet),
      })
    }
    for (const b of BUILTIN) {
      if (known.has(b.label)) continue
      options.push({
        label: b.label,
        detail: b.detail,
        type: b.label.startsWith('\\begin') ? 'class' : 'keyword',
        apply: (view, _c, from, to) => insertAt(view, from, to, b.snippet),
      })
    }
    return { from: word.from, options, validFor: /^\\[A-Za-z]*$/ }
  }
}

/** I4 : saute à une ligne (1-based), curseur en début de ligne, ligne centrée. */
function goToLine(view: EditorView, line: number) {
  const n = Math.max(1, Math.min(line, view.state.doc.lines))
  const pos = view.state.doc.line(n).from
  view.dispatch({
    selection: { anchor: pos },
    effects: EditorView.scrollIntoView(pos, { y: 'center' }),
  })
  view.focus()
}

const theme = EditorView.theme({
  // U1 : couleurs via variables CSS (voir index.css) pour suivre le thème clair/sombre.
  '&': { height: '100%', fontSize: '12.5px', backgroundColor: 'var(--cm-bg)', color: 'var(--cm-fg)' },
  '.cm-scroller': {
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
    overflow: 'auto',
    lineHeight: '1.55',
  },
  '.cm-content': { padding: '8px 0', caretColor: 'var(--cm-fg)' },
  '.cm-cursor, .cm-dropCursor': { borderLeftColor: 'var(--cm-fg)' },
  '&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection': {
    backgroundColor: 'var(--cm-selection)',
  },
  '.cm-gutters': { backgroundColor: 'var(--cm-gutter-bg)', color: 'var(--cm-gutter-fg)', borderRight: '1px solid var(--cm-line)' },
  '.cm-activeLineGutter': { backgroundColor: 'var(--cm-active-gutter)' },
  '.cm-activeLine': { backgroundColor: 'var(--cm-active-line)' },
  '&.cm-focused': { outline: 'none' },
  '.cm-tooltip': { backgroundColor: 'var(--cm-tooltip-bg)', color: 'var(--cm-fg)', border: '1px solid var(--cm-line)' },
  '.cm-tooltip.cm-tooltip-autocomplete > ul': {
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
    fontSize: '12px',
  },
  '.cm-tooltip-autocomplete ul li[aria-selected]': { backgroundColor: 'var(--cm-selection)', color: 'var(--cm-fg)' },
  '.cm-completionDetail': { color: 'var(--cm-gutter-fg)', marginLeft: '0.75em' },
  '.cm-panels': { backgroundColor: 'var(--cm-gutter-bg)', color: 'var(--cm-fg)' },
  '.cm-panels.cm-panels-top': { borderBottom: '1px solid var(--cm-line)' },
  '.cm-panels.cm-panels-bottom': { borderTop: '1px solid var(--cm-line)' },
  '.cm-searchMatch': { backgroundColor: 'var(--cm-search-match)' },
  '.cm-searchMatch.cm-searchMatch-selected': { backgroundColor: 'var(--cm-search-match-selected)' },
  '.cm-selectionMatch': { backgroundColor: 'var(--cm-selection-match)' },
  '.cm-matchingBracket, &.cm-focused .cm-matchingBracket': { backgroundColor: 'var(--cm-selection-match)', outline: 'none' },
  // I8b : fautes d'orthographe en vaguelettes rouges, à la manière d'un traitement de texte
  '.cm-lintRange-warning': {
    backgroundImage: 'none',
    textDecoration: 'underline wavy #dc2626',
    textDecorationSkipInk: 'none',
    textUnderlineOffset: '2px',
  },
  '.cm-tooltip-lint': { fontFamily: 'system-ui, sans-serif', fontSize: '12px' },
  '.cm-diagnosticAction': {
    backgroundColor: '#1e293b',
    borderRadius: '3px',
    padding: '1px 6px',
    marginLeft: '4px',
    fontFamily: 'ui-monospace, Menlo, monospace',
  },
})

function spellExtension(
  check: (text: string) => Promise<{ issues: SpellIssue[]; pending: number }>,
  onStatus: (s: SpellStatus) => void,
  onAllow: (() => ((word: string) => Promise<void> | void) | undefined),
  requestRelint: (delayMs: number) => void,
) {
  const source = async (view: EditorView): Promise<Diagnostic[]> => {
    const text = view.state.doc.toString()
    if (!text.trim()) {
      onStatus({ state: 'ok', n: 0 })
      return []
    }
    onStatus({ state: 'running' })
    try {
      const { issues, pending } = await check(text)
      onStatus({ state: 'ok', n: issues.length })
      if (pending > 0) requestRelint(2500)
      const max = text.length
      return issues
        .filter((i) => i.start >= 0 && i.end > i.start && i.end <= max)
        .map((i) => {
          const allow = onAllow()
          return {
            from: i.start,
            to: i.end,
            severity: 'warning' as const,
            source: 'LanguageTool',
            message: i.message,
            actions: [
              ...i.replacements.map((r) => ({
                name: r,
                apply: (v: EditorView, from: number, to: number) =>
                  v.dispatch({ changes: { from, to, insert: r }, scrollIntoView: true }),
              })),
              ...(allow
                ? [
                    {
                      name: `✓ toujours « ${i.original} »`,
                      apply: () => void allow(i.original),
                    },
                  ]
                : []),
            ],
          }
        })
    } catch (e) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      onStatus({ state: 'error', message: err.response?.data?.detail ?? err.message ?? 'erreur' })
      return []
    }
  }
  return [lintGutter(), linter(source, { delay: 1500 })]
}

/** Contrôle de structure : erreurs bloquantes pour LaTeX, signalées sans compiler. */
function structureExtension(codeEnvs: ReadonlySet<string>) {
  const source = (view: EditorView): Diagnostic[] =>
    checkStructure(view.state.doc.toString(), codeEnvs).map((i) => ({
      from: i.from,
      to: Math.max(i.to, i.from + 1),
      severity: 'error' as const,
      source: 'Structure',
      message: i.message,
    }))
  return [lintGutter(), linter(source, { delay: 400 })]
}

export const LatexEditor = forwardRef<LatexEditorHandle, Props>(function LatexEditor(
  { value, onChange, onSave, readOnly = false, commands, className, autoFocus, spellcheck, onSpellStatus, onAllowWord, onCursorContext, structure, onCursorLine, onViewLine },
  ref,
) {
  const hostRef = useRef<HTMLDivElement>(null)
  const viewRef = useRef<EditorView | null>(null)
  const onChangeRef = useRef(onChange)
  const onSaveRef = useRef(onSave)
  const onSpellStatusRef = useRef(onSpellStatus)
  const onAllowWordRef = useRef(onAllowWord)
  const onCursorContextRef = useRef(onCursorContext)
  const onCursorLineRef = useRef(onCursorLine)
  const onViewLineRef = useRef(onViewLine)
  onCursorLineRef.current = onCursorLine
  onViewLineRef.current = onViewLine
  const lineTimer = useRef<number | undefined>(undefined)
  const scrollTimer = useRef<number | undefined>(undefined)
  const ctxTimer = useRef<number | null>(null)
  const lastCtxKey = useRef<string>('')
  const commandsRef = useRef<LatexCommand[]>(commands ?? [])
  const completionCompartment = useRef(new Compartment())
  const readOnlyCompartment = useRef(new Compartment())
  const spellCompartment = useRef(new Compartment())
  const structureCompartment = useRef(new Compartment())
  const spellRef = useRef(spellcheck ?? null)
  spellRef.current = spellcheck ?? null
  const relintTimer = useRef<number | null>(null)
  const buildSpell = useCallback((check: NonNullable<Props['spellcheck']>) =>
    spellExtension(
      check,
      (s) => onSpellStatusRef.current?.(s),
      () => onAllowWordRef.current,
      (delayMs) => {
        // Des suggestions arrivent encore côté serveur : on repasse, sauf si
        // une frappe relance déjà la vérification entre-temps.
        if (relintTimer.current !== null) window.clearTimeout(relintTimer.current)
        relintTimer.current = window.setTimeout(() => {
          relintTimer.current = null
          const view = viewRef.current
          const current = spellRef.current
          if (view && current) view.dispatch({ effects: spellCompartment.current.reconfigure(buildSpell(current)) })
        }, delayMs)
      },
    ), [])
  onChangeRef.current = onChange
  onSaveRef.current = onSave
  onSpellStatusRef.current = onSpellStatus
  onAllowWordRef.current = onAllowWord
  onCursorContextRef.current = onCursorContext

  useImperativeHandle(ref, () => ({
    insertSnippet: (snippet: string) => {
      const view = viewRef.current
      if (!view) return
      const { from, to } = view.state.selection.main
      insertAt(view, from, to, snippet)
    },
    focus: () => viewRef.current?.focus(),
    relint: () => {
      // forceLinting() ne relance rien si aucune frappe n'est en attente :
      // on rebranche l'extension, dont l'initialisation lance une passe.
      const view = viewRef.current
      if (!view || !spellRef.current) return
      view.dispatch({ effects: spellCompartment.current.reconfigure(buildSpell(spellRef.current)) })
    },
    goToLine: (line: number) => {
      const view = viewRef.current
      if (!view) return
      goToLine(view, line)
    },
    revealLine: (line: number, select: boolean) => {
      const view = viewRef.current
      if (!view) return
      const l = view.state.doc.line(Math.max(1, Math.min(line, view.state.doc.lines)))
      view.dispatch({
        effects: EditorView.scrollIntoView(l.from, { y: 'center' }),
        ...(select ? { selection: { anchor: l.from, head: l.to } } : {}),
      })
    },
    dismissWord: (word: string) => {
      const view = viewRef.current
      if (!view) return
      const keep: Diagnostic[] = []
      forEachDiagnostic(view.state, (d, from, to) => {
        if (view.state.doc.sliceString(from, to) !== word) keep.push({ ...d, from, to })
      })
      view.dispatch(setDiagnostics(view.state, keep))
    },
  }))

  // Création de la vue (une fois).
  useEffect(() => {
    if (!hostRef.current) return
    const saveKeymap = Prec.highest(
      keymap.of([
        {
          key: 'Mod-s',
          run: () => {
            onSaveRef.current?.()
            return true
          },
        },
      ]),
    )
    const state = EditorState.create({
      doc: value,
      extensions: [
        lineNumbers(),
        highlightActiveLineGutter(),
        history(),
        drawSelection(),
        rectangularSelection(),
        EditorState.allowMultipleSelections.of(true),
        bracketMatching(),
        closeBrackets(),
        highlightActiveLine(),
        highlightSelectionMatches(),
        search({ top: true }),
        syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
        // U1 : classes `tok-*` stables, recolorées en mode sombre par index.css
        syntaxHighlighting(classHighlighter),
        StreamLanguage.define(stex),
        EditorView.lineWrapping,
        theme,
        completionCompartment.current.of(
          autocompletion({
            override: [completionSource(commandsRef.current)],
            activateOnTyping: true,
            icons: false,
          }),
        ),
        readOnlyCompartment.current.of(EditorState.readOnly.of(readOnly)),
        spellCompartment.current.of([]),
        structureCompartment.current.of([]),
        saveKeymap,
        keymap.of([
          ...closeBracketsKeymap,
          ...defaultKeymap,
          ...searchKeymap,
          ...historyKeymap,
          ...completionKeymap,
          ...lintKeymap,
          indentWithTab,
        ]),
        EditorView.updateListener.of((u) => {
          if (u.docChanged) onChangeRef.current(u.state.doc.toString())
          // Synchronisation : seulement les déplacements faits par l'utilisateur (éditeur actif).
          if (u.selectionSet && u.view.hasFocus && onCursorLineRef.current) {
            window.clearTimeout(lineTimer.current)
            const line = u.state.doc.lineAt(u.state.selection.main.head).number
            lineTimer.current = window.setTimeout(() => onCursorLineRef.current?.(line), 250)
          }
          // I8d : contexte du curseur (debounce 120 ms, notifie seulement les changements).
          if ((u.docChanged || u.selectionSet) && onCursorContextRef.current) {
            if (ctxTimer.current) window.clearTimeout(ctxTimer.current)
            ctxTimer.current = window.setTimeout(() => {
              const cb = onCursorContextRef.current
              if (!cb) return
              const ctx = detectContext(u.state.doc.toString(), u.state.selection.main.head)
              const key = ctx ? `${ctx.kind}|${ctx.from}|${ctx.to}|${ctx.code}` : ''
              if (key === lastCtxKey.current) return
              lastCtxKey.current = key
              cb(ctx)
            }, 120)
          }
        }),
      ],
    })
    const view = new EditorView({ state, parent: hostRef.current })
    viewRef.current = view
    // Défilement : ligne au centre de la zone visible (synchronisation avec le PDF).
    view.scrollDOM.addEventListener('scroll', () => {
      if (!onViewLineRef.current) return
      window.clearTimeout(scrollTimer.current)
      scrollTimer.current = window.setTimeout(() => {
        const dom = view.scrollDOM
        const block = view.lineBlockAtHeight(dom.scrollTop + dom.clientHeight / 2)
        onViewLineRef.current?.(view.state.doc.lineAt(block.from).number)
      }, 200)
    })
    if (autoFocus) view.focus()
    return () => {
      view.destroy()
      viewRef.current = null
    }
    // La valeur initiale seule est lue ici ; les mises à jour passent par l'effet suivant.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Valeur contrôlée : si le parent change `value` (rechargement, annulation),
  // on remplace le document sans toucher à l'historique des frappes locales.
  useEffect(() => {
    const view = viewRef.current
    if (!view) return
    const current = view.state.doc.toString()
    if (current !== value) {
      view.dispatch({ changes: { from: 0, to: current.length, insert: value } })
    }
  }, [value])

  useEffect(() => {
    commandsRef.current = commands ?? []
    viewRef.current?.dispatch({
      effects: completionCompartment.current.reconfigure(
        autocompletion({
          override: [completionSource(commandsRef.current)],
          activateOnTyping: true,
          icons: false,
        }),
      ),
    })
  }, [commands])

  useEffect(() => {
    viewRef.current?.dispatch({
      effects: readOnlyCompartment.current.reconfigure(EditorState.readOnly.of(readOnly)),
    })
  }, [readOnly])

  // I8b : (dé)branche la vérification orthographique quand la fonction change.
  useEffect(() => {
    const view = viewRef.current
    if (!view) return
    const ext = spellcheck ? buildSpell(spellcheck) : []
    view.dispatch({ effects: spellCompartment.current.reconfigure(ext) })
    if (!spellcheck) onSpellStatusRef.current?.({ state: 'idle' })
  }, [spellcheck, buildSpell])

  // Contrôle de structure : (dé)branché quand la liste des environnements de code change.
  useEffect(() => {
    viewRef.current?.dispatch({
      effects: structureCompartment.current.reconfigure(structure ? structureExtension(structure) : []),
    })
  }, [structure])

  return <div ref={hostRef} className={'h-full min-h-0 ' + (className ?? '')} />
})
