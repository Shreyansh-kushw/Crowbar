"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { GitCommitHorizontal, PlayCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  formatDuration,
  statusBadgeClass,
  type RunSummaryItem,
} from "@/app/repositories/[id]/page";
import { bffFetch } from "@/lib/api-client";

export default function RunsPage() {
  const runsQuery = useQuery<RunSummaryItem[]>({
    queryKey: ["all-runs"],
    queryFn: () => bffFetch<RunSummaryItem[]>("runs?limit=50"),
  });

  return (
    <AppShell
      title="Recent Runs"
      subtitle="All modernization runs across connected repositories."
    >
      <div className="rounded-xl border border-border bg-surface overflow-hidden">
        {runsQuery.isLoading ? (
          <div className="p-6 text-sm text-muted">Loading runs...</div>
        ) : !runsQuery.data?.length ? (
          <div className="p-10 text-center space-y-2">
            <PlayCircle className="h-8 w-8 text-muted mx-auto" />
            <div className="text-sm font-medium">No runs recorded yet</div>
            <p className="text-xs text-muted">
              Open a connected repository to trigger a run.
            </p>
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
                {runsQuery.data.map((run) => (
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
      </div>
    </AppShell>
  );
}
