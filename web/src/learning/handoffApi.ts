import {request} from "../api";
import type {ActivityState, ActivityTarget} from "./activityApi";

export type HandoffTarget = Extract<ActivityTarget, {kind: "node"}>;
export type HandoffSourceKind = "message" | "note" | "attempt" | "step_check" | "assessment" | "file";
export interface HandoffSourceRef {kind: HandoffSourceKind; id: string; file_id?: string}
export interface HandoffSource {ref: HandoffSourceRef; label: string}
interface PreviewSource extends HandoffSource {source_id: string; text: string}
export interface HandoffSources {
  sessions: {id: string; title: string; revision: number; status: string}[];
  sources: HandoffSource[];
  target_title: string;
  handoffs?: {id: string; status: string; created_at: string}[];
}
export interface HandoffSelection {
  target: HandoffTarget;
  source_session_id: string;
  expected_source_revision: number;
  sources: HandoffSourceRef[];
}
export interface HandoffPreview {
  preview_token: string;
  old_goal: string;
  new_goal: string;
  sources: PreviewSource[];
}
export interface Finding {text: string; source_refs: string[]}
export interface HandoffSections {
  observed_actions: Finding[];
  supported_findings: Finding[];
  unresolved_questions: Finding[];
  relevant_foundations: Finding[];
  suggested_first_check: Finding[];
}
export interface HandoffResult {
  id: string;
  status: string;
  error?: string | null;
  old_goal?: string;
  new_goal?: string;
  sources?: PreviewSource[];
  sections?: HandoffSections;
  adopted_session_id?: string | null;
}
export interface GenerateHandoff extends HandoffSelection {preview_token: string; request_id: string}
export interface AdoptHandoff {
  target: HandoffTarget;
  mode: "new_round";
  expected_activity_revision: number;
  request_id: string;
  handoff: {run_id: string; sections: HandoffSections};
}
export interface TransferCandidate {
  session_id: string;
  title: string;
  revision: number;
  status: string;
  source_activity_revision: number;
  source_target: HandoffTarget;
  source_version?: number;
}
export interface TransferCandidates {target_revision: number; discussions: TransferCandidate[]}
export interface TransferInput {
  target: HandoffTarget;
  source_session_id: string;
  expected_session_revision: number;
  expected_source_activity_revision: number;
  expected_activity_revision: number;
  request_id: string;
}

const spacePath = (id: string) => `/spaces/${encodeURIComponent(id)}`;
const targetParam = (target: HandoffTarget) => `target=${encodeURIComponent(JSON.stringify(target))}`;

export const handoffApi = {
  sources: (spaceId: string, target: HandoffTarget, source: string, signal?: AbortSignal) =>
    request<HandoffSources>(`${spacePath(spaceId)}/learning-handoffs/sources?${targetParam(target)}` +
      (source ? `&source_session_id=${encodeURIComponent(source)}` : ""), "GET", undefined, signal),
  preview: (spaceId: string, input: HandoffSelection, signal?: AbortSignal) =>
    request<HandoffPreview>(`${spacePath(spaceId)}/learning-handoffs/preview`, "POST", input, signal),
  generate: (spaceId: string, input: GenerateHandoff) =>
    request<{id: string; status: string}>(`${spacePath(spaceId)}/learning-handoffs`, "POST", input),
  result: (spaceId: string, runId: string, signal?: AbortSignal) =>
    request<HandoffResult>(`${spacePath(spaceId)}/learning-handoffs/${encodeURIComponent(runId)}`, "GET", undefined, signal),
  adopt: (spaceId: string, input: AdoptHandoff) =>
    request<ActivityState>(`${spacePath(spaceId)}/learning-activities/sessions`, "POST", input),
  transferCandidates: (spaceId: string, target: HandoffTarget, signal?: AbortSignal) =>
    request<TransferCandidates>(`${spacePath(spaceId)}/learning-activities/transfer?${targetParam(target)}`, "GET", undefined, signal),
  transfer: (spaceId: string, input: TransferInput) =>
    request<ActivityState>(`${spacePath(spaceId)}/learning-activities/transfer`, "POST", input),
};
