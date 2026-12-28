# ROADMAP — bookai

Document vivant. Mis à jour à chaque session.

## Légende

- `[x]` fait et committé
- `[~]` en cours
- `[ ]` à faire

---

## ✅ Versions livrées

### v0.1 — Socle CLI (5 commandes)
- [x] `bookai init` (15 sous-répertoires + book.toml + git init)
- [x] `bookai status`, `compile`, `correct`, `open pdf`

### v0.2 — Intégration API
- [x] `correct` via API publique de latex-correct
- [x] CI GitLab active
- [x] `sync-config`, `check-clean`, `snapshot`, `reformulate`

### v0.3 — Analyse + UI polish
- [x] `analyze terminology`
- [x] Fix `init`, `status`, `check-clean`, `analyze` (lisibilité)

### v0.4 — Backend FastAPI
- [x] API REST locale (port 8030)
- [x] Routes `/api/projects`, `/api/projects/{slug}`, `/api/compile`
- [x] WebSocket `/api/projects/{slug}/correct`
- [x] Routes `/api/projects/{slug}/files/.../raw` (GET, PUT, HEAD pour /pdf)
- [x] Commande `bookai serve`

### v0.5 — Frontend Vite + React 19 + Tailwind 4
- [x] Dashboard liste 14+ projets
- [x] ProjectDetail (volumes, fichiers .tex, book.toml)
- [x] VolumeDetail (chapitre par chapitre)
- [x] CorrectionView 3 panneaux (source / correction / PDF)
- [x] Surlignage précis du mot fautif + paragraphe
- [x] Édition source dans le panneau gauche
- [x] Contrôles : providers, picky, scope, start/stop, recompile auto
- [x] Raccourcis clavier (a/r/i/q/1-9)
- [x] Navigation manuelle + historique
- [x] SourceMinimap (marges colorées)
- [x] Pre-scan (analyse seule sans interaction)
- [x] Reset des décisions persistées
- [x] Édition source pendant correction (stoppe la session)
- [x] DecisionsEditor (page dédiée pour `decisions.json`)
- [x] **Modale révision avant apply** (peut tout modifier en bloc)

### v0.6 — Page Docs
- [x] Visualisation et édition `.md` (CLAUDE, prompts, specs, plans, etc.)
- [x] Rendu Markdown via `react-markdown` + `remark-gfm` + `rehype-highlight`
- [x] Sidebar arborescente

### v0.7 — Templates
- [x] 5 templates : mono-livre, livre complet, collection multi-tomes, fascicule pédagogique, vide
- [x] Page CreateProject avec formulaire auto-généré depuis le schéma
- [x] Slug validation `[a-z0-9_-]+`

### v0.8 — Bibliothèque _shared
- [x] Routes `/api/shared/files` (GET/PUT/POST/DELETE)
- [x] Page SharedLibrary (édition .sty/.bib/.md/.tex/.cls/.cfg/.toml/.yaml)

### v0.9 — Lot 1 frictions (2026-05-25)
- [x] F1 édition pendant correction sans redémarrer, F2 suggestions multi-providers groupées, F3 logs de compilation streamés (WebSocket)
- [x] Compilation d'un chapitre seul
- [x] v0.9.1 : F4, F6, I1 (snapshot Git 1 clic)

### v0.10 → v0.14 — Programme « cap qualité » (2026-06-08 → 06-10)
- [x] v0.10 Correction riche 1 : modes orthographe / style / reformulation, config LLM, passes successives, revue par paragraphe (C1–C4)
- [x] v0.11 Analyses globales : audit TeXtidote (C8), références & TODO (C7), terminologie (C5)
- [x] v0.12 Lot « faciliter la correction » + streaming LLM (M7)
- [x] v0.13 Livre & apparence : compilation multi-cibles standard/liseuse (L1), page Apparence (L2), page Specs (L3), template « Livre standard » (L4)
- [x] v0.14 Dashboard projet (spec 28), répétitions & lisibilité (C6)
- [x] Polish UI U1–U4 (design system, mode sombre, micro-interactions) — livré le 2026-10-22 (v0.16)

