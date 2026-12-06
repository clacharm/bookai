"""Traduction d'un projet Bookai (voir ``docs/plan_import_epub_traduction.md``).

``units`` découpe et protège le LaTeX, ``workspace`` range glossaire, style et
unités traduites dans ``traduction/<langue>/``, ``engine`` estime et traduit par
lots (modèles des Réglages IA), ``build`` produit la copie traduite du projet.
"""

from bookai.translation.workspace import TranslationError, Workspace

__all__ = ["TranslationError", "Workspace"]
