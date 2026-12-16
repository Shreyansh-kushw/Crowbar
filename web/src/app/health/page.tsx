"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, RefreshCw, XCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { bffFetch } from "@/lib/api-client";

interface HealthResponse {
  status: "ok" | "degraded";
  checks: {
    postgres: string;
    valkey: string;
    workspace_writable: boolean;
  };
  auth_mode: string;
  version: string;
}

function StatusCard({
  label,
  value,
  healthy,
}: {
  label: string;
  value: string;
  healthy: boolean;
}) {
  return (
    <div className="rounded-xl border border-border bg-surface p-5 flex items-center justify-between">
      <div>
        <div className="text-xs text-muted">{label}</div>
        <div className="text-base font-semibold font-mono mt-1">{value}</div>
      </div>
      {healthy ? (
        <CheckCircle2 className="h-5 w-5 text-success" />
      ) : (
        <XCircle className="h-5 w-5 text-danger" />
      )}
    </div>
  );
}

export default function SystemHealthPage() {
  const healthQuery = useQuery<HealthResponse>({
    queryKey: ["system-health"],
    queryFn: () => bffFetch<HealthResponse>("health"),
    refetchInterval: 15_000,
  });

  const data = healthQuery.data;

  return (
    <AppShell
      title="System Health"
      subtitle="Live readiness probes across the control plane API, PostgreSQL, Valkey, and workspace storage."
      actions={
        <button
          type="button"
          onClick={() => void healthQuery.refetch()}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-border bg-surface-elevated hover:bg-border/40 text-xs font-medium"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${healthQuery.isFetching ? "animate-spin" : ""}`}
          />
          <span>Refresh</span>
        </button>
      }
    >
      {healthQuery.isLoading ? (
        <div className="text-sm text-muted">Checking control-plane health...</div>
      ) : healthQuery.isError || !data ? (
        <div className="rounded-xl border border-danger/40 bg-danger/10 p-4 text-sm text-danger">
          Unable to reach FastAPI `/api/v1/health` via BFF proxy.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <StatusCard
              label="Control Plane API"
              value={`${data.status} (v${data.version})`}
              healthy={data.status === "ok"}
            />
            <StatusCard
              label="PostgreSQL 18"
              value={data.checks.postgres}
              healthy={data.checks.postgres === "ok"}
            />
            <StatusCard
              label="Valkey 9"
              value={data.checks.valkey}
              healthy={data.checks.valkey === "ok"}
            />
            <StatusCard
              label="Workspace Volume"
              value={data.checks.workspace_writable ? "writable" : "read-only"}
              healthy={data.checks.workspace_writable}
            />
            <StatusCard
              label="Auth Mode"
              value={data.auth_mode}
              healthy={Boolean(data.auth_mode)}
            />
          </div>
        </div>
      )}
    </AppShell>
  );
}
