# Choix techniques — Plateforme d’écriture de livres avec IA

> **⚠ Document historique de réflexion — figé le 2026-05-22**
>
> Ce document trace le raisonnement option-par-option qui a conduit aux décisions techniques. Il est conservé pour l'onboarding et la traçabilité des arbitrages, mais **n'est plus la source de vérité opérationnelle**.
>
> Pour la **stack figée et opérationnelle**, voir :
>
> - [`spec_technique_latex_correct.md`](./spec_technique_latex_correct.md) — spec technique du correcteur LaTeX
> - [`spec_technique_bookai.md`](./spec_technique_bookai.md) — spec technique de la plateforme bookai
>
> **Révisions notables par rapport au document ci-dessous** :
>
> 1. **Correcteur macOS** : abandon du helper Swift au profit de `pyobjc` (binding direct à `NSSpellChecker` depuis Python). Une stack en moins à maintenir. Concerne §14, §22 choix 9, §28 décision 9, §32.
> 2. **Parsing LaTeX** : abandon de l'hésitation "parseur prudent maison vs pylatexenc". `pylatexenc` est obligatoire et exclusif. Aucun parseur regex maison pour les commandes/environnements/maths. Concerne §13.
> 3. **Architecture V0** : `latex-correct` est extrait de `bookai` et devient un paquet PyPI autonome dans un dépôt séparé. `bookai` en dépend. La structure `src/bookai/latex/` et `src/bookai/correction/` du §18 ne s'applique plus — ces modules sont dans le repo `latex-correct`. Concerne §18, §19, §20, §21.
> 4. **Mode reformulation** : commande dédiée non-batch (`latex-correct reformulate ... --paragraph N`), jamais accessible via `fix --mode reformulation`. Garde-fous quantifiés (Levenshtein, ratio longueur).
> 5. **Scope v0.1 bookai** : strictement 5 commandes (`init`, `status`, `compile`, `correct`, `open pdf`). Toutes les autres commandes du §27 et §22 choix 1-10 sont reportées à v0.2+.

## 1. Objet du document

Ce document propose les choix technologiques possibles pour développer la plateforme `bookai`, c’est-à-dire un environnement local d’aide à l’écriture, correction, compilation et gestion de livres techniques ou pédagogiques.

Le document ne fige pas encore l’architecture définitive. Il sert à trancher progressivement entre plusieurs options :

- Python ou Rust ;
- application terminal, web locale ou application native ;
- Django, FastAPI, Flask ou pas de serveur web ;
- React ou interface plus simple ;
- stockage fichiers uniquement ou base de données ;
- intégration Git ;
- intégration LaTeX ;
- intégration LLM local et services distants.

---

## 2. Rappel du besoin

L’application doit permettre de gérer un projet de livre sous forme de répertoire structuré.

Elle doit fournir :

- gestion de projet livre ou collection multi-tomes ;
- gestion des sources LaTeX et Markdown ;
- compilation LaTeX ;
- visualisation PDF ;
- correction orthographique et grammaticale ;
- correction LaTeX sécurisée ;
- intégration LanguageTool, TeXtidote, correcteur macOS, LLM local ;
- intégration Git ;
- gestion de prompts IA ;
- mémoire éditoriale du projet ;
- lancement de shell contextualisé ;
- lancement de Codex CLI, Claude Code ou outils équivalents ;
- interface de visualisation et de validation des diffs.

Le besoin principal est un outil local, robuste, non intrusif, qui ne transforme pas le livre dans un format propriétaire.

---

## 3. Contraintes fortes

### 3.1 Contraintes fonctionnelles

- Le livre doit rester éditable sans `bookai`.
- Les sources restent en LaTeX, Markdown, YAML/TOML, BibTeX, images, PDF.
- Git reste la base de sécurité.
- Toute correction automatique doit produire un diff.
- Les corrections LaTeX doivent préserver commandes, maths, labels, références et citations.
- L’application doit pouvoir fonctionner sans cloud.
- L’utilisation d’IA distante doit être optionnelle.

### 3.2 Contraintes techniques

- Compatible macOS et Linux/Fedora.
- Première version utilisable rapidement.
- Possibilité d’intégrer des outils CLI existants.
- Possibilité de lancer des processus externes : `latexmk`, `git`, `textidote`, `ollama`, etc.
- Possibilité de manipuler beaucoup de petits fichiers.
- Possibilité de traiter des projets lourds, par exemple 700 pages réparties en plusieurs tomes.

