import { request } from "./api";
import type { Run } from "./types";
import type { PlanDraft, PlanningGenerationOptions, PlanningState } from "./learningPlanningTypes";

const path = (graphId: string) => `/graphs/${encodeURIComponent(graphId)}/planning`;
export const learningPlanningApi = {
  get: (graphId: string, signal?: AbortSignal) => request<PlanningState>(path(graphId), "GET", undefined, signal),
  start: (graphId: string, expected_revision: number, request_id: string, start_new_session = false) =>
    request<PlanningState>(path(graphId), "POST", { expected_revision, request_id, start_new_session }),
  save: (graphId: string, expected_revision: number, source_candidate_version_id: string | null,
    request_id: string, draft: PlanDraft) => request<PlanningState>(`${path(graphId)}/candidates`, "POST", {
      expected_revision, source_candidate_version_id, request_id, ...draft,
    }),
  generate: (graphId: string, expected_revision: number, candidate_version_id: string | null,
    feedback: string, request_id: string, options?: PlanningGenerationOptions) => request<Run>(`${path(graphId)}/generate`, "POST", {
      expected_revision, candidate_version_id, feedback, request_id, ...options,
    }),
  decide: (graphId: string, expected_revision: number, candidate_version_id: string,
    expected_active_version_id: string | null, decision: "confirm" | "reject") =>
    request<PlanningState>(`${path(graphId)}/decision`, "POST", {
      expected_revision, candidate_version_id, expected_active_version_id, decision,
    }),
};