### v1.0 — Stabilisation et publication (2026-10-22)
- [x] App de bureau Tauri 2 (I7) : sidecar PyInstaller, GUI servie par `bookai serve`, bundles AppImage/deb/rpm
- [x] latex-correct 1.0.0 : API publique figée et documentée (`docs/api.md`), bookai sur l'API publique seule
- [x] Guide utilisateur `docs/guide_utilisateur.md`, README d'installation
- [x] Paquets Python (wheel avec GUI embarquée), miroirs GitHub, release GitHub v1.0.0 avec les bundles
- [x] Synchronisation multi-machines (page Socle) : mettre à jour les projets, tirer tous les dépôts, récupérer les livres de l'hébergeur

### v0.16 — Éditeur LaTeX, orthographe, aperçus, polish UI, recherche (2026-10-20 → 10-22)
- [x] Éditeur LaTeX intégré CodeMirror 6 + palette des commandes du style (I8), page `/projects/:slug/edit`
- [x] Orthographe en ligne du texte hors LaTeX : Hunspell (rapide, défaut) ou LanguageTool par blocs (I8b), allowlist en un clic
- [x] Extraits maths / TikZ / circuitikz / pgfplots : palette, menu Insérer, autocomplétion (I8c) ; fix circuitikz + babel-french dans le style partagé
- [x] Polish UI U1–U4 : design system, mode sombre, fil d'Ariane + sections du projet, filtres du dashboard, vue correction enrichie (diff, contexte, stats), confirmations modales, aide `?`
- [x] Recherche plein texte dans les fichiers d'un projet (I4), lien vers l'éditeur à la ligne
- [x] Aperçus sous le curseur : formule KaTeX en direct, figure TikZ/circuit compilée avec le préambule du livre (I8d)
- [x] Styles `_shared` symlinkés protégés (409) ; corps des `\newcommand` exposé par l'API

### v0.15 — Git, Socle, Bibliothèque (2026-10-01 → 10-20)
Lot né de l'usage réel, hors programme initial.
- [x] Export EPUB 3 (tex4ebook + post-correction + EPUBCheck), CLI `bookai export epub`
- [x] Projets imbriqués (slug `a~b`), deux formats de `book.toml`, scanner profondeur 4 (Pedagogie)
- [x] Projets « recueil de documents » multi-versions (étudiant / enseignant), `[tasks]`, `[latex] texinputs`
- [x] Vue Git par projet (diff, commit sélectif, historique, pull ff / push, création du dépôt distant gh/glab) — couvre I2
- [x] Réglages Git globaux (`~/.config/bookai/settings.toml`) et par projet (`[git]` du book.toml)
- [x] Nouveau livre = dépôt prêt à pousser (init + premier commit + distant)
- [x] Socle : dépôt Git de la racine `~/Mes_Livres` (_shared, _ressources, projets.tsv) + inventaire
- [x] Bibliothèque : couvertures, types, collections (tomes côte à côte, vue matrice), lecteur PDF/EPUB, notes de lecture multi-fichiers (éditeur Markdown), export vers l'app Livres (iPad)
- [x] Fiabilité compilation : verrou par projet (409), sortie latexmk conservée dans `build/`, délai GUI 1 h
- [x] Sécurité : `resolve_project_dir` centralisé (20 routes)
- [x] Lanceurs shell agnostiques au répertoire du repo (migration Mac → Fedora)

### Import EPUB et traduction (branche `epub-import-traduction`, 2026-11-28)
- [x] Import EPUB → projet LaTeX (CLI, API, GUI), compilé avec LuaLaTeX ; essai *Car Hacker's Handbook*
- [x] Traduction : unités protégées, glossaire, style, estimation, lots repris, repli, revue, copie traduite
- [ ] Suite : voir `docs/plan_import_epub_traduction.md` § « État »

---

## 🟥 Frictions remontées en usage réel (priorité décroissante)

| ID | Friction | Impact | Effort |
|----|----------|--------|--------|
| F1 | ~~**Édition source pendant correction redémarre la session**~~ | ✅ Fixé `bookai v0.9.0` | — |
| F2 | ~~**2 providers en cascade = suggestions dupliquées**~~ | ✅ Fixé `bookai v0.9.0` | — |
| F3 | ~~**Compilation : pas de log streaming**~~ | ✅ Fixé `bookai v0.9.0` (WebSocket) | — |
| F4 | ~~**Faux positifs picky LT** (`a` au milieu de mots)~~ | ✅ Fixé `latex-correct v0.4.3` | — |
| F5 | **Pas de terminal embarqué** dans la GUI | Faible | gros (~3h) ou laisser tomber |
| F8 | **Compilations concurrentes** dans un même dossier → échecs fantômes (`.bcf-SAVE-ERROR`) | Gros | ✅ Fixé `v0.15.0` (verrou par projet) |
| F6 | ~~**Modale révision : pas de Cmd+Enter pour valider**~~ | ✅ Fixé `bookai v0.9.1` | — |
| F7 | ~~**Bug `pylatexenc` strict** sur `lstlisting`+`$`~~ | ✅ Fixé en `latex-correct v0.4.2` | — |