### 3.3 Contraintes de maintenance

- Éviter une architecture trop lourde dès le départ.
- Éviter de développer une application native complète trop tôt.
- Garder une séparation nette entre le moteur métier et l’interface.
- Permettre une évolution progressive : CLI → TUI → web locale ou app desktop.

---

## 4. Décision structurante : moteur métier séparé de l’interface

Quelle que soit l’interface choisie, le cœur de l’application doit être indépendant.

Architecture recommandée :

```text
bookai-core/
  moteur métier
  parsing projet
  parsing LaTeX
  correcteurs
  Git
  compilation
  prompts
  LLM

interfaces/
  CLI
  TUI
  web locale
  desktop éventuel
```

Le cœur doit pouvoir être appelé :

- depuis une commande terminal ;
- depuis une TUI ;
- depuis une API locale ;
- depuis une application desktop.

C’est le choix le plus important du projet.

---

## 5. Langage principal : Python ou Rust ?

## Option A — Python comme langage principal

### Avantages

Python est très adapté pour :

- manipuler des fichiers ;
- lancer des commandes système ;
- écrire des CLI ;
- intégrer des outils existants ;
- utiliser LanguageTool ;
- appeler Ollama ou des APIs locales ;
- parser du texte ;
- générer des rapports ;
- faire rapidement un prototype robuste.

C’est aussi le langage le plus naturel pour :

- `Typer` ou `Click` pour la CLI ;
- `Rich` pour l’affichage terminal ;
- `Textual` pour une TUI ;
- `FastAPI` ou `Django` si une interface web locale est ajoutée ;
- intégration avec des scripts de correction et d’analyse.

### Inconvénients

- Moins performant que Rust pour du parsing massif.
- Distribution desktop parfois moins propre.
- Gestion des dépendances à stabiliser.
- Packaging multiplateforme plus délicat.

### Verdict

Python est le meilleur choix pour la V0 et la V1 fonctionnelle.

Il permet de construire rapidement l’outil réellement utile : parsing, correction, Git, compilation, prompts, LLM.

---

## Option B — Rust comme langage principal

### Avantages

Rust est excellent pour :

- créer un binaire robuste ;
- parser rapidement de gros fichiers ;
- faire une application desktop avec Tauri ;
- garantir une meilleure sûreté mémoire ;
- distribuer un outil autonome ;
- construire une architecture long terme solide.

Rust est aussi cohérent avec une application système locale, proche du fichier, du terminal, du Git et des processus externes.

### Inconvénients

- Développement plus long.
- Intégration des bibliothèques de correction linguistique plus limitée.
- Moins pratique pour prototyper des pipelines IA.
- Moins naturel pour appeler certains outils Python existants.
- Courbe de développement plus élevée.

### Verdict

Rust est intéressant pour une V2 ou pour certains modules critiques :

- parser LaTeX plus robuste ;
- moteur de diff performant ;
- binaire desktop Tauri ;
- watchers de fichiers ;
- intégration système.

Mais Rust ne doit probablement pas être le langage principal de la première version.

---

## Recommandation langage

Choix recommandé :

```text
V0 / V1 : Python
V2 éventuelle : Rust pour certains composants ou pour l’enveloppe desktop Tauri
```

Architecture cible :

```text
Python core d’abord
Rust/Tauri plus tard si besoin d’une app desktop propre
```

---

## 6. Type d’interface : CLI, TUI, web locale ou app native ?

## Option A — CLI pure

### Description

Une commande `bookai` utilisable dans le terminal.

Exemples :

```bash
bookai init
bookai status
bookai compile tome-1
bookai correct tome-1
bookai git diff
bookai shell tome-1
```

### Avantages

- Rapide à développer.
- Robuste.
- Très adaptée aux usages développeur/auteur technique.
- Facile à intégrer avec Git, LaTeX, Claude Code, Codex CLI.
- Facile à tester.
- Fonctionne sur Mac et Linux.
- Pas besoin de serveur.

### Inconvénients

- Moins confortable pour relire des diffs complexes.
- Moins adaptée à la visualisation PDF/Markdown.
- Moins accessible à un utilisateur non technique.

