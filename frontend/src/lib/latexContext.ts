/** I8d (v0.16) : où est le curseur ? Dans une formule (`$…$`, `\(…\)`,
 *  `\[…\]`, `equation`, `align`…) ou dans une figure TikZ / circuitikz.
 *  Sert à l'aperçu en direct de l'éditeur (KaTeX, figure compilée). */

export type ContextKind = 'math' | 'tikz'

export interface LatexContext {
  kind: ContextKind
  /** Code à rendre : la formule (sans ses délimiteurs `$`… ; avec `\begin{align}` pour les environnements) ou l'environnement TikZ complet. */
  code: string
  /** Formule hors texte (display) ou en ligne. Toujours `true` pour TikZ. */
  display: boolean
  /** Étendue dans le document (délimiteurs compris). */
  from: number
  to: number
  /** Nom de l'environnement, s'il y en a un (`align`, `tikzpicture`…). */
  env?: string
}

export const MATH_ENVS = new Set([
  'math',
  'displaymath',
  'equation',
  'equation*',
  'align',
  'align*',
  'alignat',
  'alignat*',
  'gather',
  'gather*',
  'multline',
  'multline*',
  'flalign',
  'flalign*',
  'eqnarray',
  'eqnarray*',
])

/** Environnements qui vivent à l'intérieur d'une formule : on remonte à la formule englobante. */
const MATH_INNER_ENVS = new Set([
  'aligned',
  'gathered',
  'alignedat',
  'split',
  'cases',
  'dcases',
  'rcases',
  'array',
  'matrix',
  'pmatrix',
  'bmatrix',
  'Bmatrix',
  'vmatrix',
  'Vmatrix',
  'smallmatrix',
  'subarray',
])

export const TIKZ_ENVS = new Set(['tikzpicture', 'circuitikz'])

interface EnvSpan {
  name: string
  start: number
  end: number
  /** Fin de `\begin{…}` (début du contenu). */
  contentFrom: number
  /** Début de `\end{…}` (fin du contenu). */
  contentTo: number
}

const ENV_RE = /\\(begin|end)\s*\{([A-Za-z*]+)\}/g

/** Positions de début des commentaires `%` (non échappés), par ligne. */
function commentStarts(text: string): number[] {
  const out: number[] = []
  let lineStart = 0
  for (;;) {
    const nl = text.indexOf('\n', lineStart)
    const line = text.slice(lineStart, nl < 0 ? text.length : nl)
    for (let i = 0; i < line.length; i++) {
      const ch = line[i]
      if (ch === '\\') {
        i++
        continue
      }
      if (ch === '%') {
        out.push(lineStart + i)
        break
      }
    }
    if (nl < 0) break
    lineStart = nl + 1
  }
  return out
}

function inComment(pos: number, text: string, starts: number[]): boolean {
  // Le commentaire qui commence sur la même ligne, avant pos.
  const lineStart = text.lastIndexOf('\n', pos - 1) + 1
  for (const s of starts) {
    if (s >= lineStart && s <= pos) return true
    if (s > pos) break
  }
  return false
}

/** Tous les environnements du texte avec leur étendue (appariement par pile). */
export function environmentSpans(text: string): EnvSpan[] {
  const starts = commentStarts(text)
  const stack: Array<{ name: string; start: number; contentFrom: number }> = []
  const spans: EnvSpan[] = []
  ENV_RE.lastIndex = 0
  let m: RegExpExecArray | null
  while ((m = ENV_RE.exec(text)) !== null) {
    if (inComment(m.index, text, starts)) continue
    const name = m[2]!
    if (m[1] === 'begin') {
      stack.push({ name, start: m.index, contentFrom: m.index + m[0].length })
    } else {
      // Dépile jusqu'au begin correspondant (tolère un \end orphelin).
      for (let i = stack.length - 1; i >= 0; i--) {
        if (stack[i]!.name === name) {
          const open = stack[i]!
          stack.length = i
          spans.push({ name, start: open.start, end: m.index + m[0].length, contentFrom: open.contentFrom, contentTo: m.index })
          break
        }
      }
    }
  }
  return spans
}

interface DollarSpan {
  from: number
  to: number
  contentFrom: number
  contentTo: number
  display: boolean
}

