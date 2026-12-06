# Spécifications fonctionnelles — Plateforme d’aide à l’écriture de livres avec IA

## 1. Vision générale

Le projet consiste à créer un outil complet d’aide à l’écriture, à la correction, à la structuration et à la publication de livres techniques, pédagogiques ou scientifiques.

L’outil doit fonctionner localement sur un poste de travail, principalement macOS et Linux/Fedora, avec une approche orientée projet.

Un livre n’est pas seulement un ensemble de fichiers LaTeX ou Markdown. C’est un projet complet contenant :

- des sources éditoriales ;
- des spécifications ;
- des prompts ;
- des règles de style ;
- une architecture de contenu ;
- des modèles communs ;
- des fichiers de compilation ;
- une mémoire de projet ;
- un historique Git ;
- des rapports de correction ;
- des exports PDF/HTML/EPUB ;
- des interactions avec des IA locales ou distantes.

L’objectif n’est pas de remplacer l’auteur, mais de fournir un environnement robuste où l’auteur peut écrire, corriger, compiler, versionner, visualiser, demander de l’aide à une IA, et conserver une cohérence éditoriale sur des documents longs ou des collections multi-tomes.

---

## 2. Objectifs principaux

L’outil doit permettre de :

1. créer et gérer un projet de livre ;
2. organiser les sources LaTeX, Markdown et annexes ;
3. décrire l’architecture du livre ou d’une collection ;
4. gérer une ligne éditoriale ;
5. stocker des prompts réutilisables ;
6. corriger les textes LaTeX sans casser la structure ;
7. brancher des correcteurs locaux ;
8. brancher des LLM locaux ou distants ;
9. utiliser les outils natifs macOS quand disponibles ;
10. compiler les documents LaTeX ;
11. visualiser les sources et les exports ;
12. utiliser Git pour les diffs, commits, branches et remotes ;
13. lancer un shell dans le bon contexte projet ;
14. lancer Claude Code, Codex CLI ou équivalents dans le bon répertoire ;
15. produire des rapports de qualité ;
16. maintenir une cohérence sur plusieurs tomes.

---

## 3. Philosophie de conception

### 3.1 Le projet est la source de vérité

Chaque livre ou collection doit être un répertoire autonome.

Le répertoire contient à la fois :

- le texte ;
- les règles ;
- les prompts ;
- les modèles ;
- les paramètres de compilation ;
- les dictionnaires ;
- les fichiers de contexte IA ;
- les rapports ;
- l’historique Git.

L’outil ne doit pas enfermer les données dans une base opaque.

Les fichiers doivent rester lisibles et modifiables avec un éditeur classique.

### 3.2 Priorité aux formats ouverts

Formats recommandés :

- LaTeX pour les livres structurés et scientifiques ;
- Markdown pour les notes, prompts, specs, brouillons ;
- YAML ou TOML pour les configurations ;
- JSON pour les états machines ;
- PDF pour les exports ;
- HTML pour les rapports ;
- Git pour l’historique.

### 3.3 L’IA est un assistant, pas un moteur automatique incontrôlé

L’outil doit toujours permettre de voir ce qui est modifié.

Aucune modification de source ne doit être appliquée sans :

- diff ;
- validation ;
- possibilité d’annulation ;
- traçabilité Git.

### 3.4 Le mode local doit être pleinement utilisable

L’outil doit pouvoir fonctionner sans envoyer les manuscrits à un service distant.

Fonctions locales :

- correction orthographique ;
- correction grammaticale ;
- correction typographique ;
- IA locale via Ollama, llama.cpp ou LM Studio ;
- correcteur macOS sur Mac ;
- compilation LaTeX ;
- Git local.

### 3.5 Le mode distant doit être optionnel

L’auteur peut choisir d’utiliser :

- Claude Code ;
- Codex CLI ;
- API OpenAI ;
- API Anthropic ;
- autre service compatible.

Mais l’outil doit pouvoir fonctionner sans dépendre de ces services.

---

## 4. Structure recommandée d’un projet

Un projet de livre ou de collection doit suivre une arborescence claire.

Exemple général :

```text
mon-projet-livre/
├── book.toml
├── README.md
├── .git/
├── .gitignore
├── .editorconfig
├── specs/
├── prompts/
├── editorial/
├── architecture/
├── sources/
├── models/
├── assets/
├── build/
├── reports/
├── scripts/
├── tools/
├── memory/
├── exports/
└── workspace/
```

---

## 5. Fichier racine `book.toml`

