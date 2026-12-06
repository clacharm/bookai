import { inDesktopApp, type GitInfo } from "../lib/api";

/** État de synchronisation local/distant, résumé pour le bouton Git de la page projet. */
function gitSync(git: GitInfo): {
  level: "ok" | "warn" | "alert";
  detail: string;
} {
  if (!git.initialized || !git.has_commits) return { level: "ok", detail: "" };
  const ahead = git.ahead ?? 0;
  const behind = git.behind ?? 0;
  if (!git.has_remote) return { level: "alert", detail: "sans distant" };
  const parts: string[] = [];
  if (ahead) parts.push(`↑ ${ahead} à pousser`);
  if (behind) parts.push(`↓ ${behind} à récupérer`);
  if (parts.length) return { level: "alert", detail: parts.join(" · ") };
  if (git.ahead === null || git.ahead === undefined)
    return { level: "alert", detail: "branche non suivie" };
  if (git.n_modified)
    return {
      level: "warn",
      detail: `${git.n_modified} modif${git.n_modified > 1 ? "s" : ""} non commitée${git.n_modified > 1 ? "s" : ""}`,
    };
  return { level: "ok", detail: "synchronisé" };
}

const STYLES = {
  ok: "bg-emerald-50 border-emerald-300 text-emerald-800 hover:bg-emerald-100",
  warn: "bg-amber-50 border-amber-300 text-amber-800 hover:bg-amber-100",
  alert: "bg-red-50 border-red-400 text-red-800 hover:bg-red-100",
} as const;

const TITLES = {
  ok: "Local et distant synchronisés — ouvre la vue Git dans un nouvel onglet",
  warn: "Modifications locales non commitées — ouvre la vue Git dans un nouvel onglet",
  alert:
    "Local et distant ne sont pas synchronisés — ouvre la vue Git dans un nouvel onglet",
} as const;

// Dans l'application de bureau, la vue Git s'ouvre dans la même fenêtre (elle a son
// fil d'Ariane de retour) : un lien `target="_blank"` n'y ferait rien.
/** Bouton « Git » de la page projet : rouge si le distant n'est pas synchro avec le local. */
export function GitLink({ slug, git }: { slug: string; git: GitInfo }) {
  const sync = gitSync(git);
  return (
    <a
      href={`/projects/${slug}/git`}
      target={inDesktopApp ? undefined : "_blank"}
      rel={inDesktopApp ? undefined : "noreferrer"}
      title={TITLES[sync.level]}
      className={`block px-3 py-2 rounded border text-sm text-center ${STYLES[sync.level]}`}
    >
      🌿 Git : modifications, commits, GitHub/GitLab ↗
      {sync.detail && (
        <span className="ml-2 font-semibold">({sync.detail})</span>
      )}
    </a>
  );
}
