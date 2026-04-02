import { useCallback, useEffect, useMemo, useState } from "react";
import AddRepoDialog from "./components/AddRepoDialog.jsx";
import ChatInterface from "./components/ChatInterface.jsx";
import RepoRail from "./components/RepoRail.jsx";
import Sidebar from "./components/Sidebar.jsx";
import WorkspaceHeader from "./components/WorkspaceHeader.jsx";
import { useIngestionPolling } from "./hooks/useIngestionPolling";
import {
  batchIngest,
  chatQuery,
  deleteApplication,
  deleteRepository,
  fetchApplicationRepos,
  fetchApplications,
} from "./services/api";
import { normalizeRepoUrl } from "./utils/repoUrl.js";

function mapRepoFromApi(row) {
  const s = (row.status || "").toLowerCase();
  if (s === "completed") {
    return { url: row.url, ingestStatus: "completed" };
  }
  if (s === "failed") {
    return { url: row.url, ingestStatus: "failed", error: row.error ?? null };
  }
  return { url: row.url, ingestStatus: "idle" };
}

function mergeRepoLists(existing, urls, jobMap) {
  const byUrl = new Map(existing.map((r) => [normalizeRepoUrl(r.url), { ...r }]));
  for (const u of urls) {
    const key = normalizeRepoUrl(u);
    const jobId = jobMap.get(key);
    const prev = byUrl.get(key);
    byUrl.set(key, {
      url: u.trim(),
      jobId: jobId ?? prev?.jobId,
      ingestStatus: jobId ? "pending" : prev?.ingestStatus ?? "idle",
      error: prev?.error ?? null,
    });
  }
  return Array.from(byUrl.values());
}

