/** Contrôle de structure d'un source LaTeX, pour l'éditeur : accolades,
 *  environnements \begin/\end, formules \[ \], \( \) et $ … $.
 *
 *  Fonction pure, linéaire, sans compiler : elle signale ce que LaTeX
 *  refuserait (ou avalerait de travers) avant même l'enregistrement.
 *  Sont ignorés : les commentaires (%), le contenu de \verb|…| et de
 *  \lstinline, et celui des environnements de code (verbatim, lstlisting,
 *  minted, comment, et tout environnement dont le nom finit par « code »,
 *  « listing » ou « verbatim », ex. sqlcode, ainsi que ceux que le style du
 *  livre déclare par \lstnewenvironment ou \newtcblisting : `codeEnvs`), où
 *  les accolades n'ont pas à être équilibrées. Le corps des définitions
 *  (\newcommand, \def, \newenvironment…) n'est pas contrôlé : un \end{x}
 *  y est souvent volontairement seul. */

export interface StructureIssue {
  from: number
  to: number
  message: string
}

const VERBATIM = /^(verbatim|lstlisting|minted|comment|alltt|sortie)\*?$|(code|listing|verbatim)\*?$/i

export function isVerbatimEnvironment(name: string, codeEnvs?: ReadonlySet<string>): boolean {
  return VERBATIM.test(name) || !!codeEnvs?.has(name)
}

/** Définers dont les environnements ont un contenu verbatim (inventaire du style). */
export const CODE_DEFINERS = new Set(['lstnewenvironment', 'newtcblisting', 'NewTCBListing', 'DeclareTCBListing'])

/** Commandes mathématiques suivies d'un | qui n'ouvre pas un verbatim (\left|, \big|…). */
const MATH_SIZES = new Set(['left', 'right', 'middle', 'big', 'Big', 'bigg', 'Bigg', 'bigl', 'bigr', 'Bigl', 'Bigr', 'biggl', 'biggr', 'Biggl', 'Biggr', 'bigm', 'Bigm', 'mid', 'vert', 'Vert'])

const DEFINITIONS = new Set([
  'newcommand', 'renewcommand', 'providecommand', 'DeclareRobustCommand',
  'def', 'gdef', 'edef', 'xdef', 'let',
  'newenvironment', 'renewenvironment',
  'NewDocumentCommand', 'RenewDocumentCommand', 'ProvideDocumentCommand', 'DeclareDocumentCommand',
  'NewDocumentEnvironment', 'RenewDocumentEnvironment', 'DeclareDocumentEnvironment',
])

interface Open {
  kind: '{' | 'env' | '\\[' | '\\('
  name: string
  from: number
  to: number
}

/** Fin d'un groupe équilibré ouvert par `open` en `at` (\{ et \} échappés ignorés), ou -1. */
function skipGroup(text: string, at: number, open: string, close: string): number {
  let depth = 0
  for (let k = at; k < text.length; k++) {
    const ch = text[k]
    if (ch === '\\') { k++; continue }
    if (ch === '%') { const eol = text.indexOf('\n', k); if (eol < 0) return -1; k = eol; continue }
    if (ch === open) depth++
    else if (ch === close && --depth === 0) return k + 1
  }
  return -1
}

/** Fin d'une définition commencée en `at` (juste après \newcommand, \def…), ou -1. */
function skipDefinition(text: string, at: number): number {
  let k = at
  let seenCs = false
  for (;;) {
    let m = k
    // Espaces et un seul saut de ligne permis entre les morceaux (pas de ligne vide).
    while (m < text.length && (text[m] === ' ' || text[m] === '\t')) m++
    if (text[m] === '\n') { m++; while (m < text.length && (text[m] === ' ' || text[m] === '\t')) m++ }
    if (text[m] === '*' && !seenCs) { k = m + 1; continue }
    const ch = text[m]
    if (ch === '{') {
      const end = skipGroup(text, m, '{', '}')
      if (end < 0) return -1
      k = end
    } else if (ch === '[') {
      const end = text.indexOf(']', m)
      if (end < 0) return k
      k = end + 1
    } else if (ch === '\\' && !seenCs) {
      seenCs = true
      let e = m + 1
      while (e < text.length && /[A-Za-z@]/.test(text[e]!)) e++
      k = e === m + 1 ? m + 2 : e
    } else if (ch === '#' && /[0-9]/.test(text[m + 1] ?? '')) {
      k = m + 2
    } else return k
    seenCs = true
  }
}

