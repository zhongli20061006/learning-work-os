export type HistoryFilter =
  | "all"
  | "learning"
  | "work"
  | "session"
  | "task"
  | "run"
  | "artifact";

export type HistoryKind =
  | "learning_item"
  | "learning_session"
  | "session"
  | "work_session"
  | "task"
  | "run"
  | "artifact";

export type HistorySort =
  | "created_at_desc"
  | "created_at_asc"
  | "updated_at_desc"
  | "updated_at_asc";

export interface HistoryTarget {
  view: "learning" | "work" | "projects" | null;
  project_id?: string | null;
  space_id?: string | null;
  session_id?: string | null;
  practice_session_id?: string | null;
  node_revision_id?: string | null;
  node_id?: string | null;
  graph_version_id?: string | null;
  practice_id?: string | null;
  item_id?: string | null;
  tab?: string | null;
  kind?: "run";
  run_id?: string;
  source?: HistoryTarget;
}

export interface HistoryRelation {
  kind: string;
  id: string;
  title: string;
}

export interface HistoryRecord {
  activity_id?: string | null;
  activity_kind?: "node" | "practice" | "material" | "exploration" | null;
  source_unavailable_reason?: string;
  id: string;
  type: HistoryKind;
  title: string;
  status: string;
  lifecycle_state?: "active" | "archived" | "redacted";
  lifecycle_revision?: number;
  session_revision?: number;
  session_status?: string;
  created_at: string;
  updated_at: string;
  origin: {
    kind: string;
    label: string;
    project_id?: string | null;
    project_title?: string | null;
    space_id?: string | null;
    space_name?: string | null;
  };
  relations: HistoryRelation[];
  detail_target: HistoryTarget;
  can_continue: boolean;
}

export interface HistoryPage {
  items: HistoryRecord[];
  next_cursor: string | null;
}

export interface HistoryQuery {
  activity_id?: string;
  activity_kind?: "node" | "practice" | "material" | "exploration";
  type: HistoryFilter;
  q: string;
  sort: HistorySort;
  cursor?: string;
  limit?: number;
  project_id?: string;
  space_id?: string;
}