### Verdict

Indispensable. C’est la première interface à développer.

---

## Option B — TUI terminal

### Description

Interface terminal enrichie, avec panneaux, menus, navigation et validation de diffs.

Technologie recommandée : `Textual` en Python.

Exemple d’écran :

```text
┌ Projet ─────────────┐ ┌ Fichier ─────────────────────┐
│ Tome 1              │ │ chapitre-03.tex              │
│ Tome 2              │ │                              │
│ Rapports            │ │ Avant / Après                │
│ Git                 │ │                              │
└─────────────────────┘ └──────────────────────────────┘
```

### Avantages

- Très bon compromis entre CLI et application graphique.
- Développement rapide en Python.
- Utilisable en local ou SSH.
- Parfait pour valider des corrections.
- Ne nécessite pas React ni serveur web.

### Inconvénients

- Moins naturel pour prévisualiser PDF ou HTML.
- Moins “grand public”.
- Moins confortable qu’une vraie interface graphique pour de longs documents.

### Verdict

Très bon choix pour la V1 après la CLI.

---

## Option C — Interface web locale

### Description

Lancer un serveur local :

```bash
bookai serve
```

Puis ouvrir :

```text
http://localhost:8000
```

L’interface permettrait :

- naviguer dans le projet ;
- afficher Markdown ;
- afficher PDF ;
- voir les diffs ;
- lancer compilation ;
- lancer correction ;
- gérer prompts et mémoire.

### Avantages

- Interface riche.
- Plus confortable pour navigation et visualisation.
- Très bonne séparation backend/frontend.
- Compatible avec React.
- Peut devenir une application collaborative plus tard.

### Inconvénients

- Plus lourd.
- Nécessite serveur local.
- Plus de surface de bugs.
- Gestion sécurité locale à penser.
- Peut devenir disproportionné pour une V0.

### Verdict

Très intéressant, mais pas en première étape.

À envisager après stabilisation du cœur et de la CLI.

---

## Option D — Application desktop native

### Description

Application installable sur Mac/Linux/Windows.

Options :

- Tauri + React/Svelte/Vue ;
- Electron + React ;
- PySide/PyQt ;
- native Swift macOS uniquement.

### Avantages

- Meilleure expérience utilisateur.
- Intégration OS.
- Gestion fichiers/PDF plus naturelle.
- Peut encapsuler serveur local ou moteur interne.

### Inconvénients

- Beaucoup plus lourd.
- Packaging à maintenir.
- Risque de passer trop tôt dans l’UI au lieu de solidifier le moteur.
- Multiplateforme plus complexe.

### Verdict

Pas pour la V0.

Cible possible : Tauri + frontend web + moteur Python appelé localement ou réécrit partiellement en Rust.

---

## Recommandation UI

Ordre recommandé :

```text
1. CLI Python
2. TUI Textual
3. Web locale si besoin
4. Desktop Tauri si le produit devient mature
```

Ne pas commencer par React ou une app native.

---

## 7. Backend web : Django, DRF, FastAPI, Flask ou rien ?

## Option A — Pas de backend web au départ

### Description

L’application est une CLI/TUI qui appelle directement le cœur métier.

### Avantages

- Simple.
- Robuste.
- Pas de serveur à gérer.
- Pas d’API à stabiliser trop tôt.
- Développement rapide.

### Inconvénients

- Pas d’interface web immédiate.
- Moins simple d’intégrer React.

### Verdict

Meilleur choix pour la V0.

---

## Option B — FastAPI

### Description

Serveur local léger exposant une API HTTP.

Exemples :

```text
GET /project/status
POST /compile/tome-1
POST /correct/tome-1
GET /git/diff
```

### Avantages

- Moderne.
- Léger.
- Très adapté à une API locale.
- Typage Python agréable.
- Documentation automatique.
- Moins lourd que Django.
- Très bon avec React.

### Inconvénients

- Moins de batteries incluses que Django.
- Pour une app locale fichier, il faut développer davantage de structure.
- Pas utile si on reste CLI/TUI.

### Verdict

Très bon choix si on développe une interface web locale.

Plus adapté que Django pour une application locale pilotant des fichiers et processus.

---

## Option C — Django pur

### Description

