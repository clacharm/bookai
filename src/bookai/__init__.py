"""bookai : plateforme locale d'écriture de livres techniques."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

# Source de vérité unique : la version déclarée dans pyproject.toml, lue via
# les métadonnées du paquet installé. Évite toute dérive d'un __version__ codé en dur.
try:
    __version__ = _pkg_version("bookai")
except PackageNotFoundError:  # paquet non installé (exécution depuis les sources brutes)
    __version__ = "0.0.0"
