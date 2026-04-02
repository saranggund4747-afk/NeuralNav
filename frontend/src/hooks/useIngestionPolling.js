import { useEffect, useRef } from "react";
import { getJobStatus } from "../services/api";

const POLL_MS = 3000;

/**
 * Polls GET /jobs/{job_id} for each active job every 3s until completed or failed.
 *
 * @param {Array<{ jobId: string, repoUrl: string, applicationId: string }>} activeJobs
 * @param {(jobId: string, payload: { status: string, error?: string | null, result?: unknown }) => void} onUpdate
 */
export function useIngestionPolling(activeJobs, onUpdate) {
  const onUpdateRef = useRef(onUpdate);
  onUpdateRef.current = onUpdate;

  const jobsKey = activeJobs.map((j) => j.jobId).join("|");

  useEffect(() => {
    if (!activeJobs.length) return undefined;

    let cancelled = false;
    const terminal = new Set();
    const snapshot = [...activeJobs];

    const tick = async () => {
      for (const job of snapshot) {
        if (cancelled || terminal.has(job.jobId)) continue;
        try {
          const data = await getJobStatus(job.jobId);
          const status = (data.status || "").toLowerCase();
          onUpdateRef.current(job.jobId, {
            status,
            error: data.error ?? null,
            result: data.result,
          });
          if (status === "completed" || status === "failed") {
            terminal.add(job.jobId);
          }
        } catch (e) {
          const msg = e instanceof Error ? e.message : String(e);
          onUpdateRef.current(job.jobId, {
            status: "failed",
            error: msg,
            result: null,
          });
          terminal.add(job.jobId);
        }
      }
    };

    tick();
    const id = window.setInterval(tick, POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [jobsKey]);
}
