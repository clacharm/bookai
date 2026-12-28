# Spécification technique — bookai

> Document de référence opérationnelle pour le développement.
> Pour les choix fonctionnels : voir `spec_plateforme_ecriture_livre_ia.md`.
> Pour le raisonnement derrière les choix : voir `choix_techniques_bookai.md` (historique).

---

## 1. Stack figée

| Catégorie               | Techno / Outil                              | Version min       | Obligatoire / Optionnel |
|-------------------------|---------------------------------------------|-------------------|-------------------------|
| Langage                 | Python                                      | 3.12              | Obligatoire             |
| Gestionnaire d'env/pkg  | uv                                          | 0.5+              | Obligatoire (dev)       |
| Lint / Format           | Ruff                                        | 0.6+              | Obligatoire             |
| Type checking           | mypy (mode `--strict`)                      | 1.10+             | Obligatoire             |
| Tests                   | pytest, pytest-cov                          | pytest 8+         | Obligatoire             |
| CLI                     | Typer + Rich                                | Typer 0.12+       | Obligatoire             |
| Validation config       | Pydantic v2                                 | 2.6+              | Obligatoire             |
| Git (intégration)       | `subprocess` (CLI `git`) — pas GitPython    | git 2.34+         | Obligatoire (runtime)   |
| Lecture TOML            | `tomllib` (stdlib)                          | Python 3.12       | Obligatoire             |
| Écriture TOML           | `tomli-w`                                   | 1.0+              | Obligatoire             |
| Templates fichiers      | Jinja2                                      | 3.1+              | Obligatoire             |
| Intégration correcteur  | `latex-correct` (API Python)                | >=0.2,<1.0        | Obligatoire             |
| Logs                    | `logging` (stdlib)                          | —                 | Obligatoire             |
| TUI                     | textual                                     | 0.60+             | Optionnel (v0.6+)       |
| CI                      | GitLab CI (forge.univ-lyon1.fr)             | —                 | Obligatoire             |
| Distribution            | PyPI (build `hatchling`)                    | —                 | Obligatoire             |
| Versioning              | SemVer                                      | dès v1.0          | Obligatoire             |

Distribution utilisateur : `pipx install bookai` ou `uv tool install bookai`.

---

## 2. Plateformes et versions supportées

- **Python** : 3.12 minimum. CI teste 3.12 et 3.13.
- **macOS** : 13 (Ventura) et plus récent.
- **Linux** : Fedora 40+, Ubuntu 22.04+ et Debian 12+ (équivalents glibc).
- **Windows** : **non supporté en v0.1**. Réévaluation v0.5+ (chemins, ouverture PDF, encoding console).
- **LaTeX** : `latexmk` via TeX Live (Linux) ou MacTeX (macOS). Optionnel à l'installation de `bookai`, **requis au runtime** uniquement pour `bookai compile`.
- **CLI externes optionnels**, détectés au runtime via `shutil.which`, **jamais bloquants** à l'import ni à `bookai status` :
  - `claude` CLI (Anthropic Claude Code)
  - `codex` CLI (OpenAI Codex)
  - `ollama` (serveur LLM local)
  - `git` (requis pour les commandes qui en dépendent, vérifié à l'utilisation)

Le démarrage de la CLI ne doit jamais échouer à cause d'un outil externe manquant. Toute absence est signalée dans `bookai status` et au moment précis où la commande l'exige.

---

## 3. Structure du dépôt

```text
bookai/
├── pyproject.toml
├── README.md
├── CHANGELOG.md
├── LICENSE
├── .gitignore
├── .pre-commit-config.yaml
├── .gitlab-ci.yml
│   └── workflows/
│       └── ci.yml
├── src/
│   └── bookai/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── errors.py
│       ├── project.py
│       ├── config.py
│       ├── git.py
│       ├── viewer.py
│       ├── logging_setup.py
│       ├── _internal/
│       │   ├── __init__.py
│       │   ├── paths.py
│       │   └── platform.py
│       ├── commands/
│       │   ├── __init__.py
│       │   ├── init.py
│       │   ├── status.py
│       │   ├── compile.py
│       │   ├── correct.py
│       │   └── open_pdf.py
│       └── templates/
│           ├── book.toml.j2
│           ├── gitignore.j2
│           └── tree/
│               ├── main.tex.j2
│               ├── README.md.j2
│               └── chapters/
│                   └── chapitre-01.tex.j2
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_config.py
    │   ├── test_project.py
    │   ├── test_git.py
    │   └── test_viewer.py
    ├── integration/
    │   ├── test_cli_init.py
    │   ├── test_cli_status.py
    │   ├── test_cli_compile.py
    │   ├── test_cli_correct.py
    │   └── test_cli_open_pdf.py
    └── fixtures/
        └── sample_book/
            └── ...
```

Notes :
- Layout `src/` obligatoire (évite les imports involontaires depuis la racine).
- `__main__.py` permet `python -m bookai`.
- `_internal/` : helpers privés, jamais ré-exportés depuis `bookai`.

---

## 4. pyproject.toml type

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "bookai"
version = "0.1.0"
description = "Orchestrateur de projet de livre (LaTeX/Markdown) avec délégation de la correction à latex-correct."
readme = "README.md"
requires-python = ">=3.12"
license = { text = "AGPL-3.0-or-later" }
authors = [
    { name = "Cédric Lacharmoise", email = "36226707+clacharm@users.noreply.github.com" },
]
keywords = ["latex", "book", "writing", "cli", "ai"]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Intended Audience :: End Users/Desktop",
    "License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)",
    "Operating System :: MacOS",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.12",
    "Programming Language :: Python :: 3.13",
    "Topic :: Text Processing :: Markup :: LaTeX",
    "Topic :: Software Development :: Documentation",
]
dependencies = [
    "typer>=0.12",
    "rich>=13.7",
    "pydantic>=2.6",
    "tomli-w>=1.0",
    "jinja2>=3.1",
    "latex-correct>=0.2,<1.0",
]

