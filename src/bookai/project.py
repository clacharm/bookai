"""Modèle BookaiProject."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from bookai.config import BookaiConfig, load_book_toml


@dataclass(frozen=True)
class BookaiProject:
    root: Path
    config: BookaiConfig

    @classmethod
    def from_root(cls, root: Path) -> BookaiProject:
        """Charge un projet bookai depuis sa racine.

        La racine doit contenir un book.toml.
        """
        return cls(root=root.resolve(), config=load_book_toml(root / "book.toml"))

    @property
    def main_tex(self) -> Path:
        """Chemin absolu du fichier .tex principal."""
        return self.root / self.config.latex.main
