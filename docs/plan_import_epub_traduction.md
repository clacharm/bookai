# Plan — import EPUB et traduction d'un projet

Branche `epub-import-traduction`. Deux fonctions nouvelles : transformer un EPUB
en projet LaTeX Bookai qui compile, puis traduire un projet (importé ou écrit
dans Bookai) dans le projet même (`livre-<langue>.tex` → `livre-<langue>.pdf`),
unité par unité, avec un modèle choisi.

## 1. Import EPUB → projet Bookai

### Chaîne

```
book.epub ─► lecture (zip, container.xml, OPF, spine, nav/NCX, métadonnées)
          ─► XHTML nettoyé (arbre ElementTree ; repli tolérant html.parser si le XML est mal formé)
          ─► réécritures sur l'arbre : ancres globales, notes, figures, légendes, encadrés, index/sommaire écartés
          ─► découpage en chapitres (niveau de titre « chapitre » déduit du livre)
          ─► pandoc (HTML → LaTeX, un seul appel pour tout le livre, marqueurs de découpe)
          ─► post-traitement (notes, renvois, code, tableaux) ─► projet (book.toml, livre.tex, chapitres/, figures/)
```

Pas de nouvelle dépendance Python pour l'analyse (zipfile + xml.etree + html.parser) ;
pandoc et les convertisseurs d'images sont des outils externes, comme latexmk ou
tex4ebook (absence signalée clairement). Pillow est ajouté pour convertir les
images matricielles (WebP, GIF, BMP, TIFF → PNG) de façon portable.

### Correspondances

