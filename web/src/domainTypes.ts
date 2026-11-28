import type {
  Entity,
  Material,
  MemoryCandidate,
  MemoryEntry,
  PageImageAttachment,
  Project,
  Proposal,
  Run,
  SourceReference,
  Task,
} from "./types";
export type Capability = "learning" | "reading" | "work";
export type ManualTaskStatus = "planned" | "in_progress" | "completed";
export interface WorkItem extends Entity {
  workspace_id: string;
  project_id: null;
  space_id: null;
  proposal_id: null;
  session_id: null;
  title: string;
  instructions: string;
  acceptance_criteria: string;
  status: ManualTaskStatus;
  revision: number;
  creation_kind: "manual";
  origin: "work" | "unknown";
}
export type MasteryLevel =
  | "unknown"
  | "learning"
  | "understood"
  | "applied"
  | "mastered";
export const masteryLabels: Record<MasteryLevel, string> = {
  unknown: "未评估",
  learning: "正在学习",
  understood: "基本理解",
  applied: "能够应用",
  mastered: "熟练掌握",
};
/** Mastery scope: "general" or "project:<project_id>"; every Space of one Project shares it. */
export type MasteryScope = string;
export const GENERAL_MASTERY_SCOPE: MasteryScope = "general";
export const projectMasteryScope = (projectId: string): MasteryScope =>
  `project:${projectId}`;
export interface Space extends Entity {
  project_id: string;
  name: string;
  preset: string;
  capabilities: Capability[];
  status: "active" | "archived";
  revision: number;
  lifecycle_state?: "active" | "archived" | "deleted_pending" | "deleted" | null;
  lifecycle_revision?: number;
}
export interface LifecycleImpact {
  operation: string;
  root: { kind: string; id: string; business_status?: string | null; lifecycle_state?: string | null; revision?: number | null };
  nodes: Array<Record<string, unknown>>;
  edges: Array<Record<string, unknown>>;
  files: Array<Record<string, unknown>>;
  runs: Array<Record<string, unknown>>;
  usage: Array<Record<string, unknown>>;
  blockers: Array<{ code: string; kind: string; id: string; reason: string }>;
  dependency_digest: string;
  generated_at: string;
}
export type Focus =
  | { kind: "space"; space_id?: string }
  | {
      kind: "node";
      graph_version_id: string;
      node_id: string;
      node_revision_id: string;
    }
  | {
      kind: "material";
      material_id: string;
      path: string;
      start_line: number;
      end_line: number;
    }
  | { kind: "practice"; practice_id: string }
  | { kind: "task"; task_id: string };
export interface Session extends Entity {
  learning_activity_id?: string | null;
  prior_activity_targets?: Extract<import("./learning/activityApi").ActivityTarget, {kind: "node"}>[];
  activity_target?: import("./learning/activityApi").ActivityTarget | null;
  activity_revision?: number | null;
  current_session_id?: string | null;
  is_current_activity_session?: boolean;
  legal_actions?: string[];
  lifecycle_state?: "active" | "archived" | "redacted";
  lifecycle_revision?: number;
  project_id: string;
  space_id: string;
  title: string;
  status: "active" | "paused" | "completed";
  revision: number;
  current_focus: Focus;
  summary: string | null;
}
export interface Draft {
  session_id: string;
  kind: string;
  target_id: string;
  content: string;
  revision: number;
  references?: SourceReference[];
  references_revision?: number;
}
export interface Snapshot extends Entity {
  scope: string;
  focus: Focus;
  resolved_context: Record<string, unknown>;
  evidence_refs: unknown[];
}
export interface SessionMessage extends Entity {
  memory_coverage?: {status: "matched" | "no_match" | "no_valid_match" | "unavailable"; included_count: number};
  future_context?: {available: boolean; reason?: string | null};
  source_references?: SourceReference[];
  page_image?: PageImageAttachment | null;
  session_id: string;
  seq: number;
  role: string;
  content: string;
  request_id?: string | null;
  run_id?: string;
  context_snapshot?: Snapshot;
}
export interface SessionDetail {
  session: Session;
  focus: Focus;
  drafts: Draft[];
  runs: Run[];
  evidence: Assessment[];
}
export interface GraphNode {
  client_key?: string;
  node_id: string;
  node_revision_id: string;
  title: string;
  objective: string;
  knowledge_points: string[];
  competency_version: number;
  position: number;
  mastery: { level: MasteryLevel; revision: number; scope: MasteryScope };
}
export interface GraphEdge {
  source_node_id: string;
  target_node_id: string;
  kind: "contains" | "prerequisite";
}
export interface GraphVersion extends Entity {
  planning_managed?: boolean;
  graph_id: string;
  version: number;
  status: string;
  source: string;
  base_version_id: string | null;
  nodes: GraphNode[];
  edges: GraphEdge[];
}
export interface Graph extends Entity {
  space_id: string;
  goal: string;
  active_version_id: string | null;
}
export interface LearningItem extends Entity {
  title: string;
  goal: string;
  workspace_id: string;
  space_id: null;
  revision: number;
  origin: "learning" | "unknown";
  active_version_id: string | null;
}
export interface LearningAssociation extends Entity {
  graph_id: string;
  project_id: string;
  space_id: string | null;
  project_title: string;
  space_name: string | null;
}
export interface LearningNodeResource extends Entity {
  node_id: string;
  title: string;
  url: string;
  revision: number;
}
export interface WorkAssociation extends Entity {
  task_id: string;
  project_id: string;
  space_id: string | null;
  project_title: string;
  space_name: string | null;
}
export interface GraphDetail {
  graph: Graph;
  active_version: GraphVersion | null;
  versions: GraphVersion[];
}
export interface CandidateNode {
  client_key: string;
  node_id: string | null;
  title: string;
  objective: string;
  knowledge_points: string[];
}
export interface CandidateEdge {
  source_key: string;
  target_key: string;
  kind: "contains" | "prerequisite";
}
export interface GraphCandidate {
  base_version_id: string | null;
  nodes: CandidateNode[];
  edges: CandidateEdge[];
}
export interface Assessment extends Entity {
  project_id: string;
  node_id?: string | null;
  node_revision_id?: string | null;
  session_id?: string | null;
  attempt_id?: string | null;
  kind: string;
  findings: Record<string, unknown>;
  confirmed_by_user: boolean;
  confirmation_revision: number;
  project_title?: string;
  node_title?: string;
  source_run_id?: string | null;
}
export interface MasteryProposal extends Entity {
  node_id: string;
  competency_version: number;
  assessment_id: string;
  base_mastery_revision: number;
  suggested_level: MasteryLevel;
  reason: string;
  status: string;
}
export interface MasteryDetail {
  state: { level: MasteryLevel; revision: number; competency_version: number };
  scope: MasteryScope;
  node_revision: {
    id: string;
    title: string;
    objective: string;
    knowledge_points: string[];
    competency_version: number;
  };
  assessments: Assessment[];
  proposals: MasteryProposal[];
}
export interface Practice extends Entity {
  interaction_config?: { schema_version: number } | null;
  project_id: string;
  space_id: string;
  node_id: string | null;
  node_revision_id: string | null;
  title: string;
  instructions: string;
  type: "coding" | "quiz" | "writing" | "speaking" | "experiment";
  difficulty: number | null;
  source: string;
  coding_config: { language: string; runner: string; starter_code: string } | null;
  node_focus?: {kind: "node"; graph_version_id: string; node_id: string; node_revision_id: string} | null;
}
export interface PracticeAttempt extends Entity {
  practice_id: string;
  session_id?: string | null;
  submission: { language?: string; code?: string; text?: string };
  assessment?: Assessment | null;
  run_id: string;
  status: string;
  stdout: string;
  stderr: string;
  exit_code: number | null;
  context_snapshot_id?: string;
}
export interface DomainProposal extends Proposal {
  space_id: string | null;
  delivery_space_id: string | null;
  session_id: string | null;
}
export interface DomainTask extends Task {
  space_id: string;
  session_id: string | null;
}
export interface ArtifactVersion extends Entity {
  artifact_id: string;
  version: number;
  content: string | null;
  file_relpath: string | null;
  content_hash: string;
  source_run_id: string | null;
}
export interface DomainArtifact extends Entity {
  project_id: string;
  origin_space_id: string | null;
  session_id: string | null;
  task_id: string | null;
  node_id: string | null;
  source_run_id: string | null;
  creator_kind: string;
  kind: string;
  title: string;
  status: "draft" | "accepted";
  visibility: "run_only" | "project";
  current_version?: ArtifactVersion | null;
}
export type SharedContentKind =
  | "material"
  | "session"
  | "evidence"
  | "artifact";
