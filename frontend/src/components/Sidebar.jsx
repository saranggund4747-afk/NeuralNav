import { Loader2, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import WorkspaceStackIcon from "./WorkspaceStackIcon.jsx";

/**
 * @param {{
 *   applications: { id: string, name: string }[],
 *   activeAppId: string | null,
 *   loading?: boolean,
 *   onSelectApp: (id: string) => void,
 *   onCreateApp: (name: string) => void,
 *   onDeleteApp: (id: string) => Promise<void>,
 * }} props
 */
export default function Sidebar({
  applications,
  activeAppId,
  loading = false,
  onSelectApp,
  onCreateApp,
  onDeleteApp,
}) {
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [deletingId, setDeletingId] = useState(null);
  const [deleteError, setDeleteError] = useState(null);

  async function handleDelete(e, appId) {
    e.stopPropagation();
    setDeleteError(null);
    setDeletingId(appId);
    try {
      await onDeleteApp(appId);
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : String(err));
    } finally {
      setDeletingId(null);
    }
  }

  function submitCreate(e) {
    e.preventDefault();
    const name = newName.trim();
    if (!name) return;
    onCreateApp(name);
    setNewName("");
    setCreating(false);
  }

  return (
    <aside className="flex w-[220px] shrink-0 flex-col border-r border-[#e8e4dc] bg-[#fffefb]">
      <div className="flex items-center gap-2 border-b border-[#e8e4dc] px-3 py-3">
        <WorkspaceStackIcon size={26} />
        <span className="text-[0.68rem] font-bold uppercase tracking-[0.18em] text-nn-muted-light">
          Workspaces
        </span>
      </div>

      <nav className="flex-1 overflow-y-auto p-2">
        {loading && applications.length === 0 ? (
          <div className="flex min-h-[140px] flex-col items-center justify-center gap-2 py-6">
            <Loader2 className="h-8 w-8 animate-spin text-zinc-500" aria-label="Loading workspaces" />
            <span className="text-[11px] font-medium uppercase tracking-wide text-nn-muted-light">
              Loading…
            </span>
          </div>
        ) : null}
        <ul className={`m-0 list-none space-y-1 p-0 ${loading && applications.length === 0 ? "hidden" : ""}`}>
          {applications.map((app) => {
            const active = app.id === activeAppId;
            const isDeleting = deletingId === app.id;
            return (
              <li key={app.id}>
                <div
                  className={`group flex items-center gap-0.5 rounded-[11px] border-[1.5px] ${
                    active
                      ? "border-[#F0C97A] bg-white shadow-sm"
                      : "border-transparent hover:border-[#e8e4dc] hover:bg-white"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelectApp(app.id)}
                    className="flex min-w-0 flex-1 items-center px-2.5 py-2 text-left text-[13px] font-medium text-nn-text"
                  >
                    <span className="truncate">{app.name}</span>
                  </button>
                  <button
                    type="button"
                    onClick={(e) => handleDelete(e, app.id)}
                    disabled={isDeleting}
                    title="Delete workspace"
                    className={`mr-1 rounded-md p-1.5 transition-colors ${
                      isDeleting
                        ? "text-red-500"
                        : "text-nn-muted-light hover:bg-[#fff1f2] hover:text-[#c2410c]"
                    } disabled:opacity-60`}
                  >
                    {isDeleting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-label="Deleting" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                    )}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </nav>

      {deleteError ? (
        <p className="border-t border-[#e8e4dc] px-3 py-2 text-xs text-red-600">{deleteError}</p>
      ) : null}

      <div className="border-t border-[#e8e4dc] p-3">
        {creating ? (
          <form onSubmit={submitCreate} className="space-y-2">
            <input
              autoFocus
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Workspace name"
              className="w-full rounded-[11px] border-[1.5px] border-[#e8e4dc] bg-white px-2.5 py-2 text-sm text-nn-text placeholder:text-nn-muted-light outline-none focus:border-[#F0C97A]"
            />
            <div className="flex gap-2">
              <button
                type="submit"
                className="rounded-[11px] border-[1.5px] border-[#e85a1a] bg-gradient-to-b from-[#FF6B24] to-[#e85a1a] px-3 py-1.5 text-xs font-bold text-white"
              >
                Create
              </button>
              <button
                type="button"
                onClick={() => {
                  setCreating(false);
                  setNewName("");
                }}
                className="rounded-[11px] px-3 py-1.5 text-xs text-nn-muted hover:text-nn-text"
              >
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="flex w-full items-center justify-center gap-2 rounded-[11px] border border-dashed border-[#d6d3d1] py-2.5 text-xs font-semibold text-nn-muted transition hover:border-[#F0C97A] hover:bg-[#FFF5F0] hover:text-nn-text"
          >
            <Plus className="h-3.5 w-3.5" />
            New workspace
          </button>
        )}
      </div>
    </aside>
  );
}
