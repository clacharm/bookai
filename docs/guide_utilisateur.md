# bookai — Guide utilisateur

bookai est une plateforme **locale** pour écrire, corriger, compiler et
piloter des livres techniques en LaTeX : un livre seul, une collection de
tomes ou un recueil de supports de cours. Rien ne quitte votre machine : la
correction s'appuie sur LanguageTool, Hunspell et, si vous le souhaitez, un
modèle de langue local servi par Ollama.

Ce guide s'adresse à l'auteur. Pour l'architecture et les choix techniques,
voir `docs/spec_technique.md` ; pour le moteur de correction,
[latex-correct](https://github.com/clacharm/latex-correct).

---

## 1. Installation

### 1.1 Prérequis

| Outil | Rôle | Obligatoire |
|---|---|---|
| Python 3.12 ou plus récent, [`uv`](https://docs.astral.sh/uv/) ou `pipx` | exécuter bookai | oui |
| TeX Live complet (`latexmk`, `pdflatex`, `biber`) | compiler les livres | oui |
| `git` | historique, sauvegarde, synchronisation | oui |
| Java 17 ou plus récent | LanguageTool (orthographe, grammaire), EPUBCheck, TeXtidote | pour la correction et l'EPUB |
| `hunspell` + dictionnaire `hunspell-fr` | orthographe en direct dans l'éditeur | recommandé |
| `gh` (GitHub CLI) ou `glab` (GitLab CLI), connecté | créer les dépôts distants, retrouver les livres d'une autre machine | pour Git distant |
| [Ollama](https://ollama.com) + un modèle (ex. `qwen2.5:7b`) | style, reformulation | optionnel |
| `tex4ebook` (tex4ht récent), JAR EPUBCheck | export EPUB | optionnel |
| `textidote` | audit de structure et de style | optionnel |
| [`pandoc`](https://pandoc.org) 3, `rsvg-convert` (librsvg) | importer un EPUB (SVG → PDF) | pour l'import EPUB |

Fedora :

```bash
sudo dnf install texlive-scheme-full latexmk hunspell hunspell-fr java-21-openjdk-headless git gh
```

macOS :

```bash
xcode-select --install
brew install gh node openjdk hunspell
brew install --cask mactex
```

### 1.2 Installer bookai (paquet Python)

Télécharger les deux wheels sur la
[dernière release GitHub](https://github.com/clacharm/bookai/releases)
(`latex_correct-*.whl` sur la release de
[latex-correct](https://github.com/clacharm/latex-correct/releases)), puis :

```bash
uv tool install ./latex_correct-1.0.0-py3-none-any.whl ./bookai-1.1.0-py3-none-any.whl
bookai --help
```

Le paquet contient l'interface web compilée : aucune installation Node
n'est nécessaire. LanguageTool est téléchargé automatiquement au premier
usage (environ 250 Mo, dans `~/.cache/language_tool_python`).

Mise à jour : relancer la commande avec les wheels de la nouvelle release.
Sur une machine de développement, l'installation depuis les sources (§ 1.4,
ou `_outils/restaurer.sh --bookai` du socle) reste la plus simple.

### 1.3 Application de bureau

Une application native (fenêtre dédiée, backend embarqué) est publiée en
AppImage, deb et rpm sur la page des versions GitHub. Elle n'a pas besoin de
Python : seuls LaTeX, Java, hunspell et git restent à installer. Sous macOS,
elle se construit sur le Mac avec `scripts/build-desktop.sh` (voir
`desktop/README.md`), qui produit `.app` et `.dmg`.

```bash
sudo dnf install ./bookai-<version>-1.x86_64.rpm      # Fedora
sudo apt install ./bookai_<version>_amd64.deb         # Debian, Ubuntu
chmod +x bookai_<version>_amd64.AppImage && ./bookai_<version>_amd64.AppImage
```

Variables utiles : `BOOKS_ROOT` (racine des livres, défaut `~/Mes_Livres`),
`BOOKAI_PORT` (port du backend, sinon un port libre).

**Mises à jour** : Réglages → Mise à jour → « Rechercher une mise à jour »
compare la version installée à la dernière release GitHub et propose de
l'installer : sur Fedora, le rpm est installé par `dnf` (le mot de passe
administrateur est demandé) ; sur macOS, l'application se ferme, est
remplacée dans `/Applications` et redémarre.

Publier une version : taguer `v<version>`, pousser le tag sur GitHub, puis
lancer `scripts/release.sh` sur la Fedora (AppImage, deb, rpm) et sur le Mac
(`.dmg`) ; la release est créée au premier passage et complétée au second.

### 1.4 Depuis les sources

```bash
git clone https://github.com/clacharm/bookai.git
cd bookai && uv sync
scripts/build-gui.sh                 # compile l'interface (Node 20+)
uv run bookai serve --open
```

---

## 2. Premiers pas

### 2.1 La racine des livres

bookai cherche les projets dans `~/Mes_Livres` (option `--root` ou variable
`BOOKS_ROOT`). Chaque projet est un **dossier autonome** : ses sources `.tex`,
son `book.toml`, ses specs, son dépôt Git. bookai ne stocke rien dans une base
de données ; tout reste lisible et modifiable sans l'outil.

Arborescence type :

```
~/Mes_Livres/
├── _shared/                 styles communs (livre-commun.sty…), specs partagées, outillage EPUB
├── _ressources/             tout ce qui n'est pas un livre
├── projets.tsv              inventaire des projets (voir § 7)
├── mon_livre/               un livre : book.toml, livre.tex, chapitres/, specs/, .git
└── Pedagogie/BUT/GEII/…     des projets pédagogiques rangés par niveau
```

Les dossiers dont le nom commence par `_` ou `.` ne sont jamais considérés
comme des projets. Un projet est reconnu par son `book.toml`.

### 2.2 Lancer l'interface

```bash
bookai serve --open          # http://127.0.0.1:8030
```

Ou l'application de bureau. Dans un navigateur Chromium, « Installer comme
application » donne une fenêtre sans barre d'adresse.

### 2.3 Créer un livre

Dans l'interface, bouton **🆕 Nouveau projet** : le modèle **« Livre
standard »** crée l'arborescence complète, copie les styles depuis `_shared`
et pré-remplit les specs. En ligne de commande :

```bash
mkdir ~/Mes_Livres/mon_livre && cd ~/Mes_Livres/mon_livre
bookai init "Mon livre"      # book.toml, arborescence, git init, dépôt distant, inventaire
```

Pour **reprendre un livre existant au format EPUB**, voir § 2.5.

Dans les deux cas, le projet est **sur l'hébergeur dès le début** : dépôt
distant créé selon les réglages Git (`livre-mon_livre` chez votre compte) et
premier commit poussé, puis l'inventaire du socle est mis à jour, commité et
poussé. Les autres machines le verront à leur prochaine ouverture de bookai
(§ 7.3). `bookai init --no-remote` ou la case « Créer le dépôt distant »
décochée pour s'en passer.

### 2.4 Le fichier book.toml

Le `book.toml` décrit le projet. Minimum :

```toml
[project]
name = "Mon livre"
type = "single-book"        # ou "collection"
language = "fr"

[latex]
main = "livre.tex"
command = "latexmk -pdf -interaction=nonstopmode"
```

La référence complète est au § 8.

---

### 2.5 Importer un EPUB

Page **🆕 Nouveau projet**, bloc **Importer un EPUB** (choisir le fichier, le
slug est tiré du titre), ou en ligne de commande :

```bash
bookai import-epub livre.epub                     # → ~/Mes_Livres/<titre>
bookai import-epub livre.epub --dest ~/essai --no-git --compile
```

L'EPUB devient un projet LaTeX autonome : `livre.tex`, un fichier par chapitre
(`frontmatter/`, `chapitres/`, `annexes/`, `backmatter/`), images dans
`figures/<chapitre>/` avec des noms lisibles (tirés des légendes), style local
`livre-import.sty`, `book.toml` rempli depuis les métadonnées (titre, auteurs,
langue, droits, ISBN, couverture). Repris : titres (numéros retirés, capitales
ramenées à la casse du texte), notes (`\footnote`), figures et légendes,
renvois « Figure 1-2 » devenus `\ref`, tableaux à colonnes calculées, blocs de
code (lignes longues coupées), encadrés (avertissements, notes), listes,
citations, maths MathML, liens. Les images SVG sont converties en PDF, WebP,
GIF, BMP et TIFF en PNG. L'index et le sommaire de l'EPUB sont écartés
(`\tableofcontents` refait le sommaire) ; la mise en forme CSS est ignorée.
Le livre se compile avec **LuaLaTeX** (`latexmk -lualatex`, déjà inscrit dans
`book.toml`), qui accepte tous les caractères d'un EPUB. Le rapport
`import/rapport-import.md` liste les chapitres, les conversions et ce qui a été
écarté.

### 2.6 Traduire un livre

Section **🌐 Traduire** d'un projet (ou `bookai translate`). La traduction vit
**dans le projet de l'original** : `livre-fr.tex` (même préambule, babel en
français) à côté de `livre.tex`, sources traduites dans `traduction/fr/` (même
arborescence : `chapitres/`, `annexes/`…), produites à partir des paragraphes
traduits rangés dans `traduction/fr/unites/`. La compilation donne
`livre-fr.pdf` à côté de `livre.pdf` ; `book.toml` liste les traductions
(`[[translations]]` : langue, fichiers, modèles, date, avancement).

1. **Modèle et coût** : choisir un **profil** de Réglages → IA (il apporte la
   clé et l'adresse : Claude, OpenAI, API compatible ou Ollama local, gratuit),
   puis le **modèle** : pour un profil Anthropic, les modèles Claude conseillés
   (Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5) et tous ceux que la clé donne
   (liste lue chez le fournisseur), avec leurs tarifs ; le modèle du profil est
   proposé par défaut. Un profil réglé sur Haiku permet donc de traduire avec
   Fable ou Opus, sans créer d'autre profil. Un modèle hors barème demande ses
   tarifs (jamais d'estimation à 0 $). Si le modèle refuse un passage, les
   modèles de repli du catalogue (Fable, Opus → Sonnet, Haiku) sont essayés
   avec la même clé ; d'autres profils peuvent s'y ajouter. La page donne aussi
   les liens vers les clés, les tarifs et les modèles de chaque fournisseur.
2. **Glossaire** (`glossaire.toml` : traductions imposées, termes gardés tels
   quels) et **fiche de style** (une décision par ligne) : le modèle les suit
   dans cet ordre.
3. **Estimer** puis **Traduire** : cocher des chapitres (ou rien : tout le
   livre), puis « Estimer » dans le panneau « Modèle et coût » : un tableau
   compare, pour chaque modèle Claude conseillé (et le modèle choisi), les
   tokens d'entrée et de sortie et le coût estimé ; un clic sur une ligne
   choisit le modèle. Le **plafond** est prérempli à l'estimation + 20 %
   (arrondie au centime supérieur), modifiable ; « Traduire » reste grisé tant
   qu'aucune estimation n'existe pour ce modèle et cette sélection. La
   traduction tourne en tâche de fond : la page montre le lot en cours (n/N),
   les paragraphes traduits, le coût cumulé et le modèle, avec « Arrêter après
   ce lot ». Ensuite, « Aucune traduction en cours » et le bilan de la dernière
   exécution : dates, paragraphes par modèle, coût réel (et estimé), raison de
   l'arrêt (plafond atteint…), et pour chaque lot refusé le modèle qui l'a
   traduit à la place. Les caractères spéciaux que le modèle ajoute (« 10 % »,
   « 1 300 $ », entités HTML) sont protégés automatiquement ; une traduction
   dont le LaTeX ne compilerait pas reste « à revoir » avec sa raison, et la
   proposition s'affiche dans l'éditeur du paragraphe. Chaque lot est
   enregistré dès sa réception : une traduction interrompue reprend où elle
   s'est arrêtée. Le LaTeX n'est jamais traduit : les commandes sont remplacées
   par des codes que le modèle doit rendre intacts (sinon le paragraphe est
   rejeté et reste à faire) ; le code et les maths ne sont pas envoyés.
4. **Revoir** un chapitre (bouton « Lire » de la liste des chapitres), en
   **lecture côte à côte** (par défaut) : le chapitre entier en deux colonnes,
   original à gauche, traduction à droite, un paragraphe par ligne (même hauteur,
   un seul défilement), le LaTeX rendu lisiblement (titres, emphase, listes,
   code, figures en vignettes avec leur légende, tableaux, encadrés, notes entre
   crochets). Un paragraphe pas encore traduit est marqué « VO » (fond ambré,
   texte d'origine en italique) ; le code et les images seules occupent une ligne
   commune. Cliquer un paragraphe ouvre ses actions : corriger le LaTeX, marquer
   « relu » ou « à revoir », demander une nouvelle proposition à l'IA avec une
   consigne et le modèle de son choix (coût affiché avant l'envoi ; le modèle qui
   a traduit chaque paragraphe est indiqué), ou ouvrir le paragraphe dans Google
   Traduction, DeepL ou Bing et coller le résultat. Clavier : ↓/↑ (ou j/k)
   paragraphe suivant/précédent, Entrée ouvre ou ferme ses actions, Échap ferme,
   ←/→ chapitre précédent/suivant. L'onglet « Liste des paragraphes » garde la
   vue compacte (source LaTeX | traduction modifiable), « PDF côte à côte » ouvre
   la comparaison des PDF.
5. **Générer et compiler livre-fr.pdf** : les sources traduites sont
   régénérées (corrigez dans la revue : un fichier traduit retouché à la main
   n'est plus écrasé, il est signalé), puis compilées. Un paragraphe pas encore
   traduit reste dans la langue d'origine, en orange (réglage : en couleur,
   « VO » dans la marge, ou sans marque) : le PDF compile toujours.
6. **Comparer les PDF** : original et traduction côte à côte, défilement lié
   section par section (les `\label` sont les mêmes dans les deux versions), liste
   « Aller à… » des chapitres et sections. La fiche du projet donne aussi les
   liens « 📄 livre.pdf », « 📄 livre-fr.pdf » et « Comparer ».

**Publication.** Une traduction est un livrable à part entière, publiée sous
son **titre traduit seul** : `title` et `subtitle` de son entrée
`[[translations]]` (source unique), sinon le titre lu dans `livre-fr.tex`, que
la première construction recopie dans `book.toml` pour qu'on le corrige là.
bookai l'écrit sur la page de garde (`\LivreMakeTitle`, `\title`,
`\coursnom`). Une traduction garde **la série et le rang de l'original** ;
`collection` et `volume_word` traduisent le nom de la série et le mot du rang
(« Compilers and Interpreters – Foundations of Computer Science – Volume 3 »),
écrits dans `livre-serie-fr.tex` pour la pastille de la page de garde. Le PDF
est aussi copié sous ce titre publié. `bookai compile-all` (avec `--epub`)
compile chaque traduction après son original et signale celles qui sont
incomplètes ; `bookai export epub --lang fr` exporte l'EPUB de la traduction,
dont l'OPF porte la langue, le titre de l'original (`dc:source`) et la mention
« Traduction assistée par IA » (rôle `trl`). Dans la
bibliothèque, la carte de l'original montre une pastille par langue (PDF, sinon
EPUB ; avancement en pourcentage si la traduction est incomplète), et la
recherche trouve aussi le titre traduit.

```toml
[[translations]]
lang = "en"
main = "livre-en.tex"
title = "Compilers and Interpreters"
subtitle = "From automata to virtual machines"
collection = "Foundations of Computer Science"   # facultatif : sinon le nom de l'original
volume_word = "Volume"                           # facultatif : sinon celui de l'original
```

Compilation du projet (bouton « 🔨 PDF », `bookai compile`) : l'original seul
par défaut ; cochez « compiler aussi les traductions » (`bookai compile
--translations`) pour refaire aussi `livre-fr.pdf`. Une ancienne copie séparée
`<slug>-fr` (premières versions de la traduction) n'est plus mise à jour ni
effacée : supprimez-la si elle ne sert plus.

```bash
bookai translate status -p ~/Mes_Livres/livre --to fr
bookai translate estimate -p ~/Mes_Livres/livre --to fr --profile claude
bookai translate estimate -p ~/Mes_Livres/livre --to fr --profile claude --model claude-fable-5-2
bookai translate run -p ~/Mes_Livres/livre --to fr --profile claude -f chapitres/01-intro.tex --max-usd 1 --yes
bookai translate build -p ~/Mes_Livres/livre --to fr [--no-compile] [--marque couleur|marge|aucun]
bookai compile --translations          # depuis le dossier du livre : original puis livre-fr.pdf
```

## 3. L'interface

La barre du haut donne accès à la **Bibliothèque** (page d'accueil), aux
**Projets** (tableau de bord), aux **Réglages**, à l'aide des raccourcis
(`?`) et au choix du thème (clair, sombre, système).

### 3.1 Bibliothèque

Les livres présentés comme sur une étagère : couverture, tranche de la couleur
du livre, mots-clés, collection et numéro de tome. Un clic ouvre la fiche ;
le bouton de lecture ouvre le PDF ou l'EPUB dans un lecteur intégré. Les
métadonnées viennent de la section `[library]` du `book.toml` ou sont déduites
du `.tex` principal.

### 3.2 Projets (tableau de bord)

Toutes les fiches, groupées par dossier. Recherche (`/`), filtres par type
(mono-livre, collection) et par état Git (modifications non commitées, à
pousser ou récupérer, sans distant), tri. Les badges d'alerte en haut
permettent d'un clic de voir les projets à sauvegarder.

Le camembert de chaque fiche montre l'avancement de la rédaction : part des chapitres
**relus** (vert), **écrits** (bleu), en **squelette** (orange) et **vides** (gris) ; le
pourcentage compte les chapitres écrits ou relus. Dans un projet à plusieurs tomes, chaque
tome pèse autant. Le détail par tome est dans la vue d'ensemble du projet.

L'état vient de `specs/avancement.json`, un fichier par livre ou par tome :

```json
{
  "version": 1,
  "chapitres": [
    {"numero": 1, "titre": "Une question de 1936", "statut": "relu"},
    {"numero": 2, "titre": "La machine", "statut": "squelette"}
  ]
}
```

Statuts : `vide`, `squelette`, `ecrit`, `relu`, et aucun autre (`a_ecrire` est lu comme `vide`).
Un chapitre au statut inconnu n'est pas compté : un **⚠** le signale sur la carte et la fiche du
projet, et `bookai avancement` refuse de modifier le fichier tant qu'il n'est pas corrigé. Sans ce fichier, l'état est estimé (« ≈ ») :
un chapitre de moins de 120 mots est un squelette, et les marques de `suivi-redaction.md`
ajoutent les chapitres prévus et les relectures. `bookai avancement init` crée le fichier à
partir de cette estimation ; il fait ensuite foi, et se tient à jour à chaque session de
rédaction (`_shared/specification_suivi_editorial.md`).

### 3.3 La fiche d'un projet et ses sections

Sous le fil d'Ariane, chaque projet a ses sections :

| Section | Ce qu'on y fait |
|---|---|
| **🏠 Vue d'ensemble** | métadonnées, fichiers, tomes, lecture (PDF, EPUB), **📁 Ouvrir le dossier** dans le Finder, actions de compilation, snapshot Git |
| **✅ Corriger** | session de correction interactive (§ 4) |
| **✏️ Éditer** | éditeur LaTeX avec palette des commandes du style, orthographe en direct, aperçus (§ 5) |
| **🔎 Rechercher** | recherche plein texte dans les fichiers du projet (expression régulière, casse, mot entier, filtre par extension et dossier) ; un résultat ouvre l'éditeur à la ligne |
| **📊 Dashboard** | avancement et statistiques du livre |
| **🧭 Analyses** | références cassées, labels orphelins, citations sans entrée, figures manquantes, TODO/FIXME, cohérence terminologique ; chaque problème ouvre la bonne ligne |
| **🔍 Audit** | audit TeXtidote de la structure et du style |
| **📖 Dictionnaire** | termes techniques jamais signalés par la correction |
| **⚙ Décisions** | corrections refusées, mémorisées pour ne plus être proposées |
| **🎨 Apparence** | palette des 9 couleurs du livre (`livre-couleur.sty`) avec aperçu ; le style commun n'est jamais modifié par livre |
| **🗂 Specs** | ligne éditoriale, style d'écriture, thème, suivi : fusion des specs partagées et de celles du livre |
| **📚 Doc** | notes de lecture et documents Markdown du projet |
| **🎓 Documents** | recueils de documents autonomes : état de chaque PDF, versions étudiant / enseignant, tâches (§ 6.4) |
| **🌿 Git** | modifications et diff, commit sélectif, historique, pousser / récupérer, création du dépôt distant |

### 3.4 Bibliothèque `_shared`

Page **📚 Bibliothèque _shared** : les styles, images et ressources partagés
par tous les livres, avec les commandes LaTeX qu'ils définissent.

### 3.5 Socle

Page **🗄️ Socle** : l'état Git de la racine des livres elle-même et la
synchronisation entre machines (§ 7).

### 3.6 Réglages

Hébergeur Git par défaut (GitHub ou GitLab, serveur GitLab), compte,
visibilité des nouveaux dépôts, préfixes de nommage (`livre-` pour les livres,
`peda-` pour les projets du dossier `Pedagogie`). Chaque projet peut
surcharger ces valeurs dans la section `[git]` de son `book.toml`. Les
réglages sont dans `~/.config/bookai/settings.toml`. En tête de page,
**Mise à jour** recherche et installe une nouvelle version (§ 1.3).

### 3.7 Raccourcis clavier

Touche `?` partout pour l'aide. Les principaux :

| Contexte | Touches |
|---|---|
| Tableau de bord | `/` rechercher, `Échap` vider |
| Correction | `a` accepter, `1`…`9` choisir une proposition, `r` rejeter (mémorisé), `i` ignorer, `e` éditer, `←` `→` naviguer, `q` quitter, `Ctrl+Entrée` valider la revue |
| Éditeur | `Ctrl+S` enregistrer, `Ctrl+F` rechercher / remplacer, `\` autocomplétion, `Ctrl+Espace` forcer, `F8` faute suivante, `Alt+↑↓` déplacer la ligne |

---

## 4. Corriger un livre

### 4.1 Les trois modes

| Mode | Moteur | Ce qu'il fait |
|---|---|---|
| Orthographe et grammaire | LanguageTool (option « picky » pour les règles strictes : a/à, ce/se, accords) | signale les fautes, propose des corrections |
| Style léger | modèle local via Ollama | reformule légèrement une phrase lourde, sans changer le sens |
| Reformulation | modèle local via Ollama | réécrit le paragraphe entier, validation obligatoire |

Les passes peuvent s'enchaîner : orthographe, puis style, puis reformulation,
chaque passe relisant le fichier corrigé.

### 4.2 Une session

Ouvrir **✅ Corriger** sur un fichier. Trois panneaux : le source (éditable),
la suggestion courante avec ses occurrences en rouge pastel et son
explication, le PDF. Accepter, rejeter ou éditer chaque proposition ; la
**revue groupée par paragraphe** montre le diff mot à mot avant écriture et
permet d'accepter ou refuser en masse.

Ce que la correction ne touche **jamais** : commandes LaTeX, `\ref`,
`\cite`, `\label`, mathématiques, environnements `verbatim`, `lstlisting`,
`tikzpicture`, tableaux. Les fragments protégés sont remplacés par des jetons
pendant la correction ; une réponse qui altérerait un jeton est rejetée.

### 4.3 Décisions et dictionnaire

Un rejet est mémorisé dans `.latex-correct/decisions.json` du projet : la
même proposition ne reviendra pas. Le **dictionnaire technique** (section
📖, fichier `latex-correct.toml`, section `[terms]`) liste les termes à ne
jamais signaler : acronymes, noms propres, jargon.

### 4.4 Sélection → ✨ Reformuler

Dans le source, sélectionner un passage puis **✨ Reformuler** : le modèle
propose une réécriture, à valider avant remplacement.

### 4.5 Modèles Ollama

Le menu des modèles liste ceux installés localement (`ollama list`). Un
modèle de 7 milliards de paramètres donne de bons résultats en français ;
l'indicateur signale un serveur Ollama absent.

---

## 5. Éditer

L'éditeur (section **✏️ Éditer**) est un éditeur LaTeX complet :
coloration, numéros de ligne, recherche et remplacement, accolades fermées,
`Ctrl+S` pour enregistrer.

- **Palette des commandes du style** : panneau listant les commandes et
  environnements définis par les styles du livre (`livre-commun.sty`,
  macros du `.tex` principal…), groupés et filtrables ; un clic insère
  l'extrait au curseur. La même liste alimente l'autocomplétion après `\`.
- **Extraits TikZ, circuitikz, maths, pgfplots** dans la palette et le menu
  Insérer.
- **Orthographe en direct** (Hunspell) : soulignement des mots inconnus,
  `F8` pour passer au suivant, ajout au dictionnaire du projet.
- **Aperçus sous le curseur** (bouton 👁) : une formule est rendue en direct
  (KaTeX, rendu indicatif) ; une figure `tikzpicture` ou `circuitikz` est
  compilée avec le préambule du livre, à la demande ou automatiquement, et
  affichée en SVG.

---

## 6. Compiler et exporter

### 6.1 PDF

Depuis la vue d'ensemble : livre entier, ou **chapitre seul** (bookai
fabrique un document enveloppe), en deux cibles : **PDF standard** ou **📱
liseuse** (option `ereader` du style commun : noir et blanc, polices
épaisses), sans toucher aux sources. Les logs de `latexmk` défilent en direct
et le PDF reste exposé même si des références sont non résolues. En ligne de
commande : `bookai compile [tome]`.

Le délai maximal d'une compilation est de 600 s (`[latex] timeout`).

Pour compiler toute la bibliothèque en une commande, depuis n'importe quel
dossier :

```bash
bookai compile-all --dry-run                  # vérifier la liste, sans écrire
bookai compile-all                            # PDF standard de chaque livre et tome
bookai compile-all --variant both --force     # standard + liseuse, même si les sources sont inchangées
bookai compile-all --root ~/Mes_Livres        # choisir une autre racine si nécessaire
bookai compile-all --epub                     # PDF + EPUB de chaque livre et tome (long : tex4ebook)
bookai compile-all --epub --sortie ~/Livres-export   # et tout copier dans un seul dossier
```

`--sortie DOSSIER` copie chaque PDF (et EPUB avec `--epub`) produit dans un même
dossier, nommé d'après le titre du livre ; les fichiers restent aussi dans leur
projet. Deux livres de même titre donnent « Titre.pdf » et « Titre (2).pdf ».

La commande inclut les projets des sous-dossiers et tous les tomes des
collections. Elle exclut les archives (`_ressources`, dossiers cachés…) et
les recueils de documents autonomes sans tomes, comme la bibliothèque (d'un
recueil à tomes, seuls les tomes sont compilés). Les compilations
s'appliquent aussi au livre assemblé à la racine d'une collection. Dans un
tome sans `livre.tex` ni `main.tex`, un unique fichier autonome contenant
`\documentclass` est reconnu ; plusieurs candidats sont signalés sans choix
arbitraire. Les compilations
sont séquentielles ; les dépendances `[latex].prebuild` sont compilées une
seule fois par projet. Chaque PDF porte le titre du livre ou du tome ; le
PDF intermédiaire `livre.pdf` reste disponible pour LaTeX. Une erreur
n'interrompt pas les autres livres : un bilan final liste les échecs et la
commande retourne un code non nul si l'un d'eux a échoué. Les sorties complètes
de `latexmk` sont conservées dans le dossier `build/` de chaque compilation.

Le lanceur lié au dépôt source utilise les corrections immédiatement à sa
prochaine invocation ; redémarrez un serveur `bookai serve` déjà lancé pour
qu'il les charge. Une application de bureau autonome embarque sa propre copie
du code : elle doit être reconstruite et remplacée pour recevoir ces corrections.
Recompiler les livres ne met pas à jour une application autonome ni les copies
déjà importées dans l'app Livres.

### 6.2 Collections multi-tomes

Un projet de type `collection` en mode `multi-volume` a un dossier par tome,
chacun avec son `.tex` principal ; la fiche du projet liste les tomes et
chaque tome a sa propre vue.

#### Séries

Une **série** est un nom (`[library] collection`) ; chaque volume y porte un **rang**
déclaré dans le book.toml. Un projet séparé et un tome de projet multi-volume sont traités
de la même façon, et une même série peut mêler les deux (« Radio et transmission » : tomes
1 et 2 dans `radio`, tome 3 dans `capteur_iot`).

```toml
# projet séparé
[library]
collection = "Fondements de l'informatique"
volume = 3
volume_word = "Tome"            # facultatif : Tome (défaut), Volume, Livre…

# projet multi-volume
[structure]
mode = "multi-volume"
volumes = [
  { dir = "tome-1-but2", volume = 1, epub_main = "livre_texte.tex" },
  { dir = "tome-2-but3", volume = 2 },
]
```

- **Titre publié** (PDF, EPUB, bibliothèque) : « Titre du volume – Série – Tome N »
  (« Compiler et interpréter – Fondements de l'informatique – Tome 3 »). La série n'est pas
  répétée si le titre la contient déjà ; le titre du volume, dans le `.tex`, ne doit porter
  ni la série ni le rang.
- **EPUB** : série et rang dans l'OPF (`belongs-to-collection`, `calibre:series`).
  `epub_main` d'un tome : source en texte de son EPUB (relative à son dossier) quand son
  `livre.tex` assemble des PDF.
- **Page de garde** : avant chaque compilation, bookai écrit à côté du `.tex` principal du
  volume un fichier `livre-serie.tex` (`\LivreSerie{série}{mot}{rang}`), lu par
  `livre-commun.sty` et `livre-fascicule.sty` (nom de la série et pastille « Tome N »). Il
  ne le réécrit que s'il change et le retire si le livre quitte la série ; un fichier écrit
  à la main (sans la ligne « Généré par bookai ») n'est jamais touché. À versionner : une
  compilation sans bookai donne la même page.
- **Version étudiant** (fascicules) : seul le volume relié appartient à la série. Sa version
  étudiant partage son rang et se publie sous « … – Tome N (version étudiant) ». bookai ne
  la fabrique pas lui-même (chaque fascicule a sa recette) : `student_pdf` désigne le PDF
  produit et `student_task` la tâche `[tasks]` qui le produit. `compile-all` lance la tâche
  après le PDF enseignant, copie le PDF sous son titre publié (et dans `--sortie`) ; la
  bibliothèque l'ouvre par le bouton « Étudiant » de la carte.

  ```toml
  [library]
  student_pdf = "filtrage-but1-complet-etudiant.pdf"
  student_task = "complet-etu"
  [tasks]
  complet-etu = "make complet-etu"
  # tome d'un projet multi-volume : chemins relatifs au dossier du tome
  volumes = [{ dir = "tome-1-but2", volume = 1, student_pdf = "etudiant/livre-etudiant.pdf", student_task = "etudiant-t1" }]
  ```
- `bookai series check` : rangs en double (erreur), rangs absents ou manquants, mots de
  rang différents dans une série. La bibliothèque affiche les mêmes avertissements dans
  l'encart de chaque série.
- `bookai series migrate [--dry-run]` : écrit le rang deviné (titre, puis nom de dossier)
  des tomes encore déclarés par leur seul nom (`volumes = ["tome-1", …]`, encore lu) et
  signale les titres qui portent la série, le rang ou « Volume complet ».

**Rangement sur disque.** Toute série a son dossier, dans le dossier de regroupement de
ses projets (`Mes_Livres/` ou `Pedagogie/<niveau>/<diplôme>/`) : un dépôt par tome, un seul
dépôt multi-volume, ou les deux.

```
Mes_Livres/fondements/typage/            dépôt, tome 2
Mes_Livres/fondements/compiler_interpreter/
Mes_Livres/linux/linux_os_libres/        dépôt multi-volume (tome-1-origines/…)
```

- Nom du dossier : `[library] series_dir = "fondements"` (déclaré par un volume, il vaut
  pour toute la série), sinon dérivé du nom de la série (« Penser l'IA en matériel » →
  `penser_l_ia_en_materiel`). Deux `series_dir` différents dans une série : erreur.
- `bookai series check` signale aussi les projets mal rangés.
- `bookai series ranger [--dry-run]` déplace les projets mal rangés : refus si un
  processus travaille dans le dossier ou si la cible existe ; les liens symboliques relatifs
  qui sortent du projet (`../_shared/livre-commun.sty`) sont recalculés et commités seuls
  (les autres modifications restent en l'état) ; un dossier de série vidé est supprimé ;
  `projets.tsv` est réécrit (à commiter et pousser dans le socle). Un dossier de série porte
  un marqueur `.bookai-serie`.
- Sur une autre machine, `bookai socle update` (et le démarrage de `bookai serve`) déplace
  au nouveau chemin un clone qui figure dans `projets.tsv` sous une autre adresse, puis le
  tire, au lieu de recloner.
- La bibliothèque ignore le dossier de série pour le regroupement ; le nom de dépôt
  proposé l'ignore aussi (`fondements/typage` → `livre-typage`).
- Profondeur maximale d'un projet sous la racine des livres : 6.

**Créer une série.**

- `bookai series new "Nom" --titre "Tome 1" --titre "Tome 2"` (ou `--tomes N`) : dossier
  de série, un dépôt par tome (livre standard, lien vers `_shared`), `collection`, rang et
  `series_dir` dans chaque book.toml, dépôts distants et inventaire du socle. Options :
  `--dir` (nom court du dossier), `--groupe Pedagogie/BUT/GEII`, `--un-depot` (un seul
  dépôt multi-volume, dossiers `tome-1`… ou `tome-01`… au-delà de 9 tomes),
  `--no-remote` (ni dépôts distants ni push : les commits du socle restent locaux).
- Dans le socle, `series new` et `series ajouter` ne commitent que ce qu'ils ont créé : les
  `specs/`, `styles/` et marqueurs des nouvelles collections, le bloc généré du `.gitignore` et
  `projets.tsv`. Le travail en cours d'une autre session (autres collections, autres lignes du
  `.gitignore`, index) reste tel quel. bookai ne pousse jamais un socle qui portait déjà des
  commits non poussés : il le signale.
- `bookai series ajouter "Nom" [--titre …]` : tome suivant (rang maximal + 1). Série d'un
  seul dépôt multi-volume : nouveau dossier `tome-N-<titre>` dans le dépôt et entrée
  `volumes` (rien n'est commité) ; sinon nouveau dépôt dans le dossier de série.

**Consignes en cascade.** Chaque niveau a son dossier `specs/` et s'ajoute aux précédents,
du plus général au plus particulier ; on ne recopie rien plus bas :

1. commun : `_shared/specification_*.md` ;
2. collection : `maths/specs/` ;
3. sous-collection : `maths/algebre/specs/` ;
4. livre : `<projet>/specs/` ;
5. tome : `<projet>/<tome>/specs/`.

- Les `specs/` des dossiers de collection sont versionnés par le **socle** (bloc généré du
  `.gitignore`, avec le marqueur `.bookai-serie`) : ils suivent sur toutes les machines.
- `bookai series new` crée `specs/consignes.md` à chaque niveau de collection, depuis
  `_shared/modele_consignes_collection.md`.
- `bookai consignes [dossier]` liste les consignes d'un livre ou d'un tome ; `--contenu` les
  assemble en un seul texte.
- Agents (Claude, Codex) : une section générée de `AGENTS.md` liste les consignes héritées
  (chemins, pas de copie) ; `CLAUDE.md` l'importe (`@AGENTS.md`), ou reçoit la même section
  s'il a son propre texte. `bookai consignes --maj [--commit]` met à jour le `.gitignore` du
  socle et ces fichiers dans tous les livres (et les commite seuls, puis pousse).
- Page **Specs** d'un livre : encart « Consignes en cascade » (collection, sous-collection,
  tomes).

**Styles en cascade.** Les fichiers LaTeX communs d'une collection (`.sty`, `.cls`, `.tex`,
`.bib`) se rangent dans `<collection>/styles/`, à côté de `specs/` :

- `styles/` est versionné par le **socle**, comme `specs/` (même bloc généré du `.gitignore`).
- Chaque livre de la collection reçoit un lien symbolique relatif par fichier, à côté de son
  document principal : à la racine d'un projet séparé, dans chaque dossier de tome d'un projet
  multi-volume. Les liens sont versionnés dans le dépôt du livre, comme `livre-commun.sty`.
- Les liens sont posés par `bookai series new` et `bookai series ajouter`, recalculés et
  complétés par `bookai series ranger`, et tenus à jour pour tous les livres par
  `bookai consignes --maj [--commit]` (liens absents posés, liens cassés refaits, liens vers un
  style retiré supprimés).
- Collection mère et sous-collection peuvent avoir chacune leur `styles/` ; à nom égal, le
  fichier de la plus proche l'emporte.
- **Palette de collection** : `styles/livre-couleur.sty` donne la même palette à tous les
  tomes. Une copie identique, octet pour octet, est remplacée par le lien
  (`bookai consignes --maj`) ; un nouveau tome reçoit le lien à la place de la palette du
  gabarit. Pour passer une série à une palette commune : déplacer l'une des copies dans
  `styles/`, puis `bookai consignes --maj`.
- Un fichier propre au livre qui diffère du style de collection n'est jamais remplacé :
  `bookai series check` le signale, avec les liens manquants ou cassés et les copies
  identiques à remplacer.
- bookai ne charge rien : le `\usepackage` reste écrit dans le `.tex`, après `livre-commun`.
  La section générée de `AGENTS.md` liste les styles hérités.

**Sous-collections.** Une grande collection (« Mathématiques », 40 tomes et plus) se
découpe en sous-collections, chacune une série ordinaire qui déclare sa collection mère :

```toml
[library]
collection = "Algèbre"               # la sous-collection : rang et titre publié
parent_collection = "Mathématiques"  # collection mère
parent_dir = "maths"                 # facultatif : dossier de la collection mère
collection_rank = 2                  # facultatif : rang de la sous-collection dans la mère
```

- Rang **dans la sous-collection** ; titre publié « Groupes et anneaux – Algèbre – Tome 3 ».
- Page de garde : « Mathématiques · Algèbre » au-dessus du titre (`\LivreCollection`, écrit
  par bookai dans `livre-serie.tex`). OPF : la collection mère en `belongs-to-collection`
  de type `set`, la sous-collection en série (`series`, `calibre:series`).
- Rangement : `<groupe>/<parent_dir>/<series_dir>/<projet>` (`maths/algebre/algebre/tome-01`
  pour un dépôt multi-volume par sous-collection). `parent_dir` déclaré par un volume vaut
  pour toute la collection mère ; deux valeurs différentes, ou deux collections mères dans
  une même série, sont des erreurs (`bookai series check`).
- Bibliothèque : la collection mère forme un encadré autour de ses sous-collections, qui se
  suivent par `collection_rank` (puis par ordre alphabétique, les sous-collections sans rang
  en dernier) ; tous les tomes d'une sous-collection déclarent le même rang (`bookai series
  check`). Encadrés repliés par défaut ; ▸ les déplie, l'état est gardé, et une recherche
  déplie tout.
- Création : `bookai series new "Algèbre" --parent "Mathématiques" --parent-dir maths
  --un-depot --tomes 12 --rang-collection 1` ; les sous-collections suivantes reprennent le
  dossier de la collection mère.

### 6.3 EPUB

**📖 EPUB 3** (livre entier ou tome) : tex4ebook avec MathML et figures TikZ
en SVG, post-correction des défauts connus de tex4ht, validation EPUBCheck
avec rapport. Résultat dans `epub/`. En ligne de commande : `bookai export
epub [tome]`. Prérequis : tex4ht récent, Java, le JAR EPUBCheck dans
`_shared/epub/epubcheck/` ou désigné par `BOOKAI_EPUBCHECK_JAR`.

**Fascicule relié (`\includepdf`).** Un volume complet qui assemble des PDF déjà
compilés n'a pas de texte à convertir. On lui associe une version en texte du
même contenu (les parties incluses par `\input`), déclarée dans `book.toml` :

```toml
[latex]
main = "fascicule_complet.tex"            # PDF : assemblage des PDF
epub_main = "fascicule_complet_texte.tex" # EPUB : même contenu, en texte
```

`compile-all --epub`, `bookai export epub` et le bouton EPUB l'utilisent ; sans
`epub_main`, un assemblage de PDF est compté à part et n'a pas d'EPUB.

**Réglages propres à un livre.** Un fichier `livre-epub.cfg` trouvé à côté du
document est chargé dans la configuration tex4ebook (sans effet sur le PDF) :
on y redéfinit pour l'EPUB les macros que tex4ht rend mal, par exemple un bouton
dessiné en TikZ rendu en texte encadré (`\Css{…}` pour le style). Les fascicules
BUT partagent `_shared/livre-epub-fascicule.cfg` par un lien symbolique.

### 6.4 Recueils de documents (supports de cours)

Un projet peut être un ensemble de dizaines de documents autonomes (CM, TD,
TP, fiches) avec un style commun à la racine. Déclarer dans `book.toml` :

```toml
[latex]
texinputs = ["."]                      # le style de la racine est visible partout

[documents]
include = ["**/*.tex"]
exclude = ["_archives/**"]
variants_apply = ["TD*", "TP*"]        # documents qui existent en plusieurs versions

[[documents.variants]]
name = "etudiant"
label = "Étudiant"

[[documents.variants]]
name = "enseignant"
label = "Enseignant"
suffix = "-corrige"
preamble = "\\PassOptionsToPackage{corrige}{monstyle}"

[tasks]
assembler = "make fascicules"          # commandes lancées depuis la page Documents
```

La page **🎓 Documents** montre l'état de chaque PDF (à jour, périmé, absent)
et compile un document dans chaque version.

Un recueil n'est pas dans la bibliothèque, sauf s'il déclare des **tomes** : il
devient alors une série, avec une carte par tome. Le document principal d'un tome
porte le même nom que `[latex] main`, dans le dossier du tome ; `title` et `subtitle`
donnent le titre du tome quand son `.tex` le construit par une macro. Les autres
documents restent sur la page Documents et gardent leurs noms ; `compile-all` ne
compile que les tomes.

```toml
[structure]
mode = "multi-volume"
volumes = [
  { dir = "but1", volume = 1, title = "Comprendre l'APC", student_pdf = "fascicule-etudiant.pdf", student_task = "etudiant-but1" },
  { dir = "but2", volume = 2, title = "Le PAÉ en BUT2" },
]
[latex]
main = "but1/guide-enseignant.tex"     # carte : guide enseignant ; bouton « Étudiant » : fascicule
[library]
collection = "APC et PAÉ en BUT GEII"
```

---

## 7. Travailler sur plusieurs machines

### 7.1 Un dépôt Git par livre

Chaque projet a son dépôt. La section **🌿 Git** permet de commiter, pousser,
récupérer, et de **créer le dépôt distant** chez l'hébergeur (GitHub ou
GitLab) avec le nom proposé par les préfixes des réglages : `livre-<dossier>`
ou `peda-<niveaux>-<dossier>`. Le tableau de bord signale les projets avec
des modifications non commitées, des commits à pousser, ou sans distant.

### 7.2 Le socle

La racine des livres peut être elle-même un dépôt Git, le **socle**, qui
versionne `_shared/`, `_ressources/` et l'**inventaire** `projets.tsv`
(chemin, distant et branche de chaque projet) tout en excluant les livres,
qui gardent chacun leur dépôt. bookai met l'inventaire à jour quand un projet
est créé ou reçoit un distant. Pour l'initialiser à la main :

```bash
cd ~/Mes_Livres
git init -b main
printf '/*\n!/.gitignore\n!/_shared/\n!/_ressources/\n!/projets.tsv\n' > .gitignore
bookai socle inventaire
git add -A && git commit -m "socle" && git remote add origin <url> && git push -u origin main
```

### 7.3 À chaque ouverture, puis la page Socle

Au démarrage de `bookai serve` (et donc de l'application de bureau), le socle
est **tiré automatiquement** en arrière-plan : styles communs et inventaire
à jour, projets de l'inventaire absents du disque clonés à leur place,
inventaire poussé s'il a changé. L'interface affiche un message si quelque
chose a été récupéré. La variable `BOOKAI_NO_AUTO_SYNC=1` désactive ce
comportement.

Sur la page **🗄️ Socle**, **Synchroniser avec les autres machines** :

- **⟳ Mettre à jour les projets** : tire le socle, clone à leur place les
  projets de l'inventaire absents de ce disque, régénère l'inventaire.
- **↓ Tirer tous les dépôts** : `git pull --ff-only` dans chaque dépôt de
  projet qui suit une branche distante, avec le détail par projet. Jamais de
  fusion implicite : un dépôt divergent est signalé, pas modifié.
- **Nouveaux dépôts chez l'hébergeur** : les dépôts de votre compte dont le
  nom porte les préfixes `livre-` / `peda-` et qui ne figurent pas dans
  l'inventaire, c'est-à-dire des livres créés sur une autre machine sans que
  le socle ait été poussé. L'emplacement proposé est modifiable ; **↓
  Récupérer** clone et met l'inventaire à jour.

En ligne de commande : `bookai socle update`, `bookai socle pull`,
`bookai socle nouveaux [--cloner]`, `bookai socle status`, `bookai socle
inventaire`.

### 7.4 Routine conseillée

Sur la machine où l'on vient d'écrire : commiter et pousser le livre
(section Git), puis pousser le socle si `_shared` a changé (l'inventaire,
lui, part tout seul). Sur l'autre machine : ouvrir bookai (le socle se met à
jour), puis page Socle, **Tirer tous les dépôts**.

### 7.5 Nouvelle machine

```bash
gh auth login
git clone <url du socle> ~/Mes_Livres
~/Mes_Livres/_outils/restaurer.sh --bookai   # ou les wheels de la release GitHub (§ 1.2)
bookai socle update              # clone tous les livres de l'inventaire
```

---

## 8. Référence book.toml

```toml
[project]
name = "Mon livre"              # obligatoire
type = "single-book"            # single-book | collection
language = "fr"
author = "…"                    # optionnels : author, subtitle, year, license

[structure]
mode = "mono-volume"            # mono-volume | multi-volume
volumes = [{ dir = "tome1", volume = 1 }, { dir = "tome2", volume = 2, epub_main = "livre_texte.tex" }]

[formats]
primary = "latex"               # latex | markdown
exports = ["pdf"]

[latex]
main = "livre.tex"              # .tex principal (relatif au projet, ou au tome)
command = "latexmk -pdf -interaction=nonstopmode"
timeout = 600                   # secondes
texinputs = []                  # dossiers ajoutés à TEXINPUTS (récursif)
prebuild = []                   # .tex compilés avant le principal
epub_main = "…"                 # source en texte de l'EPUB si main assemble des PDF

[git]
require_clean_before_ai_changes = true
require_commit_message = true
remote = "origin"
main_branch = "main"
# surcharges des réglages globaux : provider, owner, repo_name, visibility

[correction]
default_providers = ["languagetool"]
mode = "orthographe"            # orthographe | style-leger
interactive = true

[ai.llm]
default = "local"               # local | remote | none
local_backend = "ollama"
local_model = "qwen2.5:7b"

[library]
title = "…"                     # sinon lu dans le .tex principal
kind = "livre"                  # livre | fascicule | article | autre
keywords = ["réseaux", "sécurité"]
cover = "figures/couverture.png" # sinon figures/couverture.* puis page 1 du PDF
color = "#1F4E79"               # tranche ; sinon colPrincipal de livre-couleur.sty
collection = "Informatique"     # série (§ 6.2)
volume = 2                      # rang dans la série
volume_word = "Tome"            # Tome (défaut), Volume, Livre…
student_pdf = "…-etudiant.pdf"  # version étudiant du volume relié (§ 6.2)
student_task = "complet-etu"    # tâche [tasks] qui la produit

[[translations]]                # une par langue, écrite par bookai translate build (§ 2.6)
lang = "en"
main = "livre-en.tex"
title = "…"                     # titre publié de la traduction (sinon lu dans livre-en.tex)
subtitle = "…"
collection = "…"                # nom de la série traduit (facultatif)
volume_word = "Volume"          # mot du rang traduit (facultatif)

[documents]                     # recueils de documents, voir § 6.4
[tasks]                         # commandes du projet, voir § 6.4
[meta]                          # métadonnées libres (fascicules)
```

Les fascicules pédagogiques peuvent utiliser une section `[book]` (title,
subtitle, authors, year, language) à la place de `[project]` ; bookai la
convertit en mémoire sans réécrire le fichier.

Le fichier `latex-correct.toml` (dictionnaire, providers, langue) peut être
dérivé du `book.toml` avec `bookai sync-config`.

---

## 9. Référence CLI

```
bookai init [NOM] [--no-git] [--no-remote] [--force]   créer un projet (dépôt distant + inventaire poussés)
bookai status                                état du projet courant
bookai compile [TOME] [--clean] [--translations]  compiler (latexmk selon book.toml ; + traductions)
bookai compile-all [--root …] [--variant standard|ereader|both] [--force] [--epub] [--sortie DOSSIER] [--dry-run]
bookai export epub [TOME] [--lang LANGUE]    EPUB 3 validé → epub/ (--lang : la traduction)
bookai correct FICHIER [--providers …] [--picky] [--allow-dirty] [--backup] [--dry-run]
bookai reformulate FICHIER -p N [--model …]  reformuler un paragraphe
bookai analyze terminology                   cohérence terminologique
bookai serve [--port 8030] [--root …] [--open]
bookai open pdf                              ouvrir le PDF du projet
bookai avancement voir [dossier]             statut de chaque chapitre
bookai avancement init [dossier] [--tous]    créer ou compléter specs/avancement.json
bookai avancement statut 4-9 relu [dossier]  changer le statut de chapitres
bookai snapshot "message"                    commit de tout l'état
bookai check-clean                           échoue si le dépôt n'est pas propre
bookai sync-config [-o latex-correct.toml]   dériver latex-correct.toml
bookai socle status | inventaire | update | pull | nouveaux [--cloner]
bookai series check | migrate [--dry-run] [--root …]   séries : cohérence des rangs, migration
bookai import-epub LIVRE.epub [--dest …] [--slug …] [--root …] [--no-git] [--compile]
bookai translate status|estimate|run|build [-p PROJET] [--to fr] [--profile ID] [--model ID] [--fallback ID]
                 [-f FICHIER.tex] [--max-usd 1] [--yes] [--no-compile] [--marque couleur|marge|aucun]
```

Toutes les commandes acceptent `--help`.

---

## Lecture annotée et révision IA

Dans la bibliothèque, ouvrez un livre et choisissez **Côte à côte**.
Le lecteur affiche le numéro de page physique du PDF (il peut différer du
numéro imprimé, notamment dans les préliminaires).

- **Livre complet** : les sources de la page sont identifiées par le fichier
  SyncTeX produit lors de la compilation. Recompilez les anciens PDF pour
  générer cet index. Si plusieurs sources contribuent à la page, choisissez
  celle que vous souhaitez annoter. Sans index, choisissez manuellement
  le fichier dans **Source / notes**.
- **Fichier LaTeX par fichier** : sélectionnez une source puis **Compiler ce
  fichier**. Les chapitres utilisent le préambule du livre ou du tome ; les
  documents autonomes se compilent directement. Les boutons **Fichier →**
  et **← Fichier** permettent de parcourir les sources. Les dépendances qui
  nécessitent le reste du livre peuvent empêcher une compilation isolée :
  utilisez alors le PDF complet.

Chaque source a son Markdown sous `specs/notes-sources/`, avec son chemin
complet : deux fichiers `intro.tex` de tomes différents ont des notes distinctes.
**＋ Note** insère automatiquement la page et la source sélectionnée. Une
note non enregistrée suspend le suivi automatique des sources pour préserver
son brouillon. **Notes globales du livre** donne accès aux notes existantes,
qui ne sont pas déplacées ni réparties automatiquement.

### Mode lecture (iPad, tablette)

Sur un écran tactile, le lecteur s'ouvre en **mode lecture** : le livre et ses
notes en plein écran, sans les outils LaTeX. Sur un ordinateur, le bouton
**📱 Mode lecture** l'active ; **🛠️ Outils** revient au lecteur complet.

- **Tourner les pages** : balayage horizontal ou flèches pour un PDF ; pour un
  EPUB, toucher ou balayer le bord gauche ou droit de la page.
- **📝 Notes / 📖 Livre** ouvre et ferme les notes : à droite en paysage, en
  panneau sur le bas de la page en portrait. **⤢ Agrandir** leur donne tout l'écran.
- Les notes s'enregistrent seules après une courte pause.
- La lecture reprend à la dernière page, mémorisée par fichier sur chaque appareil
  (aussi hors du mode lecture).

L'iPad se connecte au Mac, qui doit être allumé. Le serveur n'a **aucune
authentification** : ne pas l'ouvrir au réseau avec `--host 0.0.0.0`. Passer par un
réseau privé comme Tailscale, installé sur les deux appareils : `bookai serve`,
puis `tailscale serve --bg 8030`, et ouvrir l'adresse affichée dans Safari. La
lecture hors ligne n'est pas encore disponible.

### Note modifiée ailleurs

Une note ouverte sur deux appareils (ou modifiée par l'IA) n'est jamais écrasée
en silence : à l'enregistrement, bookai signale que l'autre version a changé et
propose de **Réunir les deux** (l'autre version, plus vos nouvelles lignes dans
`## À traiter` ; vos suppressions ne sont pas reprises), de **Garder la mienne**
ou de **Prendre l'autre**. Ce contrôle couvre les notes du lecteur, pas les autres
documents ouverts dans **📚 Doc**.

### Dialogue avec l'IA et consignes traitées

Après l'envoi, la fenêtre présente un **dialogue** : votre demande, la réponse
de l'IA (ce qu'elle a fait pour chaque consigne, ses réserves) et, à droite,
les différences avec la source. Pour préciser ou demander autre chose,
écrivez dans la zone de réponse, **Estimer la relance**, puis **Envoyer** :
l'IA reçoit tout l'échange et repropose le fichier entier. Les consignes de la
section `## À traiter` de la note sont numérotées dans la demande ; celles que
l'IA dit avoir traitées sont cochées. **Accepter** les fait passer dans
`## Traité`, avec la date et le modèle, recharge la note et la source, et
recompile (si **Compiler à l'enregistrement** est coché).

### PDF et source synchronisés

En mode **Livre complet**, avec la source ouverte : un clic (ou une sélection)
dans le PDF ouvre le fichier LaTeX correspondant et sélectionne la ligne ;
déplacer le curseur dans la source amène le PDF à la page et encadre le
passage un instant. Avec **Défilement lié** coché, faire défiler l'un fait
défiler l'autre (le côté que vous manipulez mène). La correspondance vient du
fichier SyncTeX produit à la compilation : recompilez si le PDF est ancien.

### Volets détachés (plusieurs écrans)

Le petit bouton **⧉** de l'en-tête d'un volet (source, PDF, notes) l'ouvre dans
une fenêtre à part, à placer sur un autre écran ; la fenêtre principale le
masque et affiche **↩ Rattacher** (le **↩** du volet détaché, ou fermer sa
fenêtre, le rattache aussi). Les fenêtres restent liées : changer de page dans le PDF
détaché fait suivre la source, cliquer dans la source déplace le PDF détaché,
un enregistrement recompile et recharge le PDF partout. Dans l'application de
bureau, fermer la fenêtre principale ferme toutes les fenêtres.

### Largeur des volets

Les séparateurs entre la source, le PDF et les notes se glissent à la souris
(ou flèches ← → une fois sélectionnés) ; double-clic : largeur par défaut.
Les largeurs sont mémorisées.

### Naviguer dans le PDF

Flèches **← →** du clavier ; molette ou trackpad : continuer à défiler au-delà
du bas (ou du haut) de la page passe à la page suivante (ou précédente) ;
balayage horizontal à deux doigts. Les liens du PDF sont cliquables : table des
matières, renvois (`\ref`), adresses web.

### Modifier le source pendant la lecture

**✏️ Source LaTeX** ouvre (ou replie, bouton **⟨**) le fichier de la page lue à
gauche du PDF, les notes restant à droite en **Côte à côte**. L'éditeur se place
sur la première ligne de ce fichier dans la page (SyncTeX) et suit les pages
tant que le fichier n'est pas modifié. Il colore la syntaxe, complète les
commandes du style après `\`, vérifie l'orthographe et **contrôle la structure
en direct** : accolade jamais fermée ou orpheline, `\begin{…}` sans `\end{…}`
correspondant (ou l'inverse), `\[`, `\(` ou `$` non fermés. Une marque rouge dans
la marge signale l'erreur ; le survol donne le message. Le contenu des
environnements de code (`verbatim`, `lstlisting`, environnements déclarés par
`\lstnewenvironment` ou `\newtcblisting` dans le style) n'est pas contrôlé.

**Ctrl-S** (ou **💾 Enregistrer**) écrit le fichier. Avec **Compiler à
l'enregistrement** (coché par défaut), bookai recompile aussitôt : le fichier
seul en mode **Fichier LaTeX par fichier**, le livre entier en mode **Livre
complet** (la version lue : standard, liseuse ou version du `book.toml` comme
« Enseignant »). Le PDF est rechargé à la même page. Un enregistrement pendant
une compilation en relance une à la fin. Si une note appliquée modifie le
fichier pendant que vous l'éditez, un bandeau propose de le relire.

Dans **Réglages → IA**, configurez un profil par modèle : fournisseur,
identifiant API exact, clé, fenêtre de contexte, limite de sortie et tarifs
entrée/sortie en dollars par million de tokens. Choisir le fournisseur remplit
son adresse (Anthropic, OpenAI, Ollama). Saisissez la clé, puis **↻ Charger les
modèles** : bookai interroge l'API du fournisseur et propose ses modèles.
En choisir un remplit l'identifiant et, pour Claude, la fenêtre de contexte, la
sortie maximale (ramenée à 64 K, maximum de bookai) et les tarifs publics
(barème daté, à vérifier). OpenAI ne publie que les identifiants : contexte et
tarifs restent à saisir. Pour Ollama, la liste est celle des modèles installés. Aucun modèle ni tarif distant
n'est imposé : renseignez ceux de votre contrat fournisseur. Les tarifs ne
sont pas actualisés automatiquement. Ollama utilise `localhost` et son nom de
modèle installé ; aucun frais d'API n'est estimé pour ce profil.

Les clés sont dans `~/.config/bookai/ai-secrets.toml` (permissions `0600`),
séparément des projets. Les variables `OPENAI_API_KEY` et `ANTHROPIC_API_KEY`
sont prioritaires pour leurs fournisseurs. `BOOKAI_CONFIG_DIR` change le
répertoire de configuration. Une saisie vide efface la clé enregistrée ; ne
modifiez pas le champ pour conserver la clé existante.

Après avoir enregistré la note, cliquez sur **Demander à l'IA** :

1. Choisissez le profil et, si nécessaire, jusqu'à douze autres sources LaTeX
   du projet en contexte de lecture seule.
2. Cliquez sur **Estimer avant l'envoi**. La liste précise des fichiers transmis
   et un budget indicatif sont affichés. Le décompte est une approximation
   UTF-8 ; la sortie est limitée, mais ce budget n'est pas un plafond de
   facturation garanti. Aucun appel IA n'a lieu à cette étape.
3. **Envoyer à l'IA et préparer la comparaison** déclenche un seul appel,
   sans relance automatique. Seuls la note, la cible et le contexte sélectionné
   sont transmis ; les pages PDF et le répertoire entier ne sont pas envoyés.
   Une API distante n'a aucun accès direct aux fichiers du Mac.
4. Lisez le résumé et comparez le diff ou les deux sources côte à côte.
   **Accepter et modifier la source** écrit uniquement la cible. **Refuser**
   conserve le fichier original. Fermer permet de reprendre la proposition
   plus tard, via le même bouton IA.
5. Recompilez après acceptation. La proposition n'est pas compilée avant
   validation. Les notes restent intactes ; marquez vous-même les points traités.

Les propositions et leurs originaux sont conservés dans
`build/bookai-review/` du projet, généralement ignoré par Git. Leur suppression
efface cet historique. Si une source, une note ou un tarif change après
l'estimation, une nouvelle estimation est requise. Si la source change
pendant l'appel, son acceptation est bloquée. Une réponse tronquée n'est jamais
présentée comme une source complète : augmentez la limite de sortie ou
choisissez un fichier plus court.

Les adaptateurs utilisent les contrats documentés de
[Responses OpenAI](https://developers.openai.com/api/reference/resources/responses/methods/create),
[Messages Claude](https://platform.claude.com/docs/en/api/messages/create) et
[Chat Ollama](https://docs.ollama.com/api/chat).

## 10. Dépannage

**« Vérifier que le backend bookai tourne »** dans l'interface : lancer
`bookai serve`, ou vérifier le port (`--port`).

**LanguageTool ne démarre pas** : Java 17 ou plus récent est requis
(`java -version`). Le premier démarrage télécharge LanguageTool ; derrière un
proxy, définir `HTTPS_PROXY`.

**Orthographe en direct absente** : installer `hunspell` et le dictionnaire
de la langue (`hunspell-fr` sur Fedora, `hunspell-fr` via Homebrew sur macOS).

**La compilation échoue** : lire le journal dans la fenêtre de compilation ;
`bookai compile --clean` supprime les fichiers auxiliaires. Un gros livre à
froid peut dépasser le délai : augmenter `[latex] timeout`.

**Aucun modèle dans le menu Ollama** : `ollama serve` doit tourner et au moins
un modèle être tiré (`ollama pull qwen2.5:7b`).

**« Tirer tous les dépôts » signale un échec** sur un projet : il a divergé
(commits locaux et distants). Ouvrir sa section Git, commiter puis pousser, ou
résoudre avec `git pull --rebase` dans un terminal. bookai ne fusionne jamais
à votre place.

**Nouveaux dépôts chez l'hébergeur : « gh n'est pas installé »** ou compte
manquant : installer et connecter `gh auth login` (ou `glab auth login`), et
renseigner le compte dans les Réglages.

**L'application de bureau ne s'ouvre pas sous Wayland** (pilotes NVIDIA) :
elle désactive déjà le rendu DMA-BUF ; si la variable
`WEBKIT_DISABLE_DMABUF_RENDERER` est définie à `0` dans votre environnement,
la retirer.
