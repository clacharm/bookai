/** I8c (v0.16) : bibliothèque d'extraits LaTeX pour la palette, le menu
 *  « Insérer » et l'autocomplétion — maths (amsmath, siunitx), figures TikZ,
 *  circuits (circuitikz) et graphiques (pgfplots). Tous les paquets et
 *  bibliothèques utilisés sont chargés par `livre-commun.sty` ; les couleurs
 *  sont celles de la palette du livre (`colPrincipal`, `colClair`…).
 *
 *  Dans un extrait, `$0` marque la position du curseur après insertion. */

export type SnippetCategory = 'maths' | 'tikz' | 'circuits' | 'plots'

export interface Snippet {
  /** Libellé court (menu, palette). */
  label: string
  /** Ce que ça produit, en une phrase. */
  doc: string
  /** Texte inséré ; `$0` = curseur. */
  snippet: string
  /** Libellé proposé à l'autocomplétion sur `\` (ex. `\frac`, `\begin{align}`). */
  completion?: string
  /** Section dans la palette. */
  section: string
}

export const SNIPPET_CATEGORIES: Array<{ key: SnippetCategory; label: string; title: string }> = [
  { key: 'maths', label: '∑ Maths', title: 'Équations, symboles, unités (amsmath, siunitx)' },
  { key: 'tikz', label: '✏️ TikZ', title: 'Schémas, blocs, flèches (tikz, positioning, arrows.meta)' },
  { key: 'circuits', label: '⚡ Circuits', title: 'Schémas électroniques (circuitikz)' },
  { key: 'plots', label: '📈 Graphiques', title: 'Courbes et histogrammes (pgfplots)' },
]

