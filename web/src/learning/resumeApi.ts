import {useLayoutEffect, useRef, useState} from "react";
import {ApiError, request} from "../api";
import {humanError} from "../ui";
import type {ActivityTarget} from "./activityApi";

export interface ReadingLocator {
  kind: "source" | "pdf_page" | "docx_block" | "pptx_slide" | "xlsx_sheet" | "text";
  source_sha256: string; parse_result_id?: string;
  page?: number; block_id?: number; slide?: number; sheet?: string; path?: string; start_line?: number;
}
export interface ResumeSessions {
  node?: {id: string; revision: number};
  practice?: {id: string; revision: number};
  discussion?: {id: string; revision: number};
}
export interface PracticeLocator {
  kind: "practice"; workspace_revision: number; step_id?: string | null; file_id?: string;
}
export type ResumeLocator = ReadingLocator | PracticeLocator;
export interface ResumeState {
  revision: number; target: ActivityTarget | null; locator: ResumeLocator | null;
  sessions: ResumeSessions; node_target?: Extract<ActivityTarget, {kind: "node"}> | null;
  available: boolean; reason?: string | null; title?: string; updated_at?: string; replayed?: boolean;
}
export interface ResumeWrite {
  target: ActivityTarget; locator?: ReadingLocator | null; sessions?: ResumeSessions;
  node_target?: Extract<ActivityTarget, {kind: "node"}>; event: "reading" | "open";
  expected_revision: number; request_id: string;
}
export const resumeApi = {
  get: (spaceId: string, signal?: AbortSignal) =>
    request<ResumeState>("/spaces/" + encodeURIComponent(spaceId) + "/learning-resume", "GET", undefined, signal),
  put: (spaceId: string, body: ResumeWrite) =>
    request<ResumeState>("/spaces/" + encodeURIComponent(spaceId) + "/learning-resume", "PUT", body),
};

type ResumeIntent = {
  key: string;
  input: Omit<ResumeWrite, "expected_revision" | "request_id">;
};

type ResumeQueue = {
  spaceId: string;
  reader: AbortController;
  running: boolean;
  latest?: ResumeIntent;
  pending?: {key: string; body: ResumeWrite};
};

/** Keep the latest explicit reading position behind any unconfirmed write. */
export function useLearningResumeWriter(spaceId: string) {
  const [error, setError] = useState("");
  const [pendingConfirmation, setPendingConfirmation] = useState(false);
  const queue = useRef<ResumeQueue | null>(null);
  useLayoutEffect(() => {
    const reader = new AbortController();
    queue.current = {spaceId, reader, running: false};
    setError("");
    setPendingConfirmation(false);
    return () => {
      queue.current = null;
      reader.abort();
    };
  }, [spaceId]);
  const drain = async (state: ResumeQueue) => {
    if (queue.current !== state || state.running) return;
    state.running = true;
    try {
      while (state.pending || state.latest) {
        setError("");
        if (!state.pending) {
          try {
            const current = await resumeApi.get(state.spaceId, state.reader.signal);
            if (queue.current !== state || !state.latest) return;
            const {key, input} = state.latest;
            state.latest = undefined;
            state.pending = {key, body: {...input, expected_revision: current.revision, request_id: crypto.randomUUID()}};
          } catch (failure) {
            if (queue.current === state) setError("续学位置未保存。" + humanError(failure));
            return;
          }
        }
        try {
          const result = await resumeApi.put(state.spaceId, state.pending.body);
          if (!Number.isSafeInteger(result?.revision)) throw new Error("本机服务未确认续学位置。");
        } catch (failure) {
          if (queue.current !== state) return;
          const unknown = !(failure instanceof ApiError) || failure.status >= 500 || failure.code === "INVALID_RESPONSE";
          setPendingConfirmation(unknown);
          setError("续学位置未确认，当前阅读和输入保留。" + humanError(failure));
          if (unknown) return;
          state.pending = undefined;
          continue;
        }
        if (queue.current !== state) return;
        state.pending = undefined;
        setPendingConfirmation(false);
      }
    } finally {
      state.running = false;
    }
  };
  const write = async (target: ActivityTarget, locator?: ReadingLocator | null, sessions?: ResumeSessions,
    nodeTarget?: Extract<ActivityTarget, {kind: "node"}>) => {
    const state = queue.current;
    if (!state || state.spaceId !== spaceId) return;
    const input = {target, locator, sessions, node_target: nodeTarget, event: "reading"} as const;
    const key = JSON.stringify(input);
    state.latest = state.pending?.key === key ? undefined : {key, input};
    if (!state.pending) await drain(state);
  };
  const retry = async () => {
    const state = queue.current;
    if (state?.spaceId === spaceId && state.pending) await drain(state);
  };
  return {write, error, pendingConfirmation, retry};
}
