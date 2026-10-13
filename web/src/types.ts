export interface Entity {
  id: string;
  created_at?: string;
  updated_at?: string;
}
export interface Project extends Entity {
  title: string;
  goal: string;
  stage: string;
  active_roadmap_id?: string | null;
}
export type Mode = "learning" | "work";
/**
 * Historical /conversations payload retained for the Overview contract only.
 * The retired conversation UI was removed; context shape is no longer modeled
 * because nothing consumes it.
 */
export interface Conversation extends Entity {
  project_id: string;
  title: string;
  mode: Mode;
  context?: Record<string, unknown>;
}
export interface Message extends Entity {
  conversation_id: string;
  role: string;
  content: string;
  run_id?: string;
}
export interface RoadmapNode {
  id: string;
  title: string;
  description: string;
}
export interface Roadmap extends Entity {
  title: string;
  version: number;
  status: string;
  nodes: RoadmapNode[];
  source: string;
}
export interface LearningState extends Entity {
  node_id: string;
  status: string;
  notes: string;
}
export type MemoryLayer = "personal" | "project" | "conversation" | "learning";
export interface MemoryCandidate extends Entity {
  layer: MemoryLayer;
  content: string;
  source: string;
  status: string;
}
export interface MemoryEntry extends Entity {
  layer: MemoryLayer;
  content: string;
  source: string;
  deleted?: boolean;
  history?: unknown[];
}
export interface Material extends Entity {
  title: string;
  source_path: string;
  snapshot_path: string;
  manifest: Record<string, unknown>;
  analysis: Record<string, unknown>;
}
export interface MaterialFile {
  path: string;
  language?: string;
  size?: number;
}
export interface FileContent {
  path: string;
  content: string;
  language: string;
  analysis?: Record<string, unknown>;
}
export interface Annotation extends Entity {
  path: string;
  start_line: number;
  end_line: number;
  note: string;
}
export interface Exercise extends Entity {
  title: string;
  instructions: string;
  starter_code: string;
  test_code: string;
  node_id?: string;
}
export interface ExerciseAttempt extends Entity {
  code: string;
  run_id?: string;
  status: string;
  stdout: string;
  stderr: string;
  exit_code: number | null;
}
export interface Proposal extends Entity {
  title: string;
  goal: string;
  background: string;
  hypothesis: string;
  method: string;
  risks: string;
  acceptance_criteria: string;
  material_id?: string | null;
  status: string;
  version: number;
}
export interface Task extends Entity {
  proposal_id: string;
  title: string;
  instructions: string;
  acceptance_criteria: string;
  status: string;
}
export interface Approval extends Entity {
  run_id: string;
  kind: string;
  payload: Record<string, unknown>;
  status: string;
  decision?: string;
  can_accept?: boolean;
}
export interface Run extends Entity {
  project_id: string;
  kind: string;
  task_id?: string;
  status: string;
  result: Record<string, unknown>;
  input_data: Record<string, unknown>;
  error?: string;
  permission_level: number;
  cancel_requested: boolean;
  approvals?: Approval[];
}
export interface RunEvent {
  seq: number;
  run_id: string;
  type: string;
  payload: Record<string, unknown>;
  created_at: string;
}
export interface Artifact extends Entity {
  kind: string;
  path: string;
  content: string;
}
export interface Overview {
  project: Project;
  conversations: Conversation[];
  roadmaps: Roadmap[];
  materials: Material[];
  exercises: Exercise[];
  proposals: Proposal[];
  tasks: Task[];
  memory_candidates: MemoryCandidate[];
  memory_entries: MemoryEntry[];
  runs: Run[];
  learning_states: LearningState[];
}
export interface Settings {
  model: string;
  daily_token_limit: number;
  run_token_limit: number;
  max_output_tokens: number;
  input_price: number | null;
  cached_price: number | null;
  output_price: number | null;
  price_date: string | null;
  api_key_configured?: boolean;
  api_key?: string;
  api_key_source?: string;
  api_key_set?: boolean;
  api_key_masked?: string;
  has_api_key?: boolean;
}
export interface UsageRecord extends Entity {
  model: string;
  purpose: string;
  status: string;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  reserved_tokens: number;
  cost: number | null;
  price_date?: string;
}
export interface Usage {
  totals: Record<string, number | null>;
  records: UsageRecord[];
  budget: Record<string, number | string>;
}
export interface RuntimeStatus {
  available?: boolean;
  sandbox_verified?: boolean;
  enabled?: boolean;
  status?: string;
  reason?: string;
  codex_version?: string;
  [key: string]: unknown;
}