const MATHS: Snippet[] = [
  // --- Environnements
  { section: 'Environnements', label: 'equation (numérotée)', doc: 'Équation seule, numérotée, référençable par \\label', completion: '\\begin{equation}',
    snippet: '\\begin{equation}\n  $0\n  \\label{eq:}\n\\end{equation}' },
  { section: 'Environnements', label: 'equation* (sans numéro)', doc: 'Équation seule, non numérotée', completion: '\\begin{equation*}',
    snippet: '\\begin{equation*}\n  $0\n\\end{equation*}' },
  { section: 'Environnements', label: 'align (système aligné)', doc: 'Plusieurs lignes alignées sur &, chaque ligne numérotée (\\nonumber pour en exclure une)', completion: '\\begin{align}',
    snippet: '\\begin{align}\n  $0 &= \\\\\n   &= \n\\end{align}' },
  { section: 'Environnements', label: 'align* (aligné, sans numéros)', doc: 'Lignes alignées sur &, sans numérotation', completion: '\\begin{align*}',
    snippet: '\\begin{align*}\n  $0 &= \\\\\n   &= \n\\end{align*}' },
  { section: 'Environnements', label: 'gather (centrées)', doc: 'Plusieurs équations centrées, numérotées, séparées par \\\\', completion: '\\begin{gather}',
    snippet: '\\begin{gather}\n  $0\n\\end{gather}' },
  { section: 'Environnements', label: 'cases (par morceaux)', doc: 'Définition par cas, à utiliser dans une équation', completion: '\\begin{cases}',
    snippet: '\\begin{cases}\n  $0 & \\text{si } \\\\\n   & \\text{sinon}\n\\end{cases}' },
  { section: 'Environnements', label: 'pmatrix (matrice)', doc: 'Matrice entre parenthèses ; bmatrix pour des crochets', completion: '\\begin{pmatrix}',
    snippet: '\\begin{pmatrix}\n  $0 & \\\\\n   & \n\\end{pmatrix}' },
  { section: 'Environnements', label: 'subequations', doc: 'Numérotation (3a), (3b)… pour un groupe d’équations', completion: '\\begin{subequations}',
    snippet: '\\begin{subequations}\n  \\begin{align}\n    $0 &= \\\\\n     &= \n  \\end{align}\n\\end{subequations}' },
  { section: 'Environnements', label: 'maths en ligne $…$', doc: 'Formule dans le texte', snippet: '$$0$' },
  { section: 'Environnements', label: 'maths hors texte \\[…\\]', doc: 'Formule centrée non numérotée', snippet: '\\[\n  $0\n\\]' },
  // --- Constructions
  { section: 'Constructions', label: '\\frac{a}{b}', doc: 'Fraction', completion: '\\frac', snippet: '\\frac{$0}{}' },
  { section: 'Constructions', label: '\\dfrac{a}{b}', doc: 'Fraction en taille hors-texte (dans le texte)', completion: '\\dfrac', snippet: '\\dfrac{$0}{}' },
  { section: 'Constructions', label: '\\sqrt{x}', doc: 'Racine carrée ; \\sqrt[n]{x} pour la n-ième', completion: '\\sqrt', snippet: '\\sqrt{$0}' },
  { section: 'Constructions', label: '\\sum_{i=1}^{n}', doc: 'Somme avec bornes', completion: '\\sum', snippet: '\\sum_{$0}^{}' },
  { section: 'Constructions', label: '\\prod_{i=1}^{n}', doc: 'Produit avec bornes', completion: '\\prod', snippet: '\\prod_{$0}^{}' },
  { section: 'Constructions', label: '\\int_{a}^{b} … \\,dx', doc: 'Intégrale avec bornes', completion: '\\int', snippet: '\\int_{$0}^{} \\,\\mathrm{d}x' },
  { section: 'Constructions', label: '\\lim_{x \\to 0}', doc: 'Limite', completion: '\\lim', snippet: '\\lim_{$0 \\to }' },
  { section: 'Constructions', label: 'dérivée d/dt', doc: 'Dérivée avec d droit (convention française)', snippet: '\\frac{\\mathrm{d}$0}{\\mathrm{d}t}' },
  { section: 'Constructions', label: 'dérivée partielle ∂/∂x', doc: 'Dérivée partielle', completion: '\\partial', snippet: '\\frac{\\partial $0}{\\partial x}' },
  { section: 'Constructions', label: '\\left( … \\right)', doc: 'Parenthèses à la taille du contenu', completion: '\\left', snippet: '\\left( $0 \\right)' },
  { section: 'Constructions', label: '\\vec{v}', doc: 'Vecteur (flèche)', completion: '\\vec', snippet: '\\vec{$0}' },
  { section: 'Constructions', label: '\\overline{x}', doc: 'Barre (moyenne, complément)', completion: '\\overline', snippet: '\\overline{$0}' },
  { section: 'Constructions', label: '\\hat{x}, \\tilde{x}', doc: 'Chapeau (estimateur), tilde', completion: '\\hat', snippet: '\\hat{$0}' },
  { section: 'Constructions', label: '\\mathbf{M}', doc: 'Gras (matrice, vecteur)', completion: '\\mathbf', snippet: '\\mathbf{$0}' },
  { section: 'Constructions', label: '\\mathrm{texte}', doc: 'Romain droit (unités, indices textuels)', completion: '\\mathrm', snippet: '\\mathrm{$0}' },
  { section: 'Constructions', label: '\\text{mots}', doc: 'Texte normal dans une formule', completion: '\\text', snippet: '\\text{$0}' },
  { section: 'Constructions', label: 'x^{n}, x_{i}', doc: 'Exposant, indice', snippet: 'x_{$0}^{}' },
  { section: 'Constructions', label: '\\binom{n}{k}', doc: 'Coefficient binomial', completion: '\\binom', snippet: '\\binom{$0}{}' },
  // --- Symboles
  { section: 'Symboles', label: 'α β γ δ ε θ λ μ π σ τ ω', doc: 'Lettres grecques minuscules', snippet: '\\alpha $0' },
  { section: 'Symboles', label: 'Δ Σ Ω Φ', doc: 'Lettres grecques majuscules', snippet: '\\Delta $0' },
  { section: 'Symboles', label: '≤ ≥ ≠ ≈ ≡', doc: '\\leq \\geq \\neq \\approx \\equiv', snippet: '\\leq $0' },
  { section: 'Symboles', label: '× · ÷ ±', doc: '\\times \\cdot \\div \\pm', snippet: '\\times $0' },
  { section: 'Symboles', label: '→ ⇒ ⇔ ∞', doc: '\\to \\Rightarrow \\Leftrightarrow \\infty', snippet: '\\to $0' },
  { section: 'Symboles', label: '∈ ∉ ⊂ ∪ ∩ ∀ ∃', doc: '\\in \\notin \\subset \\cup \\cap \\forall \\exists', snippet: '\\in $0' },
  { section: 'Symboles', label: 'ℝ ℕ ℤ ℂ', doc: '\\mathbb{R} … (amssymb)', completion: '\\mathbb', snippet: '\\mathbb{$0}' },
  { section: 'Symboles', label: '… ⋯ ⋮', doc: '\\ldots \\cdots \\vdots', snippet: '\\ldots $0' },
  // --- Unités (siunitx)
  { section: 'Unités (siunitx)', label: '\\qty{3.3}{\\volt}', doc: 'Nombre + unité, espace et format corrects (locale FR : 3,3 V)', completion: '\\qty', snippet: '\\qty{$0}{}' },
  { section: 'Unités (siunitx)', label: '\\unit{\\milli\\ampere}', doc: 'Unité seule', completion: '\\unit', snippet: '\\unit{$0}' },
  { section: 'Unités (siunitx)', label: '\\num{1.5e6}', doc: 'Nombre formaté (séparateurs, puissance de 10)', completion: '\\num', snippet: '\\num{$0}' },
  { section: 'Unités (siunitx)', label: '\\qtyrange{1}{10}{\\volt}', doc: 'Plage : de 1 à 10 V', completion: '\\qtyrange', snippet: '\\qtyrange{$0}{}{}' },
  { section: 'Unités (siunitx)', label: '\\ang{90}', doc: 'Angle en degrés', completion: '\\ang', snippet: '\\ang{$0}' },
  { section: 'Unités (siunitx)', label: 'unités courantes', doc: '\\volt \\ampere \\ohm \\watt \\hertz \\second \\metre \\gram \\celsius \\percent, préfixes \\kilo \\milli \\micro \\nano \\mega',
    snippet: '\\qty{$0}{\\kilo\\ohm}' },
]