Le fichier `book.toml` décrit le projet.

Exemple :

```toml
[project]
name = "Transmission numérique et modulation"
type = "collection"
language = "fr"
author = "Auteur"
license = "Tous droits réservés"

[structure]
mode = "multi-volume"
volumes = ["tome-1", "tome-2", "tome-3"]

[formats]
primary = "latex"
secondary = ["markdown"]
exports = ["pdf", "html", "epub"]

[latex]
main = "sources/tome-1/main.tex"
compiler = "latexmk"
command = "latexmk -pdf -interaction=nonstopmode main.tex"

[git]
require_clean_before_ai_changes = true
require_commit_message = true
remote = "origin"
main_branch = "main"

# Configuration des LLM (usage général : résumé, cohérence, génération)
[ai.llm]
default = "local"                # "local" | "remote" | "none"
local_backend = "ollama"
local_model = "qwen2.5:7b"
remote_enabled = false

# Configuration spécifique aux correcteurs (délégué à latex-correct)
[correction]
default_providers = ["languagetool", "macos", "local-llm"]
mode = "orthographe"
interactive = true

[macos]
use_native_spellchecker = true

[viewer]
default = "pdf"
```

Note importante :

- la section `[ai.llm]` décrit le LLM utilisé pour des usages éditoriaux généraux (résumé de chapitre, vérification de cohérence, génération de questions) ;
- la section `[correction]` décrit spécifiquement les fournisseurs de correction délégués à `latex-correct` ;
- les deux sections sont distinctes pour éviter toute ambiguïté entre "LLM local pour assistance" et "LanguageTool / macOS / LLM en tant que provider de correction".

Dérivation :

`bookai sync-config` génère ou met à jour les fichiers `sources/tome-N/latex-correct.toml` à partir de la section `[correction]` du `book.toml`. La dérivation est unidirectionnelle (`book.toml` → `latex-correct.toml`).

---

## 6. Répertoire `specs/`

Ce répertoire contient les spécifications du livre ou de la collection.

Exemples :

```text
specs/
├── objectif-general.md
├── public-cible.md
├── niveau-attendu.md
├── contraintes-pedagogiques.md
├── contraintes-scientifiques.md
├── contraintes-edition.md
├── format-des-chapitres.md
├── progression.md
└── backlog.md
```

### 6.1 `objectif-general.md`

Décrit :

- le but du livre ;
- le besoin auquel il répond ;
- le type de lecteur ;
- la promesse pédagogique ;
- les limites du livre.

### 6.2 `public-cible.md`

Décrit :

- niveau scolaire ou universitaire ;
- prérequis ;
- profil des lecteurs ;
- vocabulaire autorisé ;
- profondeur mathématique attendue ;
- niveau d’autonomie.

### 6.3 `contraintes-pedagogiques.md`

Décrit :

- la progression ;
- les objectifs d’apprentissage ;
- les exemples récurrents ;
- les exercices ;
- les corrections ;
- les rappels nécessaires.

### 6.4 `contraintes-scientifiques.md`

Décrit :

- les notations ;
- les conventions ;
- les définitions ;
- les hypothèses ;
- le niveau de rigueur ;
- les sources de référence.

### 6.5 `backlog.md`

Liste les choses à faire :

```markdown
# Backlog

## À écrire
- [ ] Chapitre 3 : modulation QAM
- [ ] Annexe sur transformée de Fourier

## À corriger
- [ ] Harmoniser les notations de fréquence
- [ ] Vérifier les figures du tome 2

## À compiler
- [ ] Export PDF final tome 1
```

---

## 7. Répertoire `prompts/`

Ce répertoire contient les prompts utilisés avec les IA.

Exemple :

```text
prompts/
├── system/
├── correction/
├── reformulation/
├── structure/
├── pedagogie/
├── latex/
├── critique/
└── agents/
```

### 7.1 Prompts système

```text
prompts/system/
├── auteur-technique.md
├── assistant-latex.md
├── correcteur-francais.md
└── relecteur-pedagogique.md
```

### 7.2 Prompts de correction

```text
prompts/correction/
├── orthographe-stricte.md
├── typographie-francaise.md
├── correction-latex-protege.md
├── correction-sans-reformulation.md
└── correction-avec-diff.md
```

### 7.3 Prompts de reformulation

```text
prompts/reformulation/
├── style-clair.md
├── style-pedagogique.md
├── simplification.md
├── niveau-but.md
└── niveau-cycle-2.md
```

### 7.4 Prompts d’analyse de structure

