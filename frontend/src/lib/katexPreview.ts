import katex from 'katex'
import type { LatexCommand } from './api'

/** I8d (v0.16) : rendu KaTeX d'une formule de l'éditeur.
 *
 *  KaTeX ne connaît ni siunitx ni les macros du livre : on fournit des
 *  approximations pour les commandes usuelles (`\SI`, `\num`, `\qty`…) et
 *  les `\newcommand` simples du style (corps renvoyé par l'API). Le rendu
 *  reste indicatif : la référence est le PDF compilé. */

/** Approximations des commandes hors KaTeX fréquentes dans les livres techniques. */
export const BASE_MACROS: Record<string, string> = {
  '\\SI': '#1\\,\\mathrm{#2}',
  '\\si': '\\mathrm{#1}',
  '\\num': '#1',
  '\\qty': '#1\\,\\mathrm{#2}',
  '\\unit': '\\mathrm{#1}',
  '\\degree': '^{\\circ}',
  '\\celsius': '^{\\circ}\\mathrm{C}',
  '\\percent': '\\%',
  '\\R': '\\mathbb{R}',
  '\\N': '\\mathbb{N}',
  '\\Z': '\\mathbb{Z}',
  '\\C': '\\mathbb{C}',
  '\\abs': '\\left|#1\\right|',
  '\\norm': '\\left\\lVert#1\\right\\rVert',
  '\\dd': '\\mathrm{d}',
  '\\e': '\\mathrm{e}',
  '\\ii': '\\mathrm{i}',
  '\\jj': '\\mathrm{j}',
  '\\vect': '\\vec{#1}',
  '\\transpose': '^{\\mathsf{T}}',
  '\\anglais': '\\textit{#1}',
  '\\motcle': '\\textbf{#1}',
  '\\concept': '\\textit{#1}',
}

const UNSUPPORTED_RE = /\\label\s*\{[^}]*\}|\\intertext\s*\{[^}]*\}|\\nonumber|\\notag|\\allowdisplaybreaks|\\qedhere/g

/** Macros KaTeX : base + `\newcommand` simples du style (sans argument optionnel). */
export function macrosFromCommands(commands: LatexCommand[]): Record<string, string> {
  const out: Record<string, string> = { ...BASE_MACROS }
  for (const c of commands) {
    if (c.kind !== 'command' || !c.body || c.optional !== null) continue
    if (c.body.includes('\\def') || c.body.includes('\\csname') || c.body.length > 400) continue
    out['\\' + c.name] = c.body
  }
  return out
}

export interface MathRender {
  html: string
  /** Message d'erreur KaTeX (rendu partiel en rouge), s'il y en a un. */
  error: string | null
}

/** Environnements numérotés → version étoilée : le numéro n'a pas de sens dans l'aperçu
 *  et KaTeX le superpose à la formule quand la place manque. */
const NUMBERED_ENV_RE = /\\(begin|end)\{(equation|align|gather|multline|flalign|alignat|eqnarray)\}/g

export function renderMath(code: string, display: boolean, macros: Record<string, string>): MathRender {
  const src = code
    .replace(UNSUPPORTED_RE, '')
    .replace(NUMBERED_ENV_RE, '\\$1{$2*}')
    .trim()
  if (!src) return { html: '', error: null }
  // `macros` est muté par KaTeX (\def dans la formule) : on passe une copie.
  const m = { ...macros }
  try {
    const html = katex.renderToString(src, {
      displayMode: display,
      throwOnError: false,
      strict: 'ignore',
      trust: false,
      macros: m,
      errorColor: '#dc2626',
      output: 'htmlAndMathml',
    })
    // throwOnError:false insère un <span class="katex-error" title="…">.
    const err = /class="katex-error"[^>]*title="([^"]*)"/.exec(html)
    return { html, error: err ? decodeEntities(err[1]!) : null }
  } catch (e) {
    return { html: '', error: (e as Error).message }
  }
}

function decodeEntities(s: string): string {
  return s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
}