[project.optional-dependencies]
tui = ["textual>=0.60"]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "ruff>=0.6",
    "mypy>=1.10",
    "pre-commit>=3.7",
]

[project.scripts]
bookai = "bookai.cli:app"

[project.urls]
Homepage = "https://forge.univ-lyon1.fr/c.lacharmoise/bookai"
Repository = "https://forge.univ-lyon1.fr/c.lacharmoise/bookai"
Changelog = "https://forge.univ-lyon1.fr/c.lacharmoise/bookai/-/blob/main/CHANGELOG.md"

[tool.hatch.build.targets.wheel]
packages = ["src/bookai"]

[tool.hatch.build.targets.sdist]
include = ["src/bookai", "README.md", "CHANGELOG.md", "LICENSE", "pyproject.toml"]

[tool.ruff]
target-version = "py312"
line-length = 120
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "W", "F", "I", "B", "UP", "C4", "SIM"]
ignore = []

[tool.ruff.lint.per-file-ignores]
"tests/**/*.py" = ["B011"]

[tool.ruff.lint.isort]
known-first-party = ["bookai"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
line-ending = "lf"

[tool.mypy]
python_version = "3.12"
strict = true
warn_unused_ignores = true
warn_redundant_casts = true
warn_return_any = true
disallow_any_generics = true
no_implicit_reexport = true
files = ["src/bookai"]

[[tool.mypy.overrides]]
module = ["latex_correct.*"]
ignore_missing_imports = false

[tool.pytest.ini_options]
testpaths = ["tests"]
markers = [
    "unit: tests unitaires rapides, sans I/O réseau",
    "integration: tests qui exercent plusieurs modules ou la CLI",
    "slow: tests longs (à exclure en CI rapide)",
]
addopts = [
    "-ra",
    "--strict-markers",
    "--cov=bookai",
    "--cov-report=term-missing",
    "--cov-branch",
]

[tool.coverage.run]
branch = true
source = ["bookai"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
]
```

---

## 5. Conventions de code

### Nommage

- Modules / packages : `snake_case`
- Classes / exceptions : `PascalCase`
- Fonctions, méthodes, variables : `snake_case`
- Constantes : `UPPER_SNAKE_CASE`
- Méthodes privées : préfixe `_`

### Typage

- 100 % des fonctions et méthodes publiques typées (mypy `--strict`).
- Pas de `typing.Any` sauf justification commentée :
  ```python
  # mypy: justifié — payload externe non-typé par <lib>, validé en aval par Pydantic
  ```
- Préférer `pathlib.Path` à `str` pour les chemins.
- `from __future__ import annotations` n'est plus requis (Python 3.12).

### Style

- f-strings partout, jamais `%`-formatting ni `.format()`.
- Encodage source UTF-8, déclaration explicite uniquement si non-ASCII problématique.
- Docstrings format **Google** sur tout symbole public.
  ```python
  def compile_tome(tome: str | None) -> int:
      """Compile un tome avec latexmk.

      Args:
          tome: Nom du tome ou None pour mono-volume.

      Returns:
          Exit code latexmk (0 = succès).

      Raises:
          LatexCompileError: Si latexmk est absent ou échoue.
      """
  ```

### Imports

- Tri Ruff/isort : stdlib → third-party → first-party (`bookai`).
- Pas d'imports relatifs profonds : préférer `from bookai.config import ...`.
- Pas de `import *`.

### I/O et concurrence

- I/O fichier exclusivement via `pathlib.Path`.
- Pas d'`async` en v0.1 (réévaluation v0.7 si web FastAPI).
- Sortie console : `rich.console.Console` uniquement. **Jamais `print()`** dans le code de production.
- Subprocess git : **toujours** via le wrapper `bookai.git`. Aucun `subprocess.run(["git", ...])` dispersé ailleurs.

### Erreurs

- Lever des exceptions de la hiérarchie `BookaiError` (voir §10).
- Ne jamais capturer `Exception` sans relogger ni relever.
- Pas de `assert` pour valider une entrée utilisateur (utilisé uniquement pour invariants internes).

---

## 6. Architecture interne (modules)

### Diagramme texte

```text
                ┌──────────┐
                │  cli.py  │  (Typer app)
                └────┬─────┘
                     │
              ┌──────┴──────┐
              ▼             ▼
        commands/init   commands/status
        commands/compile  commands/correct
        commands/open_pdf
              │
   ┌──────────┼─────────────┬─────────────┐
   ▼          ▼             ▼             ▼
project.py  config.py     git.py       viewer.py
   │           │           │              │
   │           │           ▼              ▼
   │           │      subprocess     subprocess
   │           │      (git CLI)      (open / xdg-open)
   │           ▼
   │      pydantic v2 ← tomllib (read) / tomli-w (write)
   ▼
commands/correct ──► latex_correct (API Python)
                     from latex_correct import
                       Project, CorrectionSession, CorrectionMode
```

### Détail par module

#### `cli.py`
- Application Typer principale (`app = typer.Typer(...)`)
- Enregistre les 5 sous-commandes via `app.command()` ou `app.add_typer()` selon granularité.
- Centralise les options globales : `--verbose`, `--debug`, `--no-color`.
- Initialise le logging (`bookai.logging_setup.configure(...)`).

#### `commands/init.py`
- Génère l'arborescence projet à partir des templates Jinja2 (`templates/tree/`).
- Rend `book.toml` depuis `templates/book.toml.j2` avec valeurs interactives ou par défaut.
- Lance `git init` via `bookai.git` si `--no-git` n'est pas posé.
- Crée le commit initial (`Initial commit (bookai init)`).
- Refuse d'écraser un dossier non vide sauf `--force`.

#### `commands/status.py`
- Rapport multi-section affiché en panneaux Rich :
  - Identité projet (nom, type, langue)
  - État Git (branche, propre/sale, dernier commit)
  - Fichiers `.tex` (nombre, derniers modifiés)
  - Dernière compilation (mtime du PDF de sortie, taille)
  - Outils externes détectés (`latexmk`, `git`, `claude`, `codex`, `ollama`)
- Aucune action mutante. Exit 0 par défaut.

#### `commands/compile.py`
- Résout le tome cible (mono-volume par défaut).
- Vérifie `shutil.which("latexmk")`. Sinon → `LatexCompileError` exit 1.
- `--clean` : supprime fichiers `.aux`, `.log`, `.out`, `.toc`, `.fls`, `.fdb_latexmk` avant compilation.
- Lance `latexmk -pdf -interaction=nonstopmode <main>` (commande paramétrable via `book.toml`).
- Streame stdout/stderr via Rich (mode condensé sauf `--verbose`).

#### `commands/correct.py`
- Charge `book.toml`, vérifie l'état Git si `correction.interactive` et pas `--allow-dirty`.
- Instancie l'API publique de `latex-correct` :
  ```python
  from latex_correct import Project, CorrectionSession, CorrectionMode
  project = Project.load(path=Path.cwd())
  session = CorrectionSession(
      project=project,
      providers=opts.providers,
      mode=CorrectionMode(opts.mode),
      interactive=not opts.non_interactive,
  )
  result = session.run(target=opts.target, patch_output=opts.patch)
  raise typer.Exit(result.exit_code)
  ```
- Capture toute `latex_correct.LatexCorrectError` et la ré-emballe en `LatexCorrectIntegrationError` (§7).

#### `commands/open_pdf.py`
- Détermine le PDF cible : `<tome>/build/main.pdf` ou `build/main.pdf`.
- `open` sur macOS, `xdg-open` sur Linux (via `bookai.viewer`).
- Exit 1 si PDF absent, 2 si aucun viewer détecté.

#### `project.py`
- Modèle `BookaiProject` (dataclass ou Pydantic) :
  - `root: Path`
  - `config: BookaiConfig`
  - `tomes: list[Tome]` (vide si mono-volume)
- Méthode `load(root: Path) -> BookaiProject` : lit `book.toml`, valide, construit.
- Méthode `tome(name: str | None) -> Tome` : résout le tome demandé.

#### `config.py`
- Tous les modèles Pydantic v2 du `book.toml` (voir §8).
- `load_book_toml(path: Path) -> BookaiConfig` :
  ```python
  import tomllib
  with path.open("rb") as f:
      data = tomllib.load(f)
  return BookaiConfig.model_validate(data)
  ```
- `dump_book_toml(cfg: BookaiConfig, path: Path) -> None` via `tomli_w.dumps`.

#### `git.py`
- Wrapper unique des appels Git.
- API minimale v0.1 :
  ```python
  def init(root: Path) -> None: ...
  def is_repo(root: Path) -> bool: ...
  def is_clean(root: Path) -> bool: ...
  def current_branch(root: Path) -> str: ...
  def last_commit(root: Path) -> CommitInfo: ...
  def add(root: Path, paths: Iterable[Path]) -> None: ...
  def commit(root: Path, message: str) -> None: ...
  ```
- Toute erreur subprocess → `GitError`.
- `subprocess.run` avec `check=True`, `capture_output=True`, `text=True`, `cwd=root`.

#### `viewer.py`
- `open_pdf(path: Path) -> None` cross-platform.
- Détection plateforme via `sys.platform` (`darwin` → `open`, `linux` → `xdg-open`).
- `ViewerError` si commande absente.

#### `templates/`
- Fichiers Jinja2 (`.j2`) pour génération du projet par `init`.
- Variables : `project_name`, `project_type`, `language`, `author`, `date_iso`.

---

## 7. Intégration avec latex-correct

### Mode d'intégration

- **API Python publique uniquement.** Imports autorisés :
  ```python
  from latex_correct import (
      Project,
      CorrectionSession,
      CorrectionMode,
      LatexCorrectError,
  )
  ```
- **Aucun appel subprocess vers la CLI `latex-correct`** en v0.1. Si une situation l'exige (par ex. fonctionnalité non encore exposée par l'API), créer une issue et documenter dans le code.

### Pinning version

- Contrainte : `latex-correct>=0.2,<1.0` tant que l'API publique n'est pas stabilisée (avant v1.0 du paquet).
- Passage à `>=1.0,<2.0` une fois `latex-correct` 1.0 publié.

### Fichiers partagés

| Fichier                              | Propriétaire     | Versionné par défaut ? |
|--------------------------------------|------------------|------------------------|
| `book.toml`                          | bookai           | Oui                    |
| `latex-correct.toml`                 | latex-correct    | Oui (recommandé)       |
| `.latex-correct/decisions.json`      | latex-correct    | Décision projet — mentionné dans `.gitignore` template avec commentaire explicatif |
| `.latex-correct/cache/`              | latex-correct    | Non (toujours ignoré)  |

Le `.gitignore` généré par `bookai init` contient :
```gitignore
# latex-correct : décisions de correction
# Décommentez la ligne suivante si vous NE souhaitez PAS versionner les décisions.
# .latex-correct/decisions.json

# Cache latex-correct (toujours ignoré)
.latex-correct/cache/
```

### Sync de configuration

- Mécanisme prévu (post-v0.1) : `bookai sync-config` lira la section `[correction]` de `book.toml` et écrira/mettra à jour `latex-correct.toml` en conséquence.
- En v0.1, l'utilisateur édite directement `latex-correct.toml`.

### Gestion d'erreurs

```python
from latex_correct import LatexCorrectError
from bookai.errors import LatexCorrectIntegrationError

try:
    session.run(...)
except LatexCorrectError as exc:
    raise LatexCorrectIntegrationError(
        f"latex-correct a échoué : {exc}",
    ) from exc
```

Tout exit code non-nul renvoyé par `CorrectionSession.run` est propagé tel quel via `typer.Exit`.

---

## 8. Configuration utilisateur (book.toml)

### Modèles Pydantic

```python
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class ProjectMeta(BaseModel):
    name: str
    type: Literal["single-book", "collection"] = "single-book"
    language: str = "fr"
    author: str | None = None
    license: str | None = None


class StructureConfig(BaseModel):
    mode: Literal["mono-volume", "multi-volume"] = "mono-volume"
    volumes: list[str] = Field(default_factory=list)


class FormatsConfig(BaseModel):
    primary: Literal["latex", "markdown"] = "latex"
    secondary: list[str] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=lambda: ["pdf"])


