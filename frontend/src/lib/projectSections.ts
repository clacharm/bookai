/** U3 (v0.16) : sections d'un projet (navigation sous le fil d'Ariane). */

export interface ProjectSection {
  key: string
  label: string
  icon: string
  /** Chemin relatif à `/projects/:slug` ; `file` ajoute `?file=<main>`. */
  path: string
  file?: boolean
  title: string
  /** Visible seulement si le projet a des documents étudiant/enseignant. */
  documentsOnly?: boolean
}

export const PROJECT_SECTIONS: ProjectSection[] = [
  { key: '', label: "Vue d'ensemble", icon: '🏠', path: '', title: 'Métadonnées, fichiers, actions' },
  { key: 'correct', label: 'Corriger', icon: '✅', path: '/correct', file: true, title: 'Session de correction interactive' },
  { key: 'edit', label: 'Éditer', icon: '✏️', path: '/edit', file: true, title: 'Éditeur LaTeX (palette, orthographe)' },
  { key: 'search', label: 'Rechercher', icon: '🔎', path: '/search', title: 'Recherche plein texte dans les .tex (I4)' },
  { key: 'dashboard', label: 'Dashboard', icon: '📊', path: '/dashboard', title: 'Avancement, statistiques' },
  { key: 'analyze', label: 'Analyses', icon: '🧭', path: '/analyze', title: 'Références, TODO, termes' },
  { key: 'audit', label: 'Audit', icon: '🔍', path: '/audit', title: 'Audit TeXtidote' },
  { key: 'allowlist', label: 'Dictionnaire', icon: '📖', path: '/allowlist', title: 'Dictionnaire technique (allowlist)' },
  { key: 'decisions', label: 'Décisions', icon: '⚙', path: '/decisions', title: 'Décisions de correction persistées' },
  { key: 'appearance', label: 'Apparence', icon: '🎨', path: '/appearance', title: 'Palette et fichiers .sty' },
  { key: 'specs', label: 'Specs', icon: '🗂', path: '/specs', title: 'Specs du livre' },
  { key: 'docs', label: 'Doc', icon: '📚', path: '/docs', title: 'Documentation du projet' },
  { key: 'documents', label: 'Documents', icon: '🎓', path: '/documents', title: 'Versions étudiant / enseignant', documentsOnly: true },
  { key: 'translate', label: 'Traduire', icon: '🌐', path: '/translate', title: 'Traduction du livre (glossaire, modèles, revue)' },
  { key: 'git', label: 'Git', icon: '🌿', path: '/git', title: 'Historique, commits, synchronisation' },
]

