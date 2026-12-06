#!/usr/bin/env bash
# build-gui.sh — compile le frontend et le copie dans src/bookai/web/static/
# pour que `bookai serve` (et l'app desktop) servent la GUI sans Vite.
set -euo pipefail
REPO="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO/frontend"
[[ -d node_modules ]] || npm ci
npm run build
rm -rf "$REPO/src/bookai/web/static"
cp -r dist "$REPO/src/bookai/web/static"
echo "GUI copiée dans src/bookai/web/static ($(du -sh "$REPO/src/bookai/web/static" | cut -f1))"