Application web locale ou serveur complet en Django, avec templates Django.

### Avantages

- Framework complet.
- Admin intégré.
- Forms, auth, ORM, templates.
- Bon pour applications web structurées.
- Tu le connais déjà bien.

### Inconvénients

- Trop lourd pour une application locale centrée fichiers.
- ORM peu utile si les données restent dans des fichiers.
- Auth peu utile en local mono-utilisateur.
- Risque de transformer un outil fichier en application web trop lourde.

### Verdict

Pas recommandé pour la première version.

Django devient intéressant seulement si `bookai` devient une plateforme web multi-utilisateur ou collaborative.

---

## Option D — Django + DRF + React

### Description

Architecture web moderne : backend Django/DRF, frontend React.

### Avantages

- Très structuré.
- Scalable.
- Adapté à une plateforme collaborative.
- Tu maîtrises déjà ce type de stack via tes projets Django/DRF.

### Inconvénients

- Surdimensionné pour une application locale.
- Beaucoup de code pour peu de valeur au départ.
- Nécessite gestion API, frontend, build, auth éventuelle.
- Ralentit la V0.

### Verdict

Non recommandé pour la V0/V1.

À garder comme option future si l’outil devient une plateforme web collaborative de rédaction.

---

## Option E — Flask

### Description

Petit serveur local Flask.

### Avantages

- Simple.
- Léger.
- Facile à prototyper.
- Tu connais Flask.

### Inconvénients

- Moins structurant que FastAPI.
- Typage et documentation API moins naturels.
- Moins intéressant pour une API locale moderne.

### Verdict

Possible, mais FastAPI est plus adapté si on part sur une API.

---

## Recommandation backend

```text
V0 : pas de serveur
V1 : CLI + TUI
V2 : FastAPI local si besoin d’une interface web
V3 : Django/DRF uniquement si collaboration multi-utilisateur
```

---

## 8. Frontend : React ou autre ?

## Option A — Pas de frontend web au départ

### Avantages

- Moins de complexité.
- Concentration sur le moteur.
- Meilleure vitesse de développement.

### Verdict

Recommandé au départ.

---

## Option B — React

### Avantages

- Excellent pour interface riche.
- Très bon pour diff, panneaux, visualisation de projet.
- Large écosystème.
- Compatible Tauri.
- Compatible FastAPI ou DRF.

### Inconvénients

- Build frontend à maintenir.
- Ajoute une stack JS.
- Pas nécessaire pour la V0.

### Verdict

Très bon choix si interface web ou desktop Tauri.

Mais à reporter.

---

## Option C — Svelte

### Avantages

- Plus léger que React.
- Très agréable pour applications desktop/web locales.
- Compatible Tauri.
- Moins de boilerplate.

### Inconvénients

- Écosystème plus petit.
- Tu connais moins probablement que React.
- Moins standard dans tes projets actuels.

### Verdict

Très intéressant techniquement, mais React est plus cohérent avec tes autres projets.

---

## Option D — HTMX + templates

### Avantages

- Simple.
- Peu de JavaScript.
- Très efficace avec Django ou FastAPI/Jinja.
- Suffisant pour beaucoup d’interactions.

### Inconvénients

- Moins adapté à un diff riche ou une interface très dynamique.
- Moins adapté à une app desktop moderne.

### Verdict

Option intéressante pour une web UI locale simple, mais moins ambitieuse que React.

---

## Recommandation frontend

```text
V0/V1 : aucun frontend web
V2 web locale : React ou HTMX selon ambition
V3 desktop : Tauri + React
```

Choix préféré à long terme : React, car cohérent avec DRF/FastAPI/Tauri et tes autres réflexions.

---

## 9. Application native : Tauri, Electron, PySide ou Swift ?

## Option A — Tauri

### Description

Application desktop avec frontend web et backend système en Rust.

### Avantages

- Léger.
- Moderne.
- Multiplateforme.
- Très bonne intégration système.
- Compatible React/Svelte/Vue.
- Peut appeler des commandes locales.
- Cohérent avec une V2/V3 mature.

### Inconvénients

- Nécessite Rust.
- Packaging à gérer.
- Communication avec moteur Python à concevoir.
- Plus lourd qu’une CLI/TUI.

### Verdict

Meilleur choix pour une future app desktop.

Mais pas maintenant.

