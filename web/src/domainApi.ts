import { request } from "./api";
import type { Run } from "./types";
import type {
  ArtifactVersion,
  Assessment,
  DomainArtifact,
  DomainOverview,
  DomainProposal,
  Draft,
  Focus,
  GraphCandidate,
  GraphDetail,
  GraphVersion,
  LearningAssociation,
  LearningItem,
  WorkAssociation,
  WorkItem,
  ManualTaskStatus,
  MasteryDetail,
  MasteryLevel,
  MasteryScope,
  NavigatorResult,
  Practice,
  PracticeAttempt,
  Session,
  SessionDetail,
  SessionMessage,
  Space,
  SpaceOverview,
  SharedContentKind,
  SharedContentItem,
  SharedContentDetail,
  ContentAssociation,
  LifecycleImpact,
} from "./domainTypes";
import type {
  FileContent,
  Material,
  MemoryCandidate,
  MemoryEntry,
} from "./types";
const id = encodeURIComponent;
const sharingPaths: Record<SharedContentKind, string> = {
  material: "materials",
  session: "sessions",
  evidence: "assessments",
  artifact: "artifacts",
};
export const domainApi = {
  sharedCandidates: (kind: SharedContentKind) =>
    request<SharedContentItem[]>(`/shared-content?kind=${kind}`),
  sharedContent: (kind: SharedContentKind, itemId: string) =>
    request<SharedContentDetail>(`/shared-content/${kind}/${id(itemId)}`),
  sharedMaterialFile: (itemId: string, path: string) =>
    request<FileContent>(
      `/shared-content/material/${id(itemId)}/file?path=${id(path)}`,
    ),
  createContentAssociation: (
    kind: SharedContentKind,
    itemId: string,
    target: { project_id: string } | { space_id: string },
  ) =>
    request<ContentAssociation>(
      `/${sharingPaths[kind]}/${id(itemId)}/associations`,
      "POST",
      target,
    ),
  deleteContentAssociation: (
    kind: SharedContentKind,
    itemId: string,
    associationId: string,
  ) =>
    request<void>(
      `/${sharingPaths[kind]}/${id(itemId)}/associations/${id(associationId)}`,
      "DELETE",
    ),
  createSpaceTask: (
    spaceId: string,
    data: {
      title: string;
      instructions: string;
      acceptance_criteria: string;
      status: ManualTaskStatus;
    },
  ) => request<WorkItem>(`/spaces/${id(spaceId)}/tasks`, "POST", data),
  importSpaceMaterial: (spaceId: string, path: string) =>
    request<Material>(`/spaces/${id(spaceId)}/materials/import`, "POST", {
      path,
    }),
  workItems: () => request<WorkItem[]>("/work-items"),
  workItem: (itemId: string) => request<WorkItem>(`/work-items/${id(itemId)}`),
  createWorkItem: (data: {
    title: string;
    instructions: string;
    acceptance_criteria: string;
    status: ManualTaskStatus;
  }) => request<WorkItem>("/work-items", "POST", data),
  updateWorkItem: (
    item: WorkItem,
    data: {
      title: string;
      instructions: string;
      acceptance_criteria: string;
      status: ManualTaskStatus;
    },
  ) =>
    request<WorkItem>(`/work-items/${id(item.id)}`, "PATCH", {
      ...data,
      expected_revision: item.revision,
    }),
  learningItems: () => request<LearningItem[]>("/learning-items"),
  createLearningItem: (data: { title: string; goal: string }) =>
    request<LearningItem>("/learning-items", "POST", data),
  learningItem: (itemId: string) =>
    request<LearningItem>(`/learning-items/${id(itemId)}`),
  updateLearningItem: (
    item: LearningItem,
    data: { title: string; goal: string },
  ) =>
    request<LearningItem>(`/learning-items/${id(item.id)}`, "PATCH", {
      ...data,
      expected_revision: item.revision,
    }),
  learningAssociations: (itemId: string) =>
    request<LearningAssociation[]>(
      `/learning-items/${id(itemId)}/associations`,
    ),
  createLearningAssociation: (
    itemId: string,
    target: { project_id: string } | { space_id: string },
  ) =>
    request<LearningAssociation>(
      `/learning-items/${id(itemId)}/associations`,
      "POST",
      target,
    ),
  deleteLearningAssociation: (itemId: string, associationId: string) =>
    request<void>(
      `/learning-items/${id(itemId)}/associations/${id(associationId)}`,
      "DELETE",
    ),
  workAssociations: (itemId: string) =>
    request<WorkAssociation[]>(`/work-items/${id(itemId)}/associations`),
  createWorkAssociation: (
    itemId: string,
    target: { project_id: string } | { space_id: string },
  ) =>
    request<WorkAssociation>(
      `/work-items/${id(itemId)}/associations`,
      "POST",
      target,
    ),
  deleteWorkAssociation: (itemId: string, associationId: string) =>
    request<void>(
      `/work-items/${id(itemId)}/associations/${id(associationId)}`,
      "DELETE",
    ),
  overview: (projectId: string) =>
    request<DomainOverview>(`/projects/${id(projectId)}/overview`),
  lifecycleImpact: (projectId: string, operation = "request_delete") =>
    request<LifecycleImpact>(`/projects/${id(projectId)}/lifecycle-impact?operation=${id(operation)}`),
  spaceLifecycleImpact: (spaceId: string, operation = "request_delete") =>
    request<LifecycleImpact>(`/spaces/${id(spaceId)}/lifecycle-impact?operation=${id(operation)}`),
  spaces: (projectId: string) =>
    request<Space[]>(`/projects/${id(projectId)}/spaces`),
  createSpace: (
    projectId: string,
    data: { name: string; preset: string; capabilities: string[] },
  ) => request<Space>(`/projects/${id(projectId)}/spaces`, "POST", data),
  patchSpace: (
    space: Space,
    data: { name?: string; status?: string; capabilities?: string[] },
  ) =>
    request<Space>(`/spaces/${id(space.id)}`, "PATCH", {
      ...data,
      expected_revision: space.revision,
    }),
  spaceOverview: (spaceId: string) =>
    request<SpaceOverview>(`/spaces/${id(spaceId)}/overview`),
  createSession: (spaceId: string, title: string, focus?: Focus) =>
    request<SessionDetail>(`/spaces/${id(spaceId)}/sessions`, "POST", {
      title,
      focus,
    }),
  spaceSessions: (spaceId: string) =>
    request<Session[]>(`/spaces/${id(spaceId)}/sessions`),
  session: (sessionId: string) =>
    request<SessionDetail>(`/sessions/${id(sessionId)}`),
  resumeSession: (session: Session) =>
    request<SessionDetail>(`/sessions/${id(session.id)}/resume`, "POST", {
      expected_revision: session.revision,
    }),
  patchSession: (
    session: Session,
    data: { title?: string; status?: string; focus?: Focus; summary?: string },
  ) =>
    request<Session>(`/sessions/${id(session.id)}`, "PATCH", {
      ...data,
      expected_revision: session.revision,
    }),
  messages: (sessionId: string) =>
    request<SessionMessage[]>(`/sessions/${id(sessionId)}/messages`),
  send: (
    session: Session,
    content: string,
    request_id: string,
    expected_draft_revision?: number,
  ) =>
    request<{
      message: SessionMessage;
      run: Run;
      draft_cleared: boolean;
      draft_state: Draft;
    }>(
      `/sessions/${id(session.id)}/messages`,
      "POST",
      {
        content,
        request_id,
        expected_session_revision: session.revision,
        expected_draft_revision,
      },
    ),
  draft: (sessionId: string, kind: string, targetId: string) =>
    request<Draft>(
      `/sessions/${id(sessionId)}/drafts/${id(kind)}/${id(targetId)}`,
    ),
  saveDraft: (
    sessionId: string,
    kind: string,
    targetId: string,
    content: string,
    expected_revision: number,
  ) =>
    request<Draft>(
      `/sessions/${id(sessionId)}/drafts/${id(kind)}/${id(targetId)}`,
      "PUT",
      { content, expected_revision },
    ),
  evidence: () => request<Assessment[]>("/assessments?confirmed_only=true"),
  sessionEvidence: (session: Session, assessment_ids: string[]) =>
    request<Session>(`/sessions/${id(session.id)}/evidence`, "PATCH", {
      assessment_ids,
      expected_revision: session.revision,
    }),
  graph: (spaceId: string) =>
    request<GraphDetail>(`/spaces/${id(spaceId)}/graph`),
  graphVersions: (graphId: string) =>
    request<GraphVersion[]>(`/graphs/${id(graphId)}/versions`),
  candidate: (graphId: string, data: GraphCandidate) =>
    request<GraphVersion>(`/graphs/${id(graphId)}/versions`, "POST", data),
  generateGraph: (
    graphId: string,
    goal: string,
    base_version_id: string | null,
    session_id?: string,
  ) =>
    request<Run>(`/graphs/${id(graphId)}/generate`, "POST", {
      goal,
      base_version_id,
      session_id,
    }),
  graphDecision: (
    versionId: string,
    decision: "confirm" | "reject",
    expected_active_version_id: string | null,
    goal?: string,
  ) =>
    request<GraphVersion>(`/graph-versions/${id(versionId)}/decision`, "POST", {
      decision,
      expected_active_version_id,
      goal,
    }),
  mastery: (nodeId: string, revisionId: string, scope?: MasteryScope) =>
    request<MasteryDetail>(
      `/nodes/${id(nodeId)}/mastery?node_revision_id=${id(revisionId)}${
        scope ? `&scope=${encodeURIComponent(scope)}` : ""
      }`,
    ),
  selfReport: (
    nodeId: string,
    node_revision_id: string,
    level: MasteryLevel,
    notes: string,
    expected_revision: number,
    scope?: MasteryScope,
  ) =>
    request<MasteryDetail>(`/nodes/${id(nodeId)}/mastery`, "PATCH", {
      node_revision_id,
      level,
      notes,
      expected_revision,
      scope,
    }),
  assess: (
    nodeId: string,
    node_revision_id: string,
    session_id: string,
    attempt_ids: string[],
  ) =>
    request<Run>(`/nodes/${id(nodeId)}/assessments`, "POST", {
      node_revision_id,
      session_id,
      attempt_ids,
    }),
  assessmentDecision: (
    assessment: Assessment,
    decision: "confirm" | "revoke",
  ) =>
    request<Assessment>(`/assessments/${id(assessment.id)}/decision`, "POST", {
      decision,
      expected_revision: assessment.confirmation_revision,
    }),
  masteryDecision: (
    proposalId: string,
    decision: "confirm" | "reject",
    expected_revision: number,
  ) =>
    request(`/mastery-proposals/${id(proposalId)}/decision`, "POST", {
      decision,
      expected_revision,
    }),
  practice: (practiceId: string) =>
    request<Practice>(`/practices/${id(practiceId)}`),
  createPractice: (spaceId: string, data: Record<string, unknown>) =>
    request<Practice>(`/spaces/${id(spaceId)}/practices`, "POST", data),
  practiceSolution: (practiceId: string) =>
    request<{ solution: string }>(`/practices/${id(practiceId)}/solution`),
  attempts: (practiceId: string) =>
    request<PracticeAttempt[]>(`/practices/${id(practiceId)}/attempts`),
  attempt: (practiceId: string, code: string, session_id?: string) =>
    request<{ attempt: PracticeAttempt; run: Run }>(
      `/practices/${id(practiceId)}/attempts`,
      "POST",
      {
        submission: { language: "python", code },
        session_id,
        network_enabled: false,
      },
    ),
  hint: (
    practiceId: string,
    code: string,
    level: number,
    session_id?: string,
  ) =>
    request<Run>(`/practices/${id(practiceId)}/hint`, "POST", {
      code,
      level,
      session_id,
    }),
  generatePractice: (
    materialId: string,
    space_id: string,
    path: string,
    goal: string,
    node?: { node_id: string; node_revision_id: string },
  ) =>
    request<Run>(`/materials/${id(materialId)}/practices/generate`, "POST", {
      space_id,
      path,
      goal,
      node_id: node?.node_id,
      node_revision_id: node?.node_revision_id,
    }),
  explain: (
    materialId: string,
    data: {
      path: string;
      start_line: number;
      end_line: number;
      question: string;
      space_id?: string;
      session_id?: string;
    },
  ) => request<Run>(`/materials/${id(materialId)}/explain`, "POST", data),
  proposal: (projectId: string, data: Partial<DomainProposal>) =>
    request<DomainProposal>(
      `/projects/${id(projectId)}/proposals`,
      "POST",
      data,
    ),
  generateProposal: (
    projectId: string,
    data: { goal: string; material_id: string; space_id: string },
  ) =>
    request<Run>(
      `/projects/${id(projectId)}/proposals/generate`,
      "POST",
      data,
    ),
  proposalDecision: (
    proposal: DomainProposal,
    decision: "confirm" | "reject",
    delivery_space_id?: string,
  ) =>
    request(`/proposals/${id(proposal.id)}/decision`, "POST", {
      decision,
      expected_version: proposal.version,
      delivery_space_id,
    }),
  startTask: (
    taskId: string,
    permission_level: 0 | 1,
    network_enabled = false,
    session_id?: string,
  ) =>
    request<Run>(`/tasks/${id(taskId)}/runs`, "POST", {
      permission_level,
      network_enabled,
      session_id,
    }),
  acceptRun: (runId: string) =>
    request<Run>(`/runs/${id(runId)}/accept`, "POST", { apply: true }),
  memoryCandidates: (projectId: string) =>
    request<MemoryCandidate[]>(`/projects/${id(projectId)}/memory-candidates`),
  createMemoryCandidate: (
    projectId: string,
    data: {
      layer: "personal" | "project" | "session" | "learning";
      content: string;
      session_id?: string;
      node_id?: string;
    },
  ) =>
    request<MemoryCandidate>(
      `/projects/${id(projectId)}/memory-candidates`,
      "POST",
      data,
    ),
  decideMemory: (candidateId: string, decision: "confirm" | "reject") =>
    request<MemoryCandidate>(
      `/memory-candidates/${id(candidateId)}/decision`,
      "POST",
      { decision },
    ),
  updateMemory: (memoryId: string, content: string) =>
    request<MemoryEntry>(`/memory/${id(memoryId)}`, "PATCH", { content }),
  deleteMemory: (memoryId: string) =>
    request<void>(`/memory/${id(memoryId)}`, "DELETE"),
  navigator: (projectId: string) =>
    request<NavigatorResult>(`/projects/${id(projectId)}/navigator`),
  requestNavigator: (
    projectId: string,
    space_id: string | undefined,
    assessment_ids: string[],
    request_id: string,
  ) =>
    request<Run>(`/projects/${id(projectId)}/navigator`, "POST", {
      space_id,
      assessment_ids,
      request_id,
    }),
  artifacts: (projectId: string) =>
    request<DomainArtifact[]>(`/projects/${id(projectId)}/artifacts`),
  artifact: (
    projectId: string,
    data: {
      title: string;
      content: string;
      origin_space_id?: string;
      session_id?: string;
      node_id?: string;
    },
  ) =>
    request<DomainArtifact>(
      `/projects/${id(projectId)}/artifacts`,
      "POST",
      data,
    ),
  artifactVersions: (artifactId: string) =>
    request<ArtifactVersion[]>(`/artifacts/${id(artifactId)}/versions`),
  artifactVersion: (
    artifactId: string,
    content: string,
    expected_version: number,
  ) =>
    request<ArtifactVersion>(`/artifacts/${id(artifactId)}/versions`, "POST", {
      content,
      expected_version,
    }),
};
