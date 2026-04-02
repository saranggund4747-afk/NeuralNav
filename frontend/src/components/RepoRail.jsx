import { AlertCircle, GitBranch, Loader2 } from "lucide-react";
import { useState } from "react";

/**
 * @param {{
 *   activeApp: { id: string, name: string } | null,
 *   repos: { url: string, jobId?: string, ingestStatus?: string, error?: string | null }[],
 *   reposLoading?: boolean,
 *   onRequestAdd: () => void,
 *   onDeleteRepo: (repoUrl: string) => Promise<void>,
 * }} props
 */
export default function RepoRail({
  activeApp,
  repos,
  reposLoading = false,
  onRequestAdd,
  onDeleteRepo,
}) {
  const [deletingUrl, setDeletingUrl] = useState(null);
  const [deleteRepoError, setDeleteRepoError] = useState(null);

  function shortLabel(url) {
    let s = url.replace(/^https?:\/\/github\.com\//i, "");
    if (s.length > 36) return `${s.slice(0, 33)}…`;
    return s;
  }

  async function handleRemove(url) {
    setDeleteRepoError(null);
    setDeletingUrl(url);
    try {
      await onDeleteRepo(url);
    } catch (err) {
      setDeleteRepoError(err instanceof Error ? err.message : String(err));
    } finally {
      setDeletingUrl(null);
    }
  }

  return (
    <div className="rounded-2xl border border-[#e8e4dc] bg-white p-5 shadow-[0_4px_24px_rgba(15,23,42,0.05)]">
      <p className="mb-1 mt-0 text-[0.68rem] font-bold uppercase tracking-[0.18em] text-nn-muted-light">
        Repositories
      </p>
      <p className="mb-3 mt-0 text-xs leading-snug text-nn-muted">
        Queries use every indexed repo in this workspace.
      </p>

      {!activeApp ? (
        <p className="ws-empty-repos m-0 rounded-xl border border-dashed border-stone-300 bg-[#fafafa] p-4 text-center text-sm text-nn-muted">
          Create or select a workspace to manage repositories.
        </p>
      ) : reposLoading ? (
        <div className="flex min-h-[120px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-stone-200 bg-[#fafafa] py-8">
          <Loader2 className="h-8 w-8 animate-spin text-zinc-500" aria-label="Loading repositories" />
          <span className="text-xs text-nn-muted">Loading repositories…</span>
        </div>
      ) : repos.length === 0 ? (
        <p className="ws-empty-repos m-0 rounded-xl border border-dashed border-stone-300 bg-[#fafafa] p-4 text-center text-sm text-nn-muted">
          No repositories
        </p>
      ) : (
        <ul className="m-0 list-none space-y-2 p-0">
          {repos.map((r) => {
            const st = (r.ingestStatus || "").toLowerCase();
            const polling = st === "pending" || st === "running";
            const failed = st === "failed";
            const removeDisabled = polling || deletingUrl === r.url;

            return (
              <li key={r.url} className="flex gap-2">
                <div className="flex min-w-0 flex-1 items-center gap-2 rounded-[11px] border-[1.5px] border-[#e8e4dc] bg-[#fafafa] px-3 py-2.5 text-left text-sm font-medium text-nn-text">
                  {polling ? (
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin text-nn-muted-light" aria-label="Ingesting" />
                  ) : failed ? (
                    <AlertCircle className="h-4 w-4 shrink-0 text-red-500" aria-label="Failed" />
                  ) : (
                    <GitBranch className="h-4 w-4 shrink-0 text-nn-muted-light" aria-hidden />
                  )}
                  <span className="min-w-0 truncate" title={r.url}>
                    {shortLabel(r.url)}
                  </span>
                </div>
                <button
                  type="button"
                  title={polling ? "Wait for ingest to finish" : "Remove this repository"}
                  disabled={removeDisabled}
                  onClick={() => handleRemove(r.url)}
                  className="min-w-[2.25rem] shrink-0 rounded-[11px] border-[1.5px] border-[#e8e4dc] bg-white px-2 py-2.5 text-sm font-bold text-[#c2410c] transition hover:border-[#fecaca] hover:bg-[#fff1f2] hover:text-[#b91c1c] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {deletingUrl === r.url ? (
                    <Loader2 className="mx-auto h-4 w-4 animate-spin" aria-label="Removing" />
                  ) : (
                    "×"
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <div className="mt-4">
        <button
          type="button"
          onClick={onRequestAdd}
          disabled={!activeApp}
          className="w-full rounded-[11px] border-[1.5px] border-[#F0C97A] bg-white py-2.5 text-sm font-semibold text-nn-text transition hover:border-[#ffb347] hover:bg-[#FFF5F0] disabled:cursor-not-allowed disabled:opacity-45"
        >
          + Add repo
        </button>
      </div>

      {deleteRepoError ? <p className="mt-3 text-xs text-red-600">{deleteRepoError}</p> : null}
    </div>
  );
}