```text
prompts/structure/
├── verifier-progression.md
├── detecter-redondances.md
├── proposer-plan.md
├── verifier-coherence-tome.md
└── verifier-coherence-collection.md
```

### 7.5 Prompts spécialisés LaTeX

```text
prompts/latex/
├── proteger-commandes.md
├── corriger-sans-casser-latex.md
├── verifier-labels.md
├── verifier-references.md
└── verifier-compilation.md
```

---

## 8. Répertoire `editorial/`

Ce répertoire définit la ligne éditoriale.

Exemple :

```text
editorial/
├── ligne-editoriale.md
├── ton.md
├── style.md
├── conventions-typographiques.md
├── vocabulaire.md
├── termes-interdits.md
├── dictionnaire-technique.md
├── notations.md
├── exemples-recurrents.md
└── regles-de-coherence.md
```

### 8.1 Ligne éditoriale

Le fichier `ligne-editoriale.md` doit décrire :

- le ton général ;
- la relation au lecteur ;
- le niveau de précision ;
- la place des exemples ;
- la place de l’intuition ;
- la place du formalisme ;
- ce que le livre ne doit pas faire.

### 8.2 Conventions typographiques

Exemples de règles :

- utiliser les guillemets français « » ;
- respecter les espaces insécables avant `:`, `;`, `?`, `!` ;
- écrire les unités avec `siunitx` ;
- utiliser une seule notation pour les vecteurs ;
- harmoniser les majuscules dans les titres.

### 8.3 Dictionnaire technique

Ce fichier liste les termes acceptés.

Exemple :

```markdown
# Dictionnaire technique

- GEII
- Nyquist
- Shannon
- modulation QAM
- modulation FSK
- transformée de Fourier
- rapport signal sur bruit
- Sallen-Key
- CoppeliaSim
- ROS2
```

---

## 9. Répertoire `architecture/`

Ce répertoire décrit la structure intellectuelle du livre.

Exemple :

```text
architecture/
├── collection.md
├── tome-1.md
├── tome-2.md
├── tome-3.md
├── progression-globale.md
├── dependances-chapitres.md
├── cartes-concepts.md
└── graphe-notions.md
```

### 9.1 Architecture d’un tome

Exemple :

```markdown
# Tome 1 — Bases de la transmission numérique

## Partie 1 — Signaux et systèmes

### Chapitre 1 — Signal, bruit et mesure
Objectif : introduire les notions de signal, bruit, fréquence, mesure.

### Chapitre 2 — Échantillonnage
Objectif : expliquer le passage du continu au discret.

## Partie 2 — Codage et modulation
...
```

### 9.2 Graphe de dépendances

L’outil doit pouvoir représenter les dépendances entre chapitres.

Exemple :

```text
Chapitre 1 → Chapitre 2 → Chapitre 4
Chapitre 3 → Chapitre 5
```

À terme, une visualisation Mermaid peut être générée :

```mermaid
graph TD
  C1[Signal et bruit] --> C2[Echantillonnage]
  C2 --> C4[Modulation numérique]
  C3[Fourier] --> C4
```

---

## 10. Répertoire `sources/`

Ce répertoire contient les textes sources.

### 10.1 Projet mono-livre

```text
sources/
├── main.tex
├── preambule.tex
├── chapitres/
├── annexes/
├── figures/
├── tableaux/
├── bibliographie/
└── index/
```

### 10.2 Collection multi-tomes

```text
sources/
├── collection.tex
├── shared/
│   ├── preambule-common.tex
│   ├── macros-common.tex
│   └── bibliographie-common.bib
├── tome-1/
│   ├── main.tex
│   ├── chapitres/
│   ├── annexes/
│   └── figures/
├── tome-2/
│   ├── main.tex
│   ├── chapitres/
│   ├── annexes/
│   └── figures/
└── tome-3/
    ├── main.tex
    ├── chapitres/
    ├── annexes/
    └── figures/
```

---

## 11. Répertoire `models/`

Ce répertoire contient les modèles communs.

Exemple :

```text
models/
├── latex/
├── markdown/
├── prompts/
├── chapitre/
├── exercice/
├── correction/
├── figure/
└── rapport/
```

### 11.1 Modèles LaTeX

```text
models/latex/
├── main-book.tex
├── preambule.tex
├── macros.tex
├── chapitre.tex
├── annexe.tex
└── exercice.tex
```

### 11.2 Modèle de chapitre

