# Contribuer à bookai

## Préparer le poste

Il faut Python 3.12 ou plus, [uv](https://docs.astral.sh/uv/), Node.js et Git. TeX Live, Java et les autres outils
cités dans le [README](README.md) servent à la compilation et à la correction des livres.

`pyproject.toml` prend `latex-correct` dans le dossier voisin : cloner les deux dépôts côte à côte.

```bash
git clone https://github.com/clacharm/latex-correct.git
git clone https://github.com/clacharm/bookai.git
cd bookai
uv sync --all-extras --dev
(cd frontend && npm install)
uv run pre-commit install
uv run pre-commit install --hook-type pre-push
```

Sur Linux et macOS, `scripts/bookai-gui.sh` lance le serveur et l'interface avec rechargement automatique.

## Contrôles

`scripts/ci.sh` lance tout, dans cet ordre :

1. `uv run ruff check .` et `uv run ruff format --check .`
2. `uv run mypy src/`
3. `uv run pytest -m "not slow"`
4. dans `frontend/` : `npx tsc -b --noEmit`, `npx eslint .` et `npm run build`

Ruff et mypy tournent aussi à chaque commit. `scripts/ci.sh` tourne à chaque push et le bloque en cas d'échec.

## Branches et commits

- La branche principale est `main`. Pour une contribution extérieure, ouvrir une *pull request* vers `main`.
- Messages de commit en français, au format `type(domaine) : description`, par exemple
  `fix(notes) : ne plus écraser une note modifiée ailleurs`. Types utilisés : `feat`, `fix`, `docs`, `chore`.
- Décrire tout changement visible dans la section « Non publié » de [CHANGELOG.md](CHANGELOG.md).
- Un test accompagne une correction ou une fonction nouvelle.

## Publier une version (mainteneur)

La version s'écrit dans `pyproject.toml`. Après le commit et l'étiquette `vX.Y.Z`, `scripts/release.sh` construit les
paquets du système courant et les joint à la version GitHub. L'étiquette déclenche aussi la construction des paquets
Linux sur GitHub Actions.
