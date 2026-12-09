import axios from "axios";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { BookCover, BookSpine } from "../components/BookCover";
import {
  useBooksStatus,
  useBulkKeywords,
  useExportToBooks,
  useLibrary,
  useSeriesIssues,
  useSetKeywords,
} from "../hooks/useLibrary";
import {
  fileUrl,
  FORMAT_LABELS,
  KIND_LABELS,
  KINDS,
  readUrl,
  type BookCard,
  type BookTranslation,
  type SeriesIssue,
  type BooksStatus,
  type BookFormat,
  type BookKind,
} from "../lib/api";
import { LoadingBlock } from "../components/ui";
import { SendToBooksButton } from "../components/SendToBooksButton";

const FORMATS: BookFormat[] = ["pdf", "liseuse", "epub"];
const NO_KEYWORD = "__none__";

/** Suites de livres consécutifs d'une même collection (un livre isolé forme une suite à lui seul). */
type Run = [BookCard, ...BookCard[]];

function collectionRuns(items: BookCard[]): Run[] {
  const runs: Run[] = [];
  for (const b of items) {
    const last = runs[runs.length - 1];
    if (last && b.collection && last[0].collection === b.collection)
      last.push(b);
    else runs.push([b]);
  }
  return runs;
}

/** Collections consécutives d'une même collection mère, regroupées ; toute autre suite reste seule. */
type RunGroup = [Run, ...Run[]];

function parentGroups(runs: Run[]): RunGroup[] {
  const groups: RunGroup[] = [];
  for (const run of runs) {
    const last = groups[groups.length - 1];
    const parent = run[0].collection ? run[0].parent_collection : null;
    if (parent && last && last[0][0].collection && last[0][0].parent_collection === parent)
      last.push(run);
    else groups.push([run]);
  }
  return groups;
}

/** Encadrés de collection dépliés (repliés par défaut), gardés d'une visite à l'autre. */
const EXPANDED_KEY = "bookai.library.expanded";

function loadExpanded(): Set<string> {
  try {
    const raw = localStorage.getItem(EXPANDED_KEY);
    return new Set(raw ? (JSON.parse(raw) as string[]) : []);
  } catch {
    return new Set();
  }
}

function defaultFormat(book: BookCard): BookFormat | null {
  return FORMATS.find((f) => book.formats[f]) ?? null;
}

function matches(book: BookCard, query: string): boolean {
  const q = query.trim().toLocaleLowerCase("fr");
  if (!q) return true;
  return [
    book.title,
    book.subtitle ?? "",
    book.author ?? "",
    book.collection ?? "",
    book.volume_label ?? "",
    ...book.keywords,
    ...(book.translations ?? []).map((t) => t.title),
  ]
    .join(" ")
    .toLocaleLowerCase("fr")
    .includes(q);
}

/** Avertissements de cohérence d'une série (bookai series check), dans son encart. */
function SeriesWarnings({ issues }: { issues: SeriesIssue[] }) {
  if (issues.length === 0) return null;
  return (
    <ul className="mb-3 space-y-0.5 text-xs">
      {issues.map((i) => (
        <li
          key={i.message}
          className={i.level === "erreur" ? "text-red-700" : "text-amber-800"}
        >
          {i.level === "erreur" ? "⛔" : "⚠️"} {i.message}
        </li>
      ))}
    </ul>
  );
}

/** Pastille d'une traduction : langue, PDF (sinon EPUB) ouvert dans un onglet, avancement si incomplète. */
function TranslationBadge({
  slug,
  translation: t,
}: {
  slug: string;
  translation: BookTranslation;
}) {
  const path = t.pdf ?? t.epub;
  const partial = t.total > 0 && t.translated < t.total;
  const progress = partial
    ? ` — traduction incomplète (${Math.round((100 * t.translated) / t.total)} %)`
    : "";
  const label = `${t.lang.toUpperCase()}${partial ? ` ${Math.round((100 * t.translated) / t.total)} %` : ""}`;
  const className = `rounded border px-1.5 py-0.5 text-[11px] font-medium ${
    partial
      ? "border-amber-300 bg-amber-50 text-amber-800"
      : "border-sky-300 bg-sky-50 text-sky-800"
  }`;
  if (!path) {
    return (
      <span
        className={`${className} opacity-40`}
        title={`${t.title} : pas encore compilée${progress}`}
      >
        {label}
      </span>
    );
  }
  return (
    <a
      href={fileUrl(slug, path)}
      target="_blank"
      rel="noreferrer"
      title={`${t.title}${progress}`}
      className={`${className} hover:brightness-95`}
    >
      {label}
    </a>
  );
}