```latex
\chapter{Titre du chapitre}

\section*{Objectifs}

À la fin de ce chapitre, le lecteur doit être capable de :

\begin{itemize}
  \item ...
\end{itemize}

\section{Introduction}

\section{Notions principales}

\section{Exemples}

\section{Synthèse}

\section{Exercices}
```

---

## 12. Répertoire `assets/`

Contient les ressources non textuelles.

```text
assets/
├── images/
├── figures-source/
├── diagrams/
├── tikz/
├── photos/
├── captures/
├── data/
└── external/
```

L’outil doit pouvoir :

- lister les fichiers non utilisés ;
- détecter les figures référencées mais absentes ;
- détecter les images présentes mais jamais utilisées ;
- vérifier les chemins d’images ;
- générer un rapport d’usage des ressources.

---

## 13. Répertoire `build/`

Répertoire de compilation.

```text
build/
├── tome-1/
├── tome-2/
├── html/
├── epub/
└── logs/
```

Ce répertoire peut être ignoré par Git.

---

## 14. Répertoire `reports/`

Contient les rapports produits par l’outil.

```text
reports/
├── correction/
├── compilation/
├── coherence/
├── references/
├── git/
├── ia/
└── qualite/
```

Exemples :

```text
reports/correction/textidote-tome-1.html
reports/correction/languagetool-chapitre-3.html
reports/compilation/tome-1-2026-05-22.log
reports/coherence/redondances-tome-2.md
reports/ia/session-claude-2026-05-22.md
```

---

## 15. Répertoire `memory/`

Ce répertoire contient la mémoire de projet utilisable par les IA.

```text
memory/
├── resume-projet.md
├── decisions.md
├── conventions.md
├── personnages.md
├── notions.md
├── glossaire.md
├── questions-ouvertes.md
└── historique-editorial.md
```

### 15.1 `decisions.md`

Garde la trace des décisions éditoriales.

Exemple :

```markdown
# Décisions éditoriales

## 2026-05-22

- On utilise le terme « échantillonnage » et non « sampling ».
- Les unités sont écrites via `\SI{}{}`.
- Les exemples doivent privilégier des cas GEII.
```

### 15.2 `questions-ouvertes.md`

Liste les points à trancher :

```markdown
# Questions ouvertes

- Faut-il introduire Fourier avant l’échantillonnage ?
- Quelle notation adopter pour la fréquence normalisée ?
- Séparer modulation analogique et numérique ?
```

---

## 16. Répertoire `workspace/`

Zone de travail temporaire.

```text
workspace/
├── brouillons/
├── essais-ia/
├── extraits/
├── corrections-a-valider/
└── notes-session/
```

Ce répertoire peut contenir des fichiers non finalisés.

Il peut être ignoré partiellement par Git selon la politique du projet.

---

## 17. Gestion Git

Git est le mécanisme central de sécurité, mais `bookai` n'embarque PAS de wrapper redondant autour de `git status`, `git commit`, `git push` — l'utilisateur dispose déjà de `git` en CLI.

`bookai` n'expose que les commandes à valeur ajoutée :

```bash
bookai check-clean              # vérifie que le dépôt est propre avant action IA
bookai snapshot "<message>"     # commit auto avant session IA risquée
```

### 17.1 Sécurité avant IA

Avant toute modification par IA ou correcteur automatique :

```bash
bookai check-clean
```

Si le dépôt est sale :

```text
Le dépôt contient déjà des modifications.
Créer une branche ou faire un commit avant de lancer une correction automatique.
Option : bookai snapshot "wip avant correction"
```

Option explicite pour passer outre :

```bash
bookai correct tome-1 --allow-dirty
```

Mais ce n'est jamais le comportement par défaut.

### 17.2 Hiérarchie d'appel avec latex-correct

Quand `bookai correct` invoque `latex-correct` :

1. `bookai` vérifie `git clean` en premier (peut auto-commiter via `bookai snapshot`) ;
2. `latex-correct` refait sa propre vérification (`--require-clean-git`) — sécurité indépendante.

Les deux vérifications sont volontaires. `latex-correct` doit rester sûr s'il est utilisé en standalone, hors `bookai`.

---

## 18. Compilation LaTeX

L’outil doit fournir une interface de compilation LaTeX.

`bookai compile` est l'interface utilisateur première classe pour la compilation. `latex-correct` compile en interne (en post-correction, via `--compile-at-end`). Les deux utilisent la même commande `latexmk` définie dans la section `[latex]` du `book.toml`.

Fonctions :

