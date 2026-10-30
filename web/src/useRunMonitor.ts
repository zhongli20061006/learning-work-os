import { useCallback, useEffect, useRef, useState } from "react";
import { api, streamRun } from "./api";
import type { Artifact, Run, RunEvent } from "./types";
import { humanError } from "./ui";

export const terminalRunStatuses = [
  "awaiting_review",
  "succeeded",
  "failed",
  "cancelled",
  "interrupted",
];
export const runKindNames: Record<string, string> = {
  chat: "对话",
  node_practice_generate: "节点练习生成",
  practice_review: "练习 AI 点评",
  graph_generate: "能力地图生成",
  roadmap: "路线生成",
  hint: "练习提示",
  explain: "代码解释",
  proposal: "方案生成",
  exercise: "Python 测试",
  coding: "Codex 执行",
};

export const immutableRunStatuses = [
  "succeeded",
  "failed",
  "cancelled",
  "interrupted",
];
export const MAX_RUN_EVENTS = 256;
export const MAX_RUN_EVENT_BYTES = 256 * 1024;
let readsInFlight = 0;
const pendingReads: Array<() => void> = [];

// Short monitor requests leave browser connections available for edits and exit.
// This is a request semaphore, not an execution queue or Run state machine.
function monitorRead<T>(
  operation: () => Promise<T>,
  signal: AbortSignal,
  priority: boolean,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const cancel = () => {
      const index = pendingReads.indexOf(start);
      if (index >= 0) pendingReads.splice(index, 1);
      reject(signal.reason);
    };
    const drain = () => {
      while (readsInFlight < 2 && pendingReads.length) pendingReads.shift()!();
    };
    const start = () => {
      signal.removeEventListener("abort", cancel);
      if (signal.aborted) {
        reject(signal.reason);
        return;
      }
      readsInFlight++;
      operation()
        .then(resolve, reject)
        .finally(() => {
          readsInFlight--;
          drain();
        });
    };
    if (signal.aborted) {
      reject(signal.reason);
      return;
    }
    signal.addEventListener("abort", cancel, { once: true });
    if (priority) pendingReads.unshift(start);
    else pendingReads.push(start);
    drain();
  });
}

type EventCache = {
  entries: { event: RunEvent; bytes: number }[];
  bytes: number;
  truncated: boolean;
};
const emptyEvents = (): EventCache => ({
  entries: [],
  bytes: 0,
  truncated: false,
});
const encoder = new TextEncoder();

export function useRunMonitor(
  runId: string,
  refresh: () => Promise<void>,
  enabled = true,
  streamEnabled = enabled,
  includeArtifacts = true,
) {
  const [run, setRun] = useState<Run>();
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [artifactsReady, setArtifactsReady] = useState(false);
  const [eventCache, setEventCache] = useState<EventCache>(emptyEvents);
  const [error, setError] = useState("");
  const [streamError, setStreamError] = useState("");
  const [live, setLive] = useState(false);
  const [reconnect, setReconnect] = useState(0);
  const completedStatus = useRef("");
  const cursor = useRef(0);
  const generation = useRef(0);
  const lifetime = useRef<AbortController | undefined>(undefined);
  const detailReads = useRef(includeArtifacts);
  detailReads.current = includeArtifacts;
  const refreshRef = useRef(refresh);
  refreshRef.current = refresh;

  const reload = useCallback(async () => {
    const currentGeneration = generation.current;
    const controller = lifetime.current;
    if (!controller || controller.signal.aborted) return;
    const signal = AbortSignal.any([
      controller.signal,
      AbortSignal.timeout(10000),
    ]);
    const current = await monitorRead(
      () => api.run(runId, signal),
      signal,
      detailReads.current,
    );
    let outputs: Artifact[] = [];
    const needsOutputs = detailReads.current;
    if (needsOutputs) {
      setArtifactsReady(false);
      outputs = await monitorRead(
        () => api.artifacts(runId, signal),
        signal,
        true,
      );
    }
    if (generation.current !== currentGeneration || controller.signal.aborted)
      return;
    setRun(current);
    setArtifacts(detailReads.current ? outputs : []);
    setArtifactsReady(needsOutputs && detailReads.current);
    setError("");
    if (
      terminalRunStatuses.includes(current.status) &&
      completedStatus.current !== current.status
    ) {
      completedStatus.current = current.status;
      await refreshRef.current();
    }
    return current;
  }, [runId]);

  useEffect(() => {
    if (!includeArtifacts) {
      setArtifacts([]);
      setArtifactsReady(false);
    }
  }, [includeArtifacts]);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    lifetime.current = controller;
    generation.current++;
    completedStatus.current = "";
    cursor.current = 0;
    setRun(undefined);
    setArtifacts([]);
    setArtifactsReady(false);
    setEventCache(emptyEvents());
    setError("");
    const load = async () => {
      try {
        const current = await reload();
        if (
          active &&
          current &&
          !immutableRunStatuses.includes(current.status)
        ) {
          timer = setTimeout(
            load,
            current.status === "awaiting_review" ? 5000 : 1200,
          );
        }
      } catch (failure) {
        if (active) {
          setError(humanError(failure));
          timer = setTimeout(load, 3000);
        }
      }
    };
    void load();
    return () => {
      active = false;
      generation.current++;
      controller.abort();
      clearTimeout(timer);
    };
  }, [runId, reload, enabled]);

  useEffect(() => {
    if (!enabled || !streamEnabled) {
      setLive(false);
      setEventCache(emptyEvents());
      cursor.current = 0;
      return;
    }
    const controller = new AbortController();
    setLive(true);
    setStreamError("");
    streamRun(runId, cursor.current, controller.signal, (event) => {
      if (controller.signal.aborted || event.seq <= cursor.current) return;
      cursor.current = event.seq;
      const bytes = encoder.encode(JSON.stringify(event)).byteLength;
      setEventCache((previous) => {
        if (bytes > MAX_RUN_EVENT_BYTES)
          return { ...previous, truncated: true };
        const entries = [...previous.entries, { event, bytes }];
        let retainedBytes = previous.bytes + bytes;
        let truncated = previous.truncated;
        while (
          entries.length > MAX_RUN_EVENTS ||
          retainedBytes > MAX_RUN_EVENT_BYTES
        ) {
          retainedBytes -= entries.shift()!.bytes;
          truncated = true;
        }
        return { entries, bytes: retainedBytes, truncated };
      });
    })
      .catch((failure) => {
        if (!controller.signal.aborted) setStreamError(humanError(failure));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLive(false);
      });
    return () => controller.abort();
  }, [runId, reconnect, enabled, streamEnabled]);

  return {
    run,
    artifacts,
    artifactsReady,
    events: eventCache.entries.map((entry) => entry.event),
    eventsTruncated: eventCache.truncated,
    error,
    streamError,
    live,
    reload,
    reconnect: () => setReconnect((value) => value + 1),
  };
}

export type RunMonitor = ReturnType<typeof useRunMonitor>;
