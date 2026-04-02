export function normalizeRepoUrl(a) {
  return (a || "").trim().replace(/\/+$/, "").toLowerCase();
}
