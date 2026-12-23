"""Modèles Pydantic v2 pour les réponses API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    bookai_version: str
    latex_correct_version: str | None
    books_export: bool = False  # l'app Livres (macOS) peut recevoir les PDF


class VolumeInfo(BaseModel):
    name: str
    tex_count: int
    present: bool


class GitInfo(BaseModel):
    initialized: bool
    branch: str | None = None
    has_commits: bool = False
    n_modified: int = 0
    # Écart avec la branche suivie (sans réseau) : None = pas de branche suivie
    ahead: int | None = None
    behind: int | None = None
    has_remote: bool = False


class CompileInfo(BaseModel):
    last_log: str | None = None  # nom du dernier .log
    last_modified: datetime | None = None


class TomeProgressInfo(BaseModel):
    """Nombre de chapitres par statut d'un livre ou d'un tome (``tome`` vide : livre seul)."""

    tome: str = ""
    vide: int = 0
    squelette: int = 0
    ecrit: int = 0
    relu: int = 0
    declared: bool = False  # specs/avancement.json (sinon : estimé)
    problems: list[str] = []  # chapitres écartés du fichier, ou fichier illisible


class ProgressInfo(BaseModel):
    """Avancement de la rédaction : part de chaque statut (somme 1, chaque tome pèse autant)."""

    vide: float
    squelette: float
    ecrit: float
    relu: float
    tomes: list[TomeProgressInfo]


class ProjectSummary(BaseModel):
    """Vue compacte pour la liste."""

    slug: str  # chemin relatif à books_root, segments joints par `~` (vhdlia, Pedagogie~robotique_but2)
    group: str | None = None  # dossier de regroupement (Pedagogie) ou None à la racine
    name: str  # titre réel du livre (lu dans le .tex), sinon cfg.project.name
    type: str  # single-book ou collection
    language: str
    n_tex: int
    n_volumes: int
    git_branch: str | None
    git_dirty: int
    # Commits non poussés (None : pas de branche suivie) ; présence d'un distant
    git_ahead: int | None = None
    git_behind: int | None = None
    git_has_remote: bool = False
    # Série du projet (vue Projets regroupée par collection et sous-collection)
    collection: str | None = None
    parent_collection: str | None = None
    collection_rank: int | None = None
    volume: int | None = None
    # Avancement de la rédaction (None : aucun chapitre connu)
    progress: ProgressInfo | None = None


class VersionInfo(BaseModel):
    """Une version du document principal ([[latex.versions]] du book.toml)."""

    name: str
    label: str


class TranslationInfo(BaseModel):
    """Traduction du livre dans le projet ([[translations]] du book.toml)."""

    lang: str
    main: str
    pdf: str | None = None
    pdf_exists: bool = False
    models: list[str] = Field(default_factory=list)
    updated: str | None = None
    translated: int = 0
    total: int = 0


class ProjectDetail(BaseModel):
    """Vue détaillée d'un projet."""

    slug: str
    group: str | None = None
    root: str  # chemin absolu
    name: str
    type: str
    language: str
    main: str
    mode: str  # mono-volume | multi-volume
    volumes: list[VolumeInfo] = Field(default_factory=list)
    git: GitInfo
    n_tex: int
    compile: CompileInfo
    book_toml_raw: str  # contenu raw du book.toml pour debug
    # Projet « recueil de documents » ([documents] dans book.toml) : page Documents
    documents_enabled: bool = False
    # Autres versions du document principal ([[latex.versions]]) : boutons de compilation
    versions: list[VersionInfo] = Field(default_factory=list)
    # PDF du document principal (relatif au projet) s'il existe, et traductions du livre
    pdf: str | None = None
    progress: ProgressInfo | None = None
    translations: list[TranslationInfo] = Field(default_factory=list)


class CompileRequest(BaseModel):
    tome: str | None = None
    clean: bool = False
    # L1 (v0.13) : 'standard' ou 'ereader' (liseuse : option ereader de
    # livre-commun.sty, palette N&B, polices epaisses) ; 'epub' (EPUB 3 via
    # tex4ebook, post-correction et EPUBCheck).
    variant: str = "standard"
    # Compiler aussi chaque traduction déclarée ([[translations]]) : livre-<langue>.pdf
    translations: bool = False


class EpubCheckMessageModel(BaseModel):
    severity: str  # FATAL | ERROR | WARNING
    id: str
    message: str
    location: str | None = None


class EpubCheckReportModel(BaseModel):
    """Rapport EPUBCheck (W3C) d'un export EPUB."""

    valid: bool
    fatals: int
    errors: int
    warnings: int
    messages: list[EpubCheckMessageModel] = Field(default_factory=list)


class CompileResponse(BaseModel):
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str
    # L1 : chemin du PDF produit, relatif a la racine du projet.
    pdf_path: str | None = None
    # Variante 'epub' : EPUB produit (relatif au projet) et rapport EPUBCheck
    # (None si EPUBCheck/Java indisponibles).
    epub_path: str | None = None
    epubcheck: EpubCheckReportModel | None = None
    # Traductions compilées à la demande (translations=true) : langue, PDF, succès, fin du log
    translations: list[dict[str, Any]] = Field(default_factory=list)


class CompileChapterRequest(BaseModel):
    """v0.9 : preview d'un chapitre isole."""

    # chemin relatif au projet (ex: 'tome-1/chapitres/chapitre-01.tex')
    # ou absolu si l'appelant prefere
    chapter: str
    tome: str | None = None  # pour les multi-volumes (selectionne le main.tex)
    variant: str = "standard"  # L1 : 'standard' | 'ereader'


