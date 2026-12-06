"""Liste des sous-répertoires créés par `bookai init`."""

from __future__ import annotations

# Sous-répertoires de premier niveau (cf. spec_fonctionnelle.md §4).
# Note : la spec mentionne "14 sous-répertoires" — on en a quelques-uns
# supplémentaires car on éclate sources/chapitres et reports/{correction,compilation}.
PROJECT_DIRS: list[str] = [
    "specs",
    "prompts",
    "editorial",
    "architecture",
    "sources",
    "sources/chapitres",
    "models",
    "assets",
    "build",
    "reports",
    "reports/correction",
    "reports/compilation",
    "memory",
    "exports",
    "workspace",
]