---

## Option B — Electron

### Avantages

- Très mature.
- Écosystème énorme.
- Facile avec React.

### Inconvénients

- Lourd.
- Consomme plus de RAM.
- Moins élégant pour une app locale de travail texte.

### Verdict

Non recommandé sauf besoin spécifique.

---

## Option C — PySide/PyQt

### Avantages

- Python partout.
- Interface native correcte.
- Pas besoin de stack JS.

### Inconvénients

- Développement UI moins agréable.
- Packaging parfois pénible.
- Moins moderne visuellement.
- Moins naturel pour composants web riches.

### Verdict

Possible, mais moins intéressant que Textual d’abord puis Tauri ensuite.

---

## Option D — Swift natif macOS

### Avantages

- Très bonne intégration Mac.
- Accès natif au correcteur Apple.
- Interface propre sur macOS.

### Inconvénients

- Mac uniquement.
- Non compatible Fedora.
- Double développement si Linux nécessaire.

### Verdict

À utiliser seulement pour un petit helper macOS, pas pour toute l’application.

---

## Recommandation desktop

```text
Court terme : aucune app native
Moyen terme : TUI Textual
Long terme : Tauri + React, avec moteur Python ou modules Rust
macOS : helper Swift uniquement pour le correcteur natif
```

---

## 10. Stockage : fichiers, SQLite ou base serveur ?

## Option A — Fichiers uniquement

### Description

Tout est stocké dans l’arborescence du projet.

Formats :

- `.tex` ;
- `.md` ;
- `.toml` ;
- `.yaml` ;
- `.json` ;
- `.bib` ;
- `.html` ;
- `.pdf`.

### Avantages

- Simple.
- Transparent.
- Versionnable avec Git.
- Durable.
- Modifiable sans l’application.
- Très cohérent avec le besoin.

### Inconvénients

- Recherche avancée moins performante.
- États interactifs plus difficiles à gérer.
- Peut devenir lent si beaucoup de métadonnées.

### Verdict

Choix obligatoire pour le cœur du projet.

---

## Option B — SQLite locale en cache

### Description

Les sources restent en fichiers, mais l’application crée une base SQLite de cache.

Contenu possible :

- index des fichiers ;
- arbre LaTeX ;
- diagnostics ;
- suggestions ;
- historique des corrections ;
- embeddings locaux ;
- sessions IA.

### Avantages

- Recherche rapide.
- Indexation pratique.
- Bon pour interface TUI/web.
- Peut être supprimé et reconstruit.

### Inconvénients

- Complexité supplémentaire.
- Ne doit pas devenir la source de vérité.

### Verdict

Très bon choix comme cache, pas comme stockage principal.

---

## Option C — PostgreSQL/MariaDB

### Avantages

- Robuste pour serveur multi-utilisateur.
- Bon pour collaboration.
- Bon pour plateforme SaaS.

### Inconvénients

- Totalement surdimensionné en local.
- Déploiement lourd.
- Va contre la philosophie fichiers/Git.

### Verdict

Non recommandé pour la version locale.

À envisager uniquement si plateforme collaborative serveur.

---

## Recommandation stockage

```text
Source de vérité : fichiers + Git
Cache local : SQLite optionnel
Base serveur : non pour V0/V1
```

---

## 11. Gestion Git

Git doit être utilisé via appels CLI au départ.

### Option A — Appels à `git` en subprocess

Avantages :

- simple ;
- fiable ;
- respecte le comportement Git réel ;
- pas de dépendance complexe.

Inconvénients :

- parsing des sorties à gérer ;
- dépend de Git installé.

Verdict : recommandé.

### Option B — Bibliothèque Python GitPython

Avantages :

- API Python ;
- pratique pour certaines opérations.

Inconvénients :

- abstraction parfois gênante ;
- moins transparent que CLI.

Verdict : possible en complément, mais pas nécessaire.

### Recommandation

Commencer avec `subprocess` + commandes Git explicites.

---

## 12. Compilation LaTeX

Utiliser les outils standards.

### Recommandation

- `latexmk` comme commande principale ;
- configuration par tome ;
- logs conservés ;
- ouverture PDF avec outil système ;
- nettoyage via `latexmk -C`.

Commandes :