---

## 🟦 Idées nouvelles à considérer

| ID | Idée | Valeur | Effort |
|----|------|--------|--------|
| I1 | **Snapshot Git en 1 clic** sur ProjectDetail (`git add -A && git commit -m "wip <date>"`) | Forte | small ~30min |
| I2 | ~~**Vue diff Git**~~ | ✅ Couvert par la vue Git `v0.15.0` | — |
| I3 | **Stats session** (acceptées/rejetées par chapitre/projet, historique 30 jours) | Moyenne | medium ~2h |
| I4 | ~~**Recherche full-text** dans les `.tex` d'un projet~~ ✅ 2026-10-22 (v0.16) | Forte | medium ~2h |
| I5 | **Mode multi-fenêtres** (2 projets côte à côte) | Faible | gros (les onglets browser font le job) |
| I6 | **Live preview LaTeX** (recompile chapitre courant en arrière-plan) | Forte | très gros ~5h+ |
| I7 | **Empaqueter en app desktop via Tauri** (wrappe React + backend embedded) | Moyenne | ✅ 2026-10-22 : `desktop/`, sidecar PyInstaller, bundles AppImage/deb/rpm (`scripts/build-desktop.sh`) |
| I8 | ~~**Éditeur LaTeX intégré** + palette des commandes du style~~ | ✅ Livré (non publié, 2026-10-20) : CodeMirror 6, autocomplétion sur `\`, palette par fichier/section, page `/edit` | — |
| I9 | **Export HTML** (reste de E1) | Faible | medium |

---

## 🟩 Lot 2 (v0.9.1) — quick wins ✅ livré

- [x] **F4** — filtre faux positifs picky LT (lettre isolée mid-mot) *(latex-correct)*
- [x] **F6** — Cmd+Enter valide la modale de révision
- [x] **I1** — snapshot Git en 1 clic sur ProjectDetail

---

## 🎯 Programme « cap qualité » pré-v1.0

Décision 2026-06-08 (retour usage réel) : avant la v1.0, deux objectifs
majeurs — **(A) rendre la correction vraiment riche** (aujourd'hui la GUI ne
montre que l'orthographe/grammaire LanguageTool, alors que le moteur sait déjà
faire du style LLM), et **(B) sortir l'UI du minimalisme** (design system,
vue correction enrichie, dashboard, micro-interactions).

Priorité retenue : **correction d'abord**, polish UI tissé au fil des features.

### v0.10 — Correction riche, partie 1 : modes & lot ✅ livré

| # | Feature | Repo | Effort | Statut |
|---|---------|------|--------|--------|
| C1 | **Sélecteur de mode** (orthographe / style léger) dans la GUI — câble le `mode` du moteur jusqu'au WebSocket | bookai | ~1h30 | ✅ |
| C2 | **Mode reformulation au niveau session** : `CorrectionMode.REFORMULATION` + prompt dédié + exposé GUI | latex-correct + bookai | ~2h30 | ✅ |
| C3 | **Config LLM dans la GUI** : choix modèle Ollama, base_url, indicateur provider vivant/mort | latex-correct + bookai | ~1h30 | ✅ |
| C4a | **Passes successives multi-mode** : enchaîner orthographe→style→reformulation (séquenceur client, chaque passe relit le fichier corrigé) | bookai | ~1h30 | ✅ |
| C4b | **Revue groupée par paragraphe + accept/reject en masse** : regrouper toutes les suggestions d'un paragraphe, accepter/rejeter en bloc | bookai | ~2h | ✅ |

### v0.11 — Correction riche, partie 2 : analyses globales ✅ livré

| # | Feature | Repo | Effort | Statut |
|---|---------|------|--------|--------|
| C5 | **Cohérence terminologique** : termes orthographiés différemment, casse, glossaire, acronymes non définis (analyse livre entier) | latex-correct + bookai | ~3h | ✅ |
| C6 | **Répétitions & lisibilité** : mots surutilisés, phrases longues, répétitions rapprochées, score de lisibilité par chapitre | latex-correct + bookai | ~3h | ✅ v0.14 |
| C7 | `analyze references` (refs/labels cassés) + `todos list` (`% TODO`/`% FIXME`) | bookai | ~1h30 | ✅ |
| C8 | **Audit TeXtidote document-level** : page `/audit`, structure/style/grammaire sur le `.tex` entier (vrai usage de TeXtidote, ≠ provider par paragraphe) | latex-correct + bookai | ~2h | ✅ |

### Polish UI — ✅ livré le 2026-10-22 (v0.16)

| # | Feature | Statut |
|---|---------|--------|
| U1 | **Design system** : tokens `@theme`, mode sombre (système / clair / sombre, bouton dans l'en-tête), composants `src/components/ui` (Button, Badge, Card, Modal, ConfirmDialog, Spinner, Skeleton, EmptyState, PageHeader, Kbd) | ✅ |
| U2 | **Vue correction enrichie** : diff mot à mot avant/après, contexte étendu, mini-stats de session, raccourcis `e`, ←/→ | ✅ |
| U3 | **Dashboard & navigation** : recherche `/`, filtres type et Git, tri ; fil d'Ariane + barre des sections du projet sous l'en-tête (choisie à la place d'une sidebar : les vues correction/éditeur ont besoin de toute la largeur) | ✅ |
| U4 | **Micro-interactions** : toasts animés, squelettes et spinners, confirmations modales (plus de `window.confirm`), anneau de focus clavier, `aria-label` sur les boutons-icônes, aide des raccourcis `?` | ✅ |

Mode sombre : obtenu en redéfinissant les variables de couleur Tailwind sous
`[data-theme=dark]` (échelle slate inversée, teintes d'accent sombres), ce qui
couvre les 9 000 lignes d'interface sans `dark:` par élément. Les nouveaux
composants peuvent utiliser `dark:` si besoin.

### Exports & agents (prévu v0.13 ; v0.13 a livré « Livre & apparence »)

| # | Feature | Effort | Statut |
|---|---------|--------|--------|
| E1 | `export pdf/html/epub` (pipeline multi-format) | ~2h | PDF ✅, **EPUB ✅ v0.15**, html à faire (I9) |
| E2 | `agent claude/codex` (wrapper terminal contextualisé) | ~1h | à faire |

### v1.0 — Stabilisation ✅ livré le 2026-10-22

- API publique latex-correct figée + documentée (`latex-correct` 1.0.0, `docs/api.md`, test de surface), bookai sur l'API publique seule.
- Doc utilisateur `docs/guide_utilisateur.md`.
- Paquets Python (wheel avec GUI embarquée) ; dépôts miroirs GitHub `clacharm/latex-correct`, `clacharm/bookai` ; release GitHub avec AppImage/deb/rpm. ~~Publication PyPI~~ abandonnée (décision 2026-10-22 : outil personnel, les dépôts Git et les releases GitHub suffisent).
- Bonus : synchronisation multi-machines dans la page Socle (mettre à jour les projets, tirer tous les dépôts, récupérer les livres poussés depuis une autre machine).

---

## ❌ Retirées de la roadmap

- ~~**TUI Textual**~~ — Décision utilisateur : la GUI web (clavier + sidebar + responsive) couvre déjà l'ergonomie souhaitée. Pas de duplication d'effort. Si besoin d'app desktop plus tard, on passera par **Tauri** (wrappe le frontend React + backend FastAPI embedded).

---

## 📋 Ordre d'attaque proposé

Lots 1, 2, cap qualité, polish UI, v0.15 et v0.16 : ✅ livrés (voir « Versions livrées »).

**Reste à décider (point du 2026-10-20)** :
1. ~~Éditeur LaTeX intégré + palette (I8)~~ ✅ fait le jour même.
2. ~~Polish UI (U1→U4)~~ ✅ fait le 2026-10-22.
3. ~~Recherche plein texte dans les `.tex` (I4)~~ ✅ fait le 2026-10-22.
4. ~~Orthographe en ligne dans l'éditeur (I8b)~~ ✅ fait le 2026-10-20.
5. ~~TikZ / circuitikz / maths / pgfplots : extraits dans la palette, menu Insérer, autocomplétion (I8c)~~ ✅ fait le 2026-10-20.
6. ~~Aperçus : figure TikZ/circuit compilée sous le curseur (préambule du livre), formule KaTeX en direct (I8d)~~ ✅ fait le 2026-10-22.
7. **Tauri** (I7) : ✅ fait (2026-10-22) — coquille Tauri 2 + sidecar PyInstaller + GUI servie par le backend ; `scripts/build-desktop.sh` produit AppImage, deb et rpm, fenêtre testée (démarrage du backend, GUI, arrêt propre, y compris si l'app est tuée). Alternative légère : `scripts/build-gui.sh` puis `bookai serve --open` et « installer comme application » dans le navigateur. Reste pour la v1.0 : publier les bundles en release GitHub.
8. Suites possibles : aperçu PDF synchronisé (I6), palette dans les notes Markdown, snippets personnels.

~~Puis **v1.0 — Stabilisation & publication** : API latex-correct figée, doc utilisateur, tags Git systématiques.~~ ✅ v1.0.0 livrée le 2026-10-22 (PyPI abandonné).

---

## 🔗 Inter-dépendances avec latex-correct

- bookai v0.8 dépend de `latex-correct >= 0.4.2` (fix `tolerant_parsing`)
- F1 (édition sans redémarrer) nécessitera un refactor latex-correct pour exposer un `Project.reload_source()` ou équivalent
- Le mode batch des décisions (v0.5.4 bookai) repose sur la rétro-compat des messages WS legacy

---

## Décisions structurantes archivées

| Sujet | Question | Statut |
|-------|----------|--------|
| dépôt public ? | Quand passer en public sur la forge ? | miroirs GitHub `clacharm/bookai` et `clacharm/latex-correct` créés en v1.0 (visibilité au choix de l'auteur) ; la forge Lyon 1 reste l'origine |
| Distribution PyPI ? | PyPI public ou registre interne ? | **non** (décision 2026-10-22) : dépôts Git + releases GitHub (wheel, AppImage/deb/rpm) |
| Licence | MIT confirmée ? | MIT jusqu'à la 1.8.1, AGPL v3 ou ultérieure ensuite |
| Support Windows | Activer ? | non, macOS+Linux uniquement |
| TUI Textual | Implémenter ? | **non** (décision 2026-05-25) |
| Desktop app | Tauri / Electron / autre ? | Tauri 2 (v0.16 → v1.0), bundles Linux |

---

## Notes de session

### 2026-05-22 → 2026-05-25 (sessions intensives)
- Bootstrap COR_LIVRE → repos `latex-correct` et `bookai`
- Migration 17 projets `LIVRE_IA/*` → `~/Mes_Livres/`
- CLI complète (5 commandes v0.1)
- GUI complète (v0.4 → v0.8)
- 3 grosses features livrées : Docs, Templates, Bibliothèque _shared
- Fix critique pylatexenc tolerant_parsing (latex-correct v0.4.2)

### 2026-06-08 → 2026-06-10 (programme « cap qualité »)
- v0.10 → v0.14 en trois jours : correction riche (modes, LLM, passes, revue par paragraphe), analyses globales, audit TeXtidote, compilation multi-cibles, Apparence, Specs, dashboard projet
- Polish UI repoussé

### 2026-10-01 → 2026-10-03 (retour d'usage : cours et EPUB)
- Export EPUB 3 validé EPUBCheck sur deux livres complets
- Projets imbriqués et recueils de documents pour les supports de cours (`Pedagogie/`)
- Vue Git par projet + Réglages Git

### 2026-10-19 → 2026-10-20 (migration Mac → Fedora, Bibliothèque)
- Socle Git de `~/Mes_Livres`, nouveau livre = dépôt prêt à pousser
- Bibliothèque complète : lecteur, notes, export Livres, collections, matrice
- Diagnostic des échecs LaTeX intermittents (capteur_iot) → compilations concurrentes → verrou par projet
- Bouton Git rouge si local ≠ distant ; lanceurs agnostiques au répertoire
- **Release 0.15.0** + remise à jour de cette roadmap
- I8 : éditeur LaTeX CodeMirror 6 + palette des commandes du style (`bookai.latex_commands`)
- I8b : orthographe en ligne dans l'éditeur (LanguageTool via latex-correct, `bookai.spellcheck`) ; Hunspell en moteur rapide par défaut
- I8c : extraits maths / TikZ / circuitikz / pgfplots (palette, menu Insérer, autocomplétion)
- Décision : TikZ / circuitikz (palette + aperçu compilé) juste après ; maths (palette + aperçu KaTeX) ensuite