class LatexConfig(BaseModel):
    main: str
    compiler: str = "latexmk"
    command: str = "latexmk -pdf -interaction=nonstopmode main.tex"


class GitConfig(BaseModel):
    require_clean_before_ai_changes: bool = True
    require_commit_message: bool = True
    remote: str = "origin"
    main_branch: str = "main"


class AILLMConfig(BaseModel):
    default: Literal["local", "remote", "none"] = "local"
    local_backend: str | None = "ollama"
    local_model: str | None = None
    remote_enabled: bool = False


class CorrectionConfig(BaseModel):
    default_providers: list[str] = Field(default_factory=lambda: ["languagetool"])
    mode: Literal["orthographe", "style-leger"] = "orthographe"
    interactive: bool = True


class BookaiConfig(BaseModel):
    project: ProjectMeta
    structure: StructureConfig = StructureConfig()
    formats: FormatsConfig = FormatsConfig()
    latex: LatexConfig
    git: GitConfig = GitConfig()
    ai_llm: AILLMConfig = Field(default_factory=AILLMConfig, alias="ai.llm")
    correction: CorrectionConfig = CorrectionConfig()

    model_config = {"populate_by_name": True, "extra": "forbid"}
```

### Chargement

```python
import tomllib
from pathlib import Path

def load_book_toml(path: Path) -> BookaiConfig:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return BookaiConfig.model_validate(raw)
```

### Exemple de `book.toml`

```toml
[project]
name = "mon-livre"
type = "single-book"
language = "fr"
author = "Cédric Lacharmoise"