```bash
bookai compile tome-1
bookai compile all
bookai compile tome-1 --watch
bookai clean tome-1
```

Ne pas réimplémenter un moteur de compilation.

---

## 13. Parsing LaTeX

## Option A — Parsing prudent avec Python + règles

### Description

Développer un extracteur conservateur : paragraphes, commandes connues, environnements protégés, tokens LaTeX.

### Avantages

- Rapide à développer.
- Suffisant pour correction orthographique.
- Contrôlable.

### Inconvénients

- Pas un vrai parseur LaTeX complet.
- Peut être fragile sur macros complexes.

### Verdict

Recommandé en V0.

---

## Option B — `pylatexenc`

### Avantages

- Bibliothèque existante.
- Aide à décoder et analyser du LaTeX.
- Utile pour certaines transformations.

### Inconvénients

- Ne résout pas tout.
- Nécessite une couche métier au-dessus.

### Verdict

À utiliser si elle simplifie, mais ne pas dépendre naïvement d’elle pour tout.

---

## Option C — Parseur Rust dédié

### Avantages

- Plus robuste à terme.
- Plus performant.
- Meilleur contrôle.

### Inconvénients

- Long à développer.
- Risque de détourner le projet.

### Verdict

Possible en V2 seulement si le besoin est confirmé.

---

## 14. Correcteurs

### LanguageTool

Choix prioritaire pour orthographe/grammaire.

Modes possibles :

- serveur local ;
- `language-tool-python` ;
- appel HTTP local.

Recommandation : commencer avec `language-tool-python`, puis prévoir un serveur local pour performance.

### TeXtidote

Très utile en audit global LaTeX.

Recommandation : l’intégrer comme outil de rapport, pas forcément comme moteur principal de correction interactive.

### LTeX / LTeX+

Très intéressant, mais intégration hors VSCode plus complexe.

Recommandation : option future via LSP.

### Correcteur macOS

À intégrer via helper Swift.

Recommandation : V0.3, comme provider optionnel `macos`.

### LLM local

À intégrer via Ollama d’abord.

Recommandation : utiliser seulement sur paragraphes protégés.

---

## 15. LLM local et distant

## Local

Backend prioritaire : Ollama.

Avantages :

- simple ;
- local ;
- API HTTP ;
- modèles variés ;
- compatible Mac/Linux.

Modes :

```bash
bookai ai local models
bookai correct tome-1 --provider local-llm --model qwen2.5:7b
```

## Distant

Ne pas intégrer trop tôt.

Priorité : ouvrir un shell contextualisé pour Claude Code/Codex CLI.

Commandes :

```bash
bookai shell tome-1
bookai agent claude tome-1
bookai agent codex tome-1
```

Plus tard : API OpenAI/Anthropic optionnelle.

---

## 16. Packaging et installation

### V0 Python

Utiliser :

- `uv` pour l’environnement ;
- `pyproject.toml` ;
- entrypoint console `bookai` ;
- installation editable en dev.

Commandes :

```bash
uv sync
uv run bookai status
```

### Distribution

Options :

- paquet Python installable via `pipx` ;
- archive Git ;
- plus tard binaire via `PyInstaller` ou app Tauri.

Recommandation : `pipx` ou `uv tool install` pour l’outil CLI.

---

## 17. Tests et qualité

Stack recommandée :

- `pytest` ;
- `ruff` ;
- `mypy` ;
- `black` ou formatage Ruff ;
- fixtures LaTeX ;
- tests de non-régression sur réinjection.

Tests indispensables :

- extraction de paragraphes ;
- protection de tokens ;
- réinjection sans modification des commandes ;
- diff attendu ;
- compilation après correction ;
- comportement sur dépôt Git sale ;
- correction refusée si token supprimé.

---

## 18. Architecture recommandée V0

```text
bookai/
├── pyproject.toml
├── README.md
├── src/bookai/
│   ├── cli.py
│   ├── config.py
│   ├── project.py
│   ├── git.py
│   ├── latex/
│   │   ├── compile.py
│   │   ├── parse.py
│   │   ├── extract.py
│   │   └── protect.py
│   ├── correction/
│   │   ├── providers.py
│   │   ├── languagetool.py
│   │   ├── textidote.py
│   │   ├── macos.py
│   │   └── llm.py
│   ├── ai/
│   │   ├── ollama.py
│   │   ├── prompts.py
│   │   └── context.py
│   ├── view/
│   │   ├── markdown.py
│   │   ├── pdf.py
│   │   └── diff.py
│   └── reports/
│       └── html.py
└── tests/
```

