export interface Entity {
  id: string;
  created_at?: string;
  updated_at?: string;
}
export interface Project extends Entity {
  lifecycle_state?: "active" | "archived" | "deleted_pending" | "deleted";
  lifecycle_revision?: number;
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
export type MemoryLayer = "personal" | "project" | "session" | "learning";
/** Metadata only; source text is never part of an audit/source reference. */
export interface MemorySourceRef {
  kind?: string;
  project_id?: string;
  space_id?: string | null;
  session_id?: string;
  message_id?: string;
  content_sha256?: string;
}
export interface MemoryCandidate extends Entity {
  layer: MemoryLayer;
  content: string;
  source: string;
  status: string;
  revision: number;
  context_space_id?: string | null;
  source_refs?: MemorySourceRef[];
  content_sha256?: string;
  session_id?: string | null;
  node_id?: string | null;
}
export interface MemoryEntry extends Entity {
  layer: MemoryLayer;
  content: string;
  source: string;
  revision: number;
  status: string;
  source_available?: boolean;
  context_space_id?: string | null;
  source_refs?: MemorySourceRef[];
  content_sha256?: string;
  revoked_at?: string | null;
  revoked_reason?: string | null;
  index_dirty?: boolean;
  index_generation?: number;
  session_id?: string | null;
  node_id?: string | null;
  deleted?: boolean;
  history?: unknown[];
}
export interface MemoryWriteMeta { expected_revision: number; request_id: string }
export interface MemoryCandidateInput {
  layer: MemoryLayer;
  content: string;
  source?: string;
  context_space_id?: string | null;
  session_id?: string;
  node_id?: string;
  request_id: string;
}
export interface MemoryConfirmationInput {
  source_message_id: string | null;
  content: string;
  scope: "topic" | "personal";
  expected_session_revision: number;
  request_id: string;
}
export interface MemoryAuditEvent extends Entity {
  action: string;
  operation?: string;
  from_revision: number | null;
  to_revision: number | null;
  content_sha256?: string;
  source_refs: MemorySourceRef[];
  request_id?: string;
  reason?: string | null;
}
export interface MemoryAuditPage { items: MemoryAuditEvent[]; next_cursor: string | null }
export interface MaterialDocument {
  material_id: string;
  source_kind: "uploaded_file" | "uploaded_directory" | "legacy_snapshot";
  media_kind: "text" | "code" | "directory" | "pdf" | "docx" | "pptx" | "xlsx" | "image";
  source_sha256: string;
  size_bytes: number;
  mime_type: string;
  parse_status: string;
  current_parse_result_id?: string | null;
  revision: number;
  created_at?: string;
  updated_at?: string;
}
export interface UploadedMaterialFile {
  path: string;
  sha256?: string;
  size_bytes: number;
  media_kind: string;
  mime_type: string;
  language?: string | null;
  line_count?: number | null;
}
export interface MaterialSkippedFile {
  path: string;
  reason: string;
}
/** Verified source reference frozen into a Session context snapshot (03-B). */
export interface SourceReference {
  quote_fragments?: Array<{quote: string; text_verified: boolean; source_text: string | null}>;
  kind: "pdf_page" | "image_region" | "docx_block" | "pptx_shape" | "xlsx_range";
  material_id: string;
  material_title: string;
  source_sha256: string;
  parse_result_id: string | null;
  locator: Record<string, unknown>;
  quote: string;
  text_verified: boolean;
  source_text: string | null;
  hidden?: boolean;
}
/** Caller-supplied reference; the server re-derives every field before freezing. */
export interface SourceReferenceInput {
  material_id: string;
  source_sha256: string;
  parse_result_id: string | null;
  quote: string;
  locator: Record<string, unknown>;
}
/** Legacy directory imports retain the old path fields; uploads use the explicit DTO. */
export interface Material extends Entity {
  title: string;
  project_id?: string;
  uploaded?: boolean;
  document?: MaterialDocument | null;
  files?: UploadedMaterialFile[];
  skipped?: MaterialSkippedFile[];
  node_link_count?: number;
  lifecycle_state?: "active" | "deleted";
  lifecycle_revision?: number;
  source_path?: string;
  snapshot_path?: string;
  manifest?: Record<string, unknown>;
  analysis?: Record<string, unknown>;
}
export interface MaterialParseResult {
  id: string;
  material_id: string;
  source_sha256: string;
  parser_name: string;
  parser_version: string;
  schema_version: number;
  result_sha256?: string | null;
  status: string;
  diagnostics: Record<string, unknown>;
  source_run_id?: string | null;
  created_at?: string;
  updated_at?: string;
}
export interface MaterialLifecycleImpact {
  material_id: string;
  operation: "delete" | "restore";
  lifecycle: { state: "active" | "deleted"; revision: number };
  source_sha256: string;
  media_kind: string;
  files: Array<{ relative_path: string; expected_sha256?: string; observed_sha256?: string; exists: boolean; matches: boolean }>;
  parse_results: Array<{ result_id: string; status: string; exists: boolean; matches: boolean }>;
  node_links: Array<{ link_id: string; node_id: string; material_id?: string }>;
  blockers: Array<{ code: string; message: string }>;
  dependency_digest: string;
}
export interface NodeMaterialLink extends Entity {
  node_id: string;
  material_id: string;
  revision: number;
  created_in_space_id: string;
  created_by_user_id?: string | null;
  material: Material;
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
  session_id?: string | null;
  kind: string;
  task_id?: string;
  status: string;
  result: Record<string, unknown>;
  input_data: Record<string, unknown>;
  error?: string;
  permission_level: number;
  cancel_requested: boolean;
  progress?: { generation_started: boolean };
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
  max_output_tokens_limit: number;
  daily_page_image_token_limit?: number;
  daily_page_image_call_limit?: number;
  vision_supported?: boolean;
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
export interface PageImageBudget {
  day: string;
  token_limit: number;
  used_tokens: number;
  reserved_tokens: number;
  remaining_tokens: number;
  call_limit: number;
  used_calls: number;
  reserved_calls: number;
  remaining_calls: number;
  run_token_limit?: number;
}
export interface PageImageAttachment {
  attachment_id: string;
  material_id: string;
  material_title: string;
  source_kind: "pdf_page" | "image_full" | "image_region";
  locator: Record<string, unknown>;
  source_sha256: string;
  parse_result_id: string | null;
  image_sha256: string;
  mime_type: string;
  width: number;
  height: number;
  byte_size: number;
  detail: string;
  pixel_provenance: string;
  delivery_status?: "pending" | "sent" | "not_sent" | "unknown";
  hidden?: boolean;
}
export interface PageImagePreflight {
  model: string;
  vision_supported: boolean;
  supported_details: string[];
  limits: {
    max_image_bytes: number;
    max_image_pixels: number;
    max_payload_bytes: number;
    reserved_image_tokens: number | null;
    max_image_tokens: number | null;
  };
  budget: PageImageBudget;
  material: {
    id: string;
    title: string;
    media_kind: string;
    source_sha256: string;
    parse_result_id: string | null;
    page_count: number | null;
  };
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
  page_image_budget?: PageImageBudget;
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