function KeywordEditor({
  book,
  onDone,
}: {
  book: BookCard;
  onDone: () => void;
}) {
  const [text, setText] = useState(book.keywords.join(", "));
  const mutation = useSetKeywords(book.slug);
  const save = () =>
    mutation.mutate(
      text.split(",").map((k) => k.trim()),
      { onSuccess: onDone },
    );
  return (
    <div className="mt-2 space-y-1">
      <input
        autoFocus
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && save()}
        placeholder="mot-clé, autre mot-clé"
        className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
      />
      <div className="flex gap-2 text-xs">
        <button
          type="button"
          onClick={save}
          className="text-blue-600 hover:underline"
        >
          {mutation.isPending ? "Enregistrement…" : "Enregistrer"}
        </button>
        <button
          type="button"
          onClick={onDone}
          className="text-slate-500 hover:underline"
        >
          Annuler
        </button>
        {mutation.isError && <span className="text-red-600">Échec</span>}
      </div>
    </div>
  );
}

type BooksEntry = BooksStatus["books"][string];

/** Pastille « dans Livres » : à jour, périmé (PDF recompilé depuis l'envoi), doublons. */
function BooksBadge({ entry }: { entry: BooksEntry }) {
  if (entry.state === "absent") return null;
  const sent = entry.sent
    ? new Date(entry.sent * 1000).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })
    : "?";
  const dup = entry.copies.length > 1;
  const title = [
    entry.state === "perime"
      ? `Dans Livres, mais le PDF a été recompilé depuis l'envoi du ${sent} : à renvoyer`
      : `Dans Livres, à jour (envoyé le ${sent})`,
    dup ? `${entry.copies.length} copies dans Livres : ${entry.copies.join(", ")} ; supprimez les anciennes dans Livres` : "",
  ]
    .filter(Boolean)
    .join("\n");
  const color =
    entry.state === "perime" ? "bg-amber-500" : dup ? "bg-orange-600" : "bg-emerald-600";
  return (
    <span
      title={title}
      className={`absolute right-1.5 top-1.5 z-10 rounded-full px-1.5 py-0.5 text-[10px] font-semibold text-white shadow ${color}`}
    >
      📚{entry.state === "perime" ? " ⟳" : " ✓"}
      {dup && ` ×${entry.copies.length}`}
    </span>
  );
}