function lineOf(text: string, pos: number): number {
  let n = 1
  for (let i = 0; i < pos; i++) if (text.charCodeAt(i) === 10) n++
  return n
}

function describe(o: Open): string {
  return o.kind === 'env' ? `\\begin{${o.name}}` : o.kind === '{' ? 'l’accolade {' : o.kind === '\\[' ? '\\[' : '\\('
}

export function checkStructure(text: string, codeEnvs?: ReadonlySet<string>): StructureIssue[] {
  const issues: StructureIssue[] = []
  const braces: Open[] = []
  const envs: Open[] = []
  const maths: Open[] = []
  let dollar: { from: number; display: boolean } | null = null
  const n = text.length
  let i = 0

  // Argument {…} juste après une commande (espaces permis) : [début, fin, contenu] ou null.
  const argument = (at: number): [number, number, string] | null => {
    let j = at
    while (j < n && (text[j] === ' ' || text[j] === '\t')) j++
    if (text[j] !== '{') return null
    const close = text.indexOf('}', j + 1)
    if (close < 0 || text.slice(j + 1, close).includes('\n')) return null
    return [j, close + 1, text.slice(j + 1, close).trim()]
  }

  while (i < n) {
    const c = text[i]!
    if (c === '%') {
      const eol = text.indexOf('\n', i)
      i = eol < 0 ? n : eol
      continue
    }
    if (c === '\n') {
      // Une ligne vide termine le paragraphe : une formule $ ouverte y est une erreur.
      let j = i + 1
      while (j < n && (text[j] === ' ' || text[j] === '\t')) j++
      if (text[j] === '\n' && dollar) {
        issues.push({ from: dollar.from, to: dollar.from + (dollar.display ? 2 : 1), message: `Formule ${dollar.display ? '$$' : '$'} non fermée avant la fin du paragraphe.` })
        dollar = null
      }
      i++
      continue
    }
    if (c === '$') {
      // Dans une formule $…$, TeX ferme au premier $ sans regarder le suivant :
      // « $\sim$$10^6$ » est deux formules, pas un $$.
      if (dollar && !dollar.display) { dollar = null; i++; continue }
      const display = text[i + 1] === '$'
      if (!dollar) dollar = { from: i, display }
      else if (display) dollar = null
      else issues.push({ from: i, to: i + 1, message: '$ seul à l’intérieur d’une formule $$.' })
      i += display ? 2 : 1
      continue
    }
    if (c === '{') { braces.push({ kind: '{', name: '', from: i, to: i + 1 }); i++; continue }
    if (c === '}') {
      if (braces.length) braces.pop()
      else issues.push({ from: i, to: i + 1, message: 'Accolade fermante } sans accolade ouvrante.' })
      i++
      continue
    }
    if (c !== '\\') { i++; continue }

    // Commande : \nom (lettres) ou \caractère.
    let j = i + 1
    while (j < n && /[A-Za-z]/.test(text[j]!)) j++
    if (j === i + 1) j = Math.min(n, i + 2)
    const name = text.slice(i + 1, j)

    if (name === '[' || name === '(') {
      maths.push({ kind: name === '[' ? '\\[' : '\\(', name, from: i, to: j })
      i = j
      continue
    }
    if (name === ']' || name === ')') {
      const want = name === ']' ? '\\[' : '\\('
      const top = maths[maths.length - 1]
      if (top && top.kind === want) maths.pop()
      else issues.push({ from: i, to: j, message: top ? `\\${name} ne ferme pas ${describe(top)} (ligne ${lineOf(text, top.from)}).` : `\\${name} sans ${want} ouvrant.` })
      i = j
      continue
    }
    if (text[j] === '|' && !dollar && maths.length === 0 && /^[A-Za-z]+$/.test(name) && !MATH_SIZES.has(name)) {
      // \code|…| : raccourci de \lstinline défini par le style (contenu verbatim).
      const end = text.indexOf('|', j + 1)
      const eol = text.indexOf('\n', j + 1)
      if (end >= 0 && (eol < 0 || end < eol)) { i = end + 1; continue }
    }
    if (name === 'verb' || name === 'lstinline') {
      let k = j
      if (text[k] === '*') k++
      if (name === 'lstinline' && text[k] === '[') {
        const close = text.indexOf(']', k)
        k = close < 0 ? k : close + 1
      }
      const delim = text[k]
      if (!delim || delim === '\n') { i = k; continue }
      const end = text.indexOf(delim === '{' ? '}' : delim, k + 1)
      const eol = text.indexOf('\n', k + 1)
      if (end < 0 || (eol >= 0 && end > eol)) {
        issues.push({ from: i, to: k + 1, message: `\\${name} non fermé sur sa ligne.` })
        i = eol < 0 ? n : eol
      } else i = end + 1
      continue
    }
    if (DEFINITIONS.has(name)) {
      // Sauter le nom défini, les paramètres et les groupes {…} / […] qui suivent.
      const end = skipDefinition(text, j)
      if (end < 0) {
        issues.push({ from: i, to: j, message: `Définition \\${name} : accolades non équilibrées jusqu’à la fin du fichier.` })
        i = n
      } else i = end
      continue
    }
    if (name === 'begin' || name === 'end') {
      const arg = argument(j)
      if (!arg) { i = j; continue }
      const [, argEnd, env] = arg
      if (name === 'begin') {
        if (isVerbatimEnvironment(env, codeEnvs)) {
          const closing = text.indexOf(`\\end{${env}}`, argEnd)
          if (closing < 0) {
            issues.push({ from: i, to: argEnd, message: `\\begin{${env}} jamais fermé (\\end{${env}} manquant).` })
            i = n
          } else i = closing + `\\end{${env}}`.length
          continue
        }
        envs.push({ kind: 'env', name: env, from: i, to: argEnd })
      } else {
        const top = envs[envs.length - 1]
        if (top && top.name === env) envs.pop()
        else {
          const k = envs.map(e => e.name).lastIndexOf(env)
          if (k >= 0) {
            // Les environnements ouverts au-dessus n'ont pas été fermés.
            for (const lost of envs.splice(k).slice(1)) {
              issues.push({ from: lost.from, to: lost.to, message: `\\begin{${lost.name}} n’est pas fermé avant \\end{${env}} (ligne ${lineOf(text, i)}).` })
            }
          } else {
            issues.push({ from: i, to: argEnd, message: top ? `\\end{${env}} ne correspond pas à \\begin{${top.name}} (ligne ${lineOf(text, top.from)}).` : `\\end{${env}} sans \\begin{${env}}.` })
          }
        }
      }
      i = argEnd
      continue
    }
    i = j
  }

  for (const o of braces) issues.push({ from: o.from, to: o.to, message: 'Accolade ouvrante { jamais fermée.' })
  for (const o of envs) issues.push({ from: o.from, to: o.to, message: `\\begin{${o.name}} jamais fermé.` })
  for (const o of maths) issues.push({ from: o.from, to: o.to, message: `${describe(o)} jamais fermé.` })
  if (dollar) issues.push({ from: dollar.from, to: dollar.from + 1, message: `Formule ${dollar.display ? '$$' : '$'} jamais fermée.` })
  return issues.sort((a, b) => a.from - b.from)
}
