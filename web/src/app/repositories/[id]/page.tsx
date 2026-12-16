"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  GitBranch,
  GitCommitHorizontal,
  Play,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import type { RepositoryItem } from "@/components/ConnectRepoDrawer";
import { ApiError, bffFetch } from "@/lib/api-client";

export interface RunSummaryItem {
  id: string;
  repository_id: string;
  branch: string;
  status: string;
  phase_scope: string;
  base_commit_sha: string | null;
  last_event_seq: number;
  resumed_from_checkpoint: boolean;
  heartbeat_at: string | null;
  clone_stats_json: Record<string, unknown> | null;
  inventory_summary_json: Record<string, unknown> | null;
  error_summary: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

interface PaginatedRunsResponse {
  items: RunSummaryItem[];
  total: number;
  limit: number;
  offset: number;
}

export function statusBadgeClass(status: string): string {
  if (status === "COMPLETED") {
    return "bg-success/15 text-success border-success/30";
  }
  if (status === "FAILED" || status === "CANCELLED") {
    return "bg-danger/15 text-danger border-danger/30";
  }
  if (status === "COMPLETED_WITH_TEST_WARNINGS") {
    return "bg-warning/15 text-warning border-warning/30";
  }
  return "bg-accent/15 text-accent border-accent/30";
}

export function formatDuration(
  startedAt: string | null,
  completedAt: string | null,
): string {
  if (!startedAt) return "—";
  const start = new Date(startedAt).getTime();
  const end = completedAt ? new Date(completedAt).getTime() : Date.now();
  const seconds = Math.max(0, Math.round((end - start) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const mins = Math.floor(seconds / 60);
  const rem = seconds % 60;
  return `${mins}m ${rem}s`;
}

export default function RepositoryDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const repoId = params.id;

  const [branchOverride, setBranchOverride] = useState("");
  const [offset, setOffset] = useState(0);
  const [triggerError, setTriggerError] = useState<string | null>(null);
  const limit = 10;

  const repoQuery = useQuery<RepositoryItem>({
    queryKey: ["repository", repoId],
    queryFn: () => bffFetch<RepositoryItem>(`repos/${repoId}`),
    enabled: Boolean(repoId),
  });

  const runsQuery = useQuery<PaginatedRunsResponse>({
    queryKey: ["repository-runs", repoId, offset],
    queryFn: () =>
      bffFetch<PaginatedRunsResponse>(
        `repos/${repoId}/runs?limit=${limit}&offset=${offset}`,
      ),
    enabled: Boolean(repoId),
  });

  const triggerMutation = useMutation({
    mutationFn: () =>
      bffFetch<RunSummaryItem>(`repos/${repoId}/runs`, {
        method: "POST",
        body: JSON.stringify(
          branchOverride.trim() ? { branch: branchOverride.trim() } : {},
        ),
      }),
    onSuccess: (created) => {
      setTriggerError(null);
      router.push(`/runs/${created.id}`);
    },
    onError: (err: unknown) => {
      setTriggerError(
        err instanceof ApiError ? err.message : "Failed to trigger run",
      );
    },
  });

  const total = runsQuery.data?.total ?? 0;
  const hasPrev = offset > 0;
  const hasNext = offset + limit < total;

  return (
    <AppShell
      title={repoQuery.data?.full_name ?? "Repository"}
      subtitle={
        repoQuery.data
          ? `Default branch: ${repoQuery.data.default_branch} • ${repoQuery.data.is_private ? "Private" : "Public"}`
          : "Loading repository details..."
      }
      actions={
        <Link
          href="/repositories"
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-border bg-surface-elevated text-xs font-medium text-muted hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>All Repositories</span>
        </Link>
      }
    >
      <div className="space-y-6">
        <div className="rounded-xl border border-border bg-surface p-5 flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-1">
            <div className="text-sm font-semibold">
              Trigger Modernization Run
            </div>
            <p className="text-xs text-muted">
              Performs a credential-isolated shallow clone pinned to{" "}
              <code className="font-mono text-foreground">base_commit_sha</code>{" "}
              and Phase 1 workspace inventory.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              triggerMutation.mutate();
            }}
            className="flex flex-wrap items-center gap-3"
          >
            <div className="relative">
              <GitBranch className="h-3.5 w-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={branchOverride}
                onChange={(e) => setBranchOverride(e.target.value)}
                placeholder={repoQuery.data?.default_branch ?? "branch override"}
                className="pl-8 pr-3 py-2 rounded-lg border border-border bg-surface-elevated text-xs font-mono focus:outline-none focus:border-accent"
              />
            </div>
            <button
              type="submit"
              disabled={triggerMutation.isPending}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-accent text-accent-foreground text-xs font-medium hover:opacity-95 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              <span>
                {triggerMutation.isPending ? "Queueing..." : "Trigger Run"}
              </span>
            </button>
          </form>
        </div>

        {triggerError && (
          <div className="rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-xs text-danger">
            {triggerError}
          </div>
        )}

        <div className="rounded-xl border border-border bg-surface overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between">
            <span className="text-sm font-semibold">Run History</span>
            <span className="text-xs text-muted">{total} total runs</span>
          </div>

          {runsQuery.isLoading ? (
            <div className="p-6 text-sm text-muted">Loading run history...</div>
          ) : !runsQuery.data?.items.length ? (
            <div className="p-8 text-center text-sm text-muted">
              No runs executed for this repository yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-surface-elevated text-muted">
                  <tr>
                    <th className="px-5 py-3 font-medium">Run ID</th>
                    <th className="px-5 py-3 font-medium">Status</th>
                    <th className="px-5 py-3 font-medium">Branch</th>
                    <th className="px-5 py-3 font-medium">Base Commit</th>
                    <th className="px-5 py-3 font-medium">Duration</th>
                    <th className="px-5 py-3 font-medium">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {runsQuery.data.items.map((run) => (
                    <tr key={run.id} className="hover:bg-surface-elevated/60">
                      <td className="px-5 py-3.5 font-mono">
                        <Link
                          href={`/runs/${run.id}`}
                          className="text-accent hover:underline"
                        >
                          {run.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="px-5 py-3.5">
                        <span
                          className={`inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${statusBadgeClass(run.status)}`}
                        >
                          {run.status}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 font-mono">{run.branch}</td>
                      <td className="px-5 py-3.5 font-mono text-muted">
                        {run.base_commit_sha ? (
                          <span className="inline-flex items-center gap-1 text-foreground">
                            <GitCommitHorizontal className="h-3.5 w-3.5 text-muted" />
                            {run.base_commit_sha.slice(0, 10)}
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-muted">
                        {formatDuration(run.started_at, run.completed_at)}
                      </td>
                      <td className="px-5 py-3.5 text-muted">
                        {new Date(run.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {total > limit && (
            <div className="px-5 py-3 border-t border-border flex items-center justify-between text-xs text-muted">
              <span>
                Showing {offset + 1}–{Math.min(offset + limit, total)} of{" "}
                {total}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={!hasPrev}
                  onClick={() => setOffset(Math.max(0, offset - limit))}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-border disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  <span>Prev</span>
                </button>
                <button
                  type="button"
                  disabled={!hasNext}
                  onClick={() => setOffset(offset + limit)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-border disabled:opacity-40"
                >
                  <span>Next</span>
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