- compiler un tome ;
- compiler toute la collection ;
- nettoyer les fichiers temporaires ;
- afficher les erreurs ;
- ouvrir le PDF généré ;
- surveiller les fichiers et recompiler ;
- comparer deux PDF si possible.

Commandes :

```bash
bookai compile tome-1
bookai compile all
bookai compile tome-1 --clean
bookai compile tome-1 --watch
bookai open pdf tome-1
```

Configuration :

```toml
[latex.tome-1]
main = "sources/tome-1/main.tex"
workdir = "sources/tome-1"
command = "latexmk -pdf -interaction=nonstopmode main.tex"
output = "build/tome-1/main.pdf"
```

---

## 19. Visualisation des textes

L’outil doit permettre de visualiser :

- fichiers Markdown ;
- fichiers LaTeX ;
- PDF générés ;
- rapports HTML ;
- diffs ;
- architecture du livre ;
- progression d’écriture ;
- erreurs de compilation.

### 19.1 Modes de visualisation

Trois niveaux possibles :

1. CLI simple ;
2. TUI terminal ;
3. interface graphique ou web locale.

### 19.2 Visualisation Markdown

Fonctions :

```bash
bookai view markdown specs/objectif-general.md
bookai preview markdown architecture/tome-1.md
```

### 19.3 Visualisation LaTeX

Fonctions :

```bash
bookai view latex sources/tome-1/chapitres/ch1.tex
bookai outline tome-1
```

La vue outline doit afficher :

```text
Tome 1
├── Chapitre 1 — Signal et bruit
│   ├── 1.1 Introduction
│   ├── 1.2 Grandeurs utiles
│   └── 1.3 Exercices
└── Chapitre 2 — Échantillonnage
```

### 19.4 Visualisation PDF

```bash
bookai open pdf tome-1
```

Sur macOS : ouvrir avec Preview ou Skim.

Sur Linux : ouvrir avec le lecteur PDF par défaut.

---

## 20. Correction LaTeX

`bookai correct` délègue intégralement à `latex-correct` (voir spec dédiée `spec_correcteur_latex_local.md`).

Particularités d'intégration :

- contexte d'exécution = répertoire du tome cible ;
- configuration dérivée de `book.toml` via `bookai sync-config` ;
- résultats archivés dans `reports/correction/` ;
- décisions humaines persistées dans `.latex-correct/decisions.json` (partagé entre `bookai` et `latex-correct`).

Commandes :

```bash
bookai correct tome-1                    # tout le tome
bookai correct sources/tome-1/chapitres/ch1.tex
bookai correct tome-1 --providers languagetool,macos
```

Modes batch disponibles : `orthographe`, `style-leger`. Le mode `reformulation` n'est PAS un mode batch — voir commande dédiée ci-dessous.

### 20.1 Reformulation paragraphe à paragraphe

La reformulation est une commande séparée, jamais batch :

```bash
bookai reformulate sources/tome-1/chapitres/ch1.tex --paragraph 42
```

Elle délègue à `latex-correct reformulate`. Validation humaine obligatoire pour chaque paragraphe. Enregistrement automatique dans `reports/reformulations/`.

---

## 21. LLM pour assistance éditoriale

Pour les usages de **correction de paragraphes**, voir `latex-correct` (spec dédiée). Cette section ne couvre que les usages **éditoriaux** non liés à la correction.

Usages couverts par `bookai` :

- résumé de chapitre ou de section ;
- vérification de cohérence narrative ou pédagogique ;
- détection de répétitions ou redondances ;
- génération de questions de cours ou d'exercices ;
- proposition de transitions entre sections ;
- extraction d'objectifs pédagogiques.

Backends supportés (identiques à `latex-correct`) :

- Ollama ;
- llama.cpp ;
- LM Studio ;
- serveur local compatible OpenAI.

Commandes :

```bash
bookai ai local status
bookai ai local models
bookai ai local pull qwen2.5:7b

bookai summarize tome-1 --chapter 3
bookai analyze coherence tome-1 --section 2
bookai generate questions tome-1 --chapter 3
```

Contraintes (héritées du principe général) :

- jamais de livre complet envoyé d'un coup ;
- découpage par section au maximum ;
- contexte court et explicite ;
- diff obligatoire pour toute modification de source.

---

## 23. IA distantes et agents externes

L’outil doit permettre de lancer des outils externes depuis le bon répertoire.

Exemples :

```bash
bookai shell
bookai shell tome-1
bookai agent codex tome-1
bookai agent claude tome-1
```