const TIKZ: Snippet[] = [
  { section: 'Figures', label: 'figure avec tikzpicture', doc: 'Figure flottante complète : schéma, légende, label', completion: '\\begin{tikzpicture}',
    snippet: '\\begin{figure}[htbp]\n  \\centering\n  \\begin{tikzpicture}[\n    bloc/.style={draw=colPrincipal, thick, fill=colClair, rounded corners=2pt,\n      minimum width=28mm, minimum height=10mm, align=center, font=\\small},\n    fleche/.style={-{Stealth[length=2.5mm]}, thick, colGrisFonce}\n  ]\n    $0\n  \\end{tikzpicture}\n  \\caption{}\n  \\label{fig:}\n\\end{figure}' },
  { section: 'Figures', label: 'tikzpicture nu', doc: 'Environnement seul, sans figure flottante',
    snippet: '\\begin{tikzpicture}\n  $0\n\\end{tikzpicture}' },
  { section: 'Figures', label: 'chaîne de blocs (capteur → traitement → cloud)', doc: 'Blocs alignés reliés par des flèches, avec positioning',
    snippet: '\\begin{tikzpicture}[\n  bloc/.style={draw=colPrincipal, thick, fill=colClair, rounded corners=2pt,\n    minimum width=26mm, minimum height=10mm, align=center, font=\\small},\n  fleche/.style={-{Stealth[length=2.5mm]}, thick, colGrisFonce},\n  node distance=8mm\n]\n  \\node[bloc] (a) {$0Capteur};\n  \\node[bloc, right=of a] (b) {Traitement};\n  \\node[bloc, right=of b] (c) {Transmission};\n  \\draw[fleche] (a) -- (b);\n  \\draw[fleche] (b) -- (c);\n\\end{tikzpicture}' },
  { section: 'Figures', label: 'pile de couches', doc: 'Couches empilées (modèle en couches), étiquettes à droite',
    snippet: '\\begin{tikzpicture}[\n  couche/.style={draw=colPrincipal, thick, fill=colClair, minimum width=80mm,\n    minimum height=9mm, align=center, font=\\small},\n  detail/.style={font=\\footnotesize, color=colGrisFonce, anchor=west}\n]\n  \\node[couche] (l1) {$0Application};\n  \\node[couche, below=1mm of l1] (l2) {Transport};\n  \\node[couche, below=1mm of l2] (l3) {Réseau};\n  \\node[detail, right=2mm of l1.east] {messages};\n  \\node[detail, right=2mm of l2.east] {flux};\n  \\node[detail, right=2mm of l3.east] {adressage};\n\\end{tikzpicture}' },
  { section: 'Figures', label: 'cycle (boucle de contrôle)', doc: 'Quatre blocs en carré reliés en boucle',
    snippet: '\\begin{tikzpicture}[\n  bloc/.style={draw=colPrincipal, thick, fill=colClair, rounded corners=2pt,\n    minimum width=24mm, minimum height=9mm, align=center, font=\\small},\n  fleche/.style={-{Stealth[length=2.5mm]}, thick, colGrisFonce},\n  node distance=10mm and 18mm\n]\n  \\node[bloc] (mesure) {$0Mesure};\n  \\node[bloc, right=of mesure] (decision) {Décision};\n  \\node[bloc, below=of decision] (action) {Action};\n  \\node[bloc, left=of action] (systeme) {Système};\n  \\draw[fleche] (mesure) -- (decision);\n  \\draw[fleche] (decision) -- (action);\n  \\draw[fleche] (action) -- (systeme);\n  \\draw[fleche] (systeme) -- (mesure);\n\\end{tikzpicture}' },
  { section: 'Figures', label: 'chronogramme (signal numérique)', doc: 'Axe du temps et signal en créneaux',
    snippet: '\\begin{tikzpicture}[x=8mm, y=6mm, font=\\small]\n  \\draw[-{Stealth}] (0,0) -- (9,0) node[right] {$t$};\n  \\draw[-{Stealth}] (0,0) -- (0,2.2) node[above] {niveau};\n  \\draw[thick, colPrincipal] (0,0) -- (1,0) -- (1,1.5) -- (3,1.5) -- (3,0) -- (5,0) -- (5,1.5) -- (6,1.5) -- (6,0) -- (8,0);\n  \\foreach \\x in {1,...,8} \\draw (\\x,-0.1) -- (\\x,0.1);\n  $0\n\\end{tikzpicture}' },
  { section: 'Éléments', label: '\\node[bloc] (nom) {texte};', doc: 'Nœud nommé, à placer avec right=of / below=of', completion: '\\node',
    snippet: '\\node[$0] () {};' },
  { section: 'Éléments', label: '\\draw[->] (a) -- (b);', doc: 'Flèche entre deux nœuds ; |- ou -| pour un coude', completion: '\\draw',
    snippet: '\\draw[-{Stealth[length=2.5mm]}, thick, colGrisFonce] ($0) -- ();' },
  { section: 'Éléments', label: 'flèche avec étiquette', doc: 'Texte au milieu de la flèche',
    snippet: '\\draw[-{Stealth[length=2.5mm]}, thick, colGrisFonce] ($0) -- node[above, font=\\footnotesize] {} ();' },
  { section: 'Éléments', label: 'accolade de regroupement', doc: 'decorations.pathreplacing : accolade le long d’un segment',
    snippet: '\\draw[decorate, decoration={brace, amplitude=4pt}] ($0) -- () node[midway, above=4pt, font=\\footnotesize] {};' },
  { section: 'Éléments', label: 'cadre autour de nœuds (fit)', doc: 'Rectangle englobant plusieurs nœuds, en arrière-plan',
    snippet: '\\begin{scope}[on background layer]\n  \\node[draw=colMoyen, dashed, rounded corners, fit=($0) (), inner sep=3mm, label={[font=\\footnotesize]above:}] {};\n\\end{scope}' },
  { section: 'Éléments', label: '\\foreach', doc: 'Répétition : \\foreach \\i in {1,...,4}', completion: '\\foreach',
    snippet: '\\foreach \\i in {$0} {\n  \n}' },
  { section: 'Éléments', label: 'coordonnée calculée (calc)', doc: '($(a)!0.5!(b)$) = milieu de a et b',
    snippet: '($($0)!0.5!()$)' },
]

