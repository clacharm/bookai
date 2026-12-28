# bookai

Plateforme **locale** d'aide à l'écriture, à la correction, à la compilation
et au pilotage de livres techniques LaTeX (mono-livre ou collection
multi-tomes). CLI + API FastAPI + interface web React.

Moteur de correction : [`latex-correct`](https://github.com/clacharm/latex-correct)
(parsing LaTeX sûr, protection des commandes par tokens, providers
LanguageTool / macOS / LLM local via Ollama ; API publique stable v1).

**Travail local par défaut** : la révision IA peut utiliser Ollama local ou,
après estimation et envoi explicite, une API distante configurée par l'auteur.

📘 **[Guide utilisateur](./docs/guide_utilisateur.md)** — installation,
premiers pas, tour de l'interface, correction, compilation, travail sur
plusieurs machines, référence `book.toml` et CLI.

## Installation

Depuis le wheel de la [dernière release GitHub](https://github.com/clacharm/bookai/releases)
(l'interface compilée est embarquée) :

```bash
uv tool install ./latex_correct-*.whl ./bookai-*.whl   # ou : pipx install …
bookai serve --open           # interface web sur http://127.0.0.1:8030
```

Prérequis : Python 3.12+, TeX Live
(`latexmk`), `git`, Java 17+ (LanguageTool), `hunspell` + dictionnaire ; en
option [Ollama](https://ollama.com) (LLM local), `tex4ebook` + EPUBCheck
(EPUB), `textidote` (audit), `gh` / `glab` (dépôts distants).
Les projets sont scannés dans `~/Mes_Livres` (option `--root`).

**Application de bureau** (Linux : AppImage, deb, rpm, backend embarqué) :
voir les [releases GitHub](https://github.com/clacharm/bookai/releases) et
[`desktop/README.md`](./desktop/README.md).

Depuis les sources :

```bash
git clone https://github.com/clacharm/bookai.git && cd bookai
uv sync && scripts/build-gui.sh && uv run bookai serve --open
# développement : bookai-gui (backend 8030 + Vite 5175 avec rechargement à chaud)
```

## Ce que fait l'interface web

### Corriger
- **Session interactive** 3 panneaux : source LaTeX (éditable, texte
  sélectionnable) / suggestion courante (occurrences en rouge pastel,
  tooltip explicatif) / PDF.
- **3 modes** : orthographe & grammaire (LanguageTool, option picky),
  style léger (LLM), reformulation (LLM) — génération **streamée** en direct.
- **Passes successives** : orthographe → style → reformulation enchaînées,
  chaque passe relit le fichier corrigé.
- **Sélection → ✨ Reformuler** : sélectionner un passage dans le source,
  le LLM propose une réécriture (commandes LaTeX protégées par tokens),
  validation avant remplacement.
- **Revue groupée par paragraphe** avant écriture (accept/reject en masse,
  Cmd+Enter), décisions persistées dans `.latex-correct/decisions.json`.
- **Dictionnaire technique** éditable (termes jamais signalés) et
  **dropdown des modèles Ollama** installés, indicateur provider mort.

### Analyser
- **Références** : `\ref` cassées, labels orphelins, citations sans entrée
  bib, figures manquantes — chaque problème **ouvre la vue correction à la
  bonne ligne**. Sévérité erreur/info, filtres, cache sur mtime.
- **TODO/FIXME** localisés, **cohérence terminologique** plein-livre
  (variantes de casse, acronymes non définis).
- **Audit TeXtidote** document-level (structure, style), JDK compatible
  sélectionné automatiquement.

### Compiler
- Livre entier ou **chapitre seul** (wrapper auto), en deux cibles :
  **PDF standard** ou **📱 liseuse** (option `ereader` du style commun :
  noir & blanc, polices épaisses) — sans toucher aux sources.
- Logs latexmk **streamés** en direct, recompilation auto après N
  corrections, PDF exposé même si latexmk signale des refs non résolues.
- **📖 EPUB 3** (livre entier ou tome) : tex4ebook avec MathML et figures
  TikZ en SVG, post-correction des défauts connus de tex4ht, validation
  **EPUBCheck** (rapport affiché, fichier dans `epub/`). Aussi en CLI :
  `bookai export epub [tome]`. Prérequis : tex4ht ≥ r80383 (TeX Live à jour),
  Java et le JAR EPUBCheck (`_shared/epub/epubcheck/` ou `BOOKAI_EPUBCHECK_JAR`).

### Importer un EPUB, traduire un livre
- **Import EPUB** (page Nouveau projet, `bookai import-epub`) : un EPUB devient
  un projet LaTeX qui compile (LuaLaTeX) : chapitres, titres, notes, figures et
  légendes, renvois `\ref`, tableaux, code, encadrés, images converties
  (SVG → PDF, WebP/GIF → PNG), métadonnées dans `book.toml`, rapport d'import.
  Prérequis : `pandoc` 3, `rsvg-convert` pour les SVG.
- **Traduction** (section 🌐 Traduire, `bookai translate`) : glossaire, fiche de
  style, estimation avant envoi et plafond, modèles des Réglages IA (Claude,
  OpenAI, Ollama local) avec liens vers les fournisseurs et repli si un modèle
  refuse, LaTeX protégé par codes, reprise après interruption, revue côte à
  côte ; la traduction vit dans le projet (`livre-fr.tex` → `livre-fr.pdf` à côté
  de `livre.pdf`, sources dans `traduction/fr/`), page **Comparer** (les deux PDF
  côte à côte, défilement lié section par section).

### Supports de cours (recueils de documents)
- Projets faits de dizaines de documents autonomes (CM, TD, TP, fiches) avec un
  style commun à la racine : `[documents]` + `[latex] texinputs` dans book.toml.
- Page **📚 Documents** : liste par dossier, état de chaque PDF (à jour,
  périmé, absent), compilation d'un document dans chaque **version** déclarée
  (ex. étudiant / enseignant) ; boutons pour les **tâches** du projet
  (`[tasks]`, ex. assembler les fascicules). Chaque projet garde son style.

### Git et sauvegarde
- **Vue 🌿 Git** de chaque projet (onglet dédié) : modifications et diff,
  commit sélectif avec message, historique, pousser / récupérer, création du
  dépôt distant sur GitHub ou GitLab ; badges « à pousser » / « sans distant »
  sur le tableau de bord.
- **⚙️ Réglages** : hébergeur, comptes, serveur GitLab, visibilité et nommage
  par défaut ; surcharge par projet dans `[git]` du book.toml.
- **🗄️ Socle** (`/socle`, `bookai socle status|inventaire`) : la racine des
  livres peut être elle-même un dépôt qui versionne `_shared/`, `_ressources/`
  et l'inventaire `projets.tsv` (chemin, distant, branche de chaque livre).
  Son `.gitignore` en liste blanche exclut tous les livres, présents et futurs,
  qui gardent chacun leur dépôt. bookai met l'inventaire à jour quand un projet
  est créé ou reçoit un dépôt / un distant, et signale les projets non
  restaurables (sans distant) ou non exclus. Git ne remonte jamais d'un projet
  vers le socle (`GIT_CEILING_DIRECTORIES`).
- **Plusieurs machines** (page Socle, `bookai socle update|pull|nouveaux`) :
  mettre à jour les projets (tirer le socle, cloner les projets de
  l'inventaire absents), tirer tous les dépôts (`pull --ff-only` partout,
  détail par projet), récupérer les livres poussés chez l'hébergeur depuis
  une autre machine (préfixes `livre-` / `peda-`, emplacement proposé).

### Piloter
- **Specs du livre rangées par type** : ligne éditoriale & forme, style
  d'écriture, thème/niveau/contenu, suivi & rédaction — fusion des
  spécifications partagées (`_shared`) et du noyau imposé du projet
  (badge « manquant »).
- **Apparence** : palette du livre (9 slots `livre-couleur.sty`) éditable
  avec aperçu couleur ; le style commun ne se modifie jamais par livre.
- Dashboard projets, snapshot Git 1 clic, page Docs (markdown), templates
  de création — dont **« Livre standard »** qui pose l'arborescence
  complète, copie les styles depuis `_shared` et pré-remplit les specs
  (seule la spec du thème reste à écrire).

## CLI

```bash
bookai init "Mon livre"        # arborescence + book.toml + git
bookai status                  # git, compilation, fichiers
bookai compile [tome-N]        # latexmk selon book.toml
bookai compile-all             # tous les livres et tomes de ~/Mes_Livres
bookai compile-all --dry-run   # lister sans compiler
bookai compile-all --variant both --force  # standard + liseuse, recompilation forcée
bookai compile-all --epub --sortie ~/Livres-export  # PDF + EPUB, tous copiés dans un dossier
bookai export epub [tome-N]    # EPUB 3 validé EPUBCheck -> epub/
bookai correct <fichier|tome>  # délègue à latex-correct
bookai reformulate f.tex --paragraph N
bookai analyze terminology
bookai serve                   # API + GUI
bookai open pdf / snapshot / check-clean / sync-config
bookai socle status | inventaire   # dépôt de la racine des livres
bookai socle update | pull | nouveaux [--cloner]   # synchronisation multi-machines
bookai import-epub livre.epub [--dest DIR] [--compile] # EPUB → projet LaTeX
bookai translate estimate|run|build --to fr --profile claude   # traduction
```

## Architecture

```
bookai (ce repo)                      latex-correct (repo séparé)
├── src/bookai/                       moteur de correction :
│   ├── cli.py + commands/            ├── parsing LaTeX (pylatexenc tolérant)
│   ├── analyze*.py  (refs, todos,    ├── protection tokens __LATEX_TOKEN_N__
│   │    terminologie)                ├── providers : languagetool, macos,
│   ├── chapter_compile.py            │    local-llm (Ollama, streaming)
│   ├── compile_runner.py (+ereader)  ├── garde-fous (Levenshtein, tokens)
│   ├── templates/   (création)       └── audit TeXtidote (JDK auto)
│   └── web/         (FastAPI 8030)
└── frontend/        (React 19 + Vite + Tailwind 4, port 5175)
```

Un projet livre = un répertoire autonome (`book.toml`, sources `.tex`,
`specs/`, styles `.sty`, Git). bookai n'enferme rien dans une base : tout
reste éditable hors outil. Voir `docs/spec_fonctionnelle.md`.

## Développement

```bash
./scripts/ci.sh        # pipeline local = pipeline GitLab (ruff, mypy,
                       # pytest, tsc, eslint, build) — lancé aussi par
                       # le hook pre-push (impossible de pousser du rouge)
uv run pytest          # tests backend
cd frontend && npm run dev
```

- Python 3.12+, `uv`, Ruff, mypy, pytest (~390 tests backend).
- Dépendance moteur : `latex-correct>=1.0,<2` (API publique stable, voir
  son `docs/api.md`) ; en développement, source locale éditable via
  `[tool.uv.sources]` (dépôt frère `../latex-correct`).
- Paquets : `uv build` (le wheel embarque `src/bookai/web/static`, produit
  par `scripts/build-gui.sh`) ; app de bureau : `scripts/build-desktop.sh`.
- Conventions : code en anglais, UI en français, CHANGELOG Keep-a-Changelog,
  versions synchronisées via `importlib.metadata`.

## Licence

GNU AGPL v3 ou ultérieure — voir [`LICENSE`](./LICENSE). Les versions publiées jusqu'à la 1.8.1 restent sous licence MIT.
