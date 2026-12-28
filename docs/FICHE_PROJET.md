---
nom: bookai
resume: Atelier local pour écrire, corriger, compiler, traduire et suivre des livres techniques LaTeX, en ligne de commande et dans une interface web.
categorie: application de bureau
etat: utilisé
niveau: 2
version: 1.8.1
prochaine_etape: Publier une version avec les changements de la section « Non publié » du CHANGELOG, puis remettre les tests en CI sur GitHub.
verifie_le: 2026-12-28
---

# bookai : fiche d'état

## À quoi il sert

Écrire des livres en LaTeX, seuls ou en collections de plusieurs tomes, sans envoyer le texte sur un service en ligne.
Le programme corrige, compile en PDF et en EPUB, importe un EPUB, traduit un livre, suit l'avancement de la rédaction
et gère les dépôts Git des livres.

Il ne remplace pas LaTeX : TeX Live doit être installé. La correction du texte est faite par
[latex-correct](https://github.com/clacharm/latex-correct). L'IA peut rester locale (Ollama) ; une API distante est
possible, après estimation et envoi explicite.

Pour les détails : [guide utilisateur](guide_utilisateur.md).

## Où il en est

**Fait** : version 1.8.1 publiée le 22 décembre 2026. Correction en trois modes, analyses, compilation PDF, liseuse et
EPUB, import EPUB, traduction, collections, avancement de la rédaction, lecteur, vue Git, application de bureau qui se
met à jour seule.

**En cours** : corrections et mode lecture pour tablette, déjà commités après la 1.8.1, décrits dans la section
« Non publié » du [CHANGELOG](../CHANGELOG.md).

**Reste à faire** : suite de l'import et de la traduction, listée dans
[plan_import_epub_traduction.md](plan_import_epub_traduction.md) (traduction en tâche de fond, bouton d'arrêt, mémoire de
traduction, index reconstruit à l'import).

## Technique

- Python 3.12 ou plus, FastAPI, Typer, Pydantic. Pas de base de données : fichiers du livre, `book.toml`, JSON.
- Interface : React 19, TypeScript, Vite, Tailwind 4.
- Bureau : Tauri 2, avec le serveur Python embarqué (PyInstaller).

| Dossier | Contenu |
|---|---|
| `src/bookai/` | moteur, commandes (`commands/`), API (`web/`), import EPUB, traduction |
| `frontend/` | interface web |
| `desktop/` | fenêtre native et paquets |
| `scripts/`, `tests/` | contrôles, construction, publication, tests |

## Lancer et tester

```bash
uv sync && scripts/build-gui.sh && uv run bookai serve --open   # http://127.0.0.1:8030
scripts/ci.sh                                                   # tous les contrôles, comme avant un push
```

En développement, cloner aussi `latex-correct` à côté de ce dépôt.

## Dépôts et mise en service

- `origin` (GitHub, public) : dépôt principal, branche `main`, versions étiquetées `v*`.
- `forge` (GitLab de l'université) : copie, au même commit que `origin` au dernier relevé local.
- `archive` (GitHub, privé) : historique d'avant la première version publique.

Rien n'est hébergé : l'application s'installe sur le poste. Les paquets sont joints aux
[versions GitHub](https://github.com/clacharm/bookai/releases). Les paquets Linux sont construits par GitHub Actions à
chaque étiquette ; le paquet Mac par `scripts/release.sh`.

## Documents

| Document | Présent |
|---|---|
| README | oui, [README.md](../README.md) |
| CHANGELOG | oui, [CHANGELOG.md](../CHANGELOG.md) |
| CONTRIBUTING | oui, [CONTRIBUTING.md](../CONTRIBUTING.md) |
| LICENSE | oui, AGPL v3 ou ultérieure, [LICENSE](../LICENSE) ; MIT jusqu'à la 1.8.1 |
| Feuille de route | oui, [ROADMAP.md](../ROADMAP.md) |
| Spécifications | oui, [fonctionnelle](spec_fonctionnelle.md) et [technique](spec_technique.md) |

## Points à surveiller

- La CI de GitHub ne fait que construire les paquets Linux. Les contrôles et les tests sont décrits dans
  `.gitlab-ci.yml` et joués sur le poste avant chaque push.
- gitleaks n'est ni dans pre-commit ni en CI, alors que le dépôt est public. L'application Mac n'a qu'une signature locale (ad hoc).

## Historique de la fiche

- 2026-12-28 : création.
