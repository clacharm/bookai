import { useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { Kbd, Modal } from './ui'
import { KeyboardIcon } from './ui/Icons'

/** U4 (v0.16) : aide des raccourcis clavier, ouverte par `?` (hors champ de
 *  saisie) ou par le bouton de l'en-tête. La section de la page courante est
 *  affichée en premier. */

interface Shortcut {
  keys: string[]
  /** Séparateur entre les touches : `+` (combinaison) ou `/` (alternatives). */
  sep?: '+' | '/'
  label: string
}

interface Section {
  key: string
  title: string
  /** Préfixes d'URL où cette section est « courante ». */
  match: (path: string) => boolean
  items: Shortcut[]
}

const SECTIONS: Section[] = [
  {
    key: 'global',
    title: 'Partout',
    match: () => true,
    items: [
      { keys: ['?'], label: 'Cette aide' },
      { keys: ['Échap'], label: 'Fermer la fenêtre ouverte, annuler une saisie' },
      { keys: ['Tab'], label: 'Naviguer entre les boutons (anneau bleu = focus clavier)' },
    ],
  },
  {
    key: 'dashboard',
    title: 'Projets',
    match: (p) => p === '/projects',
    items: [
      { keys: ['/'], label: 'Rechercher un projet' },
      { keys: ['Échap'], label: 'Vider la recherche' },
    ],
  },
  {
    key: 'correction',
    title: 'Session de correction',
    match: (p) => /\/projects\/[^/]+\/correct$/.test(p),
    items: [
      { keys: ['a'], label: 'Accepter la première suggestion' },
      { keys: ['1', '9'], sep: '/', label: 'Accepter la suggestion n°1 à 9' },
      { keys: ['r'], label: 'Rejeter (mémorisé dans les décisions)' },
      { keys: ['i'], label: 'Ignorer cette fois' },
      { keys: ['e'], label: 'Éditer le texte à la main' },
      { keys: ['←', '→'], sep: '/', label: 'Suggestion précédente / suivante (historique)' },
      { keys: ['q'], label: 'Quitter la session' },
      { keys: ['Ctrl', 'Entrée'], sep: '+', label: 'Fenêtre de revue : valider et appliquer' },
    ],
  },
  {
    key: 'editor',
    title: 'Éditeur LaTeX',
    match: (p) => /\/projects\/[^/]+\/(edit|correct)$/.test(p) || p === '/shared' || /\/appearance$/.test(p),
    items: [
      { keys: ['Ctrl', 'S'], sep: '+', label: 'Enregistrer' },
      { keys: ['Ctrl', 'F'], sep: '+', label: 'Rechercher / remplacer' },
      { keys: ['\\'], label: 'Autocomplétion des commandes du style et des extraits' },
      { keys: ['Ctrl', 'Espace'], sep: '+', label: 'Forcer l’autocomplétion' },
      { keys: ['Ctrl', 'Z'], sep: '+', label: 'Annuler (Ctrl+Maj+Z : rétablir)' },
      { keys: ['Ctrl', 'D'], sep: '+', label: 'Sélectionner l’occurrence suivante' },
      { keys: ['Alt', '↑↓'], sep: '+', label: 'Déplacer la ligne' },
      { keys: ['F8'], label: 'Faute d’orthographe suivante (Maj+F8 : précédente)' },
    ],
  },
  {
    key: 'notes',
    title: 'Notes et Markdown',
    match: (p) => /\/read$/.test(p) || /\/docs$/.test(p),
    items: [{ keys: ['Ctrl', 'S'], sep: '+', label: 'Enregistrer la note' }],
  },
]

function isTypingTarget(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null
  if (!el) return false
  const tag = el.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable
}

export function ShortcutsHelp() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === '?' && !e.ctrlKey && !e.metaKey && !e.altKey && !isTypingTarget(e.target)) {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const ordered = [...SECTIONS].sort((a, b) => {
    const ca = a.key !== 'global' && a.match(pathname) ? 0 : 1
    const cb = b.key !== 'global' && b.match(pathname) ? 0 : 1
    return ca - cb
  })

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="h-6 w-6 inline-flex items-center justify-center rounded opacity-80 hover:opacity-100 hover:bg-white/10 transition-colors"
        title="Raccourcis clavier (?)"
        aria-label="Raccourcis clavier"
      >
        <KeyboardIcon />
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Raccourcis clavier" size="lg" description="Appuyer sur ? pour ouvrir ou fermer cette aide.">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-5 text-sm">
          {ordered.map((s) => {
            const current = s.key !== 'global' && s.match(pathname)
            return (
              <section key={s.key}>
                <h3 className="text-xs uppercase tracking-wider text-slate-400 font-medium mb-2 flex items-center gap-2">
                  {s.title}
                  {current && <span className="normal-case tracking-normal text-[10px] px-1.5 rounded bg-blue-50 text-blue-700">cette page</span>}
                </h3>
                <ul className="space-y-1.5">
                  {s.items.map((it, i) => (
                    <li key={i} className="flex items-baseline gap-3">
                      <span className="shrink-0 w-28 flex items-center gap-1 flex-wrap">
                        {it.keys.map((k, j) => (
                          <span key={j} className="flex items-center gap-1">
                            {j > 0 && <span className="text-slate-400 text-xs">{it.sep ?? '+'}</span>}
                            <Kbd>{k}</Kbd>
                          </span>
                        ))}
                      </span>
                      <span className="text-slate-700">{it.label}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      </Modal>
    </>
  )
}
