"""Modèles Pydantic pour book.toml."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from bookai.errors import ConfigError


class ProjectMeta(BaseModel):
    name: str
    type: Literal["single-book", "collection"] = "single-book"
    language: str = "fr"
    author: str | None = None
    license: str | None = None
    subtitle: str | None = None
    year: int | None = None


class VolumeConfig(BaseModel):
    """Tome d'un projet multi-volume : ``{ dir = "tome-1", volume = 1, epub_main = "livre_texte.tex" }``.

    ``volume`` : rang du tome dans sa série (None : ancienne déclaration par simple nom de
    dossier, rang encore deviné). ``epub_main`` : source en texte de l'EPUB du tome, relative
    à son dossier, quand son document principal assemble des PDF. ``title``/``subtitle`` :
    titre du tome quand son .tex ne le donne pas lisiblement (titre construit par macro).
    """

    dir: str
    volume: int | None = Field(default=None, ge=0)
    epub_main: str | None = None
    title: str | None = None
    subtitle: str | None = None
    # Version étudiant du tome (PDF relatif au dossier du tome, tâche [tasks] qui le produit)
    student_pdf: str | None = None
    student_task: str | None = None

    @field_validator("dir", "epub_main", "student_pdf")
    @classmethod
    def _relative(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parts = Path(value).parts
        if not value.strip() or Path(value).is_absolute() or ".." in parts:
            raise ValueError(f"chemin relatif attendu : {value!r}")
        return value


class StructureConfig(BaseModel):
    mode: Literal["mono-volume", "multi-volume"] = "mono-volume"
    # Tomes : tables { dir, volume, epub_main } ; un simple nom de dossier reste lu (transition).
    volumes: list[VolumeConfig] = Field(default_factory=list)

    @field_validator("volumes", mode="before")
    @classmethod
    def _legacy_names(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [{"dir": v} if isinstance(v, str) else v for v in value]
        return value

    @property
    def volume_dirs(self) -> list[str]:
        return [v.dir for v in self.volumes]

    def volume(self, directory: str) -> VolumeConfig | None:
        return next((v for v in self.volumes if v.dir == directory), None)


class FormatsConfig(BaseModel):
    primary: Literal["latex", "markdown"] = "latex"
    secondary: list[str] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=lambda: ["pdf"])


class VariantConfig(BaseModel):
    """Version d'un document (ex. étudiant / enseignant).

    Le PDF s'appelle ``<nom><suffix>.pdf`` ; ``preamble`` est du code TeX placé
    avant ``\\input`` du document (ex. ``\\PassOptionsToPackage{corrige}{lpmve}``).
    """

    name: str
    label: str | None = None
    suffix: str = ""
    preamble: str = ""

    @field_validator("name", "suffix")
    @classmethod
    def _safe(cls, value: str) -> str:
        if not all(c.isalnum() or c in "_-." for c in value) or value.startswith("."):
            raise ValueError(f"caractères non autorisés : {value!r}")
        return value


class LatexConfig(BaseModel):
    main: str = "sources/main.tex"
    compiler: str = "latexmk"
    command: str = "latexmk -pdf -interaction=nonstopmode"
    # Timeout (secondes) d'une compilation. Un gros livre compile a froid
    # (aux/biber a reconstruire) peut depasser largement 300 s ; le process
    # tue en plein vol laissait des aux partiels (symptome : « ca finit par
    # passer en recliquant »). Ajustable par livre dans book.toml [latex].
    timeout: int = 600
    # Dossiers (relatifs au projet) ajoutés à TEXINPUTS, récursivement : un style
    # placé à la racine (ex. lpmve.sty) devient visible depuis tous les sous-dossiers.
    texinputs: list[str] = Field(default_factory=list)
    # Fichiers .tex (relatifs au projet) compilés AVANT le main, avec la même commande :
    # un document « complet » qui assemble leurs PDF (\includepdf) en dépend.
    prebuild: list[str] = Field(default_factory=list)
    # Source de l'EPUB quand le main assemble des PDF (\includepdf) : une version en texte
    # du même document (ex. fascicule_complet_texte.tex), relative au projet.
    epub_main: str | None = None
    # Autres versions du document principal (ex. enseignant, avec les corrigés) :
    # ``[[latex.versions]] name = "enseignant", label = "Enseignant",
    # preamble = "\\PassOptionsToPackage{corrections}{livre-fascicule}"``. Chacune
    # se compile par un wrapper (préambule puis \input du main) ; son PDF s'appelle
    # ``<titre> (<label>).pdf``. Sans versions, les boutons de l'interface sont grisés.
    versions: list[VariantConfig] = Field(default_factory=list)

    @field_validator("versions")
    @classmethod
    def _versions_uniques(cls, value: list[VariantConfig]) -> list[VariantConfig]:
        noms = [v.name for v in value]
        reserves = {"standard", "ereader", "epub", "toutes"}
        if len(set(noms)) != len(noms) or reserves & set(noms):
            raise ValueError(f"noms de versions en double ou réservés ({', '.join(sorted(reserves))}) : {noms}")
        return value


class DocumentsConfig(BaseModel):
    """Projet « recueil de documents autonomes » (supports de cours, fiches...)."""

    include: list[str] = Field(default_factory=lambda: ["**/*.tex"])
    exclude: list[str] = Field(default_factory=list)
    variants: list[VariantConfig] = Field(default_factory=list)
    # Motifs de noms de fichiers auxquels s'appliquent les versions ; les autres
    # documents produisent un seul PDF (<nom>.pdf).
    variants_apply: list[str] = Field(default_factory=lambda: ["*"])


class LibraryConfig(BaseModel):
    """Présentation du livre dans la bibliothèque ([library] du book.toml)."""

    keywords: list[str] = Field(default_factory=list)
    # Image de couverture (relative au projet) ; sinon figures/couverture.* puis page 1 du PDF
    cover: str | None = None
    # Couleur de la tranche (#RRGGBB) ; sinon colPrincipal de livre-couleur.sty
    color: str | None = None
    # Titre affiché (bibliothèque, nom des PDF) ; sinon lu dans le .tex principal
    title: str | None = None
    # Type de document (rangement de la bibliothèque) ; sinon déduit du .tex principal
    kind: Literal["livre", "fascicule", "article", "autre"] | None = None
    # Collection (série de tomes) et rang du livre dans cette collection
    collection: str | None = None
    volume: int | None = Field(default=None, ge=0)
    # Mot du rang (« Tome » par défaut, « Volume », « Livre »…)
    volume_word: str | None = None
    # Dossier de la série sur disque (vaut pour toute la série) ; sinon dérivé du nom de la série
    series_dir: str | None = None
    # Collection mère d'une sous-collection (« Mathématiques » pour « Algèbre ») et son dossier
    parent_collection: str | None = None
    parent_dir: str | None = None
    # Rang de la sous-collection dans sa collection mère (ordre de la bibliothèque) ; sinon alphabétique
    collection_rank: int | None = Field(default=None, ge=0)
    # Version étudiant du volume relié : PDF (relatif au projet) et tâche [tasks] qui le produit
    student_pdf: str | None = None
    student_task: str | None = None

    @field_validator("student_pdf")
    @classmethod
    def _student_relative(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or Path(value).is_absolute() or ".." in Path(value).parts):
            raise ValueError(f"chemin relatif attendu : {value!r}")
        return value

    @field_validator("series_dir", "parent_dir")
    @classmethod
    def _series_dir(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.\-]*", value):
            raise ValueError(f"nom de dossier simple attendu (lettres, chiffres, _ . -) : {value!r}")
        return value

    @field_validator("volume_word")
    @classmethod
    def _word(cls, value: str | None) -> str | None:
        return " ".join(value.split()) or None if value is not None else None

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, value: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for kw in value:
            kw = " ".join(kw.split())
            if kw:
                seen.setdefault(kw.casefold(), kw)
        return list(seen.values())


class GitConfig(BaseModel):
    require_clean_before_ai_changes: bool = True
    require_commit_message: bool = True
    remote: str = "origin"
    main_branch: str = "main"
    # Surcharges des réglages Git globaux de bookai (None : réglage global)
    provider: Literal["github", "gitlab"] | None = None
    owner: str | None = None  # compte/organisation GitHub ou espace GitLab
    repo_name: str | None = None
    visibility: Literal["private", "internal", "public"] | None = None


class AILLMConfig(BaseModel):
    default: Literal["local", "remote", "none"] = "local"
    local_backend: str | None = "ollama"
    local_model: str | None = None
    remote_enabled: bool = False


class CorrectionConfig(BaseModel):
    default_providers: list[str] = Field(default_factory=lambda: ["languagetool"])
    mode: Literal["orthographe", "style-leger"] = "orthographe"
    interactive: bool = True


class TranslationConfig(BaseModel):
    """Traduction du livre dans le même projet (``[[translations]]`` du book.toml, tenu à jour par bookai).

    Sources traduites dans ``traduction/<lang>/`` (même arborescence que l'original),
    document principal ``<main>-<lang>.tex`` à côté de l'original, PDF ``<main>-<lang>.pdf``.
    ``untranslated`` : marque des paragraphes pas encore traduits, laissés dans la langue
    d'origine (``couleur`` : texte en orange ; ``marge`` : « VO » en marge ; ``aucun``).
    """

    lang: str
    main: str
    pdf: str | None = None
    models: list[str] = Field(default_factory=list)
    updated: str | None = None
    translated: int = 0
    total: int = 0
    untranslated: Literal["couleur", "marge", "aucun"] = "couleur"
    # Titre publié de la traduction (source unique) ; sinon lu dans le document traduit
    title: str | None = None
    subtitle: str | None = None
    # Série traduite : nom et mot du rang (sinon ceux de l'original)
    collection: str | None = None
    volume_word: str | None = None


class BookaiConfig(BaseModel):
    project: ProjectMeta
    structure: StructureConfig = Field(default_factory=StructureConfig)
    formats: FormatsConfig = Field(default_factory=FormatsConfig)
    latex: LatexConfig = Field(default_factory=LatexConfig)
    git: GitConfig = Field(default_factory=GitConfig)
    ai: dict[str, AILLMConfig] = Field(default_factory=dict)  # supporte [ai.llm]
    correction: CorrectionConfig = Field(default_factory=CorrectionConfig)
    # Métadonnées libres du format fascicule ([meta] : type, public, ects...)
    meta: dict[str, Any] = Field(default_factory=dict)
    documents: DocumentsConfig | None = None
    library: LibraryConfig = Field(default_factory=LibraryConfig)
    # Commandes du projet lancées depuis bookai à la racine (ex. assembler les fascicules)
    tasks: dict[str, str] = Field(default_factory=dict)
    # Traductions du livre dans ce projet (livre-fr.tex → livre-fr.pdf)
    translations: list[TranslationConfig] = Field(default_factory=list)


def _normalize(data: dict[str, Any], path: Path) -> dict[str, Any]:
    """Ramène les deux formats de book.toml au format bookai.

    - format bookai : section ``[project]`` (name, type, language, author...) ;
    - format fascicule : section ``[book]`` (title, subtitle, authors, year,
      language), utilisé par les fascicules pédagogiques.

    ``[project]`` l'emporte si les deux sont présents. Le fichier n'est jamais
    réécrit : la conversion n'existe qu'en mémoire.
    """
    if "project" in data:
        return data
    book = data.get("book")
    if not isinstance(book, dict):
        raise ConfigError(f"book.toml sans section [project] ni [book] : {path}")
    authors = book.get("authors")
    project: dict[str, Any] = {
        "name": book.get("title") or path.parent.name,
        "language": book.get("language", "fr"),
        "author": ", ".join(authors) if isinstance(authors, list) else book.get("author"),
        "subtitle": book.get("subtitle"),
        "year": book.get("year"),
        "license": book.get("license"),
    }
    return {**data, "project": {k: v for k, v in project.items() if v is not None}}


def load_book_toml(path: Path) -> BookaiConfig:
    """Charge et valide un book.toml (format bookai ou format fascicule).

    Raises:
        ConfigError : si le fichier est introuvable ou invalide.
    """
    if not path.is_file():
        raise ConfigError(f"book.toml introuvable : {path}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"book.toml invalide : {exc}") from exc
    try:
        return BookaiConfig.model_validate(_normalize(data, path))
    except ValidationError as exc:
        raise ConfigError(f"book.toml validation : {exc}") from exc
