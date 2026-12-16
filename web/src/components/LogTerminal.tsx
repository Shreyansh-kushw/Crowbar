"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Copy, Pause, Play, Terminal } from "lucide-react";
import type {
  RunEventRecord,
  SseConnectionState,
} from "@/hooks/useRunEvents";

const LEVEL_STYLES: Record<string, string> = {
  info: "text-foreground",
  warn: "text-warning",
  error: "text-danger",
};

export function LogTerminal({
  events,
  connectionState,
}: {
  events: RunEventRecord[];
  connectionState: SseConnectionState;
}) {
  const [autoScroll, setAutoScroll] = useState(true);
  const [levelFilter, setLevelFilter] = useState<string>("all");
  const [copied, setCopied] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const filteredEvents = useMemo(() => {
    if (levelFilter === "all") return events;
    return events.filter((ev) => ev.level === levelFilter);
  }, [events, levelFilter]);

  useEffect(() => {
    if (autoScroll && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [filteredEvents.length, autoScroll]);

  async function copyLogs() {
    const text = filteredEvents
      .map(
        (ev) =>
          `[${ev.created_at}] [${ev.seq}] [${ev.stage}] [${ev.level.toUpperCase()}] ${ev.message}`,
      )
      .join("\n");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  const badge =
    connectionState === "live"
      ? { label: "Live", cls: "bg-success/15 text-success border-success/30" }
      : connectionState === "reconnecting"
        ? {
            label: "Reconnecting",
            cls: "bg-warning/15 text-warning border-warning/30",
          }
        : { label: "Ended", cls: "bg-surface-elevated text-muted border-border" };

  return (
    <div className="rounded-xl border border-border bg-surface overflow-hidden flex flex-col">
      <div className="px-4 py-3 border-b border-border bg-surface-elevated flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs font-semibold">
            <Terminal className="h-4 w-4 text-accent" />
            <span>Redacted Execution Logs</span>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border ${badge.cls}`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                connectionState === "live"
                  ? "bg-success animate-pulse"
                  : connectionState === "reconnecting"
                    ? "bg-warning animate-pulse"
                    : "bg-muted"
              }`}
            />
            {badge.label}
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <select
            aria-label="Filter log level"
            value={levelFilter}
            onChange={(e) => setLevelFilter(e.target.value)}
            className="px-2.5 py-1 rounded border border-border bg-background text-xs focus:outline-none focus:border-accent"
          >
            <option value="all">All levels</option>
            <option value="info">Info</option>
            <option value="warn">Warn</option>
            <option value="error">Error</option>
          </select>

          <button
            type="button"
            onClick={() => setAutoScroll((v) => !v)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-border bg-background hover:bg-surface text-xs"
          >
            {autoScroll ? (
              <>
                <Pause className="h-3 w-3" />
                <span>Pause scroll</span>
              </>
            ) : (
              <>
                <Play className="h-3 w-3" />
                <span>Auto-scroll</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => void copyLogs()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-border bg-background hover:bg-surface text-xs"
          >
            {copied ? (
              <>
                <Check className="h-3 w-3 text-success" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <Copy className="h-3 w-3" />
                <span>Copy</span>
              </>
            )}
          </button>
        </div>
      </div>

      <div className="p-4 h-96 overflow-y-auto bg-background font-mono text-xs space-y-1.5">
        {!filteredEvents.length ? (
          <div className="text-muted">Waiting for run events...</div>
        ) : (
          filteredEvents.map((ev) => (
            <div
              key={ev.seq}
              className="flex items-start gap-2.5 leading-relaxed break-words"
            >
              <span className="text-muted/70 shrink-0 select-none">
                #{String(ev.seq).padStart(3, "0")}
              </span>
              <span className="text-muted shrink-0">
                {new Date(ev.created_at).toLocaleTimeString()}
              </span>
              <span className="px-1.5 py-0.2 rounded bg-surface-elevated border border-border text-[10px] text-muted shrink-0">
                {ev.stage}
              </span>
              <span className={LEVEL_STYLES[ev.level] ?? "text-foreground"}>
                {ev.message}
              </span>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