[structure]
mode = "mono-volume"

[formats]
primary = "latex"
exports = ["pdf"]

[latex]
main = "main.tex"
compiler = "latexmk"
command = "latexmk -pdf -interaction=nonstopmode main.tex"

[git]
require_clean_before_ai_changes = true
main_branch = "main"

[ai.llm]
default = "local"
local_backend = "ollama"
local_model = "llama3:8b"

[correction]
default_providers = ["languagetool"]
mode = "orthographe"
interactive = true
```

La section TOML `[ai.llm]` est mappée sur le champ Python `ai_llm` via l'alias Pydantic.

---

## 9. CLI v0.1 (5 commandes)

### Tableau récapitulatif

| Commande                       | Options                                                                                         | Exit codes                                                                       |
|--------------------------------|-------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| `bookai init [<nom>]`          | `--type single-book\|collection`, `--language fr\|en`, `--no-git`, `--force`                    | 0 succès, 1 dest existe sans `--force`, 2 git init échec                         |
| `bookai status`                | (aucune)                                                                                        | 0 succès                                                                         |
| `bookai compile [<tome>]`      | `--clean`, `--verbose`                                                                          | 0 succès, 1 `latexmk` absent, 2 erreur compilation                               |
| `bookai correct <cible>`       | `--providers`, `--mode`, `--non-interactive`, `--patch <file>`, `--allow-dirty`                 | propage exit code latex-correct (0–5)                                            |
| `bookai open pdf [<tome>]`     | (aucune)                                                                                        | 0 succès, 1 PDF absent, 2 viewer absent                                          |

### Détails par commande

#### `bookai init [<nom>]`

```bash
bookai init mon-livre --type single-book --language fr
bookai init                    # mode interactif
bookai init . --force          # initialise dans le dossier courant
```

- Si `<nom>` absent → mode interactif (prompts Rich).
- Crée arborescence + `book.toml` + `.gitignore` + commit initial.
- `--no-git` saute `git init` et le commit initial.

#### `bookai status`

```bash
bookai status
```

Pas d'option. Lit `book.toml`, ne le modifie pas.

#### `bookai compile [<tome>]`

```bash
bookai compile
bookai compile tome1 --clean --verbose
```

- Pas de tome → mono-volume.
- `--clean` : nettoie les sorties intermédiaires.
- `--verbose` : log INFO (sortie latexmk complète).

#### `bookai correct <cible>`

```bash
bookai correct chapitres/01.tex
bookai correct tome1 --providers languagetool,grammalecte --mode style-leger
bookai correct main.tex --non-interactive --patch out.diff
bookai correct main.tex --allow-dirty
```

- `<cible>` : chemin de fichier `.tex`/`.md` OU nom de tome.
- `--providers` : liste séparée par virgules (override `book.toml`).
- `--mode` : `orthographe` | `style-leger`.
- `--non-interactive` : pas de prompts.
- `--patch <file>` : écrit le diff au lieu d'appliquer.
- `--allow-dirty` : autorise un repo Git sale.
- Exit code = exit code retourné par `latex-correct` (0–5, voir spec correcteur).

#### `bookai open pdf [<tome>]`

```bash
bookai open pdf
bookai open pdf tome1
```

### Commandes v0.2+ explicitement non implémentées en v0.1

Le code ne doit pas exposer ces commandes même cachées. Toute tentative d'appel renvoie l'aide standard de Typer (commande inconnue).

- `bookai check-clean` (v0.2)
- `bookai snapshot` (v0.2)
- `bookai sync-config` (v0.2)
- `bookai reformulate` (v0.2)
- `bookai analyze` (v0.3)
- `bookai dashboard` (v0.4)
- `bookai view` (v0.3)
- `bookai agent` (v0.5)
- `bookai shell` (v0.5)
- `bookai prompts` (v0.4)
- `bookai memory` (v0.4)
- `bookai export` (v0.3)
- `bookai todos` (v0.3)

---

## 10. Erreurs et logs

### Hiérarchie d'exceptions (`bookai/errors.py`)

```python
class BookaiError(Exception):
    """Classe de base pour toutes les erreurs bookai."""


