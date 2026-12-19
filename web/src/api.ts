import type {
  Annotation,
  Artifact,
  Exercise,
  ExerciseAttempt,
  FileContent,
  Material,
  MaterialDocument,
  MaterialFile,
  MaterialLifecycleImpact,
  MaterialParseResult,
  NodeMaterialLink,
  MemoryCandidate,
  MemoryEntry,
  MemoryCandidateInput,
  MemoryWriteMeta,
  Overview,
  PageImageAttachment,
  PageImagePreflight,
  Project,
  Proposal,
  Roadmap,
  Run,
  RunEvent,
  RuntimeStatus,
  Settings,
  Task,
  Usage,
} from "./types";
import type { HistoryPage, HistoryQuery } from "./historyTypes";

const prefix = "/api/v1";
const controlStorage = "learning-os-control";
const launchToken = new URLSearchParams(window.location.hash.slice(1)).get(
  "access",
);
if (launchToken && /^[A-Za-z0-9_-]{43}$/.test(launchToken)) {
  localStorage.setItem(controlStorage, launchToken);
  history.replaceState(
    null,
    "",
    window.location.pathname + window.location.search,
  );
}
function controlHeaders(): Record<string, string> {
  const token = localStorage.getItem(controlStorage);
  return token ? { "X-Learning-OS-Control": token } : {};
}
export { controlHeaders };
export const materialOriginalUrl = (materialId: string, spaceId?: string) =>
  `${prefix}/materials/${encodeURIComponent(materialId)}/original${spaceId ? `?space_id=${encodeURIComponent(spaceId)}` : ""}`;
