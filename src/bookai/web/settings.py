"""Configuration du serveur web bookai."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def _default_cors_origins() -> list[str]:
    return [
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ]


@dataclass
class WebSettings:
    """Paramètres du serveur. Lisible/instanciable depuis la CLI `bookai serve`."""

    host: str = "127.0.0.1"
    port: int = 8030
    # Racine où chercher les projets bookai (chaque sous-dir contenant un book.toml)
    books_root: Path = field(default_factory=lambda: Path.home() / "Mes_Livres")
    # Origines CORS autorisées pour le dev (Vite tourne sur 5175 par défaut)
    cors_origins: list[str] = field(default_factory=_default_cors_origins)
    # Synchroniser le socle au démarrage (pull, clonage des projets manquants, inventaire) :
    # activé par `bookai serve`, jamais par les tests.
    auto_sync: bool = False

    def __post_init__(self) -> None:
        # Ajoute systématiquement l'origine local du serveur lui-même
        self_origins = [
            f"http://localhost:{self.port}",
            f"http://127.0.0.1:{self.port}",
        ]
        for origin in self_origins:
            if origin not in self.cors_origins:
                self.cors_origins.append(origin)
