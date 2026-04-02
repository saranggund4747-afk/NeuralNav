import { useEffect, useState } from "react";

/**
 * @param {{
 *   open: boolean,
 *   onClose: () => void,
 *   onAdd: (urls: string[]) => Promise<void>,
 *   disabled?: boolean,
 * }} props
 */
export default function AddRepoDialog({ open, onClose, onAdd, disabled }) {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (open) {
      setUrl("");
      setErr(null);
    }
  }, [open]);

  if (!open) return null;

  async function handleAdd(e) {
    e.preventDefault();
    const u = url.trim();
    if (!u) return;
    setErr(null);
    setBusy(true);
    try {
      await onAdd([u]);
      onClose();
    } catch (er) {
      setErr(er instanceof Error ? er.message : String(er));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="w-full max-w-md rounded-2xl border border-[#e8e4dc] bg-white p-6 shadow-[0_4px_24px_rgba(15,23,42,0.08)]"
        role="dialog"
        aria-labelledby="add-repo-title"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <h2 id="add-repo-title" className="mb-1 text-lg font-bold text-nn-text">
          Add repository
        </h2>
        <p className="mb-3 text-xs text-nn-muted">GitHub URL</p>
        <form onSubmit={handleAdd} className="space-y-4">
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://github.com/org/repo"
            disabled={disabled || busy}
            className="w-full rounded-[11px] border-[1.5px] border-[#e8e4dc] bg-white px-3 py-2.5 text-sm text-nn-text placeholder:text-nn-muted-light outline-none focus:border-[#F0C97A]"
            autoFocus
          />
          {err ? <p className="text-xs text-red-600">{err}</p> : null}
          <div className="flex gap-3">
            <button
              type="submit"
              disabled={disabled || busy || !url.trim()}
              className="flex-1 rounded-[11px] border-[1.5px] border-[#e85a1a] bg-gradient-to-b from-[#FF6B24] to-[#e85a1a] py-2.5 text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-45"
            >
              {busy ? "Adding…" : "Add"}
            </button>
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              className="flex-1 rounded-[11px] border border-[#e8e4dc] bg-white py-2.5 text-sm font-medium text-nn-text hover:bg-[#fffefb]"
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
