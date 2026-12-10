# bookai desktop (Tauri 2)

Une fenêtre native qui embarque le backend Python de bookai. Au lancement,
l'application démarre `bookai-server serve --port <libre> --root ~/Mes_Livres`
(PyInstaller en dossier, livré dans les ressources de l'app : rien à décompresser
au lancement), attend que le port réponde, puis affiche `http://127.0.0.1:<port>/` :
le backend sert l'API **et** la GUI React compilée (`src/bookai/web/static`). À la
fermeture, le backend est arrêté.

La sortie du backend est écrite dans `serveur.log` : `~/Library/Logs/bookai/` sous
macOS, `~/.local/state/bookai/` sous Linux (le lancement précédent reste dans
`serveur.log.1`). C'est le premier fichier à lire quand l'app reste sur la page
d'attente. Un backend qui s'arrête avant d'être prêt est relancé une fois, sur un
autre port ; au second échec, la page d'attente affiche l'erreur et la fin du journal.

```
desktop/
├── ui/index.html          page d'attente (spinner) affichée avant le backend
├── sidecar/
│   ├── entry.py           point d'entrée = commande `bookai`
│   └── bookai-server.spec spec PyInstaller (un dossier, GUI embarquée)
├── src-tauri/
│   ├── src/lib.rs         port libre, backend, journal, relance, navigation, arrêt
│   ├── tauri.conf.json    fenêtre, bundles (AppImage, deb, rpm, dmg), ressources
│   ├── server/            backend copié par build-desktop.sh (non versionné)
│   ├── capabilities/      aucune API Tauri exposée au JS
│   └── icons/             générées par `npx tauri icon ../icon.png`
└── icon.svg / icon.png    source de l'icône
```

## Ce qui reste externe

LaTeX (`latexmk`, `pdflatex`…), `hunspell` + dictionnaires, Java (LanguageTool
est téléchargé au premier usage dans `~/.cache/language_tool_python`), `git`,
`gh`/`glab`, Ollama. Les paquets deb/rpm déclarent `latexmk` et `hunspell-fr`.

## Prérequis de construction (Fedora)

```bash
sudo dnf install webkit2gtk4.1-devel libappindicator-gtk3-devel librsvg2-devel patchelf rpm-build
# Rust : https://rustup.rs — Node ≥ 20 — uv
```

Debian/Ubuntu : `libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev patchelf`.

## Prérequis de construction (macOS)

Tauri ne compile pas pour macOS depuis Linux : le binaire Mac se construit
**sur le Mac**, avec le même script.

```bash
xcode-select --install                                   # compilateur, codesign
brew install node                                        # Node ≥ 20
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh   # Rust
curl -LsSf https://astral.sh/uv/install.sh | sh          # uv
cd ~/PROJET_INFO/bookai && git pull && uv sync --extra macos --dev
scripts/build-desktop.sh                                 # → .app et .dmg
```

Résultat dans `desktop/src-tauri/target/release/bundle/macos/bookai.app` et
`…/bundle/dmg/bookai_<version>_<arch>.dmg` (arm64 sur Apple Silicon). Le
sidecar embarque le provider NSSpellChecker (`pyobjc`). L'application n'est pas
signée : sur la machine où elle est construite elle s'ouvre directement ;
copiée ailleurs, retirer la quarantaine (`xattr -dr com.apple.quarantine
bookai.app`) ou autoriser dans Réglages Système → Confidentialité et sécurité.

## Construire

```bash
scripts/build-desktop.sh                              # GUI + sidecar + tauri build
scripts/build-desktop.sh --skip-gui --skip-sidecar    # ne refaire que la coquille Rust
```

Les bundles produits dépendent de la plateforme (`"targets": "all"`) : AppImage,
deb et rpm sous Linux ; `.app` et `.dmg` sous macOS.

Résultat dans `desktop/src-tauri/target/release/bundle/`. Pour développer la
coquille seule : `cd desktop && npx tauri dev` (le sidecar doit exister dans
`src-tauri/binaries/`, construit une première fois par le script).

Taille des bundles (v0.16) : AppImage ≈ 145 Mo (WebKitGTK inclus), deb et
rpm ≈ 37 Mo (le sidecar Python représente l'essentiel).

## Variables d'environnement

- `BOOKS_ROOT` : racine des livres (défaut `~/Mes_Livres`).
- `BOOKAI_PORT` : forcer le port du backend (défaut : port libre).
- `WEBKIT_DISABLE_DMABUF_RENDERER` : forcée à `1` sous Linux si absente.
  Sans cela, WebKitGTK plante à l'ouverture sous Wayland avec les pilotes
  NVIDIA (« Error 71 dispatching to Wayland display »). Mettre `0` pour
  réactiver le rendu DMA-BUF sur une machine où il fonctionne.

## Arrêt du backend

À la fermeture de la fenêtre, Tauri tue le sidecar (`RunEvent::Exit`). Si
l'app meurt sans passer par là (SIGTERM, plantage), le backend se termine
seul : `entry.py` surveille son parent direct (l'amorce PyInstaller) et le
pid de l'app, transmis dans `BOOKAI_PARENT_PID`, et s'envoie SIGTERM dès que
l'un des deux disparaît. `BOOKAI_NO_PARENT_WATCH=1` désactive ce garde-fou
(pour lancer `bookai-server` à la main depuis un shell).

## Sans Tauri : la GUI servie par `bookai serve`

Depuis la v0.16, `bookai serve` sert aussi la GUI compilée quand
`src/bookai/web/static` (ou `frontend/dist`) existe : `scripts/build-gui.sh`
puis `bookai serve --open`. Dans Chrome/Chromium, « Installer comme
application » donne une fenêtre dédiée sans barre d'adresse.
