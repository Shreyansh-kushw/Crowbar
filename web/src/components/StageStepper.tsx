"use client";

import { CheckCircle2, Circle, Clock, Loader2, XCircle } from "lucide-react";

const PHASE1_STAGES = [
  { key: "QUEUED", label: "Queued" },
  { key: "CLONING", label: "Shallow Clone (GIT_ASKPASS)" },
  { key: "AUDITING", label: "Inventory Scan (Phase 1)" },
  { key: "COMPLETED", label: "Foundation Complete" },
] as const;

const UPCOMING_STAGES = [
  { key: "PLANNING", label: "Upgrade Plan", phase: "Phase 2" },
  { key: "AWAITING_APPROVAL", label: "Human Approval", phase: "Phase 2" },
  { key: "PREPARING_SANDBOX", label: "Docker Sandbox", phase: "Phase 3" },
  { key: "BASELINE_TESTING", label: "Baseline Tests", phase: "Phase 3" },
  { key: "MIGRATING", label: "Hybrid Migration", phase: "Phase 4" },
  { key: "VERIFYING", label: "Target Verification", phase: "Phase 5" },
  { key: "PUBLISHING_PR", label: "Publish GitHub PR", phase: "Phase 5" },
] as const;

function phase1StageIndex(status: string): number {
  const idx = PHASE1_STAGES.findIndex((s) => s.key === status);
  if (idx >= 0) return idx;
  if (status === "FAILED" || status === "CANCELLED") return 2;
  return 0;
}

export function StageStepper({ status }: { status: string }) {
  const activeIdx = phase1StageIndex(status);
  const isTerminalFailure = status === "FAILED" || status === "CANCELLED";
  const isCompleted =
    status === "COMPLETED" || status === "COMPLETED_WITH_TEST_WARNINGS";

  return (
    <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-muted">
          Execution Pipeline
        </span>
        <span className="text-[11px] text-muted">
          Phase 1 Control Plane • Phases 2–5 stages queued for upcoming milestones
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {PHASE1_STAGES.map((stage, idx) => {
          const done = isCompleted || idx < activeIdx;
          const current = !isCompleted && !isTerminalFailure && idx === activeIdx;
          const errored = isTerminalFailure && idx === activeIdx;

          return (
            <div
              key={stage.key}
              className={`rounded-lg border px-3.5 py-2.5 flex items-center gap-2.5 text-xs ${
                errored
                  ? "border-danger/50 bg-danger/10 text-danger"
                  : done
                    ? "border-success/40 bg-success/10 text-success"
                    : current
                      ? "border-accent/50 bg-accent/10 text-accent"
                      : "border-border bg-surface-elevated text-muted"
              }`}
            >
              {errored ? (
                <XCircle className="h-4 w-4 shrink-0" />
              ) : done ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              ) : current ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
              ) : (
                <Circle className="h-4 w-4 shrink-0" />
              )}
              <div className="min-w-0">
                <div className="font-medium truncate">{stage.label}</div>
                <div className="text-[10px] font-mono opacity-80">
                  {stage.key}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border/70">
        {UPCOMING_STAGES.map((stage) => (
          <span
            key={stage.key}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-border/70 bg-surface-elevated/50 text-[11px] text-muted"
          >
            <Clock className="h-3 w-3 opacity-70" />
            <span>{stage.label}</span>
            <span className="font-mono text-[10px] opacity-60">
              ({stage.phase})
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}