class ConfigError(BookaiError):
    """Erreur de chargement ou de validation de book.toml."""


class GitError(BookaiError):
    """Erreur lors d'un appel subprocess git."""


class LatexCompileError(BookaiError):
    """Erreur lors de la compilation LaTeX (latexmk absent ou compil échouée)."""


class ViewerError(BookaiError):
    """Aucun viewer PDF détecté ou échec d'ouverture."""


class LatexCorrectIntegrationError(BookaiError):
    """Erreur remontée par l'API latex-correct (re-emballée)."""
```

### Logging

- Logger principal : `logging.getLogger("bookai")`
- Sous-loggers nommés explicitement :
  - `bookai.cli`
  - `bookai.commands.init`, `bookai.commands.status`, etc.
  - `bookai.git`
  - `bookai.viewer`
  - `bookai.config`
- Niveau par défaut : `WARNING`.
- `--verbose` → `INFO`.
- `--debug` → `DEBUG`.
- Format unique :
  ```text
  %(asctime)s [%(levelname)s] %(name)s: %(message)s
  ```
- Pas de handler RotatingFileHandler en v0.1 (logs sur stderr uniquement).

### Sortie utilisateur

- Toute interaction visible passe par `rich.console.Console`.
- Convention d'affichage d'erreur :
  ```python
  console.print(f"[red]Erreur :[/red] {message}")
  ```
- Convention de succès :
  ```python
  console.print(f"[green]OK[/green] : {message}")
  ```
- Aucun `print()` dans `src/bookai/` (vérifié par règle Ruff `T201` à activer en v0.2).

### Conversion exception → exit code

Chaque commande wrap son corps :

```python
try:
    do_work()
