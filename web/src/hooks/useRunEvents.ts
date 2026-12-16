"use client";

import { useEffect, useRef, useState } from "react";

export interface RunEventRecord {
  id: number;
  run_id: string;
  seq: number;
  event_type: string;
  stage: string;
  level: "info" | "warn" | "error" | string;
  message: string;
  payload: Record<string, unknown> | null;
  is_terminal: boolean;
  created_at: string;
}

export type SseConnectionState = "live" | "reconnecting" | "ended";

const EVENT_NAMES = [
  "stage_changed",
  "clone_completed",
  "run_completed",
  "run_failed",
  "run_resumed",
  "run_requeued",
  "log",
  "message",
] as const;

const TERMINAL_STATUSES = new Set([
  "COMPLETED",
  "COMPLETED_WITH_TEST_WARNINGS",
  "FAILED",
  "CANCELLED",
]);

export function useRunEvents(runId: string, initialStatus?: string) {
  const [events, setEvents] = useState<RunEventRecord[]>([]);
  const [connectionState, setConnectionState] = useState<SseConnectionState>(
    initialStatus && TERMINAL_STATUSES.has(initialStatus)
      ? "ended"
      : "reconnecting",
  );
  const [currentStatus, setCurrentStatus] = useState<string | null>(
    initialStatus ?? null,
  );
  const [resumedFromCheckpoint, setResumedFromCheckpoint] = useState(false);
  const highestSeqRef = useRef(0);

  useEffect(() => {
    if (!runId) return;

    const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
    let closedCleanly = false;

    const handleIncoming = (rawEvent: MessageEvent<string>) => {
      let parsed: RunEventRecord;
      try {
        parsed = JSON.parse(rawEvent.data) as RunEventRecord;
      } catch {
        return;
      }

      if (parsed.seq <= highestSeqRef.current) {
        return;
      }
      highestSeqRef.current = parsed.seq;

      setEvents((prev) => [...prev, parsed]);
      if (parsed.stage) {
        setCurrentStatus(parsed.stage);
      }
      if (parsed.event_type === "run_resumed") {
        setResumedFromCheckpoint(true);
      }
      if (parsed.is_terminal) {
        closedCleanly = true;
        setConnectionState("ended");
        es.close();
      }
    };

    es.onopen = () => {
      if (!closedCleanly) {
        setConnectionState("live");
      }
    };

    es.onerror = () => {
      if (closedCleanly || es.readyState === EventSource.CLOSED) {
        setConnectionState("ended");
      } else {
        setConnectionState("reconnecting");
      }
    };

    for (const eventName of EVENT_NAMES) {
      if (eventName === "message") {
        es.onmessage = handleIncoming;
      } else {
        es.addEventListener(eventName, handleIncoming as EventListener);
      }
    }

    return () => {
      closedCleanly = true;
      for (const eventName of EVENT_NAMES) {
        if (eventName !== "message") {
          es.removeEventListener(eventName, handleIncoming as EventListener);
        }
      }
      es.close();
    };
  }, [runId]);

  return {
    events,
    connectionState,
    currentStatus,
    resumedFromCheckpoint,
  };
}
