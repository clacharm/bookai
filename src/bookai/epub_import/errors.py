"""Erreurs de l'import EPUB (messages en français, montrés tels quels)."""

from __future__ import annotations


class EpubImportError(Exception):
    """L'EPUB ne peut pas être importé : message lisible par l'auteur."""