except ConfigError as exc:
    console.print(f"[red]Config invalide :[/red] {exc}")
    raise typer.Exit(code=2) from exc
except BookaiError as exc:
    console.print(f"[red]Erreur :[/red] {exc}")
    raise typer.Exit(code=1) from exc
```

---

## 11. Tests

### Organisation

- `tests/unit/` : tests isolés, pas d'I/O réseau, pas de subprocess réel.
- `tests/integration/` : tests qui exercent la CLI complète ou plusieurs modules.
- `tests/fixtures/` : projets bookai factices versionnés (mini-arborescences).

### Couverture cible

- **Production** : ≥ 80 % sur `src/bookai/` (branch coverage).
- Bloquant en CI à partir de v0.2.

### Markers

```python
@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.slow
```

### Fixtures clé

```python
# tests/conftest.py
import pytest
from pathlib import Path
from typer.testing import CliRunner

from bookai.cli import app


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def bookai_project(tmp_path: Path, runner: CliRunner) -> Path:
    """Projet bookai factice généré par `bookai init` dans tmp_path."""
    result = runner.invoke(app, ["init", "demo", "--no-git"], catch_exceptions=False)
    assert result.exit_code == 0
    return tmp_path / "demo"
```

### Tests intégration LaTeX

```python
import shutil
import pytest