---

## 19. Architecture recommandée V1

Ajouter :

```text
src/bookai/tui/
├── app.py
├── dashboard.py
├── correction_view.py
├── git_view.py
└── compile_view.py
```

Avec Textual.

---

## 20. Architecture possible V2 web locale

```text
bookai-server/
├── api/
│   ├── project.py
│   ├── compile.py
│   ├── correct.py
│   ├── git.py
│   └── ai.py
└── main.py

bookai-web/
├── src/
│   ├── App.tsx
│   ├── components/
│   ├── pages/
│   └── api/
└── package.json
```

Backend recommandé : FastAPI.

Frontend recommandé : React.

---

## 21. Architecture possible V3 desktop

```text
bookai-desktop/
├── src-tauri/
│   └── Rust shell + intégration système
├── frontend/
│   └── React
└── bookai-core/
    └── moteur Python appelé en subprocess ou service local
```

Deux stratégies :

### Stratégie A

Tauri lance le moteur Python en subprocess.

Avantage : réutilisation maximale.

### Stratégie B

Réécrire les parties critiques en Rust.

Avantage : packaging plus propre à long terme.

Recommandation : stratégie A d’abord.

---

## 22. Choix à trancher maintenant

### Choix 1 — Nom de l’outil

Options :

- `bookai` ;
- `latexbook-ai` ;
- `scriptorium` ;
- `manuscript-ai` ;
- `codex-book`.

Recommandation : garder `bookai` pour le nom de code.

### Choix 2 — Langage V0

Options :

- Python ;
- Rust ;
- mixte dès le départ.

Recommandation : Python.

### Choix 3 — Interface V0

Options :

- CLI ;
- TUI ;
- web locale ;
- desktop.

Recommandation : CLI.

### Choix 4 — Interface V1

Options :

- TUI Textual ;
- web FastAPI + React ;
- Django ;
- app Tauri.

Recommandation : TUI Textual.

### Choix 5 — Web backend futur

Options :

- FastAPI ;
- Django ;
- Flask ;
- DRF.

Recommandation : FastAPI pour app locale, Django/DRF seulement si collaboration serveur.

### Choix 6 — Frontend futur

Options :

- React ;
- Svelte ;
- HTMX ;
- pas de frontend.

Recommandation : React si interface web riche ou Tauri.

### Choix 7 — Stockage

Options :

- fichiers uniquement ;
- fichiers + SQLite cache ;
- base serveur.

Recommandation : fichiers + Git, SQLite cache plus tard.

### Choix 8 — Correcteur principal

Options :

- LanguageTool ;
- TeXtidote ;
- LTeX ;
- macOS ;
- LLM local.

Recommandation : LanguageTool en moteur principal, TeXtidote en audit, macOS et LLM local en fournisseurs complémentaires.

### Choix 9 — IA locale

Options :

- Ollama ;
- llama.cpp ;
- LM Studio ;
- API locale compatible OpenAI.

Recommandation : Ollama d’abord, interface générique compatible OpenAI ensuite.

### Choix 10 — Distribution

Options :

- paquet Python ;
- pipx ;
- uv tool ;
- binaire ;
- app desktop.

Recommandation : `uv` en développement, `pipx` ou `uv tool install` pour usage local.

---

## 23. Recommandation globale

La meilleure stratégie est progressive.

### Phase 1 — Moteur CLI Python

Objectif : rendre l’outil utile rapidement.

Stack :

```text
Python 3.12+
Typer
Rich
Pydantic
TOML
subprocess Git/LaTeX
LanguageTool
Ollama HTTP
```

Fonctions :

- init projet ;
- status ;
- compile ;
- correct ;
- git diff ;
- shell contextualisé.

### Phase 2 — TUI Textual

Objectif : améliorer le confort de correction et navigation.

Stack :

```text
Textual
Rich
moteur bookai-core existant
```

Fonctions :

- dashboard ;
- navigation arborescence ;
- diff interactif ;
- logs de compilation ;
- état Git.

### Phase 3 — Web locale optionnelle