| EPUB | Projet Bookai |
|---|---|
| métadonnées OPF (titre, auteurs, langue, date, éditeur, droits, ISBN, description) | `book.toml` (`[project]`, `[library]`, `[meta]` : `source = "epub"`, isbn, éditeur…) ; `\title`, `\author`, `\date` |
| langue (`dc:language`) | option babel de `livre.tex` (english, french, ngerman…) |
| ordre du spine (items `linear="no"` ignorés), document nav/NCX | ordre des `\include` ; le sommaire EPUB est remplacé par `\tableofcontents` |
| couverture (`cover-image` ou `<meta name="cover">`) | `figures/couverture.<ext>`, première page du livre, `[library] cover` |
| pages de couverture/titre (texte = métadonnées seules) | écartées (titre refait par `\maketitle`) ; la page de copyright est gardée |
| titres h1–h6 | niveau « chapitre » = plus petit niveau présent au moins deux fois ; les suivants → `\section` … `\paragraph` ; « Part/Partie N » → `\part` |
| un chapitre | `chapitres/NN-slug.tex` ; avant le premier chapitre numéroté → `frontmatter/` ; « Appendix/Annexe X » → `annexes/` après `\appendix` ; après le dernier chapitre ou annexe → `backmatter/` |
| numéro dans le titre (« 1 ⏎ TITRE », « Chapter 3: … ») | retiré : LaTeX numérote |
| listes, listes de définitions, citations | `itemize`, `enumerate`, `description`, `quote` (pandoc) |
| tableaux (`thead`, `colspan`) | `longtable` + booktabs ; largeurs de colonnes calculées d'après la longueur du texte (pas de débordement) ; légende « Table 1-1: … » placée avant le tableau → `\caption` + `\label` |
| `<pre>` | environnement `codeblock` (fvextra, coupure des longues lignes) ; `<code>` → `\texttt` |
| notes (`epub:type="noteref"/"footnote"`, `role="doc-noteref"`, appel `<sup><a>` vers un bloc court qui renvoie à l'appel) | `\footnote{…}` à l'endroit de l'appel ; le bloc de note et une section « Notes/Footnotes » devenue vide disparaissent |
| liens internes (`autre.xhtml#id`) | ids rendus uniques par fichier ; seuls les ids réellement visés sont gardés (`\label`) ; « Figure 1-2 », « Table 4-4 », « Chapter 5 » liés → `Figure~\ref{…}` ; autres → `\hyperref` |
| liens externes | `\href` |
| images (`<img>`, `<svg><image>`) | `figures/<chapitre>/<nn>-<légende ou nom>.<ext>` ; format réel lu dans les octets ; JPEG/PNG/PDF gardés, SVG → PDF (rsvg-convert, sinon inkscape), WebP/GIF/BMP/TIFF → PNG (Pillow, sinon magick/sips) ; image manquante ou non convertible → cadre « image absente » + avertissement |
| figure : `<figure>`/`<figcaption>`, ou bloc image suivi d'un paragraphe « Figure 1-1: … » | `figure` + `\caption` (préfixe numéroté retiré) + `\label` |
| encadrés (`aside`, classes note/warning/tip/sidebar, `epub:type` note/tip/sidebar) | `encadre` (tcolorbox) titré par le premier paragraphe en gras (« WARNING ») |
| MathML | maths LaTeX (pandoc) |
| index EPUB (listes de numéros de pages liés), sommaire en dur | écartés (signalés dans le rapport) |
| marqueurs de page (`epub:type="pagebreak"`), classes CSS, polices, couleurs | ignorés |

Le projet produit compile avec **LuaLaTeX** (`latexmk -lualatex`, dans `[latex] command`),
seul moteur qui accepte n'importe quel texte Unicode d'un EPUB ; un style local
`livre-import.sty` (fontspec, polices Latin Modern avec repli DejaVu/FreeSerif pour
les glyphes absents comme ➊, longtable, fvextra, tcolorbox, hyperref) remplace
`livre-commun.sty` (pdfLaTeX, babel français imposé). Le dépôt Git est créé
(premier commit) comme pour un livre créé par modèle.

Rapport `import/rapport-import.md` : chapitres, figures, tableaux, blocs de code,
notes, images converties, éléments écartés ou perdus, avertissements.

### Ce qui est perdu (assumé)
Mise en forme CSS (couleurs, polices, marges, flottants), formatage à l'intérieur des
blocs de code (gras de saisie), numéros de pages et index (pas de `\index`
reconstruit), contenus scriptés ou audio/vidéo, SVG en ligne complexes, mise en
page fixe (EPUB « fixed layout » : texte extrait, mise en page perdue).

### Accès
- CLI : `bookai import-epub livre.epub [--dest DIR] [--slug S] [--no-git] [--compile]`
  (défaut : `~/Mes_Livres/<slug>`).
- API : `POST /api/projects/import-epub?slug=…` (corps = octets de l'EPUB, pas de multipart),
  réponse : slug, chemin, rapport.
- GUI : page « Nouveau projet », bloc « Importer un EPUB ».

## 2. Traduction d'un projet

### Repris de bibliothèque / adapté
Repris : découpage en lots de ~1 200 mots numérotés `[[n]]`, glossaire TOML
(`terms` imposés, `keep` à garder), fiche de style (une décision par ligne),
estimation avant tout envoi et plafond en dollars, sauvegarde après chaque lot
(reprise), repli sur un autre modèle quand l'un refuse un passage, liens vers les
consoles et tarifs des fournisseurs, modèles locaux Ollama gratuits, sites de
traduction (Google, DeepL, Bing) pour coller une traduction à la main.
Adapté : bibliothèque traduit du HTML de roman avec le SDK Anthropic ; Bookai
traduit du **LaTeX technique** et passe par ses **profils IA** (`ai_settings`,
`ai_models` : Anthropic, OpenAI, API compatibles, Ollama) et le client HTTP de
`ai_review`. Pas de copie de `translate.py` (2 000 lignes propres au roman :
dialogues, noms de personnages) : le moteur est réécrit pour LaTeX, en gardant
ses règles.

### Unités et protection LaTeX
- Unité = un paragraphe LaTeX (bloc entre lignes vides), un titre, une légende, un
  `\item`, une ligne de tableau. Le contenu des environnements de code et de maths
  (`codeblock`, `verbatim`, `lstlisting`, `equation`, `tikzpicture`…) n'est jamais envoyé.
- Protection : la protection par jetons de latex-correct (`__LATEX_TOKEN_N__`)
  masque `\emph{…}` en entier, son texte ne serait pas traduit. On utilise donc des
  codes en ligne à la XLIFF : `<x3/>` pour un fragment opaque (`\ref{…}`, `$…$`,
  `\texttt{…}`, `\\`, `&`, `~`, commentaires), `<g1>…</g1>` pour une commande dont
  l'argument est du texte (`\emph`, `\textbf`, `\footnote`, `\caption`, `\section`,
  texte de `\href`). Contrôle au retour : chaque code présent une fois, paires bien
  imbriquées, accolades équilibrées ; sinon l'unité reste à refaire.
- Identité d'une unité : fichier + empreinte du texte source (une retouche de la
  source invalide seulement l'unité touchée).

### Fichiers : la traduction vit dans le projet de l'original
```
<projet>/
    livre.tex  → livre.pdf               original (inchangé)
    livre-fr.tex → livre-fr.pdf          traduction : même préambule et même style, babel dans la
                                         langue cible (dernière option, ou \PassOptionsToPackage +
                                         \selectlanguage si babel vient d'un style), \include redirigés
    traduction/fr/
        frontmatter/ chapitres/ annexes/ backmatter/   sources traduites, même arborescence que l'original
        glossaire.toml   terms = {"attack surface" = "surface d'attaque"}, keep = ["CAN", "OBD-II"]
        style.md         décisions éditoriales (vous/tu, anglicismes, unités…)
        unites/<fichier>.json  traductions faites (texte LaTeX, modèle, date, état : ia / relu / à revoir)
        journal.json     coût cumulé et lots envoyés
        generes.json     empreinte de chaque fichier produit (un fichier retouché à la main n'est pas écrasé)
    book.toml  [[translations]] lang, main, pdf, models, updated, translated, total, untranslated
```
- Les sources traduites sont **régénérées** depuis les unités (`translate build`,
  bouton « Générer et compiler ») : on corrige dans la revue. Un fichier traduit modifié
  à la main depuis la dernière génération est conservé et signalé.
- Paragraphe pas encore traduit : texte d'origine entre `\BookaiVO{}` et `\BookaiVOfin{}`
  (définis dans `livre-fr.tex` selon `untranslated` : `couleur` (orange, défaut), `marge`
  (« VO » en marge, seulement en mode paragraphe), `aucun`) ; jamais dans le préambule ni dans le
  code. Le PDF traduit compile donc toujours.
- Git : les sources traduites, `livre-fr.tex` et les fichiers de travail sont versionnés avec
  le projet ; les PDF et fichiers auxiliaires suivent le `.gitignore` existant (`*.pdf`, `*.aux`…).
- `Workspace.tex_files()` ignore `traduction/` et les `livre-<langue>.tex` : la traduction n'est
  jamais prise pour une source à traduire.
- **Migration** : l'ancienne construction en copie séparée `<slug>-<langue>` est supprimée ; une
  copie existante (repérée par `.bookai-traduction`) n'est ni effacée ni mise à jour, et chaque
  construction le rappelle (rapport, page Traduction).

### Compilation
- Compilation normale (CLI `bookai compile`, API `/compile`, bouton « 🔨 PDF ») : **l'original
  seul par défaut** ; les traductions sur demande (`--translations`, `"translations": true`, case
  « compiler aussi les traductions » sous les boutons) : sources régénérées puis
  `latexmk` sur `livre-<langue>.tex` avec la commande du projet. Choix : la compilation d'un gros
  livre prend des minutes, la doubler à chaque clic n'est pas souhaitable.
- `bookai translate build [--no-compile] [--marque couleur|marge|aucun]` et le bouton
  « Générer et compiler livre-fr.pdf » de la page Traduction.

### Comparer les deux versions
- Page « Comparer les PDF » (`/projects/<slug>/translate/compare?lang=fr`, liens depuis la page
  Traduction et la fiche du projet) : original et traduction côte à côte (lecteur PDF de la
  lecture : pages, molette, trackpad, liens), **défilement lié section par section**. Les
  `\label` sont identiques dans les deux versions : l'API lit les `.aux` des deux documents
  (`\newlabel{…}{{numéro}{page}{titre}{ancre}{}}`, parties/chapitres/sections) et le navigateur
  résout chaque ancre hyperref en page physique (destination nommée du PDF) ; une page est
  appariée à la même section de l'autre PDF, à la même avancée dans la section. Liste
  « Aller à… » des sections communes.
- Fiche du projet : liens « 📄 livre.pdf » et « 📄 livre-fr.pdf » (avancement, modèles, date) et
  « Comparer ». La revue côte à côte paragraphe par paragraphe reste sur la page Traduction.

### Modèles
Profils de Réglages → IA ; liens : console et tarifs Anthropic, clés et tarifs
OpenAI, bibliothèque Ollama (+ modèles de traduction locaux conseillés,
comme dans bibliothèque). Repli : liste de profils essayés quand le modèle refuse
(stop_reason « refusal », filtre de contenu).

### Accès
- CLI : `bookai translate estimate|run|build|status <projet> --to fr --profile claude
  [--files chapitres/01-x.tex] [--max-usd 2] [--yes]` (rien n'est envoyé sans `--yes`).
- API : `/api/projects/{slug}/translation/...` (modèles, état, estimation, lancement d'un
  chapitre, unités d'un fichier, correction d'une unité, construction de `livre-<langue>.pdf`,
  comparaison).
- GUI : page « Traduction » du projet : progression par chapitre, estimation puis
  envoi, revue côte à côte (original | traduction éditable), liens vers les modèles et
  les sites de traduction.

## 3. Ordre de travail
1. Import : lecture EPUB + métadonnées + spine/TOC (tests sur EPUB construits en test).
2. Réécritures XHTML (notes, figures, légendes, tableaux, encadrés, ancres), pandoc, post-traitement.
3. Images (extraction, noms, conversions), écriture du projet, rapport, compilation (test sauté sans TeX Live).
4. CLI, API, bloc GUI ; essai réel (Car Hacker's Handbook) en dossier de travail.
5. Traduction : unités + protection, glossaire/style, estimation, appels (modèles simulés en test), reprise, traduction dans le projet (`livre-<langue>.tex`).
6. CLI, API, page GUI ; suite complète, ruff, mypy, lint et build du frontend.

## 4. État (2026-11-28)

### Fait
- Import : `src/bookai/epub_import/` (reader, html_tree, transform, images, latex, style),
  CLI `bookai import-epub`, API `POST /api/projects/import-epub`, bloc GUI ; 32 tests
  (EPUB construits en test : notes des deux styles, figures, légendes voisines,
  tableaux, code Unicode, encadrés, titres imbriqués, annexes, index ; compilation
  LuaLaTeX réelle quand TeX Live est là).
- Essai réel *The Car Hacker's Handbook* : 24 chapitres (7 liminaires, 13, 3 annexes,
  1 de fin), 134 images, 124 figures légendées, 24 tableaux, 127 blocs de code,
  9 notes, 49 encadrés, 260 renvois `\ref` ; 240 pages A4, compilation en 22 s,
  aucune référence indéfinie, 11 boîtes trop larges (tableaux à 7-8 colonnes).
- Traduction : `src/bookai/translation/` (units, workspace, engine, build, catalog),
  `src/bookai/ai_client.py` (appel partagé avec la révision IA), CLI
  `bookai translate`, API `/api/projects/{slug}/translation…`, page « Traduire » ;
  26 tests (modèle simulé, aucun appel réel). Aller-retour complet vérifié hors
  tests sur le Car Hacker (2 077 paragraphes traduits par un modèle simulé, copie
  `-fr` recompilée sans erreur). Estimation réelle du livre entier : 66 000 mots,
  57 lots, ≈ 0,13 $ (Haiku 5.5), 2,6 $ (Sonnet 5.5), 5,1 $ (Opus 5.5), 10,2 $ (Fable 5.2).

### Reste à faire
- Import : index reconstruit (`\index` depuis les entrées de l'index EPUB qui pointent
  vers des ancres), `\part` à partir de la TOC quand les titres ne le disent pas,
  coloration du code (langage des classes `language-*` → listings/minted),
  formatage gras/italique à l'intérieur des blocs de code, EPUB à mise en page fixe,
  option « style commun Mes_Livres » (livre-commun.sty passe à LuaLaTeX).
- Traduction : exécution en tâche de fond avec progression poussée (aujourd'hui la
  requête dure le temps du chapitre ; la page interroge l'état toutes les 3 s),
  bouton d'arrêt, dialogue multi-tours par paragraphe (aujourd'hui : une consigne,
  une proposition), mémoire de traduction (paragraphes identiques réutilisés) et
  références de cohérence comme dans bibliothèque, contrôle « reste en anglais »,
  traduction des légendes `\item[…]` et `\multicolumn`, estimation des modèles
  locaux en temps, téléchargement d'un modèle Ollama depuis la page.
- `transform.py` (1 300 lignes) gagnerait à être découpé (notes, figures, structure).

### Ajouts du 2026-11-28 (suite)
- Choix du **modèle** (pas seulement du profil), comparatif des coûts par modèle, plafond prérempli.
- **Traduction dans le projet** (`traduction/<langue>/`, `livre-<langue>.tex` → `livre-<langue>.pdf`),
  marque des paragraphes non traduits, page **Comparer** (PDF liés section par section).
- Reste : volets détachables de la page Comparer (comme la lecture), lien direct d'une section du
  PDF vers son paragraphe dans la revue (clés d'unités via SyncTeX), masquer `traduction/` dans la
  liste « Fichiers .tex » de la fiche du projet.
- **Lecture côte à côte** (demande du 2026-11-28, modèle : atelier de Bibliothèque) : chapitre entier en
  deux colonnes alignées paragraphe par paragraphe (grille CSS : même hauteur de ligne, un seul défilement),
  rendu HTML tolérant du LaTeX côté serveur (`translation/render.py`, testé ; pas de pandoc requis),
  paragraphes non traduits marqués, actions du paragraphe au clic, clavier, navigation par chapitre.
- **Sûreté du LaTeX produit** (usage réel, 1.4.1) : nettoyage du texte du modèle avant restauration des
  codes (entités HTML, espaces insécables, `% & # _ $ ~ ^`), contrôle après restauration (accolades, `%` nu),
  paragraphe « à revoir » plutôt qu'écrit cassé, contrôle avant compilation dans `translate build`.
- **Tâche de fond** avec progression et arrêt ; bilan de la dernière exécution enregistré
  (`derniere-execution.json`), refus et modèle de remplacement par lot, décompte par modèle.
