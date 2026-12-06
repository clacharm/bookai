#!/usr/bin/env bash
#
# bookai-gui.sh — Lance la GUI bookai (backend FastAPI + frontend Vite)
# avec un mini shell interactif pour relancer / arreter sans quitter.
#
# Variables d'environnement :
#   BOOKAI_PORT          port backend (defaut 8030)
#   FRONTEND_PORT        port frontend (defaut 5175)
#   BOOKS_ROOT           racine projets (defaut ~/Mes_Livres)
#   NO_OPEN=1            ne pas ouvrir le navigateur au demarrage
#   OPEN_DELAY           secondes avant d'ouvrir le browser (defaut 5)
#   BOOKAI_PROJECT_ROOT  chemin du repo bookai (defaut : deduit de l'emplacement
#                        de ce script, symlinks resolus ; sinon
#                        ~/.config/bookai/project_root)
#
# Commandes interactives (taper la lettre, pas d'Enter requis) :
#   r  relance les deux (back + front)
#   b  relance le backend seul
#   f  relance le frontend seul
#   o  ouvre le navigateur
#   s  status (ports occupes ou non)
#   h  aide
#   q  quitter proprement (ou Ctrl-C)

set -u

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

BOOKAI_PORT="${BOOKAI_PORT:-8030}"
FRONTEND_PORT="${FRONTEND_PORT:-5175}"
BOOKS_ROOT="${BOOKS_ROOT:-$HOME/Mes_Livres}"
OPEN_DELAY="${OPEN_DELAY:-5}"

# Couleurs (vides si pas en TTY)
if [[ -t 1 ]]; then
    C_GREEN=$'\033[32m'
    C_RED=$'\033[31m'
    C_YELLOW=$'\033[33m'
    C_DIM=$'\033[2m'
    C_BOLD=$'\033[1m'
    C_RESET=$'\033[0m'
else
    C_GREEN=""; C_RED=""; C_YELLOW=""; C_DIM=""; C_BOLD=""; C_RESET=""
fi

# ---------------- helpers ----------------