@pytest.mark.integration
@pytest.mark.skipif(
    shutil.which("latexmk") is None,
    reason="latexmk indisponible sur cette machine",
)
def test_compile_runs_latexmk(bookai_project):
    ...
```

### Tests intégration latex-correct

- L'API `latex_correct.CorrectionSession` est **mockée** au niveau de l'import dans `bookai.commands.correct`.
- Aucun test bookai ne lance un vrai backend de correction (LanguageTool, Grammalecte, LLM).

```python
from unittest.mock import MagicMock
import latex_correct

def test_correct_propagates_exit_code(monkeypatch, runner, bookai_project):
    fake_session = MagicMock()
    fake_session.run.return_value = MagicMock(exit_code=3)
    monkeypatch.setattr(latex_correct, "CorrectionSession", lambda **kw: fake_session)
    ...
```

### CLI

- Toujours via `typer.testing.CliRunner`.
- Vérifier `result.exit_code`, `result.stdout`, exceptions.

---

## 12. CI/CD

Fichier `.gitlab-ci.yml` (forge Lyon 1, runners Linux uniquement) :

```yaml
stages:
  - lint
  - test

variables:
  UV_VERSION: "0.5"
  UV_CACHE_DIR: "$CI_PROJECT_DIR/.uv-cache"

cache:
  paths:
    - .uv-cache/

.uv-base:
  before_script:
    - pip install --quiet uv==${UV_VERSION}
    - uv sync --all-extras --dev

lint:
  stage: lint
  image: python:3.12-slim
  extends: .uv-base
  script:
    - uv run ruff check .
    - uv run ruff format --check .
    - uv run mypy src/

test:py312:
  stage: test
  image: python:3.12-slim
  extends: .uv-base
  script:
    - uv run pytest -m "not slow"

test:py313:
  stage: test
  image: python:3.13-slim
  extends: .uv-base
  script:
    - uv run pytest -m "not slow"
```

Tests macOS (pyobjc) : exécutés localement avant release, pas en CI (pas de runner macOS sur forge Lyon 1).

Règles :
- Lint et tests bloquants sur PR vers `main`.
- Pas de cache de `~/.cache/pip` (uv gère son propre cache).
- Pas de build/publish dans la CI v0.1 (release manuelle).

---

## 13. Packaging et release

### Build

```bash
uv build
# produit dist/bookai-0.1.0-py3-none-any.whl
# et    dist/bookai-0.1.0.tar.gz
```

### Publish (PyPI)

```bash
uv publish
# ou via twine si jeton spécifique :
# uv run twine upload dist/*
```

### Versioning

- **SemVer dès la v1.0**. Avant v1.0 (0.x), incréments mineurs autorisés à introduire des changements incompatibles, mais documentés dans `CHANGELOG.md`.
- Version unique source de vérité : `[project].version` dans `pyproject.toml`.
- Lecture runtime : `importlib.metadata.version("bookai")`.

### Changelog

- Format **Keep a Changelog** (`https://keepachangelog.com/`).
- Sections : `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.

### Tags

- Tags Git annotés : `v0.1.0`, `v0.2.0`, ..., `v1.0.0`.
- Création :
  ```bash
  git tag -a v0.1.0 -m "bookai 0.1.0"
  git push origin v0.1.0
  ```

### Pre-commit

`.pre-commit-config.yaml` :

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic>=2.6, types-jinja2]
        files: ^src/bookai/
  - repo: local
    hooks:
      - id: pytest-fast
        name: pytest (not slow)
        entry: uv run pytest -m "not slow" -q
        language: system
        pass_filenames: false
        stages: [pre-push]
```