export interface ContentAssociation extends Entity {
  project_id: string | null;
  space_id: string | null;
  project_title: string;
  space_title: string | null;
}
export interface SharedContentItem {
  kind: SharedContentKind;
  title: string;
  content: Material | Session | Assessment | DomainArtifact;
  origin: {
    project_id: string;
    project_title: string;
    space_id: string | null;
    space_title: string | null;
  };
  associations: ContentAssociation[];
}
export interface SharedContentDetail extends SharedContentItem {
  read_only: true;
  files?: { path: string; language?: string; size?: number }[];
  messages?: SessionMessage[];
  snapshots?: Snapshot[];
  evidence?: Assessment[];
  artifacts?: DomainArtifact[];
  versions?: ArtifactVersion[];
  current_version?: ArtifactVersion | null;
}
export interface SharedContentOverview {
  material_items: SharedContentItem[];
  session_items: SharedContentItem[];
  evidence_items: SharedContentItem[];
  artifact_items: SharedContentItem[];
}
export interface DomainOverview extends SharedContentOverview {
  project: Project & {
    description: string;
    status: string;
    workspace_id: string;
  };
  spaces: Space[];
  recent_sessions: Session[];
  graphs: Graph[];
  learning_items: LearningItem[];
  task_items: WorkItem[];
  materials: Material[];
  practices: Practice[];
  proposals: DomainProposal[];
  tasks: DomainTask[];
  artifacts: DomainArtifact[];
  memory_candidates: MemoryCandidate[];
  memory_entries: MemoryEntry[];
  runs: Run[];
  pending_assessments: Assessment[];
  pending_mastery_proposals: MasteryProposal[];
}
export interface SpaceOverview extends SharedContentOverview {
  space: Space;
  sessions: Session[];
  graph?: Graph | null;
  learning_items: LearningItem[];
  task_items: WorkItem[];
  materials: Material[];
  practices: Practice[];
  proposals: DomainProposal[];
  tasks: DomainTask[];
  artifacts: DomainArtifact[];
}
export interface NavigatorSuggestion {
  title?: string;
  reason: string;
  action?: string;
  target_id?: string;
  target_type?: string;
  object_id?: string;
  object_type?: string;
  label?: string;
}
export interface NavigatorResult {
  run: Run | null;
  suggestions?: NavigatorSuggestion[];
  recommendations?: NavigatorSuggestion[];
  fingerprint?: Record<string, unknown>;
  is_stale: boolean;
}

export interface SessionLifecycle {
  state: "active" | "archived" | "redacted";
  revision: number;
  session_revision: number;
  session_status: string;
}