class CompileChapterResponse(BaseModel):
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str
    # URL du PDF preview (relative au backend, servable via /api/projects/{slug}/files/.../raw)
    pdf_url: str | None
    wrapper_relpath: str  # nom du wrapper genere, pour le debug


class TexFileInfo(BaseModel):
    """Métadonnées d'un fichier .tex listé."""

    path: str  # relatif à la racine du projet
    size: int  # octets
    lines: int


class TexFilesResponse(BaseModel):
    files: list[TexFileInfo] = Field(default_factory=list)


class DocumentVariantModel(BaseModel):
    name: str
    label: str


class DocumentOutputModel(BaseModel):
    name: str | None  # version (None : document sans version)
    label: str | None
    pdf_path: str
    exists: bool
    up_to_date: bool


class DocumentModel(BaseModel):
    path: str
    group: str
    outputs: list[DocumentOutputModel]


class DocumentsResponse(BaseModel):
    """Projet « recueil de documents » : documents, versions et tâches déclarés."""

    enabled: bool
    variants: list[DocumentVariantModel] = Field(default_factory=list)
    documents: list[DocumentModel] = Field(default_factory=list)
    tasks: list[str] = Field(default_factory=list)


class CompileDocumentRequest(BaseModel):
    path: str  # relatif au projet
    variant: str | None = None


class TaskResponse(BaseModel):
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str


# --- Vue Git d'un projet -----------------------------------------------------


class GitFileModel(BaseModel):
    path: str
    index: str
    worktree: str
    kind: str  # modifié | nouveau | supprimé | ajouté | renommé | conflit


class ProjectGitSettingsModel(BaseModel):
    """Surcharges [git] du book.toml (None : réglage global de bookai)."""

    provider: str | None = None
    owner: str | None = None
    repo_name: str | None = None
    visibility: str | None = None


class GitStatusResponse(BaseModel):
    is_repo: bool
    branch: str | None = None
    upstream: str | None = None
    ahead: int = 0
    behind: int = 0
    remote_url: str = ""
    has_commits: bool = False
    files: list[GitFileModel] = Field(default_factory=list)
    # Réglages effectifs pour créer le dépôt distant (projet, sinon global)
    suggested_repo_name: str = ""
    provider: str = "github"
    owner: str = ""
    visibility: str = "private"
    gitlab_host: str = ""


class SocleStatusResponse(GitStatusResponse):
    """Dépôt socle de books_root (cf. bookai.socle) : statut Git + contrôles de l'inventaire."""

    is_socle: bool = False
    books_root: str = ""
    inventory_exists: bool = False
    inventory_stale: bool = False
    n_repos: int = 0
    without_remote: list[str] = Field(default_factory=list)
    without_repo: list[str] = Field(default_factory=list)
    not_excluded: list[str] = Field(default_factory=list)


class GitDiffResponse(BaseModel):
    path: str
    diff: str


class GitCommitModel(BaseModel):
    hash: str
    short: str
    author: str
    date: str
    subject: str


class GitLogResponse(BaseModel):
    commits: list[GitCommitModel]


class GitCommitRequest(BaseModel):
    message: str
    paths: list[str]


class GitCommitResponse(BaseModel):
    commit: str


class GitResultModel(BaseModel):
    success: bool
    output: str


class GitRemoteRequest(BaseModel):
    url: str


class GitCreateRemoteRequest(BaseModel):
    """Valeurs vides : réglages effectifs du projet (book.toml, sinon globaux)."""

    provider: str | None = None
    owner: str | None = None
    name: str | None = None
    visibility: str | None = None


class AuthStatusModel(BaseModel):
    logged_in: bool
    account: str
    detail: str


class GitAuthResponse(BaseModel):
    github: AuthStatusModel
    gitlab: AuthStatusModel


# --- Socle : synchronisation multi-machines (bookai.socle) ---


class ProjectOpModel(BaseModel):
    path: str
    success: bool
    output: str


class SocleUpdateResponse(BaseModel):
    """Résultat de « Mettre à jour les projets » : pull du socle, clonages, inventaire."""

    socle: GitResultModel | None = None
    restored: list[ProjectOpModel] = Field(default_factory=list)
    inventory_updated: bool = False
    remotes: list[ProjectOpModel] = Field(default_factory=list)  # « origin » alignés sur l'inventaire
    relocated: list[ProjectOpModel] = Field(default_factory=list)  # clones déplacés (rangement en série)


class SoclePullAllResponse(BaseModel):
    results: list[ProjectOpModel] = Field(default_factory=list)


class RemoteCandidateModel(BaseModel):
    name: str
    url: str
    updated_at: str
    suggested_path: str
    exists_locally: bool = False


class RemoteNewResponse(BaseModel):
    """Dépôts de l'hébergeur absents de l'inventaire ; ``error`` si l'hébergeur est inaccessible."""

    provider: str
    owner: str
    candidates: list[RemoteCandidateModel] = Field(default_factory=list)
    error: str | None = None


class SocleCloneRequest(BaseModel):
    url: str
    path: str


class StartupSyncResponse(BaseModel):
    """Synchronisation du socle lancée au démarrage de `bookai serve` (bookai.web.startup_sync)."""

    status: str = "skipped"  # skipped | running | done | error
    started_at: str = ""
    finished_at: str = ""
    socle: GitResultModel | None = None
    restored: list[ProjectOpModel] = Field(default_factory=list)
    inventory_updated: bool = False
    inventory: GitResultModel | None = None
    error: str | None = None
    remotes: list[ProjectOpModel] = Field(default_factory=list)
    relocated: list[ProjectOpModel] = Field(default_factory=list)