### 23.1 Shell contextualisé

La commande :

```bash
bookai shell tome-1
```

ouvre un shell dans :

```text
mon-projet-livre/sources/tome-1/
```

avec variables d’environnement :

```bash
BOOKAI_PROJECT_ROOT=...
BOOKAI_VOLUME=tome-1
BOOKAI_CONTEXT=...
```

### 23.2 Lancement Codex / Claude

L’outil doit pouvoir ouvrir un terminal dans le bon contexte avec un rappel des consignes.

Exemple :

```bash
bookai agent codex tome-1 --prompt prompts/agents/correction-latex.md
bookai agent claude tome-2 --context memory/resume-projet.md
```

Il ne s’agit pas forcément de piloter Claude ou Codex directement via API, mais de préparer le contexte de travail :

- bon répertoire ;
- bon fichier de prompt ;
- bon résumé projet ;
- consignes de sécurité ;
- rappel Git.

---

## 24. Gestion des prompts IA

L’outil doit permettre :

- de lister les prompts ;
- d’afficher un prompt ;
- de composer un prompt avec contexte ;
- de générer un prompt de session ;
- de sauvegarder la réponse IA ;
- de garder une trace des sessions.

Commandes :

```bash
bookai prompts list
bookai prompts show correction/orthographe-stricte
bookai prompts render correction/orthographe-stricte --file ch1.tex
bookai prompts session tome-1 --task correction
```

Un prompt rendu peut inclure :

- ligne éditoriale ;
- règles LaTeX ;
- dictionnaire technique ;
- extrait concerné ;
- objectif de la tâche ;
- contraintes de modification.

---

## 25. Mémoire de projet pour IA

L’outil doit fournir aux IA un contexte réduit et pertinent.

Commandes :

```bash
bookai memory show
bookai memory update
bookai memory summarize tome-1
bookai memory add-decision
```

La mémoire doit éviter d’envoyer tout le livre.

Elle doit contenir :

- résumé global ;
- résumé par tome ;
- conventions ;
- décisions ;
- glossaire ;
- notations ;
- questions ouvertes.

---

## 26. Analyse de cohérence

L’outil doit proposer des analyses sur le contenu.

Fonctions possibles :

```bash
bookai analyze outline tome-1
bookai analyze coherence tome-1
bookai analyze repetitions tome-1
bookai analyze terminology all
bookai analyze references tome-1
bookai analyze figures tome-1
```

### 26.1 Cohérence terminologique

Détecter :

- un terme écrit de plusieurs façons ;
- une notation variable ;
- un acronyme non défini ;
- un terme interdit ;
- une traduction incohérente.

Exemple :

```text
QAM est utilisé 43 fois.
Quadrature Amplitude Modulation est utilisé 8 fois.
modulation d’amplitude en quadrature est utilisé 12 fois.
```

### 26.2 Cohérence des références

Détecter :

- labels non utilisés ;
- références cassées ;
- figures manquantes ;
- citations absentes de la bibliographie ;
- entrées bibliographiques jamais citées.

---

## 27. Gestion d’une collection multi-tomes

L’outil doit comprendre la notion de collection.

Fonctions :

```bash
bookai volumes list
bookai volumes status
bookai volumes compile all
bookai volumes correct all
bookai volumes analyze coherence
```

Il doit gérer :

- des modèles communs ;
- une bibliographie commune ;
- une ligne éditoriale commune ;
- des macros communes ;
- un glossaire commun ;
- des notations communes ;
- des exports séparés.

---

## 28. Tableau de bord projet

À terme, l’outil doit fournir un tableau de bord.

Informations :

- nombre de chapitres ;
- avancement par chapitre ;
- dernière compilation ;
- erreurs de compilation ;
- nombre de corrections en attente ;
- état Git ;
- dernière session IA ;
- nombre de figures manquantes ;
- nombre de références cassées ;
- nombre de TODO.

Commande :

```bash
bookai dashboard
```

Exemple :

```text
Projet : Transmission numérique
Type : collection — 3 tomes

Git : propre
Dernière compilation tome-1 : OK
Dernière compilation tome-2 : échec
Corrections en attente : 148
TODO ouverts : 32
Figures manquantes : 2
Références cassées : 5
```

---

## 29. Interface utilisateur

### 29.1 Phase 1 : CLI

Commandes simples :

```bash
bookai init
bookai status
bookai compile
bookai correct
bookai view
bookai git
bookai shell
```

### 29.2 Phase 2 : TUI terminal

Interface avec `Textual` ou équivalent.

