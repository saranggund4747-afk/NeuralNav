export const NEO4J_BROWSER_DEFAULT = "http://localhost:7474";

/** HTTP URL for Neo4j Browser (7474). Override with VITE_NEO4J_BROWSER_URL. */
export function getNeo4jBrowserUrl() {
  const v = import.meta.env.VITE_NEO4J_BROWSER_URL;
  return (v && String(v).trim()) || NEO4J_BROWSER_DEFAULT;
}
