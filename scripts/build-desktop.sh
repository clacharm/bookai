#!/usr/bin/env bash
# build-desktop.sh — construit l'application de bureau bookai (Tauri 2).
#
#   0. version de pyproject.toml recopiée partout (scripts/sync_version.py)
#   1. GUI React compilée → src/bookai/web/static (scripts/build-gui.sh)
#   2. backend Python en dossier (PyInstaller) → desktop/src-tauri/server/bookai-server/
#   3. tauri build → desktop/src-tauri/target/release/bundle/
#      Linux : appimage, deb, rpm — macOS : .app et .dmg (à lancer sur un Mac :
#      Tauri ne compile pas pour macOS depuis Linux).
#
# Prérequis Linux (Fedora) :
#   sudo dnf install webkit2gtk4.1-devel libappindicator-gtk3-devel librsvg2-devel patchelf rpm-build
# Prérequis macOS : xcode-select --install ; brew install node ; rustup ; uv.
#   Le sidecar embarque le provider macOS (pyobjc) si l'extra est installé : uv sync --extra macos
# Dans les deux cas : Rust (rustup), Node ≥ 20, uv. Voir desktop/README.md.
#
# Options : --skip-gui, --skip-sidecar (réutilise ce qui existe), --debug (tauri build --debug).
set -euo pipefail
REPO="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKIP_GUI=0 SKIP_SIDECAR=0 TAURI_ARGS=()
for a in "$@"; do
    case "$a" in
        --skip-gui) SKIP_GUI=1 ;;
        --skip-sidecar) SKIP_SIDECAR=1 ;;
        --debug) TAURI_ARGS+=(--debug) ;;
        *) echo "option inconnue : $a" >&2; exit 2 ;;
    esac
done

cd "$REPO"
echo "== 0/3 version (pyproject.toml -> interface, Tauri, Cargo)"
uv run python scripts/sync_version.py
if [[ $SKIP_GUI -eq 0 ]]; then
    echo "== 1/3 GUI"
    scripts/build-gui.sh
fi

TRIPLE="$(rustc -vV | sed -n 's/^host: //p')"
# Backend PyInstaller en dossier, embarqué dans les ressources de l'app (tauri.conf.json).
SERVER_DIR="$REPO/desktop/src-tauri/server/bookai-server"
if [[ $SKIP_SIDECAR -eq 0 ]]; then
    echo "== 2/3 backend PyInstaller ($TRIPLE)"
    if [[ "$(uname -s)" == "Darwin" ]]; then
        # --extra dev : sans lui, uv sync retirerait pytest, ruff, pre-commit… du venv
        # (le groupe « dev » ne contient que pyinstaller).
        uv sync --extra macos --extra dev --dev   # NSSpellChecker (pyobjc) dans le sidecar
    fi
    uv run pyinstaller --noconfirm --clean \
        --distpath desktop/sidecar/dist --workpath desktop/sidecar/build \
        desktop/sidecar/bookai-server.spec
    rm -rf "$SERVER_DIR"
    mkdir -p "$(dirname "$SERVER_DIR")"
    # -L : liens symboliques remplacés par leur cible (Python.framework, dylibs) : Tauri ne
    # copie pas les liens de dossier dans les ressources (« Not a directory »).
    cp -RL desktop/sidecar/dist/bookai-server "$SERVER_DIR"
fi
[[ -x "$SERVER_DIR/bookai-server" ]] || { echo "backend absent : $SERVER_DIR/bookai-server" >&2; exit 1; }

echo "== 3/3 tauri build"
cd "$REPO/desktop"
[[ -d node_modules ]] || npm ci
npx tauri build ${TAURI_ARGS[@]+"${TAURI_ARGS[@]}"}
echo
echo "Paquets :"
find src-tauri/target/*/bundle -maxdepth 2 \( -name '*.AppImage' -o -name '*.deb' -o -name '*.rpm' -o -name '*.dmg' -o -name '*.app' \) 2>/dev/null | sed 's/^/  /'
if [[ "$(uname -s)" == "Darwin" ]]; then
    echo
    echo "macOS : application non signée. Pour l'ouvrir sur une autre machine après copie :"
    echo "  xattr -dr com.apple.quarantine /Applications/bookai.app"
fi
