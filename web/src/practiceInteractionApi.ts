import { request } from "./api";
import type { Draft, PracticeAttempt } from "./domainTypes";
import type { Run } from "./types";
import type { PracticeEditProposal, PracticeInteraction, PracticeStepCheck, PracticeWorkspaceSnapshot, PracticeWorkspaceState } from "./practiceInteractionTypes";

const path = (practiceId: string) => `/practices/${encodeURIComponent(practiceId)}`;
export const practiceInteractionApi = {
  interaction: (practiceId: string, signal?: AbortSignal) => request<PracticeInteraction>(`${path(practiceId)}/interaction`, "GET", undefined, signal),
  workspace: (practiceId: string, signal?: AbortSignal) => request<PracticeWorkspaceSnapshot>(`${path(practiceId)}/workspace`, "GET", undefined, signal),
  save: (practiceId: string, expectedRevision: number, state: PracticeWorkspaceState, resumeFileId?: string) => request<PracticeWorkspaceSnapshot>(`${path(practiceId)}/workspace`, "PUT", { expected_revision: expectedRevision, state, resume_file_id: resumeFileId }),
  check: (practiceId: string, expectedRevision: number, stepId: string, response: string | string[], requestId: string) => request<PracticeStepCheck>(`${path(practiceId)}/interaction/check`, "POST", { expected_revision: expectedRevision, step_id: stepId, response, request_id: requestId }),
  assist: (practiceId: string, expectedRevision: number, stepId: string, action: "explain" | "hint" | "suggest_change", fileId: string | null, selectedText: string, question: string, requestId: string,
    binding: {session_id: string; expected_session_revision: number; expected_activity_revision: number; reference_plan_token: string; selected_reference_keys: string[]; reference_policy_revision: number; expected_references_revision?: number; expected_draft_revision?: number}) =>
    request<Run & {session_revision: number; activity_revision: number; draft_state?: Draft; draft_cleared?: boolean}>(`${path(practiceId)}/assist`, "POST", { expected_revision: expectedRevision, step_id: stepId, action, file_id: fileId, selected_text: selectedText, question, request_id: requestId, ...binding }),
  decide: (practiceId: string, proposalId: string, expectedRevision: number, decision: "accept" | "reject", requestId: string) => request<PracticeWorkspaceSnapshot & { proposal: PracticeEditProposal }>(`${path(practiceId)}/edit-proposals/${encodeURIComponent(proposalId)}/decision`, "POST", { expected_revision: expectedRevision, decision, request_id: requestId }),
  review: (practiceId: string, workspaceRevision: number, requestId: string) => request<{ attempt: PracticeAttempt; run: Run }>(`${path(practiceId)}/attempts`, "POST", { mode: "interactive_review", submission: { workspace_revision: workspaceRevision }, request_id: requestId }),
  attempts: (practiceId: string, signal?: AbortSignal) => request<PracticeAttempt[]>(`${path(practiceId)}/attempts`, "GET", undefined, signal),
};
