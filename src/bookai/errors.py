"""Hiérarchie d'exceptions bookai."""

from __future__ import annotations


class BookaiError(Exception):
    """Erreur de base bookai."""


class ConfigError(BookaiError):
    """book.toml introuvable ou invalide."""


class GitError(BookaiError):
    """Erreur Git (subprocess ou état)."""


class LatexCompileError(BookaiError):
    """Échec de compilation LaTeX."""


class ViewerError(BookaiError):
    """Pas de viewer PDF disponible."""


class LatexCorrectIntegrationError(BookaiError):
    """Erreur lors de la délégation à latex-correct."""
