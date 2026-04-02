/**
 * NeuralNav backend (FastAPI). Base URL override: VITE_API_URL.
 *
 * Delete endpoints match the server: DELETE /application and DELETE /repo with JSON bodies.
 */

const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function parseErrorResponse(res) {
  let message = res.statusText || `HTTP ${res.status}`;
  try {
    const data = await res.json();
    const d = data?.detail;
    if (typeof d === "string") message = d;
    else if (d != null) message = JSON.stringify(d);
  } catch {
    try {
      const text = await res.text();
      if (text) message = text.slice(0, 500);
    } catch {
      /* ignore */
    }
  }
  return message;
}

async function jsonOrEmpty(res) {
  const ct = res.headers.get("content-type") || "";
  if (!ct.includes("application/json")) return null;
  try {
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * @returns {Promise<{ applications: { id: string, name: string }[] }>}
 */
export async function fetchApplications() {
  const res = await fetch(`${BASE_URL}/applications`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  const data = await jsonOrEmpty(res);
  return data ?? { applications: [] };
}

/**
 * @param {string} applicationId
 * @returns {Promise<{ repos: { url: string, status: string }[] }>}
 */
export async function fetchApplicationRepos(applicationId) {
  const id = (applicationId || "").trim();
  if (!id) throw new Error("application id required");

  const res = await fetch(`${BASE_URL}/applications/${encodeURIComponent(id)}/repos`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  if (res.status === 404) {
    const err = new Error("Unknown application");
    err.code = "APP_NOT_FOUND";
    throw err;
  }
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  const data = await jsonOrEmpty(res);
  return data ?? { repos: [] };
}

/**
 * @param {{ repo_urls: string[], application: string }} body
 * @returns {Promise<{ jobs: { job_id: string, repo_url: string, poll_path: string }[] }>}
 */
export async function batchIngest(body) {
  const res = await fetch(`${BASE_URL}/ingest/batch`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  return jsonOrEmpty(res);
}

/**
 * @param {string} jobId
 * @returns {Promise<{
 *   job_id: string,
 *   status: string,
 *   repo_url?: string,
 *   result?: unknown,
 *   error?: string | null
 * }>}
 */
export async function getJobStatus(jobId) {
  const res = await fetch(`${BASE_URL}/jobs/${encodeURIComponent(jobId)}`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  const data = await jsonOrEmpty(res);
  if (!data) throw new Error("Empty job response");
  return data;
}

/**
 * Backend: POST /chat (aliases: /query, /ask). Body: { question, application | repo_url, history? }.
 * @param {{
 *   question: string,
 *   application?: string,
 *   repo_url?: string,
 *   history?: { role: 'user' | 'assistant', content: string }[],
 * }} body
 */
export async function chatQuery(body) {
  const payload = {
    question: body.question,
  };
  if (body.application != null && body.application !== "") {
    payload.application = body.application;
  }
  if (body.repo_url != null && body.repo_url !== "") {
    payload.repo_url = body.repo_url;
  }
  if (Array.isArray(body.history) && body.history.length > 0) {
    payload.history = body.history.map((m) => ({
      role: m.role,
      content: m.content,
    }));
  }

  const res = await fetch(`${BASE_URL}/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  return jsonOrEmpty(res);
}

/**
 * Delete application and all its repos on the server (DELETE /application).
 * @param {string} applicationId
 */
export async function deleteApplication(applicationId) {
  const id = (applicationId || "").trim();
  if (!id) throw new Error("application id required");

  const res = await fetch(`${BASE_URL}/application`, {
    method: "DELETE",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ application: id }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  return jsonOrEmpty(res);
}

/**
 * Remove one ingested repo from Neo4j + disk (DELETE /repo).
 * @param {string} repoUrl
 */
export async function deleteRepository(repoUrl) {
  const url = (repoUrl || "").trim();
  if (!url) throw new Error("repo_url required");

  const res = await fetch(`${BASE_URL}/repo`, {
    method: "DELETE",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ repo_url: url }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorResponse(res));
  }
  return jsonOrEmpty(res);
}

export { BASE_URL };
