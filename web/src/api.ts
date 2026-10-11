import type {
  Annotation,
  Artifact,
  Conversation,
  Exercise,
  ExerciseAttempt,
  FileContent,
  Material,
  MaterialFile,
  MemoryCandidate,
  MemoryEntry,
  Message,
  Mode,
  Overview,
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
): Promise<T> {
  const response = await fetch(prefix + path, {
    method,
    headers: {
      ...controlHeaders(),
      ...(data === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: data === undefined ? undefined : JSON.stringify(data),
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
const id = encodeURIComponent;
export const api = {
  projects: () => request<Project[]>("/projects"),
  createProject: (title: string, goal: string) =>
    request<Project>("/projects", "POST", { title, goal }),
  updateProject: (projectId: string, data: Partial<Project>) =>
    request<Project>(`/projects/${id(projectId)}`, "PATCH", data),
  deleteProject: (projectId: string) =>
    request<void>(`/projects/${id(projectId)}`, "DELETE"),
  overview: (projectId: string) =>
    request<Overview>(`/projects/${id(projectId)}/overview`),
  conversation: (
    projectId: string,
    title: string,
    mode: Mode,
    context: import("./types").ConversationContext = {},
  ) =>
    request<Conversation>(`/projects/${id(projectId)}/conversations`, "POST", {
      title,
      mode,
      context,
    }),
  messages: (conversationId: string) =>
    request<Message[]>(`/conversations/${id(conversationId)}/messages`),
  send: (conversationId: string, content: string) =>
    request<{ message: Message; run: Run }>(
      `/conversations/${id(conversationId)}/messages`,
      "POST",
      { content },
    ),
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
    layer: string,
    content: string,
    source: string,
  ) =>
    request<MemoryCandidate>(
      `/projects/${id(projectId)}/memory-candidates`,
      "POST",
      { layer, content, source },
    ),
  memoryDecision: (candidateId: string, decision: "confirm" | "reject") =>
    request<MemoryEntry>(
      `/memory-candidates/${id(candidateId)}/decision`,
      "POST",
      { decision },
    ),
  updateMemory: (memoryId: string, content: string) =>
    request<MemoryEntry>(`/memory/${id(memoryId)}`, "PATCH", { content }),
  deleteMemory: (memoryId: string) =>
    request<void>(`/memory/${id(memoryId)}`, "DELETE"),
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
  run: (runId: string) => request<Run>(`/runs/${id(runId)}`),
  artifacts: (runId: string) =>
    request<Artifact[]>(`/runs/${id(runId)}/artifacts`),
  cancel: (runId: string) => request<Run>(`/runs/${id(runId)}/cancel`, "POST"),
  approval: (approvalId: string, decision: "accept" | "decline") =>
    request(`/approvals/${id(approvalId)}/decision`, "POST", { decision }),
  accept: (runId: string) =>
    request(`/runs/${id(runId)}/accept`, "POST", { apply: true }),
  settings: () => request<Settings>("/settings"),
  saveSettings: (data: Partial<Settings> & { api_key?: string }) =>
    request<Settings>("/settings", "PUT", data),
  usage: () => request<Usage>("/usage"),
  runtime: () => request<RuntimeStatus>("/runtime/status"),
  probe: () => request<RuntimeStatus>("/runtime/probe", "POST"),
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