kill_port() {
    local port=$1
    local pids
    pids=$(lsof -t -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
    if [[ -n "$pids" ]]; then
        # shellcheck disable=SC2086
        kill $pids 2>/dev/null || true
        sleep 0.3
        pids=$(lsof -t -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
        # shellcheck disable=SC2086
        [[ -n "$pids" ]] && kill -9 $pids 2>/dev/null || true
    fi
}

start_backend() {
    echo "${C_DIM}[backend]${C_RESET}  demarrage sur :${BOOKAI_PORT}..."
    ( cd "$BOOKAI_REPO" && exec uv run bookai serve --port "$BOOKAI_PORT" --root "$BOOKS_ROOT" ) &
}

start_frontend() {
    echo "${C_DIM}[frontend]${C_RESET} demarrage sur :${FRONTEND_PORT}..."
    ( cd "$BOOKAI_REPO/frontend" && exec npx vite --port "$FRONTEND_PORT" ) &
}

restart_backend() {
    kill_port "$BOOKAI_PORT"
    start_backend
    echo "${C_GREEN}[backend]${C_RESET}  relance."
}

restart_frontend() {
    kill_port "$FRONTEND_PORT"
    start_frontend
    echo "${C_GREEN}[frontend]${C_RESET} relance."
}

restart_all() {
    echo "${C_YELLOW}--- redemarrage complet ---${C_RESET}"
    kill_port "$BOOKAI_PORT"
    kill_port "$FRONTEND_PORT"
    start_backend
    start_frontend
    echo "${C_GREEN}--- relance OK ---${C_RESET}"
}

show_status() {
    echo ""
    echo "${C_BOLD}Status :${C_RESET}"
    local pids
    for label_port in "backend :$BOOKAI_PORT" "frontend:$FRONTEND_PORT"; do
        local label=${label_port%:*}
        local port=${label_port#*:}
        pids=$(lsof -t -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
        if [[ -n "$pids" ]]; then
            # shellcheck disable=SC2086
            echo "  ${C_GREEN}●${C_RESET} $label port $port  PID(s): $(echo $pids | tr '\n' ' ')"
        else
            echo "  ${C_RED}○${C_RESET} $label port $port  arrete"
        fi
    done
    echo ""
}

show_help() {
    cat <<EOF

${C_BOLD}Commandes :${C_RESET}
  ${C_GREEN}r${C_RESET}  relance les deux (back + front)
  ${C_GREEN}b${C_RESET}  relance le backend seul
  ${C_GREEN}f${C_RESET}  relance le frontend seul
  ${C_GREEN}o${C_RESET}  ouvre le navigateur
  ${C_GREEN}s${C_RESET}  status
  ${C_GREEN}h${C_RESET}  cette aide
  ${C_GREEN}q${C_RESET}  quitter (ou Ctrl-C)

EOF
}

open_browser() {
    if [[ "$(uname)" == "Darwin" ]]; then
        open "http://localhost:$FRONTEND_PORT" 2>/dev/null || true
    elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open "http://localhost:$FRONTEND_PORT" 2>/dev/null || true
    fi
}

# ---------------- cleanup ----------------

cleanup() {
    echo ""
    echo "${C_DIM}Arret en cours...${C_RESET}"
    kill_port "$BOOKAI_PORT"
    kill_port "$FRONTEND_PORT"
    pkill -P $$ 2>/dev/null || true
}
trap 'cleanup; exit 0' INT TERM
trap cleanup EXIT

# ---------------- pre-checks ----------------

if ! is_bookai_repo "$BOOKAI_REPO"; then
    echo "${C_RED}[bookai-gui]${C_RESET} Repo bookai introuvable : $BOOKAI_REPO" >&2
    echo "Indiquer le repo : export BOOKAI_PROJECT_ROOT=/chemin/vers/bookai" >&2
    echo "ou installer le lanceur en symlink : ln -s /chemin/vers/bookai/scripts/bookai-gui.sh ~/bin/bookai-gui" >&2
    echo "ou écrire le chemin dans ~/.config/bookai/project_root" >&2
    exit 1
fi
command -v uv  >/dev/null 2>&1 || { echo "${C_RED}[bookai-gui]${C_RESET} uv non installe." >&2; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "${C_RED}[bookai-gui]${C_RESET} npm non installe." >&2; exit 1; }

if [[ ! -d "$BOOKAI_REPO/frontend/node_modules" ]]; then
    echo "${C_DIM}[bookai-gui]${C_RESET} Installation des deps frontend (premiere fois)..."
    ( cd "$BOOKAI_REPO/frontend" && npm install --silent )
fi

# ---------------- lancement initial ----------------

echo ""
echo "${C_GREEN}=== bookai GUI ===${C_RESET}"
echo "  Backend  : ${C_GREEN}http://localhost:$BOOKAI_PORT${C_RESET}"
echo "  Frontend : ${C_GREEN}http://localhost:$FRONTEND_PORT${C_RESET}"
echo "  Books    : $BOOKS_ROOT"
echo "  Repo     : $BOOKAI_REPO"
echo ""
echo "${C_DIM}Cold start : quelques secondes (uv + npm).${C_RESET}"

start_backend
start_frontend

# Ouvre le browser apres delai (laisse Vite afficher son ready banner)
(
    sleep "$OPEN_DELAY"
    [[ "${NO_OPEN:-}" != "1" ]] && open_browser
) &

show_help

# ---------------- boucle interactive ----------------

# Si stdin n'est pas un TTY (script lance en arriere-plan ou via pipe),
# on retombe sur le comportement historique : on attend les enfants.
if [[ ! -t 0 ]]; then
    wait
    exit 0
fi

while true; do
    printf "${C_BOLD}bookai-gui>${C_RESET} "
    # -n 1 : un seul caractere, -s : ne pas l'echoer (on l'affiche ensuite)
    if ! IFS= read -r -n 1 -s key; then
        # stdin clos (Ctrl-D)
        echo ""
        break
    fi
    if [[ -n "$key" ]]; then echo "$key"; else echo ""; fi
    case "$key" in
        r|R) restart_all ;;
        b|B) restart_backend ;;
        f|F) restart_frontend ;;
        o|O) open_browser; echo "${C_DIM}navigateur ouvert${C_RESET}" ;;
        s|S) show_status ;;
        h|H|"?") show_help ;;
        q|Q) break ;;
        "") ;;  # Enter seul : juste un nouveau prompt
        *) echo "${C_DIM}commande inconnue : '$key' (h pour l'aide)${C_RESET}" ;;
    esac
done