const CIRCUITS: Snippet[] = [
  { section: 'Schémas complets', label: 'figure avec circuitikz', doc: 'Figure flottante : schéma électronique, légende, label', completion: '\\begin{circuitikz}',
    snippet: '\\begin{figure}[htbp]\n  \\centering\n  \\begin{circuitikz}[american, scale=0.9, font=\\small]\n    $0\n  \\end{circuitikz}\n  \\caption{}\n  \\label{fig:}\n\\end{figure}' },
  { section: 'Schémas complets', label: 'pont diviseur de tension', doc: 'Deux résistances en série, Vout au point milieu',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\draw (0,3) node[left] {$V_{in}$} to[short, o-] (0,3)\n    to[R=$R_1$] (0,1.5) to[R=$R_2$] (0,0) node[ground] {};\n  \\draw (0,1.5) to[short, -o] (1.5,1.5) node[right] {$V_{out}$};\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'filtre RC passe-bas', doc: 'R en série, C vers la masse',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\draw (0,2) node[left] {$V_{in}$} to[short, o-] (0,2) to[R=$R$] (2.5,2)\n    to[short, -o] (4,2) node[right] {$V_{out}$};\n  \\draw (2.5,2) to[C=$C$] (2.5,0) node[ground] {};\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'LED + résistance sur une pile', doc: 'Boucle pile, résistance de limitation, LED',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\draw (0,0) to[battery1, l=$\\qty{3.3}{\\volt}$] (0,3)\n    to[R=$R$] (3,3)\n    to[led, l=LED] (3,0) -- (0,0);\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'amplificateur inverseur (AOP)', doc: 'Op amp avec R1 à l’entrée et R2 en contre-réaction',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\node[op amp] (oa) {};\n  \\draw (oa.-) to[R=$R_1$, -o] ++(-2.5,0) node[left] {$V_{in}$};\n  \\draw (oa.+) -- ++(-0.5,0) node[ground] {};\n  \\draw (oa.-) -- ++(0,1.5) to[R=$R_2$] ++(2.6,0) -| (oa.out);\n  \\draw (oa.out) to[short, -o] ++(1,0) node[right] {$V_{out}$};\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'pont de Wheatstone (capteur résistif)', doc: 'Quatre résistances en losange, mesure entre les points milieux',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\draw (0,0) to[R=$R_1$] (2,2) to[R=$R_2$] (4,0)\n    to[R=$R_3$] (2,-2) to[R, l=$R_x$] (0,0);\n  \\draw (2,2) to[short, -o] (2,3) node[above] {$V_{cc}$};\n  \\draw (2,-2) node[ground] {};\n  \\draw (0,0) to[voltmeter, l=$V_m$] (4,0);\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'transistor NPN en commutation', doc: 'Charge au collecteur, résistance de base, émetteur à la masse',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\node[npn] (q) {};\n  \\draw (q.B) to[R=$R_B$, -o] ++(-2.5,0) node[left] {commande};\n  \\draw (q.E) -- ++(0,-0.5) node[ground] {};\n  \\draw (q.C) to[R=$R_C$] ++(0,2) to[short, -o] ++(0,0.5) node[above] {$V_{cc}$};\n  $0\n\\end{circuitikz}' },
  { section: 'Schémas complets', label: 'capteur analogique → ADC', doc: 'Source, filtre et bloc ADC (nœud rectangulaire)',
    snippet: '\\begin{circuitikz}[american, font=\\small]\n  \\draw (0,0) to[sV, l=capteur] (0,2) to[R=$R$] (2.5,2)\n    to[short] (3.5,2) node[draw, thick, minimum width=16mm, minimum height=10mm, anchor=west] (adc) {ADC};\n  \\draw (2.5,2) to[C=$C$] (2.5,0) -- (0,0) node[ground] {};\n  $0\n\\end{circuitikz}' },
  { section: 'Composants (to[...])', label: 'résistance to[R=$R$]', doc: 'Résistance avec étiquette', snippet: 'to[R=$$0$] ' },
  { section: 'Composants (to[...])', label: 'condensateur to[C=$C$]', doc: 'Condensateur ; pC = polarisé', snippet: 'to[C=$$0$] ' },
  { section: 'Composants (to[...])', label: 'bobine to[L=$L$]', doc: 'Inductance', snippet: 'to[L=$$0$] ' },
  { section: 'Composants (to[...])', label: 'diode to[D]', doc: 'Diode ; led, zD (zener), pD (photodiode), sD (Schottky)', snippet: 'to[D$0] ' },
  { section: 'Composants (to[...])', label: 'pile to[battery1]', doc: 'Pile ; V = source de tension, I = source de courant, sV = sinusoïdale', snippet: 'to[battery1, l=$$0$] ' },
  { section: 'Composants (to[...])', label: 'interrupteur to[nos]', doc: 'nos = normalement ouvert, ncs = normalement fermé, spdt = inverseur', snippet: 'to[nos$0] ' },
  { section: 'Composants (to[...])', label: 'ampèremètre / voltmètre', doc: 'to[ammeter] et to[voltmeter]', snippet: 'to[ammeter$0] ' },
  { section: 'Composants (to[...])', label: 'fil avec bornes to[short, o-o]', doc: 'short = fil ; o- / -o = borne ouverte, *-* = jonction', snippet: 'to[short, $0o-o] ' },
  { section: 'Composants (nœuds)', label: 'masse node[ground]', doc: 'Masse ; rground, sground pour d’autres styles', snippet: 'node[ground] {}$0' },
  { section: 'Composants (nœuds)', label: 'AOP node[op amp]', doc: 'Ancrages : .-, .+, .out', snippet: 'node[op amp] ($0) {}' },
  { section: 'Composants (nœuds)', label: 'transistor node[npn] / [nmos]', doc: 'Ancrages : .B .C .E (bipolaire), .G .D .S (MOS)', snippet: 'node[npn] ($0) {}' },
  { section: 'Composants (nœuds)', label: 'étiquette de tension / courant', doc: 'v=$u$ et i=$i$ dans les options du composant', snippet: 'to[R=$R$, v=$u$, i=$i$] $0' },
]

const PLOTS: Snippet[] = [
  { section: 'Graphiques', label: 'courbe à partir de points', doc: 'Axe avec grille, une série de coordonnées', completion: '\\begin{axis}',
    snippet: '\\begin{figure}[htbp]\n  \\centering\n  \\begin{tikzpicture}\n    \\begin{axis}[\n      width=0.85\\linewidth, height=6cm,\n      xlabel={$0}, ylabel={},\n      grid=major, grid style={colGrisClair},\n      legend pos=north west, legend style={font=\\footnotesize},\n      tick label style={font=\\footnotesize}, label style={font=\\small}\n    ]\n      \\addplot[colPrincipal, thick, mark=*, mark size=1.2pt] coordinates {\n        (0, 0) (1, 1) (2, 4) (3, 9)\n      };\n      \\addlegendentry{série 1}\n    \\end{axis}\n  \\end{tikzpicture}\n  \\caption{}\n  \\label{fig:}\n\\end{figure}' },
  { section: 'Graphiques', label: 'courbe d’une fonction', doc: 'Tracé d’une expression (domain, samples)',
    snippet: '\\begin{tikzpicture}\n  \\begin{axis}[width=0.85\\linewidth, height=6cm, xlabel={$x$}, ylabel={$y$}, grid=major, domain=0:10, samples=100]\n    \\addplot[colPrincipal, thick] {$0exp(-x/3)*sin(deg(2*x))};\n  \\end{axis}\n\\end{tikzpicture}' },
  { section: 'Graphiques', label: 'données depuis un fichier CSV', doc: 'table[col sep=comma, x=…, y=…] {fichier.csv}',
    snippet: '\\begin{tikzpicture}\n  \\begin{axis}[width=0.85\\linewidth, height=6cm, xlabel={$0}, ylabel={}, grid=major]\n    \\addplot[colPrincipal, thick] table[col sep=comma, x=t, y=valeur] {donnees/mesures.csv};\n  \\end{axis}\n\\end{tikzpicture}' },
  { section: 'Graphiques', label: 'histogramme (ybar)', doc: 'Barres verticales avec catégories en abscisse',
    snippet: '\\begin{tikzpicture}\n  \\begin{axis}[\n    ybar, bar width=9pt, width=0.85\\linewidth, height=6cm,\n    symbolic x coords={$0A, B, C}, xtick=data,\n    ylabel={}, nodes near coords, nodes near coords style={font=\\footnotesize},\n    ymin=0, enlarge x limits=0.25\n  ]\n    \\addplot[fill=colClair, draw=colPrincipal] coordinates {(A, 12) (B, 25) (C, 8)};\n  \\end{axis}\n\\end{tikzpicture}' },
  { section: 'Graphiques', label: 'deux séries + légende', doc: 'Deux \\addplot avec \\legend',
    snippet: '\\begin{tikzpicture}\n  \\begin{axis}[width=0.85\\linewidth, height=6cm, xlabel={$0}, ylabel={}, grid=major, legend pos=north west]\n    \\addplot[colPrincipal, thick] coordinates {(0,0) (1,2) (2,3)};\n    \\addplot[colAccent, thick, dashed] coordinates {(0,1) (1,1.5) (2,2.5)};\n    \\legend{mesure, modèle}\n  \\end{axis}\n\\end{tikzpicture}' },
  { section: 'Graphiques', label: 'axe logarithmique', doc: 'semilogxaxis / loglogaxis (réponse en fréquence)',
    snippet: '\\begin{tikzpicture}\n  \\begin{semilogxaxis}[width=0.85\\linewidth, height=6cm, xlabel={$f$ (Hz)}, ylabel={gain (dB)}, grid=both, domain=1:1e5, samples=200]\n    \\addplot[colPrincipal, thick] {$0-10*log10(1+(x/1000)^2)};\n  \\end{semilogxaxis}\n\\end{tikzpicture}' },
  { section: 'Éléments', label: '\\addplot coordinates', doc: 'Série de points', completion: '\\addplot', snippet: '\\addplot[colPrincipal, thick] coordinates {$0};' },
  { section: 'Éléments', label: '\\addlegendentry', doc: 'Légende de la dernière série', completion: '\\addlegendentry', snippet: '\\addlegendentry{$0}' },
]

export const SNIPPETS: Record<SnippetCategory, Snippet[]> = {
  maths: MATHS,
  tikz: TIKZ,
  circuits: CIRCUITS,
  plots: PLOTS,
}

/** Composants circuitikz proposés après `to[`. */
export const CIRCUIT_COMPONENTS: Array<{ name: string; doc: string }> = [
  { name: 'R', doc: 'résistance' },
  { name: 'vR', doc: 'résistance variable' },
  { name: 'C', doc: 'condensateur' },
  { name: 'pC', doc: 'condensateur polarisé' },
  { name: 'L', doc: 'bobine' },
  { name: 'D', doc: 'diode' },
  { name: 'led', doc: 'LED' },
  { name: 'zD', doc: 'diode Zener' },
  { name: 'pD', doc: 'photodiode' },
  { name: 'sD', doc: 'diode Schottky' },
  { name: 'battery1', doc: 'pile' },
  { name: 'V', doc: 'source de tension' },
  { name: 'I', doc: 'source de courant' },
  { name: 'sV', doc: 'source sinusoïdale' },
  { name: 'short', doc: 'fil' },
  { name: 'open', doc: 'circuit ouvert' },
  { name: 'nos', doc: 'interrupteur normalement ouvert' },
  { name: 'ncs', doc: 'interrupteur normalement fermé' },
  { name: 'spdt', doc: 'inverseur' },
  { name: 'ammeter', doc: 'ampèremètre' },
  { name: 'voltmeter', doc: 'voltmètre' },
  { name: 'lamp', doc: 'lampe' },
  { name: 'fuse', doc: 'fusible' },
  { name: 'thermistor', doc: 'thermistance' },
  { name: 'photoresistor', doc: 'photorésistance' },
  { name: 'pR', doc: 'potentiomètre' },
  { name: 'Tnpn', doc: 'transistor NPN en ligne' },
  { name: 'crystal', doc: 'quartz' },
]

/** Tous les extraits ayant un libellé d'autocomplétion. */
export function completionSnippets(): Snippet[] {
  return (Object.keys(SNIPPETS) as SnippetCategory[]).flatMap((k) => SNIPPETS[k].filter((s) => s.completion))
}