function BookTile({
  book,
  selecting,
  selected,
  onToggle,
  inBooks,
}: {
  book: BookCard;
  selecting: boolean;
  selected: boolean;
  onToggle: () => void;
  inBooks?: BooksEntry;
}) {
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const first = defaultFormat(book);
  const open = (format: BookFormat) => navigate(readUrl(book, format));
  return (
    <article
      className={`relative flex w-44 flex-col ${selected ? "rounded ring-2 ring-blue-500 ring-offset-4" : ""}`}
    >
      {selecting && (
        <input
          type="checkbox"
          checked={selected}
          onChange={onToggle}
          aria-label={`Sélectionner ${book.title}`}
          className="absolute left-2 top-2 z-10 h-5 w-5"
        />
      )}
      {inBooks && <BooksBadge entry={inBooks} />}
      <button
        type="button"
        onClick={() =>
          selecting
            ? onToggle()
            : first
              ? open(first)
              : navigate(`/projects/${book.slug}`)
        }
        className="overflow-hidden rounded-sm shadow-lg transition-transform hover:-translate-y-1"
        title={
          first ? `Lire — ${book.title}` : `Ouvrir le projet — ${book.title}`
        }
      >
        <BookCover book={book} className="aspect-[3/4] w-full" />
      </button>
      {book.volume_label && (
        <p className="mt-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
          {book.volume_label}
          {book.collection && ` · ${book.collection}`}
        </p>
      )}
      <h3
        className={`${book.volume_label ? "" : "mt-2 "}text-sm font-semibold leading-tight text-slate-900`}
      >
        {book.title}
      </h3>
      {book.author && <p className="text-xs text-slate-500">{book.author}</p>}
      <div className="mt-1 flex flex-wrap gap-1">
        {FORMATS.map((f) => (
          <button
            key={f}
            type="button"
            disabled={!book.formats[f]}
            onClick={() => open(f)}
            title={book.formats[f] ?? `${FORMAT_LABELS[f]} non compilé`}
            className="rounded border border-slate-300 px-1.5 py-0.5 text-[11px] text-slate-700 enabled:hover:bg-slate-100 disabled:opacity-30"
          >
            {FORMAT_LABELS[f]}
          </button>
        ))}
        {book.student_pdf && (
          <a
            href={fileUrl(book.slug, book.student_pdf)}
            target="_blank"
            rel="noreferrer"
            title={`Version étudiant — ${book.student_pdf}`}
            className="rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[11px] text-emerald-800 hover:brightness-95"
          >
            Étudiant
          </a>
        )}
        {(book.translations ?? []).map((t) => (
          <TranslationBadge key={t.lang} slug={book.slug} translation={t} />
        ))}
        {!selecting && (
          <SendToBooksButton
            id={book.id}
            title={book.title}
            disabled={!book.formats.pdf}
          />
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-1">
        {book.keywords.map((k) => (
          <span
            key={k}
            className="rounded bg-slate-100 px-1.5 text-[11px] text-slate-600"
          >
            {k}
          </span>
        ))}
        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          title="Mots-clés"
          className="text-xs text-slate-400 hover:text-slate-700"
        >
          🏷️
        </button>
      </div>
      {editing && (
        <KeywordEditor book={book} onDone={() => setEditing(false)} />
      )}
      <Link
        to={`/projects/${book.slug}`}
        className="mt-1 text-[11px] text-blue-600 hover:underline"
      >
        Ouvrir le projet
      </Link>
    </article>
  );
}

/** Couverture agrandie du livre survolé : elle « s'ouvre » en pivotant à chaque changement de livre. */
function BookPreview({ book }: { book: BookCard }) {
  const navigate = useNavigate();
  const first = defaultFormat(book);
  return (
    <div className="mt-8 flex justify-center" style={{ perspective: "1400px" }}>
      <button
        key={book.id}
        type="button"
        onClick={() =>
          navigate(first ? readUrl(book, first) : `/projects/${book.slug}`)
        }
        title={
          first ? `Lire — ${book.title}` : `Ouvrir le projet — ${book.title}`
        }
        className="book-open overflow-hidden rounded-sm shadow-2xl ring-1 ring-black/10"
      >
        <BookCover book={book} className="aspect-[3/4] w-72" />
      </button>
    </div>
  );
}

export default function Library() {
  const { data: books, isLoading, isError, error } = useLibrary();
  const { data: seriesIssues } = useSeriesIssues();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [folder, setFolder] = useState<string | null>(null);
  const [kind, setKind] = useState<BookKind | null>(null);
  const [view, setView] = useState<"covers" | "spines">("covers");
  const [hovered, setHovered] = useState<string | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [expanded, setExpanded] = useState<Set<string>>(loadExpanded);
  // pendant une recherche, tout est déplié : aucun résultat caché dans un encadré replié
  const isOpen = (key: string) => query.trim() !== "" || expanded.has(key);
  const toggleOpen = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      try {
        localStorage.setItem(EXPANDED_KEY, JSON.stringify([...next]));
      } catch {
        /* stockage indisponible : l'état reste en mémoire */
      }
      return next;
    });
  const [kwText, setKwText] = useState("");
  const bulk = useBulkKeywords();
  const exporter = useExportToBooks();
  const booksStatus = useBooksStatus();
  const inBooks = booksStatus.data?.books ?? {};
  const [exportFormat, setExportFormat] = useState<"pdf" | "liseuse" | "epub">(
    "pdf",
  );
  const toggle = (slug: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(slug)) next.add(slug);
      return next;
    });

  const folders = useMemo(() => {
    const counts = new Map<string, number>();
    let untagged = 0;
    for (const b of books ?? []) {
      if (b.keywords.length === 0) untagged += 1;
      for (const k of b.keywords) counts.set(k, (counts.get(k) ?? 0) + 1);
    }
    const sorted = [...counts.entries()].sort(([a], [b]) =>
      a.localeCompare(b, "fr"),
    );
    return { sorted, untagged };
  }, [books]);

  const shown = useMemo(
    () =>
      (books ?? []).filter((b) => {
        if (!matches(b, query)) return false;
        if (kind !== null && b.kind !== kind) return false;
        if (folder === null) return true;
        if (folder === NO_KEYWORD) return b.keywords.length === 0;
        return b.keywords.includes(folder);
      }),
    [books, query, folder, kind],
  );

  const kindCounts = useMemo(() => {
    const counts = new Map<BookKind, number>();
    for (const b of books ?? [])
      counts.set(b.kind, (counts.get(b.kind) ?? 0) + 1);
    return counts;
  }, [books]);

  // Un groupe par type, dans l'ordre livre / fascicule / article / autre
  const groups = useMemo(
    () =>
      KINDS.map((k) => [k, shown.filter((b) => b.kind === k)] as const).filter(
        ([, items]) => items.length > 0,
      ),
    [shown],
  );

  if (isLoading)
    return (
      <LoadingBlock text="Chargement de la bibliothèque…" />
    );
  if (isError)
    return (
      <div className="p-8 text-red-600">
        Erreur de chargement : {(error as Error).message}
        <p className="mt-2 text-sm text-slate-500">
          Vérifier que le backend bookai tourne : <code>bookai serve</code>
        </p>
      </div>
    );

  const folderClass = (active: boolean) =>
    `flex w-full items-center justify-between rounded px-2 py-1 text-left text-sm ${
      active ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
    }`;

  return (
    <div className="flex flex-1">
      <aside className="w-56 shrink-0 border-r border-slate-200 bg-white p-4">
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Type
        </h2>
        <button
          type="button"
          onClick={() => setKind(null)}
          className={folderClass(kind === null)}
        >
          <span>Tous les types</span>
        </button>
        {KINDS.filter((k) => kindCounts.get(k)).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setKind(k)}
            className={folderClass(kind === k)}
          >
            <span>{KIND_LABELS[k]}</span>
            <span className="text-xs opacity-70">{kindCounts.get(k)}</span>
          </button>
        ))}
        <h2 className="mb-2 mt-5 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Mots-clés
        </h2>
        <button
          type="button"
          onClick={() => setFolder(null)}
          className={folderClass(folder === null)}
        >
          <span>📚 Tous</span>
          <span className="text-xs opacity-70">{books?.length ?? 0}</span>
        </button>
        {folders.sorted.map(([k, n]) => (
          <button
            key={k}
            type="button"
            onClick={() => setFolder(k)}
            className={folderClass(folder === k)}
          >
            <span className="truncate">🏷️ {k}</span>
            <span className="text-xs opacity-70">{n}</span>
          </button>
        ))}
        {folders.untagged > 0 && (
          <button
            type="button"
            onClick={() => setFolder(NO_KEYWORD)}
            className={folderClass(folder === NO_KEYWORD)}
          >
            <span>🗂️ Sans mot-clé</span>
            <span className="text-xs opacity-70">{folders.untagged}</span>
          </button>
        )}
        <p className="mt-4 text-xs text-slate-400">
          Mots-clés des livres (🏷️ sous chaque livre). Collections et
          sous-collections : encadrés de la vue centrale.
        </p>
      </aside>

      <section className="flex-1 p-6">
        <div className="mb-5 flex flex-wrap items-center gap-3">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Chercher un titre, un auteur, un mot-clé…"
            className="w-80 rounded border border-slate-300 px-3 py-1.5 text-sm"
          />
          <div className="flex overflow-hidden rounded border border-slate-300 text-sm">
            {(["covers", "spines"] as const).map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => setView(v)}
                className={`px-3 py-1.5 ${view === v ? "bg-slate-900 text-white" : "bg-white hover:bg-slate-100"}`}
              >
                {v === "covers" ? "Couvertures" : "Tranches"}
              </button>
            ))}
          </div>
          <span className="text-sm text-slate-500">
            {shown.length} livre{shown.length > 1 ? "s" : ""}
          </span>
          <button
            type="button"
            onClick={() => {
              setSelecting((v) => !v);
              setSelected(new Set());
            }}
            className={`rounded border px-3 py-1.5 text-sm ${
              selecting
                ? "border-blue-600 bg-blue-50 text-blue-800"
                : "border-slate-300 hover:bg-slate-100"
            }`}
          >
            ☑ Sélectionner
          </button>
          <div className="ml-auto flex gap-2">
            <Link
              to="/projects"
              className="rounded bg-slate-100 px-3 py-1.5 text-sm hover:bg-slate-200"
            >
              🛠️ Projets
            </Link>
            <Link
              to="/new"
              className="rounded bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
            >
              🆕 Nouveau projet
            </Link>
          </div>
        </div>

        {selecting && (
          <div className="mb-5 flex flex-wrap items-center gap-2 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-sm">
            <span className="font-medium">
              {selected.size} livre{selected.size > 1 ? "s" : ""} sélectionné
              {selected.size > 1 ? "s" : ""}
            </span>
            <button
              type="button"
              onClick={() => setSelected(new Set(shown.map((b) => b.id)))}
              className="text-blue-700 hover:underline"
            >
              Tout sélectionner ({shown.length})
            </button>
            <button
              type="button"
              onClick={() => setSelected(new Set())}
              className="text-blue-700 hover:underline"
            >
              Aucun
            </button>
            {booksStatus.data?.available && (
              <button
                type="button"
                onClick={() =>
                  setSelected(
                    new Set(
                      shown
                        .filter((b) => inBooks[b.id]?.state === "perime")
                        .map((b) => b.id),
                    ),
                  )
                }
                title="Livres déjà dans l'app Livres, dont le PDF a été recompilé depuis l'envoi"
                className="text-amber-700 hover:underline"
              >
                Périmés dans Livres (
                {shown.filter((b) => inBooks[b.id]?.state === "perime").length})
              </button>
            )}
            <input
              list="library-keywords"
              value={kwText}
              onChange={(e) => setKwText(e.target.value)}
              placeholder="mot-clé(s), séparés par des virgules"
              className="ml-4 w-64 rounded border border-slate-300 px-2 py-1"
            />
            <datalist id="library-keywords">
              {folders.sorted.map(([k]) => (
                <option key={k} value={k} />
              ))}
            </datalist>
            {(["add", "remove"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                disabled={
                  selected.size === 0 || !kwText.trim() || bulk.isPending
                }
                onClick={() => {
                  const words = kwText
                    .split(",")
                    .map((w) => w.trim())
                    .filter(Boolean);
                  bulk.mutate(
                    {
                      slugs: [...selected],
                      add: mode === "add" ? words : [],
                      remove: mode === "remove" ? words : [],
                    },
                    { onSuccess: () => setKwText("") },
                  );
                }}
                className={`rounded px-3 py-1 text-white disabled:opacity-40 ${
                  mode === "add"
                    ? "bg-blue-600 enabled:hover:bg-blue-700"
                    : "bg-slate-600 enabled:hover:bg-slate-700"
                }`}
              >
                {mode === "add" ? "＋ Ajouter" : "－ Retirer"}
              </button>
            ))}
            <span className="ml-4 flex items-center gap-1">
              <select
                value={exportFormat}
                onChange={(e) =>
                  setExportFormat(e.target.value as "pdf" | "liseuse" | "epub")
                }
                aria-label="Format à exporter"
                className="rounded border border-slate-300 px-1 py-1"
              >
                <option value="pdf">PDF</option>
                <option value="liseuse">PDF liseuse</option>
                <option value="epub">EPUB</option>
              </select>
              <button
                type="button"
                disabled={selected.size === 0 || exporter.isPending}
                onClick={() =>
                  exporter.mutate({
                    slugs: [...selected],
                    format: exportFormat,
                  })
                }
                className="rounded bg-emerald-600 px-3 py-1 text-white enabled:hover:bg-emerald-700 disabled:opacity-40"
              >
                📚 Envoyer vers Livres (iPad)
              </button>
            </span>
            {exporter.isPending && (
              <span className="text-slate-600">Envoi…</span>
            )}
            {exporter.isError && (
              <span className="text-red-600">
                Export impossible (
                {axios.isAxiosError(exporter.error)
                  ? (exporter.error.response?.data?.detail ??
                    exporter.error.message)
                  : "erreur"}
                )
              </span>
            )}
            {exporter.data && (
              <span className="text-emerald-700">
                {exporter.data.exported.length} envoyé(s)
                {Object.keys(exporter.data.skipped).length > 0 &&
                  `, ${Object.keys(exporter.data.skipped).length} ignoré(s) (non compilés)`}
              </span>
            )}
            {exporter.data &&
              Object.keys(exporter.data.previous ?? {}).length > 0 && (
                <span
                  className="text-orange-700"
                  title={Object.entries(exporter.data.previous ?? {})
                    .map(([t, files]) => `${t} : ${files.join(", ")}`)
                    .join("\n")}
                >
                  ⚠ ancienne copie à supprimer dans Livres :{" "}
                  {Object.values(exporter.data.previous ?? {})
                    .flat()
                    .join(", ")}
                </span>
              )}
            {exporter.data && exporter.data.stale.length > 0 && (
              <span className="text-amber-700">
                ⚠ à recompiler (PDF plus ancien que les sources ou que le PDF normal) :{" "}
                {exporter.data.stale.join(", ")}
              </span>
            )}
            {bulk.isError && <span className="text-red-600">Échec</span>}
            {bulk.data && Object.keys(bulk.data.failed).length > 0 && (
              <span className="text-red-600">
                {Object.keys(bulk.data.failed).length} échec(s)
              </span>
            )}
          </div>
        )}

        {shown.length === 0 ? (
          <p className="text-slate-500">Aucun livre ne correspond.</p>
        ) : (
          <div className="space-y-10">
            {groups.map(([k, items]) => {
              const current =
                items.find((b) => b.id === hovered) ??
                (hovered === null ? items[0] : undefined);
              return (
                <section key={k}>
                  <h2 className="mb-4 border-b border-slate-200 pb-1 text-lg font-semibold text-slate-800">
                    {KIND_LABELS[k]}
                    <span className="ml-2 text-sm font-normal text-slate-500">
                      {items.length}
                    </span>
                  </h2>
                  {view === "covers" ? (
                    /* Matrice unique : les livres isolés sont des tuiles
                       simples ; une collection forme un encart qui garde ses
                       tomes côte à côte et se place dans la matrice comme
                       un seul élément. */
                    <div className="flex flex-wrap items-start gap-x-6 gap-y-8">
                      {parentGroups(collectionRuns(items)).map((group) => {
                        const renderRun = (run: Run, nested: boolean) => {
                          if (!run[0].collection)
                            return (
                              <BookTile
                                key={run[0].id}
                                book={run[0]}
                                selecting={selecting}
                                selected={selected.has(run[0].id)}
                                onToggle={() => toggle(run[0].id)}
                                inBooks={inBooks[run[0].id]}
                              />
                            );
                          const key = `c:${run[0].collection}`;
                          const open = isOpen(key);
                          return (
                          <div
                            key={run[0].id}
                            className={`rounded-lg border border-amber-200 bg-amber-50/60 px-4 pt-2 ${open ? "pb-4" : "pb-2"}`}
                          >
                            <h3 className={`text-sm font-semibold text-slate-700 ${open ? "mb-3" : ""}`}>
                              <button
                                type="button"
                                onClick={() => toggleOpen(key)}
                                aria-expanded={open}
                                title={open ? "Replier" : "Déplier"}
                                className="text-left hover:text-slate-900"
                              >
                              <span className="mr-1 inline-block w-3 text-slate-400">{open ? "▾" : "▸"}</span>
                              📚 {!nested && run[0].parent_collection && (
                                <span className="font-normal text-slate-500">{run[0].parent_collection} › </span>
                              )}
                              {run[0].collection}
                              <span className="ml-2 font-normal text-slate-500">
                                {run.length} tome{run.length > 1 ? "s" : ""}
                              </span>
                              </button>
                            </h3>
                            {open && (
                            <>
                            <SeriesWarnings
                              issues={seriesIssues?.get(run[0].collection) ?? []}
                            />
                            <div className="flex flex-wrap gap-x-6 gap-y-8">
                              {run.map((b) => (
                                <BookTile
                                  key={b.id}
                                  book={b}
                                  selecting={selecting}
                                  selected={selected.has(b.id)}
                                  onToggle={() => toggle(b.id)}
                                  inBooks={inBooks[b.id]}
                                />
                              ))}
                            </div>
                            </>
                            )}
                          </div>
                          );
                        };
                        /* Collection mère : un encadré autour de ses
                           sous-collections, elles-mêmes en encarts. */
                        const parent = group[0][0].collection
                          ? group[0][0].parent_collection
                          : null;
                        if (!parent) return renderRun(group[0], false);
                        const tomes = group.reduce((n, r) => n + r.length, 0);
                        const pkey = `p:${parent}`;
                        const popen = isOpen(pkey);
                        return (
                          <div
                            key={`parent-${group[0][0].id}`}
                            className={`rounded-xl border-2 border-indigo-200 bg-indigo-50/40 px-4 pt-2 ${popen ? "w-full pb-4" : "pb-2"}`}
                          >
                            <h3 className={`text-base font-semibold text-indigo-900 ${popen ? "mb-3" : ""}`}>
                              <button
                                type="button"
                                onClick={() => toggleOpen(pkey)}
                                aria-expanded={popen}
                                title={popen ? "Replier" : "Déplier"}
                                className="text-left hover:text-indigo-700"
                              >
                              <span className="mr-1 inline-block w-3 text-indigo-300">{popen ? "▾" : "▸"}</span>
                              🗂️ {parent}
                              <span className="ml-2 text-sm font-normal text-slate-500">
                                {group.length} sous-collection{group.length > 1 ? "s" : ""}
                                {" · "}
                                {tomes} tome{tomes > 1 ? "s" : ""}
                              </span>
                              </button>
                            </h3>
                            {popen ? (
                              <div className="flex flex-wrap items-start gap-x-6 gap-y-6">
                                {group.map((run) => renderRun(run, true))}
                              </div>
                            ) : (
                              <ul className="ml-4 mt-1 space-y-0.5 text-xs text-slate-600">
                                {group.map((run) => (
                                  <li key={run[0].id}>
                                    📚 {run[0].collection}
                                    <span className="ml-1 text-slate-400">({run.length})</span>
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-end gap-1 border-b-8 border-amber-900/70 pb-0 pt-4">
                        {parentGroups(collectionRuns(items)).map((group) => (
                          <div
                            key={`parent-${group[0][0].id}`}
                            className={`flex items-end gap-1 ${group.length > 1 || group[0][0].parent_collection ? "mr-4 border-b-4 border-indigo-500 pb-1" : ""}`}
                            title={group[0][0].collection ? (group[0][0].parent_collection ?? undefined) : undefined}
                          >
                        {group.map((run) => (
                          <div
                            key={run[0].id}
                            className={`flex items-end gap-1 ${run[0].collection ? "mr-3 border-b-4 border-amber-500" : ""}`}
                            title={run[0].collection ?? undefined}
                          >
                            {run.map((b) => (
                              <BookSpine
                                key={b.id}
                                book={b}
                                active={hovered === b.id}
                                onHover={() => setHovered(b.id)}
                                onClick={() =>
                                  navigate(
                                    defaultFormat(b)
                                      ? readUrl(b)
                                      : `/projects/${b.slug}`,
                                  )
                                }
                              />
                            ))}
                          </div>
                        ))}
                          </div>
                        ))}
                      </div>
                      {current && <BookPreview book={current} />}
                    </>
                  )}
                </section>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