Vues :

- tableau de bord ;
- arbre du livre ;
- diff de correction ;
- logs de compilation ;
- état Git ;
- sessions IA.

### 29.3 Phase 3 : interface web locale

Interface optionnelle :

```bash
bookai serve
```

Puis ouverture :

```text
http://localhost:8000
```

Fonctions :

- navigateur de projet ;
- aperçu Markdown ;
- aperçu PDF ;
- diff interactif ;
- lancement compilation ;
- lancement correction ;
- gestion des prompts ;
- tableau de bord.

---

## 30. Commandes principales attendues

```bash
# Commandes v0.1 (scope minimaliste)
bookai init [<nom>]
bookai status
bookai compile [<tome>]
bookai correct <fichier|tome>
bookai open pdf [<tome>]

# Commandes v0.2+
bookai check-clean
bookai snapshot "<message>"
bookai sync-config
bookai reformulate <fichier> --paragraph <N>
bookai analyze terminology <tome>
bookai analyze references <tome>

# Commandes v0.3+
bookai outline
bookai dashboard
bookai view
bookai prompts
bookai memory
bookai export
bookai agent
bookai shell
bookai ai
bookai summarize
bookai generate
bookai todos
```

La v0.1 livre 5 commandes seulement. Toute commande supplémentaire est repoussée à une version ultérieure. Si la v0.1 n'est pas livrable en 2 semaines de développement assisté par agent IA, le périmètre doit être réduit, pas étendu.

---

## 31. Initialisation d’un projet

Commande :

```bash
bookai init "Mon livre"
```

Questions possibles :

```text
Type de projet ?
[1] livre simple
[2] collection multi-tomes

Format principal ?
[1] LaTeX
[2] Markdown
[3] mixte

Langue principale ?
[fr]

Initialiser Git ?
[o/n]
```

Résultat : création de l’arborescence.

---

## 32. Export et publication

L’outil doit permettre :

```bash
bookai export pdf tome-1
bookai export html tome-1
bookai export epub tome-1
bookai export all
```

Pour LaTeX :

- PDF via `latexmk` ;
- HTML/EPUB via Pandoc si configuré.

Pour Markdown :

- PDF via Pandoc ou LaTeX ;
- HTML via Pandoc ;
- EPUB via Pandoc.

---

## 33. Gestion des tâches et TODO

L’outil doit détecter les TODO dans les fichiers.

Exemples :

```latex
% TODO: vérifier cette démonstration
% FIXME: figure à refaire
```

Commandes :

```bash
bookai todos list
bookai todos report
```

Rapport :

```text
chapitres/ch3.tex:45 TODO vérifier cette démonstration
chapitres/ch5.tex:89 FIXME figure à refaire
```

---

## 34. Journal de sessions

Chaque session importante doit pouvoir être enregistrée.

```text
reports/ia/session-2026-05-22-correction-tome-1.md
```

Contenu :

- date ;
- tâche ;
- fichiers concernés ;
- fournisseur IA utilisé ;
- prompt utilisé ;
- résumé des modifications ;
- commit associé si disponible.

---

## 35. Sécurité et confidentialité

L’outil doit distinguer clairement :

- traitement local ;
- traitement distant.

Avant tout envoi à une IA distante, l’outil doit afficher :

```text
Attention : le contenu sélectionné va être envoyé à un service distant.
Confirmer ? [o/n]
```

Option de configuration :

```toml
[privacy]
remote_ai_allowed = false
require_confirmation_for_remote = true
```

Par défaut, les projets doivent être en mode local.

---

## 36. Contraintes techniques fortes

- Ne jamais casser un fichier LaTeX sans signalement.
- Ne jamais modifier automatiquement un dépôt Git sale.
- Ne jamais envoyer un livre complet à un LLM.
- Ne jamais modifier les commandes LaTeX protégées.
- Toujours produire un diff pour les corrections.
- Toujours permettre un retour arrière.
- Toujours pouvoir recompiler après correction.
- Toujours conserver les sources dans des formats ouverts.

---

## 37. Roadmap fonctionnelle

### Version 0.1 — Socle projet (scope minimaliste, ~2 semaines avec agent IA)

5 commandes uniquement :

