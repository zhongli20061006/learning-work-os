import {useEffect, useRef, useState} from "react";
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

/** Only explicit UI handlers call write. A late GET cannot submit an older click. */
export function useLearningResumeWriter(spaceId: string) {
  const [error, setError] = useState("");
  const [pendingConfirmation, setPendingConfirmation] = useState(false);
  const epoch = useRef(0);
  const pending = useRef<{key: string; body: ResumeWrite} | undefined>(undefined);
  const busy = useRef(false);
  useEffect(() => {
    epoch.current++; pending.current = undefined; setError(""); setPendingConfirmation(false);
    return () => {epoch.current++;};
  }, [spaceId]);
  const submit = async () => {
    if (busy.current || !pending.current) return;
    busy.current = true;
    try {
      await resumeApi.put(spaceId, pending.current.body);
      pending.current = undefined; setError(""); setPendingConfirmation(false);
    } catch (failure) {
      const unknown = !(failure instanceof ApiError) || failure.status >= 500;
      if (!unknown) pending.current = undefined;
      setPendingConfirmation(unknown);
      setError("续学位置未确认，当前阅读和输入保留。" + humanError(failure));
    } finally {busy.current = false;}
  };
  const write = async (target: ActivityTarget, locator?: ReadingLocator | null, sessions?: ResumeSessions,
    nodeTarget?: Extract<ActivityTarget, {kind: "node"}>) => {
    const key = JSON.stringify({target, locator, sessions, nodeTarget});
    if (pending.current) {
      if (pending.current.key === key) await submit();
      else setError("请先确认原续学位置的保存结果，再保存新位置。");
      return;
    }
    const ticket = ++epoch.current;
    setError("");
    try {
      const current = await resumeApi.get(spaceId);
      if (ticket !== epoch.current) return;
      pending.current = {key, body: {target, locator, sessions, node_target: nodeTarget, event: "reading",
        expected_revision: current.revision, request_id: crypto.randomUUID()}};
      await submit();
    } catch (failure) {
      if (ticket === epoch.current) setError("续学位置未保存。" + humanError(failure));
    }
  };
  return {write, error, pendingConfirmation, retry: submit};
}