Objectif : visualisation plus riche.

Stack :

```text
FastAPI
React
SQLite cache éventuel
```

Fonctions :

- preview Markdown/PDF ;
- gestion prompts ;
- rapports ;
- visualisation architecture.

### Phase 4 — Desktop Tauri

Objectif : application packagée.

Stack :

```text
Tauri
React
Rust shell
Python core ou modules Rust
```

---

## 24. Choix recommandé final

Pour ne pas partir dans une usine à gaz, le choix recommandé est :

```text
Cœur : Python
Interface initiale : CLI
Interface avancée : TUI Textual
Correction : LanguageTool + TeXtidote + macOS + LLM local
IA locale : Ollama
Compilation : latexmk
Versioning : Git CLI
Stockage : fichiers + Git
Cache futur : SQLite
Web futur : FastAPI + React
Desktop futur : Tauri + React
```

Décision claire :

```text
Ne pas commencer par Django/DRF/React.
Ne pas commencer par une app native.
Ne pas commencer par Rust complet.
Commencer par un moteur Python propre, testable et utilisable en ligne de commande.
```

---

## 25. Pourquoi ne pas commencer par Django/DRF + React ?

Django/DRF + React est une excellente architecture pour une application web collaborative, multi-utilisateur, avec comptes, droits, base de données et serveur.

Mais ici, le besoin initial est :

- local ;
- fichier ;
- Git ;
- LaTeX ;
- terminal ;
- correction ;
- compilation.

Django/DRF ajouterait trop tôt :

- une base ;
- un serveur ;
- une API ;
- une logique web ;
- un frontend ;
- potentiellement de l’authentification.

Cela ralentirait le développement du vrai cœur : extraction, correction, réinjection, compilation, Git.

Django/DRF doit rester une option future si le projet devient une plateforme collaborative d’écriture.

---

## 26. Pourquoi ne pas commencer par Rust ?

Rust serait séduisant pour la robustesse et la distribution.

Mais au début, les difficultés principales ne sont pas la performance. Ce sont :

- comprendre les cas LaTeX ;
- définir les workflows ;
- intégrer des correcteurs ;
- gérer les diffs ;
- tester la réinjection ;
- ajuster l’ergonomie.

Python permet d’itérer plus vite.

Rust pourra venir ensuite pour :

- packaging desktop ;
- parseur plus robuste ;
- watchers ;
- performances ;
- intégration système.

---

## 27. Première version minimale utile

Commande :

```bash
bookai init
bookai status
bookai compile tome-1
bookai correct sources/tome-1/chapitres/ch1.tex --interactive
bookai git diff
bookai shell tome-1
```

Cette V0 doit suffire à travailler réellement sur un livre.

Elle n’a pas besoin :

- de React ;
- de serveur ;
- de base de données ;
- d’app native ;
- de synchronisation cloud.

---

## 28. Décisions proposées

Décisions à valider :

1. Nom de code : `bookai`.
2. Langage V0 : Python.
3. CLI : Typer + Rich.
4. TUI V1 : Textual.
5. Compilation : `latexmk`.
6. Correction principale : LanguageTool.
7. Audit LaTeX : TeXtidote.
8. IA locale : Ollama.
9. Correcteur macOS : helper Swift optionnel.
10. Git : appels CLI via subprocess.
11. Source de vérité : fichiers + Git.
12. Cache futur : SQLite.
13. Web futur : FastAPI.
14. Frontend futur : React.
15. Desktop futur : Tauri.

---

## 29. Point de vigilance majeur

Le risque principal est de construire trop tôt une belle interface au lieu de construire un moteur fiable.

La valeur du projet est d’abord dans :

- l’extraction sûre du texte ;
- la protection LaTeX ;
- la correction diffée ;
- la réinjection fiable ;
- la compilation ;
- l’intégration Git.

L’interface doit venir après.

---

## 30. Conclusion

Le meilleur chemin technique est :

```text
BookAI Core en Python
→ CLI utilisable
→ correction LaTeX robuste
→ Git + compilation
→ TUI Textual
→ LLM local/macOS
→ web locale FastAPI + React si besoin
→ desktop Tauri si le produit mûrit
```

Ce choix limite les risques, accélère le développement utile, et laisse toutes les portes ouvertes pour une future application plus ambitieuse.

