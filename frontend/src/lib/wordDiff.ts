/** U2 (v0.16) : diff mot à mot entre un segment original et sa correction.
 *
 *  Les deux textes sont découpés en jetons (mots, ponctuation, espaces) et
 *  alignés par plus longue sous-séquence commune (LCS). Résultat : une liste
 *  de segments `equal` / `del` / `ins`, les jetons contigus de même type
 *  étant fusionnés. Prévu pour des segments courts (une phrase) : la
 *  matrice LCS est en O(n·m). */

export type DiffType = 'equal' | 'del' | 'ins'

export interface DiffSegment {
  type: DiffType
  text: string
}

const TOKEN_RE = /[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*|\s+|[^\s\p{L}\p{N}]/gu

export function tokenize(text: string): string[] {
  return text.match(TOKEN_RE) ?? []
}

export function wordDiff(a: string, b: string): DiffSegment[] {
  if (a === b) return a ? [{ type: 'equal', text: a }] : []
  const ta = tokenize(a)
  const tb = tokenize(b)
  const n = ta.length
  const m = tb.length
  // Garde-fou : au-delà d'une taille raisonnable, on renvoie un diff brut.
  if (n * m > 250_000) {
    return [
      ...(a ? [{ type: 'del' as const, text: a }] : []),
      ...(b ? [{ type: 'ins' as const, text: b }] : []),
    ]
  }
  // lcs[i][j] = longueur de la LCS de ta[i..] et tb[j..]
  const lcs: Uint16Array[] = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1))
  for (let i = n - 1; i >= 0; i--) {
    const row = lcs[i]!
    const next = lcs[i + 1]!
    for (let j = m - 1; j >= 0; j--) {
      row[j] = ta[i] === tb[j] ? next[j + 1]! + 1 : Math.max(next[j]!, row[j + 1]!)
    }
  }
  const out: DiffSegment[] = []
  const push = (type: DiffType, text: string) => {
    const last = out[out.length - 1]
    if (last && last.type === type) last.text += text
    else out.push({ type, text })
  }
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (ta[i] === tb[j]) {
      push('equal', ta[i]!)
      i++
      j++
    } else if (lcs[i + 1]![j]! >= lcs[i]![j + 1]!) {
      push('del', ta[i]!)
      i++
    } else {
      push('ins', tb[j]!)
      j++
    }
  }
  while (i < n) push('del', ta[i++]!)
  while (j < m) push('ins', tb[j++]!)
  return out
}