### Release manuelle en v0.1

Procédure :
1. Mettre à jour `CHANGELOG.md`.
2. Bump version dans `pyproject.toml`.
3. Commit `chore(release): v0.1.0`.
4. Tag annoté + push.
5. `uv build && uv publish`.

Automatisation GitLab CI de la release : v0.2 ou v0.3.

---

## 14. Dépendances et politique de versions

### Contraintes appliquées

| Paquet            | Contrainte         | Raison                                             |
|-------------------|--------------------|----------------------------------------------------|
| `latex-correct`   | `>=0.2,<1.0`       | API publique non stabilisée avant v1.0             |
| `typer`           | `>=0.12`           | API stable, suivre les versions mineures           |
| `rich`            | `>=13.7`           | API stable                                         |
| `pydantic`        | `>=2.6`            | Pydantic v2 uniquement, syntaxe `model_validate`   |
| `tomli-w`         | `>=1.0`            | Lib mince, peu de risque de breaking               |
| `jinja2`          | `>=3.1`            | Sécurité (CVE 3.0.x)                               |
| `textual` (extra) | `>=0.60`           | Différé à v0.6+                                    |

### Politique

- **Borne haute** uniquement quand l'instabilité est avérée (cas `latex-correct` pré-1.0).
- Sinon, `>=` sans `<` pour ne pas bloquer les utilisateurs sur des montées de version mineures.
- Activation de Dependabot ou Renovate **dès v0.2** sur `pyproject.toml` (intervalle hebdomadaire).
- Avant chaque release, audit rapide : `uv pip list --outdated`.

### Sécurité

- Pas de scan automatique (bandit / pip-audit) en v0.1. À ajouter en v0.3.

---

## 15. Hors scope v0.1 (et où ça atterrit)

| Élément                                                  | Statut                      | Cible        |
|----------------------------------------------------------|-----------------------------|--------------|
| TUI Textual (`bookai tui` / interface plein écran)       | Reporté                     | v0.6         |
| Web locale (FastAPI + frontend léger)                    | Reporté, incertain          | v0.7+        |
| Wrapper `bookai git` (status/diff/commit/push)           | **Supprimé définitivement** | jamais — utiliser `git` directement |
| `bookai check-clean`                                     | Reporté                     | v0.2         |
| `bookai snapshot`                                        | Reporté                     | v0.2         |
| `bookai sync-config`                                     | Reporté                     | v0.2         |
| `bookai reformulate <fichier> <range>`                   | Reporté                     | v0.2         |
| `bookai analyze`                                         | Reporté                     | v0.3         |
| `bookai view` (alias enrichi de `open pdf`)              | Reporté                     | v0.3         |
| `bookai export` (epub, html, docx)                       | Reporté                     | v0.3         |
| `bookai todos` (parsing `% TODO:`)                       | Reporté                     | v0.3         |
| `bookai dashboard`                                       | Reporté                     | v0.4         |
| `bookai prompts` (catalogue prompts LLM)                 | Reporté                     | v0.4         |
| `bookai memory` (mémoire projet pour LLM)                | Reporté                     | v0.4         |
| `bookai agent`                                           | Reporté                     | v0.5         |
| `bookai shell` (REPL interactif)                         | Reporté                     | v0.5         |
| Multi-tomes parfaitement supporté à `init`               | Partiel (mono-volume seul)  | v0.3         |
| Application desktop (Tauri / autre)                      | Optionnel, à valider        | v1.x         |
| Support Windows                                           | Non supporté en v0.1        | Réévaluation v0.5 |

Aucun de ces éléments ne doit faire fuiter du code dans v0.1 (pas de stubs cachés, pas de commandes Typer désactivées).