export class ApiError extends Error {
  constructor(
    message: string,
    public code: string,
    public status: number,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(prefix + path, {
    method,
    headers: {
      ...controlHeaders(),
      ...(data === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  });
  const text = await response.text();
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    throw new ApiError(
      "本机服务未返回有效数据，请检查服务是否已启动。",
      "INVALID_RESPONSE",
      response.status,
    );
  }
  if (!response.ok) {
    const error = body as {
      error?: { message?: string; code?: string };
      detail?: string;
    };
    throw new ApiError(
      error?.error?.message ||
        error?.detail ||
        `请求失败（${response.status}）`,
      error?.error?.code || "REQUEST_FAILED",
      response.status,
    );
  }
  return body as T;
}
export interface MaterialUploadResponse {
  material: Material;
  document: MaterialDocument;
  replayed: boolean;
}
export interface MaterialLibraryResponse {
  space_id: string;
  items: Material[];
  total: number;
}
export interface MaterialBlobResponse {
  blob: Blob;
  status: number;
  content_range: string | null;
  content_type: string;
}
async function requestForm<T>(path: string, data: FormData, signal?: AbortSignal): Promise<T> {
  const response = await fetch(prefix + path, {
    method: "POST",
    headers: controlHeaders(),
    body: data,
    signal,
  });
  const text = await response.text();
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    throw new ApiError("本机服务未返回有效数据，请检查服务是否已启动。", "INVALID_RESPONSE", response.status);
  }
  if (!response.ok) {
    const error = body as { error?: { message?: string; code?: string } };
    throw new ApiError(error?.error?.message || `请求失败（${response.status}）`, error?.error?.code || "REQUEST_FAILED", response.status);
  }
  return body as T;
}
export async function materialBlob(path: string, method: "GET" | "HEAD" = "GET", range?: string): Promise<MaterialBlobResponse> {
  const response = await fetch(prefix + path, {
    method,
    headers: { ...controlHeaders(), ...(range ? { Range: range } : {}) },
  });
  if (!response.ok) {
    const text = await response.text();
    let code = "REQUEST_FAILED";
    let message = `请求失败（${response.status}）`;
    try {
      const body = JSON.parse(text) as { error?: { code?: string; message?: string } };
      code = body.error?.code || code;
      message = body.error?.message || message;
    } catch { /* preserve status fallback */ }
    throw new ApiError(message, code, response.status);
  }
  return {
    blob: method === "HEAD" ? new Blob() : await response.blob(),
    status: response.status,
    content_range: response.headers.get("content-range"),
    content_type: response.headers.get("content-type") || "application/octet-stream",
  };
}
const id = encodeURIComponent;
const spaceQuery = (spaceId?: string) => spaceId ? `?space_id=${id(spaceId)}` : "";
export const api = {
  projects: (signal?: AbortSignal) => request<Project[]>("/projects", "GET", undefined, signal),
  createProject: (title: string, goal: string) =>
    request<Project>("/projects", "POST", { title, goal }),
  updateProject: (projectId: string, data: Partial<Project>) =>
    request<Project>(`/projects/${id(projectId)}`, "PATCH", data),
  deleteProject: (projectId: string) =>
    request<void>(`/projects/${id(projectId)}`, "DELETE"),
  overview: (projectId: string) =>
    request<Overview>(`/projects/${id(projectId)}/overview`),
  roadmap: (
    projectId: string,
    data: {
      title: string;
      nodes: { id: string; title: string; description: string }[];
    },
  ) => request<Roadmap>(`/projects/${id(projectId)}/roadmaps`, "POST", data),
  generateRoadmap: (projectId: string, goal: string) =>
    request<Run>(`/projects/${id(projectId)}/roadmaps/generate`, "POST", {
      goal,
    }),
  roadmapDecision: (roadmapId: string, decision: "confirm" | "reject") =>
    request<Roadmap>(`/roadmaps/${id(roadmapId)}/decision`, "POST", {
      decision,
    }),
  learningState: (
    projectId: string,
    node_id: string,
    status: string,
    notes: string,
  ) =>
    request(`/projects/${id(projectId)}/learning-states`, "POST", {
      node_id,
      status,
      notes,
    }),
  memoryCandidate: (
    projectId: string,
    data: MemoryCandidateInput,
  ) =>
    request<MemoryCandidate>(
      `/projects/${id(projectId)}/memory-candidates`,
      "POST",
      data,
    ),
  memoryDecision: (candidateId: string, data: MemoryWriteMeta & {decision: "confirm" | "reject"}) =>
    request<MemoryCandidate>(
      `/memory-candidates/${id(candidateId)}/decision`,
      "POST",
      data,
    ),
  updateMemory: (memoryId: string, data: MemoryWriteMeta & {content: string}) =>
    request<MemoryEntry>(`/memory/${id(memoryId)}`, "PATCH", data),
  deleteMemory: (memoryId: string, data: MemoryWriteMeta) =>
    request<void>(`/memory/${id(memoryId)}?expected_revision=${data.expected_revision}&request_id=${id(data.request_id)}`, "DELETE"),
  importMaterial: (projectId: string, path: string) =>
    request<Material>(`/projects/${id(projectId)}/materials/import`, "POST", {
      path,
    }),
  files: (materialId: string) =>
    request<MaterialFile[]>(`/materials/${id(materialId)}/files`),
  file: (materialId: string, path: string) =>
    request<FileContent>(`/materials/${id(materialId)}/file?path=${id(path)}`),
  annotations: (materialId: string) =>
    request<Annotation[]>(`/materials/${id(materialId)}/annotations`),
  annotate: (
    materialId: string,
    data: { path: string; start_line: number; end_line: number; note: string },
  ) =>
    request<Annotation>(
      `/materials/${id(materialId)}/annotations`,
      "POST",
      data,
    ),
  explain: (
    materialId: string,
    data: {
      path: string;
      start_line: number;
      end_line: number;
      question: string;
    },
  ) => request<Run>(`/materials/${id(materialId)}/explain`, "POST", data),
  generateExercise: (materialId: string, path?: string, goal?: string) =>
    request<Run>(`/materials/${id(materialId)}/exercises/generate`, "POST", {
      path,
      goal,
    }),
  exercise: (
    projectId: string,
    data: {
      title: string;
      instructions: string;
      starter_code: string;
      solution: string;
      test_code: string;
      node_id?: string;
    },
  ) => request<Exercise>(`/projects/${id(projectId)}/exercises`, "POST", data),
  solution: (exerciseId: string) =>
    request<{ solution: string }>(`/exercises/${id(exerciseId)}/solution`),
  attempts: (exerciseId: string) =>
    request<ExerciseAttempt[]>(`/exercises/${id(exerciseId)}/attempts`),
  attempt: (exerciseId: string, code: string, network_enabled = false) =>
    request<{ attempt: ExerciseAttempt; run: Run }>(
      `/exercises/${id(exerciseId)}/attempts`,
      "POST",
      { code, network_enabled },
    ),
  hint: (exerciseId: string, code: string, level: number) =>
    request<Run>(`/exercises/${id(exerciseId)}/hint`, "POST", { code, level }),
  proposal: (projectId: string, data: Partial<Proposal>) =>
    request<Proposal>(`/projects/${id(projectId)}/proposals`, "POST", data),
  updateProposal: (proposalId: string, data: Partial<Proposal>) =>
    request<Proposal>(`/proposals/${id(proposalId)}`, "PATCH", data),
  generateProposal: (projectId: string, goal: string, material_id?: string) =>
    request<Run>(`/projects/${id(projectId)}/proposals/generate`, "POST", {
      goal,
      material_id,
    }),
  proposalDecision: (proposalId: string, decision: "confirm" | "reject") =>
    request<{ proposal: Proposal; tasks: Task[] }>(
      `/proposals/${id(proposalId)}/decision`,
      "POST",
      { decision },
    ),
  startTask: (
    taskId: string,
    permission_level: 0 | 1,
    network_enabled = true,
  ) =>
    request<Run>(`/tasks/${id(taskId)}/runs`, "POST", {
      permission_level,
      network_enabled,
    }),
  run: (runId: string, signal?: AbortSignal) =>
    request<Run>(`/runs/${id(runId)}`, "GET", undefined, signal),
  artifacts: (runId: string, signal?: AbortSignal) =>
    request<Artifact[]>(
      `/runs/${id(runId)}/artifacts`,
      "GET",
      undefined,
      signal,
    ),
  cancel: (runId: string) => request<Run>(`/runs/${id(runId)}/cancel`, "POST"),
  approval: (approvalId: string, decision: "accept" | "decline") =>
    request(`/approvals/${id(approvalId)}/decision`, "POST", { decision }),
  accept: (runId: string) =>
    request(`/runs/${id(runId)}/accept`, "POST", { apply: true }),
  settings: () => request<Settings>("/settings"),
  saveSettings: (data: Partial<Settings> & { api_key?: string }) =>
    request<Settings>("/settings", "PUT", data),
  usage: () => request<Usage>("/usage"),
  history: (query: HistoryQuery, signal?: AbortSignal) => {
    const params = new URLSearchParams({
      type: query.type,
      q: query.q,
      sort: query.sort,
      limit: String(query.limit || 30),
    });
    if (query.cursor) params.set("cursor", query.cursor);
    if (query.project_id) params.set("project_id", query.project_id);
    if (query.space_id) params.set("space_id", query.space_id);
    if (query.activity_id) params.set("activity_id", query.activity_id);
    if (query.activity_kind) params.set("activity_kind", query.activity_kind);
    return request<HistoryPage>(`/history?${params.toString()}`, "GET", undefined, signal);
  },
  runtime: (signal?: AbortSignal) => request<RuntimeStatus>("/runtime/status", "GET", undefined, signal),
  lifecycle: () =>
    request<{ managed: boolean; closing: boolean; pending_runs: number }>(
      "/runtime/lifecycle",
      "GET",
      undefined,
      AbortSignal.timeout(5000),
    ),
  shutdown: () =>
    request<{ status: "stopping" }>(
      "/runtime/shutdown",
      "POST",
      {},
      AbortSignal.timeout(10000),
    ),
  probe: () => request<RuntimeStatus>("/runtime/probe", "POST"),
  uploadMaterial: (spaceId: string, data: FormData) =>
    requestForm<MaterialUploadResponse>(`/spaces/${id(spaceId)}/materials/uploads`, data),
  materialLibrary: (spaceId: string, includeDeleted = false, signal?: AbortSignal) =>
    request<MaterialLibraryResponse>(
      `/spaces/${id(spaceId)}/materials/library${includeDeleted ? "?include_deleted=true" : ""}`,
      "GET", undefined, signal,
    ),
  materialDocument: (materialId: string, spaceId?: string, signal?: AbortSignal) =>
    request<{ document: MaterialDocument; files: NonNullable<Material["files"]> }>(
      `/materials/${id(materialId)}/document${spaceQuery(spaceId)}`, "GET", undefined, signal,
    ),
  parseMaterial: (materialId: string, data: { space_id: string; request_id: string }) =>
    request<{ run: Run; result: MaterialParseResult; replayed: boolean }>(
      `/materials/${id(materialId)}/parse`, "POST", data,
    ),
  materialParseResults: (materialId: string, spaceId?: string) =>
    request<{ items: MaterialParseResult[] }>(
      `/materials/${id(materialId)}/parse-results${spaceQuery(spaceId)}`,
    ),
  materialParseResult: (materialId: string, resultId: string, spaceId?: string) =>
    request<{ result: MaterialParseResult; body: Record<string, unknown> }>(
      `/materials/${id(materialId)}/parse-results/${id(resultId)}${spaceQuery(spaceId)}`,
    ),
  materialImpact: (materialId: string, operation: "delete" | "restore") =>
    request<MaterialLifecycleImpact>(`/materials/${id(materialId)}/lifecycle-impact?operation=${operation}`),
  changeMaterialLifecycle: (materialId: string, data: {
    state: "active" | "deleted"; expected_revision: number; dependency_digest: string;
  }) => request<Record<string, unknown>>(`/content-lifecycle/material/${id(materialId)}`, "POST", data),
  materialOriginal: (materialId: string, spaceId?: string, range?: string) =>
    materialBlob(`/materials/${id(materialId)}/original${spaceQuery(spaceId)}`, "GET", range),
  materialOriginalFile: (materialId: string, filePath: string, spaceId?: string, range?: string) =>
    materialBlob(`/materials/${id(materialId)}/original/files/${filePath.split("/").map(id).join("/")}${spaceQuery(spaceId)}`, "GET", range),
  nodeMaterials: (nodeId: string) =>
    request<{ node_id: string; graph_version_id: string; node_revision_id: string; collection_revision: number; items: NodeMaterialLink[] }>(
      `/nodes/${id(nodeId)}/materials`,
    ),
  linkNodeMaterial: (nodeId: string, data: { material_id: string; request_id: string; expected_revision: number }) =>
    request<{ link: NodeMaterialLink; replayed: boolean }>(`/nodes/${id(nodeId)}/materials`, "POST", data),
  unlinkNodeMaterial: (nodeId: string, linkId: string, data: { request_id: string; expected_revision: number }) =>
    request<{ link_id: string; material_id: string; unlinked: boolean; replayed: boolean }>(
      `/nodes/${id(nodeId)}/materials/${id(linkId)}/unlink`, "POST", data,
    ),
  pageImagePreflight: (
    spaceId: string,
    materialId: string,
    params?: { page?: number; parse_result_id?: string },
    signal?: AbortSignal,
  ) => {
    const query = new URLSearchParams();
    if (params?.page !== undefined) query.set("page", String(params.page));
    if (params?.parse_result_id) query.set("parse_result_id", params.parse_result_id);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<PageImagePreflight>(
      `/spaces/${id(spaceId)}/materials/${id(materialId)}/page-image/preflight${suffix}`,
      "GET",
      undefined,
      signal,
    );
  },
  askPageImageQuestion: (spaceId: string, materialId: string, data: FormData) =>
    requestForm<{
      message: import("./domainTypes").SessionMessage;
      run: Run | null;
      page_image: PageImageAttachment | null;
      replayed: boolean;
    }>(`/spaces/${id(spaceId)}/materials/${id(materialId)}/page-image/question`, data),
};

// Parse persisted SSE events with an abortable same-origin fetch. Event names and
// incremental transport chunks both remain compatible with the API contract.
export async function streamRun(
  runId: string,
  after: number,
  signal: AbortSignal,
  receive: (event: RunEvent) => void,
) {
  const response = await fetch(
    `${prefix}/runs/${id(runId)}/events?after=${after}`,
    { signal, headers: { Accept: "text/event-stream", ...controlHeaders() } },
  );
  if (!response.ok || !response.body)
    throw new Error("执行事件连接失败，状态将通过定时刷新更新。");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (!signal.aborted) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let boundary = buffer.indexOf("\n\n");
    while (boundary >= 0) {
      const frame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = frame
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (data) {
        try {
          const event = JSON.parse(data) as RunEvent;
          if (typeof event.seq === "number") receive(event);
        } catch {
          /* ignore heartbeat and incomplete payloads */
        }
      }
      boundary = buffer.indexOf("\n\n");
    }
  }
}