- `bookai init [<nom>]` : crée arborescence (14 sous-répertoires) + `book.toml` + `.gitignore` + `git init` en < 3 s ;
- `bookai status` : branch git, n fichiers modifiés, dernière compilation (OK/échec/N/A), n fichiers `.tex` ;
- `bookai compile [<tome>]` : appelle `latexmk` selon `book.toml`, retourne exit code propre, message clair si `latexmk` absent ;
- `bookai correct <fichier|tome>` : délègue à `latex-correct`, retourne son exit code ;
- `bookai open pdf [<tome>]` : ouvre le PDF avec le viewer système (Preview/xdg-open).

Hors scope v0.1 (à reporter explicitement) : `dashboard`, `outline`, `analyze`, `agent`, `prompts`, `memory`, `export`, `view`, wrapper `git`, `shell`.

Dépendance externe `latex-correct` : déjà publiée sur PyPI (v0.2+ du correcteur), simple ajout à `pyproject.toml`.

### Version 0.2 — Correction LaTeX

- extraction paragraphes ;
- protection commandes LaTeX ;
- LanguageTool ;
- TeXtidote ;
- diff interactif ;
- réinjection ;
- compilation après correction.

### Version 0.3 — macOS et LLM local

- correcteur natif macOS ;
- Ollama ;
- prompts de correction ;
- gestion des tokens protégés ;
- modes orthographe/style léger.

### Version 0.4 — Gestion éditoriale

- ligne éditoriale ;
- dictionnaire technique ;
- mémoire de projet ;
- analyse terminologique ;
- analyse de cohérence.

### Version 0.5 — Agents et shell

- shell contextualisé ;
- lancement Codex/Claude ;
- sessions IA enregistrées ;
- prompts rendus avec contexte.

### Version 0.6 — TUI

- tableau de bord terminal ;
- visualisation arbre ;
- correction interactive confortable ;
- logs de compilation ;
- état Git.

### Version 1.0 — Plateforme stable

- multi-tomes ;
- exports ;
- rapports ;
- workflow Git complet ;
- correction robuste ;
- documentation complète.

---

## 37 bis. Critères de succès v0.1 bookai

La v0.1 est considérée livrée si :

- `bookai init` crée 14 sous-répertoires + `book.toml` + `.gitignore` + initialise `git` en < 3 secondes ;
- `bookai compile <tome>` produit un PDF si `latexmk` est installé, sinon affiche un message d'erreur explicite (pas de stack trace Python) ;
- `bookai correct` délègue à `latex-correct` et propage son exit code ;
- `bookai status` affiche : branche git, n fichiers modifiés, dernière compilation (succès/échec/N/A), n fichiers `.tex` ;
- 0 dépendance non-Python obligatoire (`latexmk`, `claude` CLI, Ollama sont tous optionnels et détectés au runtime).

Articulation avec `latex-correct` :

- `bookai` et `latex-correct` sont publiés dans deux dépôts Git séparés et deux paquets PyPI séparés ;
- `bookai` dépend de `latex-correct >= 0.2` (déclaré dans `pyproject.toml`) ;
- `latex-correct` ne dépend jamais de `bookai`.

---

## 38. Prompt de développement initial pour agent IA

Tu dois développer une application Python nommée `bookai`.

`bookai` est un environnement local d'aide à l'écriture de livres techniques, pédagogiques ou scientifiques. Un projet `bookai` est un répertoire contenant les sources du livre, ses spécifications, sa ligne éditoriale, ses prompts IA, sa mémoire de projet, ses modèles, ses exports, ses rapports et son dépôt Git.

`bookai` est publié dans un dépôt Git et un paquet PyPI séparés de `latex-correct`. Il dépend de `latex-correct >= 0.2`.

Contraintes fondamentales :

1. Le texte source reste dans des fichiers LaTeX ou Markdown.
2. Le projet reste utilisable sans l'application (formats ouverts).
3. Git est le mécanisme central de sécurité.
4. Toute modification automatique produit un diff.
5. Les corrections LaTeX sont déléguées à `latex-correct` — ne JAMAIS réimplémenter la logique de parsing, protection de tokens, providers.
6. Les IA locales sont privilégiées ; les IA distantes nécessitent confirmation explicite.
7. La v0.1 livre 5 commandes seulement (voir §37). Aucune commande supplémentaire n'est implémentée en v0.1 même si elle paraît facile.

Commande de démarrage v0.1 :

- `bookai init [<nom>]` ;
- `bookai status` ;
- `bookai compile [<tome>]` ;
- `bookai correct <fichier|tome>` (délègue à `latex-correct`) ;
- `bookai open pdf [<tome>]`.

L'intégration de `latex-correct` se fait via son API Python publique (`from latex_correct import Project, CorrectionSession`), pas via subprocess.

