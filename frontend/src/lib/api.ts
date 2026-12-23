import axios from "axios";

/** Délai d'attente des compilations (PDF, liseuse, EPUB, chapitre). Le serveur
 *  borne lui-même chaque compilation par [latex].timeout du book.toml (réponse 504
 *  explicite) : le navigateur ne doit jamais abandonner avant lui. */
export const COMPILE_TIMEOUT_MS = 60 * 60 * 1000;

export const api = axios.create({
  baseURL: "/api",
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

// Types miroir des modèles Pydantic du backend
/** Statuts d'un chapitre, du moins au plus avancé. */
export type ChapterStatus = "vide" | "squelette" | "ecrit" | "relu";

/** Chapitres par statut d'un tome (`tome` vide : livre seul). */
export type TomeProgress = Record<ChapterStatus, number> & {
  tome: string;
  /** Lu dans specs/avancement.json ; sinon estimé. */
  declared: boolean;
  /** Chapitres écartés de specs/avancement.json, ou fichier illisible. */
  problems: string[];
};

/** Avancement de la rédaction : part de chaque statut (somme 1, chaque tome pèse autant). */
export type ProjectProgress = Record<ChapterStatus, number> & { tomes: TomeProgress[] };

export interface ProjectSummary {
  /** Chemin relatif à la racine des livres, segments joints par `~` (ex. `Pedagogie~robotique_but2`). */
  slug: string;
  /** Dossier de regroupement (ex. `Pedagogie`), null pour un projet à la racine. */
  group: string | null;
  name: string;
  type: "single-book" | "collection";
  language: string;
  n_tex: number;
  n_volumes: number;
  git_branch: string | null;
  git_dirty: number;
  /** Commits non poussés (null : pas de branche suivie) */
  git_ahead?: number | null;
  git_behind?: number | null;
  git_has_remote?: boolean;
  /** Collection (série) du projet, null pour un livre isolé. */
  collection?: string | null;
  /** Collection mère d'une sous-collection (« Mathématiques » pour « Les fondements »). */
  parent_collection?: string | null;
  /** Rang de la sous-collection dans sa collection mère. */
  collection_rank?: number | null;
  /** Rang du livre dans sa collection. */
  volume?: number | null;
  /** Avancement de la rédaction, null si aucun chapitre n'est connu. */
  progress?: ProjectProgress | null;
}

/** Une collection de la vue Projets : ses livres, ou ses sous-collections. */
export interface CollectionGroup {
  name: string;
  projects: ProjectSummary[];
  /** Sous-collections (collection mère seulement), dans l'ordre de leur rang. */
  children: CollectionGroup[];
}

const byVolumeThenName = (a: ProjectSummary, b: ProjectSummary) =>
  (a.volume ?? 9999) - (b.volume ?? 9999) || a.name.localeCompare(b.name, "fr");

/** Range les projets d'un dossier : livres isolés d'un côté, collections (et sous-collections) de l'autre. */
export function groupByCollection(projects: ProjectSummary[]): {
  loose: ProjectSummary[];
  collections: CollectionGroup[];
} {
  const loose: ProjectSummary[] = [];
  const top = new Map<string, CollectionGroup>();
  const ranks = new Map<string, number>();
  for (const p of projects) {
    if (!p.collection) {
      loose.push(p);
      continue;
    }
    const topName = p.parent_collection || p.collection;
    let group = top.get(topName);
    if (!group) {
      group = { name: topName, projects: [], children: [] };
      top.set(topName, group);
    }
    if (p.parent_collection) {
      let child = group.children.find((c) => c.name === p.collection);
      if (!child) {
        child = { name: p.collection, projects: [], children: [] };
        group.children.push(child);
      }
      child.projects.push(p);
      if (p.collection_rank != null) ranks.set(p.collection, p.collection_rank);
    } else {
      group.projects.push(p);
    }
  }
  const collections = [...top.values()].sort((a, b) => a.name.localeCompare(b.name, "fr"));
  for (const g of collections) {
    g.projects.sort(byVolumeThenName);
    g.children.sort(
      (a, b) => (ranks.get(a.name) ?? 9999) - (ranks.get(b.name) ?? 9999) || a.name.localeCompare(b.name, "fr"),
    );
    for (const c of g.children) c.projects.sort(byVolumeThenName);
  }
  return { loose, collections };
}

/** Lien de la page d'une collection (ou d'une collection mère). */
export function collectionUrl(name: string): string {
  return `/collections/${encodeURIComponent(name)}`;
}

/** Chemin lisible d'un projet à partir de son slug (`Pedagogie~robotique_but2` → `Pedagogie/robotique_but2`). */
export function slugToPath(slug: string): string {
  return slug.replaceAll("~", "/");
}

/** Regroupe les projets par dossier : projets à la racine d'abord, puis groupes triés. */
export function groupProjects(
  projects: ProjectSummary[],
): Array<[string | null, ProjectSummary[]]> {
  const groups = new Map<string | null, ProjectSummary[]>();
  for (const p of projects) {
    const list = groups.get(p.group) ?? [];
    list.push(p);
    groups.set(p.group, list);
  }
  return [...groups.entries()].sort(([a], [b]) => {
    if (a === null) return -1;
    if (b === null) return 1;
    return a.localeCompare(b, "fr");
  });
}

export interface VolumeInfo {
  name: string;
  tex_count: number;
  present: boolean;
}

export interface GitInfo {
  initialized: boolean;
  branch: string | null;
  has_commits: boolean;
  n_modified: number;
  /** Commits à pousser / à récupérer (sans réseau) ; null sans branche suivie. */
  ahead?: number | null;
  behind?: number | null;
  has_remote?: boolean;
}

export interface CompileInfo {
  last_log: string | null;
  last_modified: string | null;
}

export interface ProjectDetail {
  slug: string;
  group: string | null;
  root: string;
  name: string;
  type: string;
  language: string;
  main: string;
  mode: "mono-volume" | "multi-volume";
  volumes: VolumeInfo[];
  git: GitInfo;
  n_tex: number;
  compile: CompileInfo;
  book_toml_raw: string;
  /** Avancement de la rédaction, null si aucun chapitre n'est connu. */
  progress?: ProjectProgress | null;
  /** Projet « recueil de documents » : page Documents disponible */
  documents_enabled?: boolean;
  /** Autres versions du document principal ([[latex.versions]]) */
  versions?: VersionInfo[];
  /** PDF du document principal, s'il existe (relatif au projet). */
  pdf?: string | null;
  /** Traductions du livre dans ce projet ([[translations]] : livre-<langue>.tex → .pdf). */
  translations?: TranslationInfo[];
}

export interface TranslationInfo {
  lang: string;
  main: string;
  pdf: string | null;
  pdf_exists: boolean;
  models: string[];
  updated: string | null;
  translated: number;
  total: number;
}

export interface VersionInfo {
  name: string;
  label: string;
}

export interface HealthResponse {
  status: "ok";
  bookai_version: string;
  latex_correct_version: string | null;
  /** L'app Livres de macOS peut recevoir les PDF (backend sous macOS). */
  books_export?: boolean;
}

export async function fetchProjects(): Promise<ProjectSummary[]> {
  const { data } = await api.get<ProjectSummary[]>("/projects");
  return data;
}

export async function fetchProject(slug: string): Promise<ProjectDetail> {
  const { data } = await api.get<ProjectDetail>(`/projects/${slug}`);
  return data;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await api.get<HealthResponse>("/health");
  return data;
}

/** L1 (v0.13) : cible de compilation. 'ereader' = option ereader de
 *  livre-commun.sty (palette N&B, polices epaisses, pour liseuses) ;
 *  'epub' = EPUB 3 (tex4ebook + post-correction + EPUBCheck). */
/** standard, liseuse, EPUB, ou le nom d'une version ([[latex.versions]] : « enseignant »…). */
export type CompileVariant = "standard" | "ereader" | "epub" | (string & {});

export interface EpubCheckMessage {
  severity: "FATAL" | "ERROR" | "WARNING";
  id: string;
  message: string;
  location: string | null;
}

/** Rapport EPUBCheck (W3C) d'un export EPUB. */
export interface EpubCheckReport {
  valid: boolean;
  fatals: number;
  errors: number;
  warnings: number;
  messages: EpubCheckMessage[];
}

export interface CompileResponse {
  success: boolean;
  duration_seconds: number;
  return_code: number;
  log_tail: string;
  /** Chemin du PDF produit, relatif a la racine du projet. */
  pdf_path?: string | null;
  /** Variante 'epub' : EPUB produit, relatif a la racine du projet. */
  epub_path?: string | null;
  /** Variante 'epub' : null si EPUBCheck ou Java sont indisponibles. */
  epubcheck?: EpubCheckReport | null;
  /** Traductions compilées à la demande (translations: true) : livre-<langue>.pdf. */
  translations?: { lang: string; pdf_path: string | null; success: boolean; log_tail: string; warnings?: string[] }[];
}

export interface CompileRequest {
  tome?: string;
  clean?: boolean;
  variant?: CompileVariant;
  /** Compiler aussi chaque traduction du book.toml ([[translations]]). */
  translations?: boolean;
}

export async function compileProject(
  slug: string,
  req: CompileRequest = {},
): Promise<CompileResponse> {
  const { data } = await api.post<CompileResponse>(
    `/projects/${slug}/compile`,
    req,
    { timeout: COMPILE_TIMEOUT_MS },
  );
  return data;
}

// v0.9 : preview chapitre isole via wrapper LaTeX
export interface CompileChapterRequest {
  chapter: string;
  tome?: string;
  variant?: CompileVariant;
}

export interface CompileChapterResponse {
  success: boolean;
  duration_seconds: number;
  return_code: number;
  log_tail: string;
  pdf_url: string | null;
  wrapper_relpath: string;
}

export async function compileChapter(
  slug: string,
  req: CompileChapterRequest,
): Promise<CompileChapterResponse> {
  const { data } = await api.post<CompileChapterResponse>(
    `/projects/${slug}/compile-chapter`,
    req,
    { timeout: COMPILE_TIMEOUT_MS },
  );
  return data;
}

/** Application de bureau (Tauri) : sa fenêtre ne crée pas de nouvel onglet, un lien
 *  `target="_blank"` ou `window.open` n'y fait rien. */
export const inDesktopApp: boolean =
  typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/** Ouvre un PDF du projet : dans Aperçu (le serveur local lance `open`) dans
 *  l'application de bureau, dans un nouvel onglet du navigateur sinon. */
export async function openPdf(slug: string, path: string): Promise<void> {
  if (inDesktopApp) {
    await api.post(`/projects/${slug}/open-pdf`, null, { params: { path } });
    return;
  }
  window.open(pdfUrl(slug, path), "_blank", "noopener");
}

/** Ouvre le dossier du projet (ou d'un tome) dans le Finder : le serveur local s'en charge,
 *  dans le navigateur comme dans l'application de bureau. */
export async function openFolder(slug: string, path = ""): Promise<void> {
  await api.post(`/projects/${slug}/open-folder`, null, { params: { path } });
}

/** Application de bureau : copie un livrable dans Téléchargements (le serveur local
 *  l'écrit lui-même) et renvoie le nom retenu ; sa fenêtre enregistre un lien
 *  `download` sans rien montrer. */
export async function saveDownload(slug: string, path: string): Promise<string> {
  const { data } = await api.post<{ saved: string; name: string }>(
    `/projects/${slug}/save-download`, null, { params: { path } },
  );
  return data.name;
}

export function fileRawUrl(slug: string, path: string): string {
  return `/api/projects/${slug}/files/${path}/raw`;
}

export function pdfUrl(slug: string, path: string): string {
  return `/api/projects/${slug}/pdf?path=${encodeURIComponent(path)}`;
}

export async function fetchFileRaw(
  slug: string,
  path: string,
): Promise<string> {
  const r = await fetch(fileRawUrl(slug, path));
  if (!r.ok) throw new Error(`Erreur ${r.status}`);
  return r.text();
}

export async function writeFileRaw(
  slug: string,
  path: string,
  content: string,
): Promise<{ path: string; bytes: number }> {
  const { data } = await api.put<{ path: string; bytes: number }>(
    `/projects/${slug}/files/${path}/raw`,
    { content },
  );
  return data;
}

export interface TexFileInfo {
  path: string;
  size: number;
  lines: number;
}

export interface TexFilesResponse {
  files: TexFileInfo[];
}

export async function fetchTexFiles(
  slug: string,
  dir: string = "",
): Promise<TexFileInfo[]> {
  const params = new URLSearchParams();
  if (dir) params.set("dir", dir);
  const qs = params.toString() ? "?" + params.toString() : "";
  const { data } = await api.get<TexFilesResponse>(
    `/projects/${slug}/tex-files${qs}`,
  );
  return data.files;
}

export async function fetchMdFiles(
  slug: string,
  dir: string = "",
): Promise<TexFileInfo[]> {
  const params = new URLSearchParams();
  if (dir) params.set("dir", dir);
  const qs = params.toString() ? "?" + params.toString() : "";
  const { data } = await api.get<TexFilesResponse>(
    `/projects/${slug}/md-files${qs}`,
  );
  return data.files;
}

export interface ResetDecisionsResponse {
  status: string;
  bytes_removed?: number;
  message?: string;
}

/**
 * Supprime le fichier .latex-correct/decisions.json du projet pour que les
 * suggestions deja rejetees soient a nouveau proposees.
 */
export async function resetDecisions(
  slug: string,
): Promise<ResetDecisionsResponse> {
  const { data } = await api.delete<ResetDecisionsResponse>(
    `/projects/${slug}/decisions`,
  );
  return data;
}

// --- Snapshot Git 1 clic (v0.9.1, I1) ---------------------------------------

export interface SnapshotResponse {
  status: "ok" | "clean";
  commit?: string | null;
  message?: string | null;
}

/**
 * Commit l'ensemble des modifications du projet (git add -A && git commit).
 * status="clean" si l'arbre etait deja propre (rien a committer).
 */
export async function snapshotProject(
  slug: string,
  message?: string,
): Promise<SnapshotResponse> {
  const { data } = await api.post<SnapshotResponse>(
    `/projects/${slug}/snapshot`,
    message ? { message } : {},
  );
  return data;
}

// --- Audit document TeXtidote (v0.11) ---------------------------------------

export interface AuditWarning {
  line: number;
  column: number;
  end_line: number;
  end_column: number;
  message: string;
  suggestions: string[];
}

export interface AuditResponse {
  available: boolean;
  file: string;
  n_warnings: number;
  warnings: AuditWarning[];
  message?: string | null;
}

/**
 * Lance un audit TeXtidote document-level sur un fichier .tex du projet.
 * available=false si le binaire textidote n'est pas installe.
 */
export async function fetchAudit(
  slug: string,
  file?: string,
): Promise<AuditResponse> {
  const params = new URLSearchParams();
  if (file) params.set("file", file);
  const qs = params.toString() ? "?" + params.toString() : "";
  const { data } = await api.get<AuditResponse>(
    `/projects/${slug}/audit${qs}`,
    { timeout: 200000 }, // TeXtidote (JVM) peut etre lent
  );
  return data;
}

// --- Analyses statiques : references, todos, terminologie (v0.12) -----------

export interface RefIssue {
  kind:
    | "broken-ref"
    | "orphan-label"
    | "missing-citation"
    | "uncited-entry"
    | "missing-figure";
  file: string;
  line: number;
  name: string;
  message: string;
  /** M6 : 'error' casse la compil/le rendu ; 'info' est souvent volontaire. */
  severity: "error" | "info";
}

export interface ReferencesResponse {
  n_labels: number;
  n_refs: number;
  n_citations: number;
  n_bib_entries: number;
  n_graphics: number;
  n_issues: number;
  /** M6 : seules les erreurs comptent dans le badge rouge. */
  n_errors: number;
  issues: RefIssue[];
}

export interface TodoItem {
  file: string;
  line: number;
  tag: "TODO" | "FIXME";
  text: string;
}

export interface TodosResponse {
  n_todos: number;
  todos: TodoItem[];
}

export interface CaseVariant {
  canonical: string;
  variants: [string, number][];
}

export interface TerminologyResponse {
  total_words: number;
  top_terms: [string, number][];
  top_acronyms: [string, number][];
  case_variants: CaseVariant[];
  undefined_acronyms: string[];
}

export async function fetchReferences(
  slug: string,
): Promise<ReferencesResponse> {
  const { data } = await api.get<ReferencesResponse>(
    `/projects/${slug}/analyze/references`,
  );
  return data;
}

export async function fetchTodos(slug: string): Promise<TodosResponse> {
  const { data } = await api.get<TodosResponse>(
    `/projects/${slug}/analyze/todos`,
  );
  return data;
}

// C6 : repetitions & lisibilite par chapitre
export interface OverusedWord {
  word: string;
  count: number;
  per_1000: number;
}

export interface RepetitionHit {
  word: string;
  file: string;
  line: number;
  distance: number;
}

export interface FileStyle {
  file: string;
  n_words: number;
  n_sentences: number;
  avg_sentence_words: number;
  pct_long_sentences: number;
  readability: number | null;
  overused: OverusedWord[];
  repetitions: RepetitionHit[];
}

export interface StyleResponse {
  n_files: number;
  n_repetitions_total: number;
  files: FileStyle[];
}

export async function fetchStyle(slug: string): Promise<StyleResponse> {
  const { data } = await api.get<StyleResponse>(
    `/projects/${slug}/analyze/style`,
    {
      timeout: 120000,
    },
  );
  return data;
}

export async function fetchTerminology(
  slug: string,
): Promise<TerminologyResponse> {
  const { data } = await api.get<TerminologyResponse>(
    `/projects/${slug}/analyze/terminology`,
    { timeout: 120000 }, // parse latex-correct sur tout le livre
  );
  return data;
}

// --- Allowlist de termes techniques (v0.12, A4) ------------------------------

export interface AllowlistResponse {
  terms: string[];
  config_path: string;
  config_exists: boolean;
  n_from_files: number;
}

export async function fetchAllowlist(slug: string): Promise<AllowlistResponse> {
  const { data } = await api.get<AllowlistResponse>(
    `/projects/${slug}/allowlist`,
  );
  return data;
}

export async function putAllowlist(
  slug: string,
  terms: string[],
): Promise<AllowlistResponse> {
  const { data } = await api.put<AllowlistResponse>(
    `/projects/${slug}/allowlist`,
    { terms },
  );
  return data;
}

// --- Decouverte modeles Ollama (v0.12, A4) -----------------------------------

export interface OllamaModelsResponse {
  available: boolean;
  base_url: string;
  models: string[];
  message?: string | null;
}

export async function fetchOllamaModels(
  baseUrl?: string,
): Promise<OllamaModelsResponse> {
  const params = new URLSearchParams();
  if (baseUrl) params.set("base_url", baseUrl);
  const qs = params.toString() ? "?" + params.toString() : "";
  const { data } = await api.get<OllamaModelsResponse>(`/ollama/models${qs}`);
  return data;
}

// --- Reformulation d'une selection (v0.12, U3) -------------------------------

export interface ReformulateResponse {
  ok: boolean;
  proposal?: string | null;
  message?: string | null;
}

export async function reformulateText(
  slug: string,
  text: string,
  model?: string,
  baseUrl?: string,
): Promise<ReformulateResponse> {
  const { data } = await api.post<ReformulateResponse>(
    `/projects/${slug}/reformulate`,
    { text, model: model ?? "", base_url: baseUrl ?? "" },
    { timeout: 180000 }, // generation LLM
  );
  return data;
}

// --- Specs du livre rangees par type (v0.13, L3) ------------------------------

export interface SpecEntry {
  label: string;
  file: string;
  source: "project" | "shared";
  exists: boolean;
  required: boolean;
}

export interface SpecCategory {
  id: string;
  title: string;
  entries: SpecEntry[];
}

/** Fichier d'un niveau de consignes (chemin relatif à la racine des livres). */
export interface SpecLevelFile {
  path: string;
  /** Relatif au projet (tome) : ouvrable dans l'éditeur */
  project_file: string | null;
  /** Texte joint pour les consignes de collection (hors du projet) */
  content: string | null;
}

/** Niveau de consignes : collection, sous-collection ou tome. */
export interface SpecLevel {
  kind: "collection" | "sous-collection" | "tome" | string;
  label: string;
  directory: string;
  files: SpecLevelFile[];
}

export interface SpecsResponse {
  categories: SpecCategory[];
  missing_required: string[];
  /** Consignes héritées des collections, puis celles des tomes */
  levels?: SpecLevel[];
}

export async function fetchSpecs(slug: string): Promise<SpecsResponse> {
  const { data } = await api.get<SpecsResponse>(`/projects/${slug}/specs`);
  return data;
}

// --- Apparence du livre : palette + .sty (v0.13, L2) --------------------------

export interface ColorSlot {
  name: string;
  hex: string;
}

export interface StyFile {
  path: string;
  source: "project" | "shared";
  editable: boolean;
  /** I8 : fichier du livre en lien symbolique vers `_shared/<link_target>`. */
  link_target?: string | null;
}

export interface AppearanceResponse {
  palette_file: string | null;
  palette: ColorSlot[];
  sty_files: StyFile[];
}

export async function fetchAppearance(
  slug: string,
): Promise<AppearanceResponse> {
  const { data } = await api.get<AppearanceResponse>(
    `/projects/${slug}/appearance`,
  );
  return data;
}

export async function putPalette(
  slug: string,
  colors: Record<string, string>,
): Promise<AppearanceResponse> {
  const { data } = await api.put<AppearanceResponse>(
    `/projects/${slug}/appearance/palette`,
    { colors },
  );
  return data;
}

// --- Dashboard projet (v0.14, spec 28) ----------------------------------------

export interface DashboardResponse {
  name: string;
  type: string;
  mode: string;
  n_volumes: number;
  n_tex: number;
  n_chapters: number;
  n_words: number;
  git_branch: string | null;
  git_n_modified: number;
  last_compile_log: string | null;
  last_compile_at: string | null;
  n_ref_errors: number;
  n_broken_refs: number;
  n_missing_figures: number;
  n_orphan_labels: number;
  n_todos: number;
  n_repetitions: number;
  n_decisions_ignored: number;
  n_accepted_terms: number;
}

export async function fetchDashboard(slug: string): Promise<DashboardResponse> {
  const { data } = await api.get<DashboardResponse>(
    `/projects/${slug}/dashboard`,
    {
      timeout: 120000, // 1re visite : analyses completes (ensuite cache)
    },
  );
  return data;
}

// --- Editeur de decisions.json (v0.5.3) -------------------------------------

export interface DecisionEntry {
  text_hash: string;
  original: string;
  suggestion: string;
  provider: string;
  decided_at: string;
}

export interface DecisionsResponse {
  ignored: DecisionEntry[];
  accepted_terms: string[];
}

export async function fetchDecisions(slug: string): Promise<DecisionsResponse> {
  const { data } = await api.get<DecisionsResponse>(
    `/projects/${slug}/decisions`,
  );
  return data;
}

export async function putDecisions(
  slug: string,
  payload: DecisionsResponse,
): Promise<{ ignored_count: number; accepted_terms_count: number }> {
  const { data } = await api.put<{
    ignored_count: number;
    accepted_terms_count: number;
  }>(`/projects/${slug}/decisions`, payload);
  return data;
}

// --- Templates (v0.7) -------------------------------------------------------

export interface TemplateParamInfo {
  name: string;
  label: string;
  type: "string" | "int" | "bool" | "select";
  default: unknown;
  description?: string;
  choices?: string[];
  min_value?: number | null;
  max_value?: number | null;
}

export interface TemplateInfo {
  id: string;
  name: string;
  description: string;
  params: TemplateParamInfo[];
}

export async function fetchTemplates(): Promise<TemplateInfo[]> {
  const { data } = await api.get<TemplateInfo[]>("/templates");
  return data;
}

export interface CreateProjectRequest {
  template_id: string;
  slug: string;
  params: Record<string, unknown>;
}

export interface CreateProjectResponse {
  slug: string;
  path: string;
  template_id: string;
  /** Création du dépôt distant (paramètre create_remote) ; null si non demandée */
  remote: GitResult | null;
  /** Inventaire du socle commité et poussé ; null sans socle */
  socle: GitResult | null;
}

export async function createProject(
  req: CreateProjectRequest,
): Promise<CreateProjectResponse> {
  // La création du dépôt distant (gh / glab + push) peut prendre du temps.
  const { data } = await api.post<CreateProjectResponse>(
    "/projects/create",
    req,
    { timeout: NETWORK_TIMEOUT_MS },
  );
  return data;
}

// --- Bibliotheque _shared (v0.8) --------------------------------------------

export async function fetchSharedFiles(): Promise<TexFileInfo[]> {
  const { data } = await api.get<TexFilesResponse>("/shared/files");
  return data.files;
}

export function sharedFileRawUrl(path: string): string {
  return `/api/shared/files/${path}/raw`;
}

export async function fetchSharedFileRaw(path: string): Promise<string> {
  const r = await fetch(sharedFileRawUrl(path));
  if (!r.ok) throw new Error(`Erreur ${r.status}`);
  return r.text();
}

export async function writeSharedFileRaw(
  path: string,
  content: string,
): Promise<{ path: string; bytes: number }> {
  const { data } = await api.put<{ path: string; bytes: number }>(
    `/shared/files/${path}/raw`,
    { content },
  );
  return data;
}

export async function createSharedFile(
  path: string,
  content: string = "",
): Promise<{ path: string; bytes: number }> {
  const { data } = await api.post<{ path: string; bytes: number }>(
    "/shared/files",
    { path, content },
  );
  return data;
}

export async function deleteSharedFile(
  path: string,
): Promise<{ status: string; path: string }> {
  const { data } = await api.delete<{ status: string; path: string }>(
    `/shared/files/${path}`,
  );
  return data;
}

// --- Projets « recueil de documents » (supports de cours multi-versions) ---

export interface DocumentVariant {
  name: string;
  label: string;
}

export interface DocumentOutput {
  /** Version (null : document sans version) */
  name: string | null;
  label: string | null;
  pdf_path: string;
  exists: boolean;
  up_to_date: boolean;
}

export interface DocumentInfo {
  path: string;
  group: string;
  outputs: DocumentOutput[];
}

export interface DocumentsResponse {
  enabled: boolean;
  variants: DocumentVariant[];
  documents: DocumentInfo[];
  tasks: string[];
}

export interface TaskResponse {
  success: boolean;
  duration_seconds: number;
  return_code: number;
  log_tail: string;
}

export async function fetchDocuments(slug: string): Promise<DocumentsResponse> {
  const { data } = await api.get<DocumentsResponse>(
    `/projects/${slug}/documents`,
  );
  return data;
}

export async function compileDocument(
  slug: string,
  path: string,
  variant: string | null,
): Promise<CompileResponse> {
  const { data } = await api.post<CompileResponse>(
    `/projects/${slug}/documents/compile`,
    { path, variant },
    { timeout: COMPILE_TIMEOUT_MS },
  );
  return data;
}

export async function runProjectTask(
  slug: string,
  name: string,
): Promise<TaskResponse> {
  const { data } = await api.post<TaskResponse>(
    `/projects/${slug}/tasks/${encodeURIComponent(name)}`,
    undefined,
    {
      timeout: COMPILE_TIMEOUT_MS,
    },
  );
  return data;
}

// --- Vue Git d'un projet ---

export interface GitFile {
  path: string;
  index: string;
  worktree: string;
  /** modifié | nouveau | supprimé | ajouté | renommé | conflit */
  kind: string;
}

export interface GitStatus {
  is_repo: boolean;
  branch: string | null;
  upstream: string | null;
  ahead: number;
  behind: number;
  remote_url: string;
  has_commits: boolean;
  files: GitFile[];
  suggested_repo_name: string;
  provider: "github" | "gitlab";
  owner: string;
  visibility: "private" | "internal" | "public";
  gitlab_host: string;
}

export interface GitCommitInfo {
  hash: string;
  short: string;
  author: string;
  date: string;
  subject: string;
}

export interface GitResult {
  success: boolean;
  output: string;
}

export interface ProjectGitSettings {
  provider: "github" | "gitlab" | null;
  owner: string | null;
  repo_name: string | null;
  visibility: "private" | "internal" | "public" | null;
}

/**
 * Cible d'une opération Git : le slug d'un projet, ou `null` pour le socle
 * (dépôt de la racine des livres : _shared, _ressources, projets.tsv).
 */
export type GitTarget = string | null;
const gitBase = (target: GitTarget) =>
  target === null ? "/socle" : `/projects/${target}/git`;
/** Opérations réseau (push, pull, création de dépôt) : délai long. */
const NETWORK_TIMEOUT_MS = 5 * 60 * 1000;

export async function fetchGitStatus(target: GitTarget): Promise<GitStatus> {
  return (await api.get<GitStatus>(gitBase(target))).data;
}
export async function fetchGitDiff(
  target: GitTarget,
  path: string,
): Promise<string> {
  return (
    await api.get<{ diff: string }>(`${gitBase(target)}/diff`, {
      params: { path },
    })
  ).data.diff;
}
export async function fetchGitLog(
  target: GitTarget,
  limit = 10,
): Promise<GitCommitInfo[]> {
  return (
    await api.get<{ commits: GitCommitInfo[] }>(`${gitBase(target)}/log`, {
      params: { limit },
    })
  ).data.commits;
}
export async function gitCommit(
  target: GitTarget,
  message: string,
  paths: string[],
): Promise<string> {
  return (
    await api.post<{ commit: string }>(`${gitBase(target)}/commit`, {
      message,
      paths,
    })
  ).data.commit;
}
export async function gitAction(
  target: GitTarget,
  action: "fetch" | "pull" | "push" | "init",
): Promise<GitResult> {
  return (
    await api.post<GitResult>(`${gitBase(target)}/${action}`, undefined, {
      timeout: NETWORK_TIMEOUT_MS,
    })
  ).data;
}

// --- Socle : dépôt de la racine des livres ---

export interface SocleStatus extends GitStatus {
  is_socle: boolean;
  books_root: string;
  inventory_exists: boolean;
  /** projets.tsv ne reflète plus les dépôts présents */
  inventory_stale: boolean;
  n_repos: number;
  /** dépôts sans distant : non restaurables sur une autre machine */
  without_remote: string[];
  /** projets bookai sans dépôt Git */
  without_repo: string[];
  /** projets que le socle versionnerait (.gitignore à corriger) */
  not_excluded: string[];
}

export async function fetchSocleStatus(): Promise<SocleStatus> {
  return (await api.get<SocleStatus>("/socle")).data;
}
export async function socleInventory(): Promise<GitResult> {
  return (await api.post<GitResult>("/socle/inventory")).data;
}

/** Résultat d'une opération sur un projet (clonage, pull). */
export interface ProjectOp {
  path: string;
  success: boolean;
  output: string;
}
export interface SocleUpdateReport {
  /** pull du socle ; null si le socle ne suit pas de branche distante */
  socle: GitResult | null;
  restored: ProjectOp[];
  inventory_updated: boolean;
  /** clones dont « origin » a été aligné sur l'inventaire */
  remotes: ProjectOp[];
  /** clones déplacés au chemin de l'inventaire (rangement en dossier de série) */
  relocated?: ProjectOp[];
}
/** Dépôt de l'hébergeur absent de l'inventaire : un livre créé sur une autre machine. */
export interface RemoteCandidate {
  name: string;
  url: string;
  updated_at: string;
  suggested_path: string;
  exists_locally: boolean;
}
export interface RemoteNew {
  provider: string;
  owner: string;
  candidates: RemoteCandidate[];
  error: string | null;
}

/** Tire le socle, clone les projets de l'inventaire absents, régénère l'inventaire. */
export async function socleUpdate(): Promise<SocleUpdateReport> {
  return (
    await api.post<SocleUpdateReport>("/socle/update", undefined, {
      timeout: NETWORK_TIMEOUT_MS,
    })
  ).data;
}
/** git pull --ff-only dans chaque dépôt de projet qui suit une branche distante. */
export async function soclePullAll(): Promise<ProjectOp[]> {
  return (
    await api.post<{ results: ProjectOp[] }>("/socle/pull-all", undefined, {
      timeout: NETWORK_TIMEOUT_MS,
    })
  ).data.results;
}
/** Synchronisation du socle lancée au démarrage du serveur. */
export interface SocleStartupSync {
  status: "skipped" | "running" | "done" | "error";
  started_at: string;
  finished_at: string;
  socle: GitResult | null;
  restored: ProjectOp[];
  inventory_updated: boolean;
  inventory: GitResult | null;
  error: string | null;
  remotes: ProjectOp[];
  relocated?: ProjectOp[];
}
export async function fetchSocleStartup(): Promise<SocleStartupSync> {
  return (await api.get<SocleStartupSync>("/socle/startup")).data;
}
export async function fetchSocleRemoteNew(): Promise<RemoteNew> {
  return (
    await api.get<RemoteNew>("/socle/remote-new", {
      timeout: NETWORK_TIMEOUT_MS,
    })
  ).data;
}
export async function socleClone(
  url: string,
  path: string,
): Promise<ProjectOp> {
  return (
    await api.post<ProjectOp>(
      "/socle/clone",
      { url, path },
      { timeout: NETWORK_TIMEOUT_MS },
    )
  ).data;
}
export async function gitSetRemote(
  slug: string,
  url: string,
): Promise<GitResult> {
  return (await api.put<GitResult>(`${gitBase(slug)}/remote`, { url })).data;
}
export async function gitCreateRemote(
  slug: string,
  req: {
    provider?: string;
    owner?: string;
    name?: string;
    visibility?: string;
  },
): Promise<GitResult> {
  return (
    await api.post<GitResult>(`${gitBase(slug)}/remote/create`, req, {
      timeout: NETWORK_TIMEOUT_MS,
    })
  ).data;
}
export async function fetchProjectGitSettings(
  slug: string,
): Promise<ProjectGitSettings> {
  return (await api.get<ProjectGitSettings>(`${gitBase(slug)}/settings`)).data;
}
export async function saveProjectGitSettings(
  slug: string,
  s: ProjectGitSettings,
): Promise<ProjectGitSettings> {
  return (await api.put<ProjectGitSettings>(`${gitBase(slug)}/settings`, s))
    .data;
}

// --- Réglages de bookai (utilisateur) ---

export interface GitSettings {
  provider: "github" | "gitlab";
  github_owner: string;
  gitlab_host: string;
  gitlab_namespace: string;
  visibility: "private" | "internal" | "public";
  prefix_book: string;
  prefix_pedagogy: string;
  pedagogy_root: string;
}

export interface UserSettings {
  git: GitSettings;
}

export interface AuthStatus {
  logged_in: boolean;
  account: string;
  detail: string;
}

export async function fetchUserSettings(): Promise<UserSettings> {
  return (await api.get<UserSettings>("/settings")).data;
}
export async function saveUserSettings(s: UserSettings): Promise<UserSettings> {
  return (await api.put<UserSettings>("/settings", s)).data;
}
export async function fetchGitAuth(): Promise<{
  github: AuthStatus;
  gitlab: AuthStatus;
}> {
  return (
    await api.get<{ github: AuthStatus; gitlab: AuthStatus }>(
      "/settings/git/auth",
      { timeout: 60000 },
    )
  ).data;
}

// --- Bibliothèque ---

export type BookFormat = "pdf" | "liseuse" | "epub";

export const FORMAT_LABELS: Record<BookFormat, string> = {
  pdf: "PDF",
  liseuse: "PDF liseuse",
  epub: "EPUB",
};

export type BookKind = "livre" | "fascicule" | "article" | "autre";

export const KIND_LABELS: Record<BookKind, string> = {
  livre: "📚 Livres",
  fascicule: "📄 Fascicules",
  article: "📝 Articles",
  autre: "🗂️ Autres",
};
export const KINDS: BookKind[] = ["livre", "fascicule", "article", "autre"];

export interface BookCard {
  /** slug, ou « slug#dossier » pour un tome d'un projet multi-volume */
  id: string;
  slug: string;
  /** Dossier du tome (projet multi-volume) */
  volume_dir: string | null;
  collection: string | null;
  /** Collection mère d'une sous-collection (« Mathématiques » pour « Algèbre ») */
  parent_collection?: string | null;
  /** Rang de la sous-collection dans sa collection mère (ordre de la bibliothèque) */
  collection_rank?: number | null;
  /** Rang de tri dans la collection */
  volume: number | null;
  /** « Tome 3 » */
  volume_label: string | null;
  group: string | null;
  kind: BookKind;
  title: string;
  subtitle: string | null;
  author: string | null;
  keywords: string[];
  /** Couleur de la tranche (#RRGGBB) */
  color: string;
  has_cover: boolean;
  /** Chemin relatif au projet du livrable, null s'il n'existe pas */
  formats: Record<BookFormat, string | null>;
  /** Traductions publiées (une pastille par langue sur la carte) */
  translations: BookTranslation[];
  /** PDF de la version étudiant du volume relié (fascicule), sinon null */
  student_pdf?: string | null;
}

export interface BookTranslation {
  lang: string;
  /** Titre traduit */
  title: string;
  pdf: string | null;
  epub: string | null;
  /** Paragraphes traduits / total (0 si inconnu) */
  translated: number;
  total: number;
}

/** Incohérence d'une série (rang en double ou manquant, mots de rang différents). */
export interface SeriesIssue {
  level: "erreur" | "avertissement";
  series: string;
  message: string;
}

export async function fetchSeriesIssues(): Promise<SeriesIssue[]> {
  const { data } = await api.get<SeriesIssue[]>("/library/series-issues");
  return data;
}

export async function fetchLibrary(): Promise<BookCard[]> {
  const { data } = await api.get<BookCard[]>("/library");
  return data;
}

export async function putKeywords(
  slug: string,
  keywords: string[],
): Promise<string[]> {
  const { data } = await api.put<{ keywords: string[] }>(
    `/library/${slug}/keywords`,
    { keywords },
  );
  return data.keywords;
}

export interface BulkKeywordsResult {
  updated: Record<string, string[]>;
  failed: Record<string, string>;
}

/** Ajoute/retire des mots-clés à un ensemble de livres. */
export async function bulkKeywords(
  slugs: string[],
  add: string[],
  remove: string[],
): Promise<BulkKeywordsResult> {
  const { data } = await api.post<BulkKeywordsResult>("/library/keywords", {
    slugs,
    add,
    remove,
  });
  return data;
}

export interface ExportBooksResult {
  exported: string[];
  skipped: Record<string, string>;
  stale: string[];
  /** Titre -> copies déjà présentes dans Livres avant l'envoi (à supprimer à la main). */
  previous?: Record<string, string[]>;
}

export type BooksState = "absent" | "a_jour" | "perime";

export interface BooksStatus {
  available: boolean;
  books: Record<string, { state: BooksState; copies: string[]; sent: number | null }>;
}

/** État de chaque livre dans l'app Livres (macOS) : absent, à jour, ou PDF recompilé depuis l'envoi. */
export async function fetchBooksStatus(): Promise<BooksStatus> {
  const { data } = await api.get<BooksStatus>("/library/books-status");
  return data;
}

/** Envoie les PDF/EPUB des livres dans l'app Livres de macOS (synchronisée avec l'iPad par iCloud). */
export async function exportToBooks(
  slugs: string[],
  format: "pdf" | "liseuse" | "epub",
): Promise<ExportBooksResult> {
  const { data } = await api.post<ExportBooksResult>("/library/export-books", {
    slugs,
    format,
  });
  return data;
}

export function coverUrl(book: Pick<BookCard, "slug" | "volume_dir">): string {
  const base = `/api/library/${book.slug}/cover`;
  return book.volume_dir
    ? `${base}?volume=${encodeURIComponent(book.volume_dir)}`
    : base;
}

/** Page de lecture d'un livre (ou d'un tome), avec le format demandé. */
export function readUrl(
  book: Pick<BookCard, "slug" | "volume_dir">,
  format?: BookFormat,
): string {
  const params = new URLSearchParams();
  if (format) params.set("format", format);
  if (book.volume_dir) params.set("volume", book.volume_dir);
  const query = params.toString();
  return `/library/${book.slug}/read${query ? `?${query}` : ""}`;
}

/** URL d'un livrable (PDF/EPUB) ; le serveur renvoie le vrai nom de fichier. */
export function fileUrl(slug: string, path: string): string {
  return `/api/projects/${slug}/files/${encodeURIComponent(path)}/raw`;
}

// --- Notes de lecture (specs/notes-lecture.md et specs/notes/*.md) ---

export const DEFAULT_NOTE = "notes-lecture";

export interface NoteInfo {
  name: string;
  path: string;
  exists: boolean;
  modified: string | null;
}

export interface Notes {
  name: string;
  path: string;
  exists: boolean;
  content: string;
  /** Empreinte du fichier lu ; vide : pas encore créé. */
  version: string;
}

export async function fetchNoteList(slug: string): Promise<NoteInfo[]> {
  const { data } = await api.get<NoteInfo[]>(`/projects/${slug}/notes`);
  return data;
}

export async function fetchNote(slug: string, name: string): Promise<Notes> {
  const { data } = await api.get<Notes>(
    `/projects/${slug}/notes/${encodeURIComponent(name)}`,
  );
  return data;
}

export async function writeNote(
  slug: string,
  name: string,
  content: string,
  baseVersion: string,
): Promise<Notes> {
  const { data } = await api.put<Notes>(
    `/projects/${slug}/notes/${encodeURIComponent(name)}`,
    { content, base_version: baseVersion },
  );
  return data;
}

export async function deleteNote(slug: string, name: string): Promise<void> {
  await api.delete(`/projects/${slug}/notes/${encodeURIComponent(name)}`);
}

// --- Commandes LaTeX du style (I8, v0.16) ----------------------------------

export interface LatexCommand {
  /** Nom sans antislash (`motcle`, `pointcle`). */
  name: string;
  kind: "command" | "environment";
  /** Arguments obligatoires `{…}`. */
  nargs: number;
  /** Défaut de l'argument optionnel `[…]`, `null` s'il n'y en a pas. */
  optional: string | null;
  /** Fichier d'affichage (`_shared/livre-commun.sty`). */
  file: string;
  line: number;
  section: string;
  doc: string;
  definer: string;
  /** Corps d'une `\newcommand` simple (`#1`…), pour l'aperçu KaTeX ; sinon `null`. */
  body: string | null;
  /** Signature lisible : `\motcle{…}`. */
  usage: string;
  /** Texte à insérer. */
  snippet: string;
}

export interface LatexCommandsResponse {
  files: string[];
  commands: LatexCommand[];
}

export async function fetchLatexCommands(
  slug: string,
): Promise<LatexCommandsResponse> {
  const { data } = await api.get<LatexCommandsResponse>(
    `/projects/${slug}/latex-commands`,
  );
  return data;
}

export async function fetchSharedLatexCommands(): Promise<LatexCommandsResponse> {
  const { data } = await api.get<LatexCommandsResponse>(
    "/shared/latex-commands",
  );
  return data;
}

// --- Orthographe en ligne (I8b, v0.16) --------------------------------------

export interface SpellIssue {
  start: number;
  end: number;
  original: string;
  replacements: string[];
  message: string;
  provider: string;
  paragraph: number;
}

export type SpellEngine = "languagetool" | "hunspell";

export interface SpellcheckResponse {
  issues: SpellIssue[];
  n_paragraphs: number;
  language: string;
  engine: SpellEngine;
  duration_ms: number;
  /** Mots dont les suggestions se calculent encore (hunspell) : repasser. */
  pending: number;
}

/** Fautes probables dans le texte hors LaTeX de `text`, positions dans le
 *  source. `path` sert à la config du livre (allowlist). Moteurs :
 *  `languagetool` (grammaire, ~2 s par bloc) ou `hunspell` (orthographe, rapide). */
export async function spellcheckText(
  slug: string,
  path: string,
  text: string,
  opts: { engine?: SpellEngine; picky?: boolean } = {},
): Promise<SpellcheckResponse> {
  const { data } = await api.post<SpellcheckResponse>(
    `/projects/${slug}/spellcheck`,
    { path, text, picky: opts.picky ?? false, engine: opts.engine ?? "languagetool" },
    { timeout: 120_000 },
  );
  return data;
}

// ---------------------------------------------------------------------------
// I4 (v0.16) : recherche plein texte dans les fichiers d'un projet
// ---------------------------------------------------------------------------

export interface SearchHit {
  /** Ligne 1-based. */
  line: number;
  /** Colonnes (0-based, [col, end_col)) dans `text`. */
  col: number;
  end_col: number;
  /** Texte de la ligne (tronqué autour de l'occurrence si très long). */
  text: string;
}

export interface SearchFileHits {
  path: string;
  hits: SearchHit[];
}

export interface SearchResponse {
  query: string;
  files: SearchFileHits[];
  n_hits: number;
  n_files: number;
  n_scanned: number;
  truncated: boolean;
  duration_ms: number;
}

export type SearchExt = "tex" | "md" | "bib" | "sty" | "cls" | "toml" | "txt";

export interface SearchOptions {
  regex?: boolean;
  case?: boolean;
  word?: boolean;
  exts?: SearchExt[];
  dir?: string;
}

export async function searchProject(
  slug: string,
  q: string,
  opts: SearchOptions = {},
): Promise<SearchResponse> {
  const params = new URLSearchParams({ q });
  if (opts.regex) params.set("regex", "true");
  if (opts.case) params.set("case", "true");
  if (opts.word) params.set("word", "true");
  if (opts.exts && opts.exts.length) params.set("ext", opts.exts.join(","));
  if (opts.dir) params.set("dir", opts.dir);
  const { data } = await api.get<SearchResponse>(
    `/projects/${slug}/search?${params.toString()}`,
  );
  return data;
}

// ---------------------------------------------------------------------------
// I8d (v0.16) : aperçu compilé d'une figure TikZ / circuitikz
// ---------------------------------------------------------------------------

export interface TikzPreviewResponse {
  success: boolean;
  svg: string | null;
  png_base64: string | null;
  cached: boolean;
  duration_ms: number;
  log_tail: string;
  key: string;
  engine: string;
}

/** Compile `code` (un environnement tikzpicture/circuitikz complet) avec le
 *  préambule du livre dont dépend `path`. ~2 s, puis cache côté serveur. */
export async function previewTikz(
  slug: string,
  path: string,
  code: string,
): Promise<TikzPreviewResponse> {
  const { data } = await api.post<TikzPreviewResponse>(
    `/projects/${slug}/preview-tikz`,
    { path, code },
    { timeout: 120_000 },
  );
  return data;
}

// --- Mises à jour de l'application (releases GitHub) ---
export interface UpdateStatus {
  current: string;
  latest: string | null;
  newer: boolean;
  kind: string;
  asset: string | null;
  can_install: boolean;
  reason: string | null;
  notes: string;
  html_url: string | null;
  error: string | null;
  /** Version installable : la dernière, ou une plus ancienne si la dernière n'a pas de paquet ici. */
  install_version?: string | null;
}
export interface UpdateInstallResult {
  version: string;
  package: string;
  restarting: boolean;
  message: string;
}
export async function checkUpdate(): Promise<UpdateStatus> {
  return (await api.get<UpdateStatus>("/update/check")).data;
}
export async function installUpdate(): Promise<UpdateInstallResult> {
  return (await api.post<UpdateInstallResult>("/update/install", {}, { timeout: 15 * 60_000 })).data;
}
