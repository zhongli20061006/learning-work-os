import {request} from "../api";
import type {Session} from "../domainTypes";

export type ActivityTarget =
  | {kind: "node"; graph_version_id: string; node_id: string; node_revision_id: string}
  | {kind: "practice"; practice_id: string}
  | {kind: "material"; material_id: string}
  | {kind: "exploration"; exploration_id?: string; title?: string};
export type ActivityMode = "reuse_or_start" | "new_round" | "select_existing" | "continue_existing";
export interface ActivityState {
  activity: {id: string; kind: ActivityTarget["kind"]; canonical_target: ActivityTarget} | null;
  session: Session | null;
  current_session_id: string | null;
  revision: number;
  history: Session[];
  legal_actions: string[];
  replayed?: boolean;
}
export const activityApi = {
  current: (spaceId: string, target: ActivityTarget, signal?: AbortSignal) =>
    request<ActivityState>(`/spaces/${encodeURIComponent(spaceId)}/learning-activities/current?target=${encodeURIComponent(JSON.stringify(target))}`, "GET", undefined, signal),
  act: (spaceId: string, target: ActivityTarget, mode: ActivityMode, revision: number, requestId: string, session?: Session) =>
    request<ActivityState>(`/spaces/${encodeURIComponent(spaceId)}/learning-activities/sessions`, "POST", {
      target, mode, expected_activity_revision: revision, request_id: requestId,
      ...(session ? {session_id: session.id, expected_session_revision: session.revision} : {}),
    }),
};
