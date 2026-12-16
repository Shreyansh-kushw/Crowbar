"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  GitBranch,
  GitCommitHorizontal,
  RotateCcw,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LogTerminal } from "@/components/LogTerminal";
import { StageStepper } from "@/components/StageStepper";
import { useRunEvents } from "@/hooks/useRunEvents";
import {
  statusBadgeClass,
  type RunSummaryItem,
} from "@/app/repositories/[id]/page";
import { bffFetch } from "@/lib/api-client";

export default function RunDetailPage() {
  const params = useParams<{ id: string }>();
  const runId = params.id;

  const runQuery = useQuery<RunSummaryItem>({
    queryKey: ["run", runId],
    queryFn: () => bffFetch<RunSummaryItem>(`runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (
        status === "COMPLETED" ||
        status === "COMPLETED_WITH_TEST_WARNINGS" ||
        status === "FAILED" ||
        status === "CANCELLED"
      ) {
        return false;
      }
      return 4000;
    },
  });

  const { events, connectionState, currentStatus, resumedFromCheckpoint } =
    useRunEvents(runId, runQuery.data?.status);

  const run = runQuery.data;
  const effectiveStatus = currentStatus ?? run?.status ?? "QUEUED";
  const wasResumed =
    resumedFromCheckpoint || Boolean(run?.resumed_from_checkpoint);

  return (
    <AppShell
      title={`Run ${runId ? runId.slice(0, 8) : ""}`}
      subtitle={
        run
          ? `Phase Scope: ${run.phase_scope} • Created ${new Date(run.created_at).toLocaleString()}`
          : "Loading run metadata..."
      }
      actions={
        <div className="flex items-center gap-2">
          {run && (
            <Link
              href={`/repositories/${run.repository_id}`}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-border bg-surface-elevated text-xs font-medium text-muted hover:text-foreground"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Repository</span>
            </Link>
          )}
        </div>
      }
    >
      {runQuery.isLoading ? (
        <div className="text-sm text-muted">Loading run details...</div>
      ) : runQuery.isError || !run ? (
        <div className="rounded-xl border border-danger/40 bg-danger/10 p-4 text-sm text-danger">
          Failed to load run details.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-xl border border-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span
                className={`inline-flex px-2.5 py-1 rounded-full font-medium border ${statusBadgeClass(effectiveStatus)}`}
              >
                {effectiveStatus}
              </span>

              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-elevated border border-border font-mono">
                <GitBranch className="h-3.5 w-3.5 text-muted" />
                {run.branch}
              </span>

              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-elevated border border-border font-mono">
                <GitCommitHorizontal className="h-3.5 w-3.5 text-muted" />
                {run.base_commit_sha
                  ? run.base_commit_sha.slice(0, 12)
                  : "pending SHA"}
              </span>

              {wasResumed && (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-warning/15 text-warning border border-warning/30 font-medium">
                  <RotateCcw className="h-3.5 w-3.5" />
                  Restart-Resumed
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs text-muted font-mono">
              {run.clone_stats_json && (
                <span>
                  Files:{" "}
                  {String(run.clone_stats_json.file_count ?? 0)} (
                  {String(run.clone_stats_json.python_file_count ?? 0)} .py)
                </span>
              )}
              {run.inventory_summary_json &&
                Array.isArray(run.inventory_summary_json.manifests_detected) && (
                  <span>
                    Manifests:{" "}
                    {run.inventory_summary_json.manifests_detected.length
                      ? run.inventory_summary_json.manifests_detected.join(", ")
                      : "none"}
                  </span>
                )}
            </div>
          </div>

          {run.error_summary && (
            <div className="rounded-xl border border-danger/40 bg-danger/10 p-4 text-xs text-danger font-mono">
              {run.error_summary}
            </div>
          )}

          <StageStepper status={effectiveStatus} />

          <LogTerminal events={events} connectionState={connectionState} />
        </div>
      )}
    </AppShell>
  );
}