/** Formules délimitées par `$`, `$$`, `\(`, `\[` dans `text[rangeFrom, rangeTo)`. */
function dollarSpans(text: string, rangeFrom: number, rangeTo: number): DollarSpan[] {
  const out: DollarSpan[] = []
  const starts = commentStarts(text)
  let open: { kind: '$' | '$$' | '\\(' | '\\[' ; from: number; contentFrom: number } | null = null
  let i = rangeFrom
  while (i < rangeTo) {
    const ch = text[i]
    if (ch === '\\') {
      const next = text[i + 1]
      if (next === '(' || next === '[') {
        if (!open) open = { kind: next === '(' ? '\\(' : '\\[', from: i, contentFrom: i + 2 }
        i += 2
        continue
      }
      if ((next === ')' || next === ']') && open && open.kind === (next === ')' ? '\\(' : '\\[')) {
        out.push({ from: open.from, to: i + 2, contentFrom: open.contentFrom, contentTo: i, display: open.kind === '\\[' })
        open = null
        i += 2
        continue
      }
      i += 2 // \$ et autres échappements
      continue
    }
    if (ch === '%' && inComment(i, text, starts)) {
      const nl = text.indexOf('\n', i)
      i = nl < 0 ? rangeTo : nl + 1
      continue
    }
    if (ch === '$') {
      const dbl = text[i + 1] === '$'
      if (!open) {
        open = { kind: dbl ? '$$' : '$', from: i, contentFrom: i + (dbl ? 2 : 1) }
        i += dbl ? 2 : 1
        continue
      }
      if (open.kind === '$$' && dbl) {
        out.push({ from: open.from, to: i + 2, contentFrom: open.contentFrom, contentTo: i, display: true })
        open = null
        i += 2
        continue
      }
      if (open.kind === '$' && !dbl) {
        out.push({ from: open.from, to: i + 1, contentFrom: open.contentFrom, contentTo: i, display: false })
        open = null
        i += 1
        continue
      }
      // `$` dans un \(…\) ou `$$` fermant un `$` : on ignore.
      i += dbl ? 2 : 1
      continue
    }
    i++
  }
  return out
}

/** Limites du paragraphe (ligne vide) autour de pos. */
function paragraphRange(text: string, pos: number): [number, number] {
  const re = /\n[ \t]*\n/g
  let from = 0
  let to = text.length
  let m: RegExpExecArray | null
  while ((m = re.exec(text)) !== null) {
    if (m.index + m[0].length <= pos) from = m.index + m[0].length
    else {
      to = m.index
      break
    }
  }
  return [from, to]
}

/** Contexte de la position `pos` (offset) dans `text`, ou `null`. */
export function detectContext(text: string, pos: number): LatexContext | null {
  const spans = environmentSpans(text)
  // Environnements englobants, du plus intérieur au plus extérieur.
  const enclosing = spans.filter((s) => s.start <= pos && pos <= s.end).sort((a, b) => b.start - a.start)

  // 1. Formule `$…$` & co. dans la zone la plus proche (environnement intérieur ou paragraphe).
  const inner = enclosing[0]
  const [zoneFrom, zoneTo] = inner ? [inner.contentFrom, inner.contentTo] : paragraphRange(text, pos)
  const innerIsMath = inner !== undefined && (MATH_ENVS.has(inner.name) || MATH_INNER_ENVS.has(inner.name))
  if (!innerIsMath) {
    for (const d of dollarSpans(text, zoneFrom, zoneTo)) {
      if (d.from <= pos && pos <= d.to) {
        return { kind: 'math', code: text.slice(d.contentFrom, d.contentTo), display: d.display, from: d.from, to: d.to }
      }
    }
  }

  // 2. Environnement mathématique ou TikZ englobant (en remontant).
  for (const s of enclosing) {
    if (MATH_INNER_ENVS.has(s.name)) continue
    if (MATH_ENVS.has(s.name)) {
      const bare = s.name === 'math' || s.name === 'displaymath'
      return {
        kind: 'math',
        code: bare ? text.slice(s.contentFrom, s.contentTo) : text.slice(s.start, s.end),
        display: s.name !== 'math',
        from: s.start,
        to: s.end,
        env: s.name,
      }
    }
    if (TIKZ_ENVS.has(s.name)) {
      return { kind: 'tikz', code: text.slice(s.start, s.end), display: true, from: s.start, to: s.end, env: s.name }
    }
  }
  return null
}