export default function App() {
  const [applications, setApplications] = useState([]);
  const [activeAppId, setActiveAppId] = useState(null);
  const [hydratingApps, setHydratingApps] = useState(true);
  const [hydratingRepos, setHydratingRepos] = useState(false);
  const [pollingJobs, setPollingJobs] = useState([]);
  const [addRepoOpen, setAddRepoOpen] = useState(false);
  const activeApp = useMemo(
    () => applications.find((a) => a.id === activeAppId) ?? null,
    [applications, activeAppId],
  );

  const repos = activeApp?.repos ?? [];

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setHydratingApps(true);
      try {
        const data = await fetchApplications();
        const rows = data?.applications ?? [];
        const mapped = rows.map((a) => ({
          id: a.id,
          name: typeof a.name === "string" && a.name.trim() ? a.name.trim() : a.id,
          repos: [],
        }));
        if (!cancelled) {
          setApplications(mapped);
          setActiveAppId((cur) => {
            if (cur != null && mapped.some((a) => a.id === cur)) return cur;
            return mapped[0]?.id ?? null;
          });
        }
      } catch (e) {
        console.error("Failed to hydrate applications", e);
        if (!cancelled) setApplications([]);
      } finally {
        if (!cancelled) setHydratingApps(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!activeAppId || hydratingApps) return;
    let cancelled = false;
    (async () => {
      setHydratingRepos(true);
      try {
        const data = await fetchApplicationRepos(activeAppId);
        const nextRepos = (data?.repos ?? []).map(mapRepoFromApi);
        if (!cancelled) {
          setApplications((prev) =>
            prev.map((a) => (a.id === activeAppId ? { ...a, repos: nextRepos } : a)),
          );
        }
      } catch (e) {
        if (e?.code === "APP_NOT_FOUND") {
          /* workspace exists only in the client until the first successful ingest */
        } else {
          console.error("Failed to hydrate repositories", e);
        }
      } finally {
        if (!cancelled) setHydratingRepos(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeAppId, hydratingApps]);

  const onJobUpdate = useCallback((jobId, payload) => {
    const status = (payload.status || "").toLowerCase();
    setApplications((prev) =>
      prev.map((app) => ({
        ...app,
        repos: app.repos.map((r) => {
          if (r.jobId !== jobId) return r;
          return {
            ...r,
            ingestStatus: status,
            error: payload.error ?? null,
          };
        }),
      })),
    );
    if (status === "completed" || status === "failed") {
      setPollingJobs((pj) => pj.filter((j) => j.jobId !== jobId));
    }
  }, []);

  useIngestionPolling(pollingJobs, onJobUpdate);

  function handleCreateApp(name) {
    const id = `app-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    setApplications((prev) => [...prev, { id, name: name.trim(), repos: [] }]);
    setActiveAppId(id);
  }

  async function handleDeleteApp(appId) {
    await deleteApplication(appId);
    setApplications((prev) => {
      const next = prev.filter((a) => a.id !== appId);
      setActiveAppId((cur) => {
        if (cur !== appId) return cur;
        return next[0]?.id ?? null;
      });
      setPollingJobs((pj) => pj.filter((j) => j.applicationId !== appId));
      return next;
    });
  }

  async function handleIngestUrls(urls) {
    if (!activeAppId) return;
    const res = await batchIngest({ repo_urls: urls, application: activeAppId });
    const jobs = res?.jobs ?? [];
    const jobMap = new Map(
      jobs.map((j) => [normalizeRepoUrl(j.repo_url), j.job_id]),
    );

    setApplications((prev) =>
      prev.map((app) => {
        if (app.id !== activeAppId) return app;
        return {
          ...app,
          repos: mergeRepoLists(app.repos, urls, jobMap),
        };
      }),
    );

    setPollingJobs((pj) => {
      const next = [...pj];
      for (const j of jobs) {
        if (!next.some((x) => x.jobId === j.job_id)) {
          next.push({
            jobId: j.job_id,
            repoUrl: j.repo_url,
            applicationId: activeAppId,
          });
        }
      }
      return next;
    });
  }

  async function handleDeleteRepo(repoUrl) {
    await deleteRepository(repoUrl);
    const key = normalizeRepoUrl(repoUrl);
    setApplications((prev) =>
      prev.map((app) => {
        if (app.id !== activeAppId) return app;
        return {
          ...app,
          repos: app.repos.filter((r) => normalizeRepoUrl(r.url) !== key),
        };
      }),
    );
  }

  async function handleChatSend({ question, history }) {
    if (!activeAppId) throw new Error("No application selected");
    const data = await chatQuery({
      question,
      application: activeAppId,
      history: history ?? [],
    });
    const text = data?.answer ?? data?.response ?? "";
    if (typeof text !== "string" || !text) {
      throw new Error("Empty response from server");
    }
    return { role: "assistant", content: text };
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-white font-sans text-nn-text">
      <header className="shrink-0 border-b border-[#e8e4dc] px-6 py-5">
        <div className="mx-auto max-w-[1180px]">
          <WorkspaceHeader />
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <Sidebar
          applications={applications}
          activeAppId={activeAppId}
          loading={hydratingApps}
          onSelectApp={setActiveAppId}
          onCreateApp={handleCreateApp}
          onDeleteApp={handleDeleteApp}
        />

        <div className="mx-auto flex min-h-0 w-full max-w-[1180px] flex-1 gap-8 overflow-y-auto px-6 py-6">
          <div className="w-full min-w-0 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,2.15fr)] lg:gap-8">
            <div className="mb-6 min-h-0 lg:mb-0">
              <RepoRail
                activeApp={activeApp}
                repos={repos}
                reposLoading={hydratingRepos}
                onRequestAdd={() => setAddRepoOpen(true)}
                onDeleteRepo={handleDeleteRepo}
              />
            </div>
            <div className="flex min-h-[420px] min-w-0 flex-col lg:min-h-0">
              <ChatInterface
                key={activeAppId ?? "none"}
                activeAppId={activeAppId}
                onSend={handleChatSend}
              />
            </div>
          </div>
        </div>
      </div>

      <AddRepoDialog
        open={addRepoOpen}
        onClose={() => setAddRepoOpen(false)}
        onAdd={handleIngestUrls}
        disabled={!activeAppId}
      />

    </div>
  );
}
