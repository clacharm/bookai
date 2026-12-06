#!/usr/bin/env bash
#
# bookai-launcher.sh
#
# Wrapper qui lance la CLI `bookai` depuis n'importe quel répertoire,
# sans avoir à activer manuellement le venv ou se déplacer dans le repo.
#
# Installation conseillée :
#   1. Lier (pas copier) ce script dans un répertoire de $PATH, le repo est
#      alors retrouvé automatiquement depuis l'emplacement réel du script :
#        ln -s "$PWD/scripts/bookai-launcher.sh" ~/bin/bookai
#   2. Vérifier que ~/bin est dans $PATH (sinon ajouter `export PATH="$HOME/bin:$PATH"`
#      dans ~/.zshrc ou ~/.bashrc).
#   3. Tester depuis n'importe où :
#        cd /tmp && bookai --help
#
# Variables d'environnement supportées :
#   BOOKAI_PROJECT_ROOT : chemin absolu vers le repo bookai source.
#                         Défaut : déduit de l'emplacement de ce script
#                         (symlinks résolus), sinon ~/.config/bookai/project_root.
#
# Notes :
# - Ne nécessite PAS d'activation de venv ; `uv run` s'en charge.
# - Le répertoire courant (cwd) est préservé : `bookai init`, `bookai status`,
#   etc. opèrent toujours dans le répertoire d'invocation.
# - Tous les arguments sont passés en l'état à la CLI.

set -euo pipefail

# ---------------- localisation du repo ----------------
#
# Ordre de résolution :
#   1. BOOKAI_PROJECT_ROOT (variable d'environnement)
#   2. le dossier parent de ce script, symlinks résolus (scripts/ -> racine du repo)
#   3. le chemin écrit dans ~/.config/bookai/project_root
# Aucun chemin machine n'est codé en dur : le script est agnostique à l'endroit
# où le repo est cloné (Mac, Linux, ~/dev/..., ~/PROJET_INFO/...).

resolve_script_dir() {
    # Équivalent portable de `readlink -f` (absent du macOS de base, bash 3.2 OK).
    local src="${BASH_SOURCE[0]}" dir
    while [[ -L "$src" ]]; do
        dir=$(cd -P "$(dirname "$src")" && pwd)
        src=$(readlink "$src")
        [[ "$src" != /* ]] && src="$dir/$src"
    done
    cd -P "$(dirname "$src")" && pwd
}

is_bookai_repo() { [[ -f "$1/pyproject.toml" && -d "$1/src/bookai" ]]; }

BOOKAI_REPO="${BOOKAI_PROJECT_ROOT:-}"
if [[ -z "$BOOKAI_REPO" ]]; then
    BOOKAI_REPO="$(dirname "$(resolve_script_dir)")"
    if ! is_bookai_repo "$BOOKAI_REPO" && [[ -r "$HOME/.config/bookai/project_root" ]]; then
        BOOKAI_REPO="$(head -n 1 "$HOME/.config/bookai/project_root")"
        BOOKAI_REPO="${BOOKAI_REPO/#\~/$HOME}"
    fi
fi

if ! is_bookai_repo "$BOOKAI_REPO"; then
    echo "Erreur : repo bookai introuvable : $BOOKAI_REPO" >&2
    echo "Indiquer le repo : export BOOKAI_PROJECT_ROOT=/chemin/vers/bookai" >&2
    echo "ou installer le lanceur en symlink : ln -s /chemin/vers/bookai/scripts/bookai-launcher.sh ~/bin/bookai" >&2
    echo "ou écrire le chemin dans ~/.config/bookai/project_root" >&2
    exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "Erreur : 'uv' n'est pas installé." >&2
    echo "Installer : curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi

# --project pour pointer vers le repo, mais sans déplacer cwd
exec uv --project "$BOOKAI_REPO" run bookai "$@"
