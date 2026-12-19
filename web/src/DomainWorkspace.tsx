import {MemoryAudit, MemoryConfirmation, MemoryWriteNotice, useMemoryWrites} from "./memory/MemoryConfirmation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { WorkDiscussion } from "./WorkDiscussion";
import { ApiError, api } from "./api";
import { domainApi } from "./domainApi";
import { ChatRunStatus, latestChatTurn } from "./ChatRunStatus";
import { ConversationTimeline } from "./ConversationTimeline";
import { useProposalRequestDraft } from "./useProposalRequestDraft";
import { readUiPreferences, setUiPreference } from "./uiPreferences";
import { mapHome, routeError, type Entry, type PageRoute } from "./navigation";
import { GENERAL_MASTERY_SCOPE, projectMasteryScope } from "./domainTypes";
import type {
  DomainArtifact,
  DomainOverview,
  DomainProposal,
  Focus,
  GraphDetail,
  GraphVersion,
  MasteryDetail,
  MasteryLevel,
  MasteryScope,
  Practice,
  PracticeAttempt,
  NavigatorResult,
  SessionDetail,
  SessionMessage,
  Session,
  Space,
  SpaceOverview,
} from "./domainTypes";
import type { Material, Project, Run, RuntimeStatus, SourceReference, SourceReferenceInput } from "./types";
import { Badge, Empty, Field, PageIntro, Panel, humanError, time } from "./ui";
import type { Action } from "./ui";
import { Markdown } from "./Markdown";
import { PracticeReview } from "./NodePractice";
import { PracticeWorkspace } from "./PracticeWorkspace";
import { LearningMap } from "./LearningMap";
import { LearningPlanner } from "./LearningPlanner";
import { LearningOverview } from "./LearningOverview";
import {useLearningResumeWriter, type ResumeLocator} from "./learning/resumeApi";
import { LearningRecords } from "./LearningRecords";
import { MaterialLibraryPanel } from "./MaterialLibraryPanel";
import { ReferenceChips } from "./materials/ReferenceChips";
import {LearningActivityPanel} from "./learning/ActivityDiscussion";
import {activityApi} from "./learning/activityApi";
import {ReferenceContext, prepareReferenceSelection, type ReferenceSelection} from "./materials/referenceContext";
import { referenceInput } from "./materials/references";
import "./learningOverview.css";
import {
  LearningNode,
  focusMatchesNode,
  nodeFocus,
} from "./LearningNode";
import type { GraphNode } from "./LearningNode";

type Mode = "learning" | "work";
type Tab = "overview" | "map" | "planning" | "practice" | "resources" | "session" | "work" | "memory" | "records";

interface ChatSubmissionAttempt {
  session: Session;
  content: string;
  requestId: string;
  expectedDraftRevision?: number;
  sourceReferences?: SourceReferenceInput[];
  expectedReferencesRevision?: number;
  clearsDraft: boolean;
  referenceSelection?: ReferenceSelection;
}

/** A saved old Focus may omit node_revision_id. The exact immutable map
 * membership still identifies that revision without changing persisted data. */
function matchesSavedNodeFocus(
  focus: Focus | null | undefined,
  version: GraphVersion,
  node: GraphVersion["nodes"][number],
) {
  if (
    !focus ||
    focus.kind !== "node" ||
    focus.graph_version_id !== version.id ||
    focus.node_id !== node.node_id
  ) return false;
  const revisionId = (focus as { node_revision_id?: unknown }).node_revision_id;
  return revisionId === undefined || revisionId === null || revisionId === node.node_revision_id;
}

function normalizeSavedNodeSession(
  detail: SessionDetail,
  version: GraphVersion,
  node: GraphVersion["nodes"][number],
): SessionDetail | undefined {
  if (!matchesSavedNodeFocus(detail.focus, version, node)) return undefined;
  const focus = {
    ...detail.focus,
    kind: "node",
    graph_version_id: version.id,
    node_id: node.node_id,
    node_revision_id: node.node_revision_id,
  } as Focus;
  return {
    ...detail,
    focus,
    session: { ...detail.session, current_focus: focus },
  };
}

function allowsHistoricalNodeSession(session: Session, version: GraphVersion, node: GraphVersion["nodes"][number]) {
  return Boolean(session.learning_activity_id && session.prior_activity_targets?.some(target =>
    target.graph_version_id === version.id && target.node_id === node.node_id && target.node_revision_id === node.node_revision_id));
}

const masteryLevels: MasteryLevel[] = [
  "unknown",
  "learning",
  "understood",
  "applied",
  "mastered",
];
const masteryNames: Record<MasteryLevel, string> = {
  unknown: "未评估",
  learning: "正在学习",
  understood: "基本理解",
  applied: "能够应用",
  mastered: "熟练掌握",
};

function focusLabel(
  focus: Focus,
  graph?: GraphDetail,
  practices: Practice[] = [],
) {
  if (focus.kind === "node") {
    return (
      graph?.active_version?.nodes.find(
        (node) => node.node_id === focus.node_id,
      )?.title || "能力节点"
    );
  }
  if (focus.kind === "material") return focus.path;
  if (focus.kind === "practice")
    return (
      practices.find((practice) => practice.id === focus.practice_id)?.title ||
      "练习"
    );
  if (focus.kind === "task") return "Work Task";
  return "当前 Space";
}

function sessionTitle(item: Session) {
  const title = item.title?.trim();
  return title && !/^(?:对话|会话|session)?\s*[·:#-]?\s*[a-f\d-]{8,}$/i.test(title)
    ? title : `${item.current_focus?.kind === "node" ? "节点讨论" : "历史讨论"} · ${time(item.updated_at || item.created_at)}`;
}

export function DomainWorkspace({
  project,
  overview,
  space,
  mode,
  startTab,
  initialSessionId,
  initialPlanningVersionId,
  initialNode,
  initialPracticeId,
  initialPracticeSessionId,
  initialResumeLocator,
  initialMaterialId,
  initialMaterialPath,
  routeTab,
  routeMode,
  routeSessionId,
  entryView,
  navigatePage,
  onLocationChange,
  action,
  busy,
  runtime,
  openRun,
  openHistoryRun,
  watchRun = openRun,
  refresh,
  exitGuard,
  leaveGuard,
  historyHost,
  onHistoryNavigate,
}: {
  project: Project;
  overview: DomainOverview;
  space: Space;
  mode: Mode;
  startTab?: Tab;
  initialSessionId?: string;
  initialPlanningVersionId?: string;
  initialNode?: {nodeId: string; versionId: string; revisionId?: string};
  initialPracticeId?: string;
  initialPracticeSessionId?: string;
  initialResumeLocator?: ResumeLocator;
  initialMaterialId?: string;
  initialMaterialPath?: string;
  routeTab?: string;
  routeMode?: string;
  routeSessionId?: string;
  entryView: Entry;
  navigatePage: (target: PageRoute, replace?: boolean) => boolean;
  onLocationChange?: (change: Partial<PageRoute>, replace?: boolean) => boolean;
  action: Action;
  busy: boolean;
  runtime?: RuntimeStatus;
  openRun: (run: Run | string) => void;
  openHistoryRun: (id: string) => void;
  watchRun?: (run: Run | string) => void;
  refresh: () => Promise<void>;
  exitGuard?: { current: () => boolean };
  leaveGuard?: { current: () => boolean };
  historyHost?: HTMLElement | null;
  onHistoryNavigate?: () => void;
}) {
  const learningEnabled = space.capabilities.includes("learning");
  const resumeWriter = useLearningResumeWriter(space.id);
  const readingEnabled = space.capabilities.includes("reading");
  const workEnabled = space.capabilities.includes("work");
  const requestedTab = routeTab === "planning" ? "map" : routeTab === "reading" ? "resources" : routeTab;
  const initialTab: Tab = (() => {
    if (mode === "work") return requestedTab === "work" ? "work" : "session";
    if (requestedTab === "overview" || requestedTab === "map" || requestedTab === "records" ||
        requestedTab === "memory" || requestedTab === "resources" || requestedTab === "practice" ||
        requestedTab === "session") return requestedTab as Tab;
    if (startTab === "planning") return "map";
    if (startTab) return startTab;
    return learningEnabled ? "overview" : "resources";
  })();
  const [tab, setTab] = useState<Tab>(initialTab);
  const [planningMode, setPlanningMode] = useState(() => mode === "learning" &&
    (routeMode === "planning" || routeTab === "planning" || startTab === "planning"));
  const planningRoute = mode === "learning" && planningMode;
  const [planningDirty, setPlanningDirty] = useState(false);
  const [interactionDirty, setInteractionDirty] = useState(false);
  const confirmWorkspaceDrafts = () => !(planningDirty || interactionDirty) || window.confirm("路线或练习工作区尚有未保存内容，离开会放弃修改。确定继续吗？");
  const [discussionOpen, setDiscussionOpen] = useState(() => {
    const preference = readUiPreferences().workDiscussionOpen;
    return preference ?? window.matchMedia("(min-width: 1051px)").matches;
  });
  const [auxiliarySessionId, setAuxiliarySessionId] = useState("");
  const auxiliaryId = useRef(auxiliarySessionId);
  auxiliaryId.current = auxiliarySessionId;
  const auxiliaryGuard = useRef<() => boolean>(() => true);
  const [sessionLoading, setSessionLoading] = useState(false);
  const [composerSaving, setComposerSaving] = useState(false);
  const composerSavingRef = useRef(false);
  const [mainSending, setMainSending] = useState(false);
  const mainSendingRef = useRef(false);
  const chatSubmissionAttempt = useRef<ChatSubmissionAttempt | undefined>(undefined);
  const [chatSubmissionState, setChatSubmissionState] = useState<"sending" | "uncertain">();
  const sessionLoadEpoch = useRef(0);
  const sessionLoadController = useRef<AbortController | undefined>(undefined);
  const workSessionKey = `learning-os-work-session:${project.id}:${space.id}`;
  // "graph_version_id:node_id" of the node whose learning view is open.
  const [nodeKey, setNodeKey] = useState("");
  const [nodeRestoring, setNodeRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState("");
  const [sessionRestoreError, setSessionRestoreError] = useState("");
  const nodeOperationEpoch = useRef(0);
  const root = {view: entryView, project: project.id, space: space.id};
  const visit = (target: PageRoute, replace = false) => {
    const error = routeError(target);
    if (!error && navigatePage(target, replace)) return true;
    setLocalError(error || "页面尚未切换，请稍后重试。");
    return false;
  };
  const locationCallback = useRef(onLocationChange);
  locationCallback.current = onLocationChange;
  const nodeLeaveGuard = useRef<() => boolean>(() => true);
  const [spaceData, setSpaceData] = useState<SpaceOverview>();
  const [graph, setGraph] = useState<GraphDetail>();
  // Mastery scope per node: 通用 (general) or 本 Project. Spaces of one Project share it.
  const [masteryScope, setMasteryScope] = useState<
    Record<string, MasteryScope>
  >({});
  const [masteryByScope, setMasteryByScope] = useState<
    Record<string, MasteryDetail["state"]>
  >({});
  const [activeSession, setActiveSession] = useState<SessionDetail>();
  const mainSessionRef = useRef<string | undefined>(undefined);
  mainSessionRef.current = activeSession?.session.id;
  const bindingNode = useRef("");
  const [messages, setMessages] = useState<SessionMessage[]>([]);
  const messageScrollRef = useRef<HTMLDivElement>(null);
  const [composer, setComposer] = useState("");
  const [draftRevision, setDraftRevision] = useState(0);
  const [draftDirty, setDraftDirty] = useState(false);
  const [references, setReferences] = useState<SourceReference[]>([]);
  const [referencesRevision, setReferencesRevision] = useState(0);
  const [referenceSelection, setReferenceSelection] = useState<ReferenceSelection>();
  const [referencePlanCounter, setReferencePlanCounter] = useState(0);
  const editedExitForm = useRef(false);
  const [localError, setLocalError] = useState("");
  const goal = project.goal;
  const [materialPath, setMaterialPath] = useState("");
  const [selectedMaterialId, setSelectedMaterialId] = useState("");
  const [selectedFile, setSelectedFile] = useState<{
    path: string;
    content: string;
    language: string;
  }>();
  const [lineStart, setLineStart] = useState(1);
  const [lineEnd, setLineEnd] = useState(1);
  const [annotation, setAnnotation] = useState("");
  const [annotations, setAnnotations] = useState<
    {
      id: string;
      path: string;
      start_line: number;
      end_line: number;
      note: string;
    }[]
  >([]);
  const [selectedPracticeId, setSelectedPracticeId] = useState(initialPracticeId || "");
  const [practiceAttempts, setPracticeAttempts] = useState<PracticeAttempt[]>([]);
  const [practiceCode, setPracticeCode] = useState("");
  const [practiceDraftRevision, setPracticeDraftRevision] = useState(0);
  const [practiceDraftDirty, setPracticeDraftDirty] = useState(false);
  const [revealedSolution, setRevealedSolution] = useState("");
  const [proposalTitle, setProposalTitle] = useState("");
  const [proposalGoal, setProposalGoal] = useState("");
  const [proposalCriteria, setProposalCriteria] = useState("");
  const [proposalMaterialId, setProposalMaterialId] = useState("");
  const [proposalSourceSpaceId, setProposalSourceSpaceId] = useState("");
  const [proposalGenerationMaterialId, setProposalGenerationMaterialId] =
    useState("");
  const [deliverySpaceId, setDeliverySpaceId] = useState(space.id);
  const [memoryContent, setMemoryContent] = useState("");
  const [memoryScope, setMemoryScope] = useState<"project" | "topic">("project");
  const memoryWrites = useMemoryWrites(`space-memory:${project.id}:${space.id}`);
  const [memoryCandidates, setMemoryCandidates] = useState(
    overview.memory_candidates,
  );
  const [memoryEdit, setMemoryEdit] = useState<Record<string, {content: string; revision: number}>>({});
  const [projectArtifacts, setProjectArtifacts] = useState<DomainArtifact[]>([]);
  const [projectPicker, setProjectPicker] = useState({ proposals: false, artifacts: false, memory: false, navigator: false });
  const [artifactVersions, setArtifactVersions] = useState<
    Record<string, string>
  >({});
  const [projectNavigator, setProjectNavigator] =
    useState<Awaited<ReturnType<typeof domainApi.navigator>>>();

  const proposalRequest = useProposalRequestDraft(project.id, space.id);
  const proposalGenerationGoal = proposalRequest.content;
  const setProposalGenerationGoal = proposalRequest.setContent;

  useLayoutEffect(() => {
    if (!leaveGuard) return;
    leaveGuard.current = () => {
      return !busy && !proposalRequest.saving && !sessionLoading && !mainSending && !composerSaving &&
        (!(proposalRequest.dirty || practiceDraftDirty || planningDirty || interactionDirty || (mode === "work" && draftDirty)) ||
          window.confirm("工作区草稿尚未保存，离开会放弃修改。确定继续吗？")) &&
        nodeLeaveGuard.current() && (mode !== "work" || auxiliaryGuard.current());
    };
    return () => { leaveGuard.current = () => true; };
  }, [busy, proposalRequest.dirty, proposalRequest.saving, draftDirty, practiceDraftDirty, planningDirty, interactionDirty, mode, sessionLoading, mainSending, composerSaving, leaveGuard]);

  const materials = spaceData?.materials || [];
  const practices = spaceData?.practices || [];
  const selectedPractice =
    practices.find((item) => item.id === selectedPracticeId);
  const practiceCodeValue = practiceCode;
  const practiceEdited = useRef(false);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => { if (practiceDraftDirty) { event.preventDefault(); event.returnValue = ""; } };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [practiceDraftDirty]);
  useEffect(() => {
    setSelectedPracticeId(initialPracticeId || "");
  }, [initialPracticeId]);
  useEffect(() => {
    practiceEdited.current = false;
    setPracticeAttempts([]);
    setPracticeCode(selectedPractice?.coding_config?.starter_code || "");
    setPracticeDraftDirty(false);
    setPracticeDraftRevision(0);
  }, [selectedPractice?.id]);
  const currentDrafts = useRef({
    sessionId: "",
    composer: "",
    practiceId: "",
    practiceCode: "",
  });
  currentDrafts.current = {
    sessionId: activeSession?.session.id || "",
    composer,
    practiceId: selectedPracticeId,
    practiceCode: practiceCodeValue,
  };
  useEffect(() => {
    if (!exitGuard) return;
    exitGuard.current = () =>
      !busy && !proposalRequest.saving && !sessionLoading && !mainSending && !composerSaving &&
      (!(draftDirty || practiceDraftDirty || planningDirty || interactionDirty || proposalRequest.dirty || editedExitForm.current) ||
        window.confirm(
          "有尚未保存的草稿或表单内容，退出会放弃未保存部分。确定退出吗？",
        )) && nodeLeaveGuard.current() && (mode !== "work" || auxiliaryGuard.current());
    return () => {
      exitGuard.current = () => true;
    };
  }, [busy, draftDirty, practiceDraftDirty, planningDirty, interactionDirty, proposalRequest.dirty, proposalRequest.saving, sessionLoading, mainSending, composerSaving, mode, exitGuard]);
  const localProposals = [...new Map([
    ...(spaceData?.proposals || []),
    ...overview.proposals.filter(item => item.delivery_space_id === space.id),
  ].map(item => [item.id, item])).values()];
  const proposals = projectPicker.proposals ? overview.proposals : localProposals;
  const tasks =
    spaceData?.tasks ||
    overview.tasks.filter((item) => item.space_id === space.id);
  const workSpaces = overview.spaces.filter(
    (item) => item.capabilities.includes("work") && item.status === "active" && (item.lifecycle_state ?? "active") === "active",
  );
  const proposalSourceSpaces = overview.spaces.filter(
    (item) =>
      item.status === "active" && (item.lifecycle_state ?? "active") === "active" &&
      (item.capabilities.includes("learning") ||
        item.capabilities.includes("reading")),
  );
  const defaultProposalSourceSpaceId =
    proposalSourceSpaces.find((item) => item.id === space.id)?.id ||
    proposalSourceSpaces[0]?.id ||
    "";
  const activeVersion = graph?.active_version;
  const draftVersions =
    graph?.versions.filter((version) => version.status === "draft") || [];
  const localSessionIds = new Set([
    ...(spaceData?.sessions || []).map(item => item.id),
    ...(spaceData?.session_items || []).map(item => item.content.id),
  ]);
  const localNodeIds = new Set(graph?.versions.flatMap(version => version.nodes.map(node => node.node_id)) || []);
  const belongsToSpace = (item: { context_space_id?: string | null; session_id?: string | null; node_id?: string | null }) =>
    item.context_space_id ? item.context_space_id === space.id :
      Boolean((item.session_id && localSessionIds.has(item.session_id)) || (item.node_id && localNodeIds.has(item.node_id)));
  const visibleCandidates = projectPicker.memory ? memoryCandidates : memoryCandidates.filter(belongsToSpace);
  const localArtifacts = [...new Map([
    ...(spaceData?.artifacts || []),
    ...(spaceData?.artifact_items || []).map(item => item.content as DomainArtifact),
  ].map(item => [item.id, item])).values()];
  const artifacts = projectPicker.artifacts ? projectArtifacts : localArtifacts;
  const recentRuns = overview.runs.filter(run => run.input_data.space_id === space.id ||
    (run.session_id && localSessionIds.has(run.session_id)) ||
    (run.task_id && tasks.some(task => task.id === run.task_id)));
  const navigatorRun = recentRuns.find(run => run.kind === "navigator" && run.status === "succeeded" && run.input_data.space_id === space.id);
  const localNavigator: NavigatorResult | undefined = navigatorRun ? {
    run: navigatorRun,
    recommendations: Array.isArray(navigatorRun.result.recommendations) ? navigatorRun.result.recommendations : [],
    is_stale: Boolean((navigatorRun.result.fingerprint as { active_graph_versions?: { space_id: string; version_id: string | null }[] } | undefined)
      ?.active_graph_versions?.some(entry => entry.version_id !== (entry.space_id === space.id && graph ? graph.graph.active_version_id
        : overview.graphs.find(item => item.space_id === entry.space_id)?.active_version_id ?? null))),
  } : undefined;
  const navigatorResult = projectPicker.navigator ? projectNavigator : localNavigator;
  const sourceSpaceName = (id: string | null | undefined) => overview.spaces.find(item => item.id === id)?.name || "项目级内容";
  const memorySourceName = (item: { session_id?: string | null; node_id?: string | null }) => {
    if (item.session_id) {
      const owner = [...(spaceData?.sessions || []), ...overview.recent_sessions].find(session => session.id === item.session_id);
      return owner ? `${sourceSpaceName(owner.space_id)} · ${owner.title}` : "项目内会话（来源空间未加载）";
    }
    return item.node_id ? (localNodeIds.has(item.node_id) ? `${space.name} · 能力节点` : "项目内其他能力节点") : "项目级候选";
  };
  const toggleProjectPicker = async (kind: keyof typeof projectPicker) => {
    if (projectPicker[kind]) {
      setProjectPicker(current => ({ ...current, [kind]: false }));
      return;
    }
    try {
      if (kind === "artifacts") setProjectArtifacts(await domainApi.artifacts(project.id));
      if (kind === "memory") setMemoryCandidates(await domainApi.memoryCandidates(project.id));
      if (kind === "navigator") setProjectNavigator(await domainApi.navigator(project.id));
      setProjectPicker(current => ({ ...current, [kind]: true }));
    } catch (failure) { setLocalError(humanError(failure)); }
  };
  const executionEnabled =
    runtime?.execution_enabled === true && runtime?.sandbox_ready === true;
  // A deep link names one confirmed historical version, never the current replacement.
  const nodeLearning = (() => {
    if (!nodeKey || !graph) return undefined;
    const version = graph.versions.find((entry) => entry.status === "confirmed" && nodeKey.startsWith(`${entry.id}:`));
    const node = version?.nodes.find((item) => `${version.id}:${item.node_id}` === nodeKey);
    return version && node ? { version, node } : undefined;
  })();
  const nodeBinding = nodeRestoring;
  const nodeSession = nodeLearning && activeSession &&
    (focusMatchesNode(activeSession.focus, nodeLearning.version, nodeLearning.node) ||
      (routeSessionId && allowsHistoricalNodeSession(activeSession.session, nodeLearning.version, nodeLearning.node))) &&
    (!routeSessionId || activeSession.session.id === routeSessionId) ? activeSession : undefined;
  const nodeInteractivePractice = nodeLearning && selectedPractice?.interaction_config &&
    selectedPractice.id === initialPracticeId && selectedPractice.node_id === nodeLearning.node.node_id &&
    selectedPractice.node_revision_id === nodeLearning.node.node_revision_id &&
    (!selectedPractice.node_focus || selectedPractice.node_focus.graph_version_id === nodeLearning.version.id)
      ? selectedPractice : undefined;
  const nodePracticeError = nodeLearning && initialPracticeId && spaceData && !nodeInteractivePractice
    ? "指定练习不存在、不属于此节点版本或不支持节点内工作台；未切换到其他练习。" : "";
  const sessionRoutePending = !planningRoute && !initialNode && Boolean(initialSessionId) && activeSession?.session.id !== initialSessionId;
  const userNavigated = useRef(false);

  const invalidateNodeBinding = () => {
    nodeOperationEpoch.current++;
    bindingNode.current = "";
    setNodeRestoring(false);
  };

  useEffect(() => {
    const planning = mode === "learning" && (routeMode === "planning" || routeTab === "planning" || startTab === "planning");
    const targetTab: Tab = planning ? "map"
      : routeTab === "planning" ? "map"
      : routeTab === "reading" ? "resources"
      : routeTab && ["overview", "map", "records", "memory", "resources", "practice", "session", "work"].includes(routeTab)
        ? routeTab as Tab
      : startTab === "planning" ? "map"
      : startTab || initialTab;
    setPlanningMode(planning);
    if (targetTab === tab) return;
    invalidateNodeBinding();
    setTab(targetTab);
  }, [mode, space.id, startTab, routeTab, routeMode, initialTab]);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const detail = await domainApi.spaceOverview(space.id);
        if (!alive) return;
        setSpaceData(detail);
        setSelectedMaterialId((current) =>
          detail.materials.some((material) => material.id === current) ? current : "");
        if (detail.practices[0] && !initialPracticeId)
          setSelectedPracticeId((current) => current || detail.practices[0].id);
        const graphDetail = learningEnabled ? await domainApi.graph(space.id) : undefined;
        if (!alive) return;
        setGraph(graphDetail);
        setMemoryCandidates(overview.memory_candidates);
      } catch (failure) {
        if (alive) setLocalError(humanError(failure));
      }
    };
    void load();
    return () => {
      alive = false;
    };
  }, [space.id, project.id, overview.runs, learningEnabled, initialPracticeId]);

  const draftDirtyRef = useRef(draftDirty);
  draftDirtyRef.current = draftDirty;
  const needsLegacySessionPolling = Boolean(
    activeSession &&
    ((tab === "session" && !(mode === "learning" && activeSession.session.activity_target)) ||
      (tab === "map" && learningEnabled && nodeSession && !nodeSession.session.learning_activity_id)),
  );
  useEffect(() => {
    if (!activeSession || !needsLegacySessionPolling) return;
    let alive = true;
    let currentController: AbortController | undefined;
    const load = async () => {
      if (sessionLoadController.current || mainSendingRef.current || composerSavingRef.current) return;
      const sequence = sessionLoadEpoch.current;
      if (currentController) return;
      const controller = new AbortController();
      currentController = controller;
      const deadline = window.setTimeout(() => controller.abort(), 10000);
      try {
        const [detail, rows, draft] = await Promise.all([
          domainApi.session(activeSession.session.id, controller.signal),
          domainApi.messages(activeSession.session.id, controller.signal),
          domainApi.draft(
            activeSession.session.id,
            "message_composer",
            "default",
            controller.signal,
          ),
        ]);
        if (!alive || controller.signal.aborted || sequence !== sessionLoadEpoch.current) return;
        const knownNode = mode === "learning" && nodeLearning &&
          matchesSavedNodeFocus(activeSession.focus, nodeLearning.version, nodeLearning.node)
          ? nodeLearning
          : undefined;
        const normalized = knownNode
          ? normalizeSavedNodeSession(detail, knownNode.version, knownNode.node) ?? detail
          : detail;
        setActiveSession(normalized);
        setMessages(rows);
        if (!draftDirtyRef.current) {
          setComposer(draft.content);
          setDraftRevision(draft.revision);
        }
        setReferences(draft.references || []);
        setReferencesRevision(draft.references_revision ?? 0);
      } catch (failure) {
        if (
          alive &&
          !controller.signal.aborted &&
          !(failure instanceof DOMException && failure.name === "AbortError")
        ) {
          setLocalError(humanError(failure));
        }
      } finally {
        window.clearTimeout(deadline);
        if (currentController === controller) currentController = undefined;
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 1800);
    return () => {
      alive = false;
      currentController?.abort();
      window.clearInterval(timer);
    };
  }, [
    activeSession?.session.id,
    activeSession?.focus.kind === "node"
      ? `${activeSession.focus.graph_version_id}:${activeSession.focus.node_id}:${activeSession.focus.node_revision_id}`
      : activeSession?.focus.kind,
    mode,
    needsLegacySessionPolling,
    nodeLearning?.version.id,
    nodeLearning?.node.node_id,
  ]);

  useEffect(() => {
    if (!activeSession || !draftDirty || activeSession.session.status !== "active") return;
    const sessionId = activeSession.session.id;
    const sequence = sessionLoadEpoch.current;
    const timer = window.setTimeout(async () => {
      if (sequence !== sessionLoadEpoch.current || composerSavingRef.current || mainSendingRef.current) return;
      composerSavingRef.current = true;
      setComposerSaving(true);
      try {
        const saved = await domainApi.saveDraft(
          sessionId,
          "message_composer",
          "default",
          composer,
          draftRevision,
        );
        if (sequence !== sessionLoadEpoch.current || currentDrafts.current.sessionId !== sessionId) return;
        setDraftRevision(saved.revision);
        setDraftDirty(currentDrafts.current.composer !== composer);
      } catch (failure) {
        setLocalError(humanError(failure));
      } finally {
        composerSavingRef.current = false;
        setComposerSaving(false);
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [activeSession?.session.id, composer, draftDirty, draftRevision]);

  useEffect(() => {
    if (!activeSession || !selectedPracticeId || selectedPractice?.interaction_config) return;
    let alive = true;
    void domainApi
      .draft(activeSession.session.id, "practice_code", selectedPracticeId)
      .then((draft) => {
        if (alive && !practiceEdited.current) {
          setPracticeDraftRevision(draft.revision);
          if (draft.content) setPracticeCode(draft.content);
          else
            setPracticeCode(
              practices.find((item) => item.id === selectedPracticeId)
                ?.coding_config?.starter_code || "",
            );
          setPracticeDraftDirty(false);
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [activeSession?.session.id, selectedPracticeId, selectedPractice?.interaction_config]);

  useEffect(() => {
    if (!activeSession || activeSession.session.lifecycle_state === "archived" || !selectedPracticeId || !practiceDraftDirty) return;
    const timer = window.setTimeout(async () => {
      try {
        const saved = await domainApi.saveDraft(
          activeSession.session.id,
          "practice_code",
          selectedPracticeId,
          practiceCodeValue,
          practiceDraftRevision,
        );
        if (
          currentDrafts.current.sessionId !== activeSession.session.id ||
          currentDrafts.current.practiceId !== selectedPracticeId
        ) return;
        setPracticeDraftRevision(saved.revision);
        setPracticeDraftDirty(
          currentDrafts.current.practiceCode !== practiceCodeValue,
        );
      } catch (failure) {
        setLocalError(humanError(failure));
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [
    activeSession?.session.id,
    selectedPracticeId,
    practiceCodeValue,
    practiceDraftRevision,
    practiceDraftDirty,
  ]);

  const mutate = async <T,>(
    operation: () => Promise<T>,
    success?: string,
    onSubmitted?: (result: T) => void,
  ): Promise<T | undefined> => {
    setLocalError("");
    const result = await action(async () => {
      const submitted = await operation();
      // The write acknowledgement is independent of subsequent snapshot reads.
      onSubmitted?.(submitted);
      return submitted;
    }, success);
    if (result === undefined) return undefined;
    try {
      const [detail, graphDetail, candidates, ownedArtifacts, navigator] =
        await Promise.all([
          domainApi.spaceOverview(space.id),
          learningEnabled
            ? domainApi.graph(space.id)
            : Promise.resolve(undefined),
          domainApi.memoryCandidates(project.id),
          projectPicker.artifacts ? domainApi.artifacts(project.id) : Promise.resolve(undefined),
          projectPicker.navigator ? domainApi.navigator(project.id) : Promise.resolve(undefined),
        ]);
      setSpaceData(detail);
      if (graphDetail) setGraph(graphDetail);
      setMemoryCandidates(candidates);
      if (ownedArtifacts) setProjectArtifacts(ownedArtifacts);
      if (navigator) setProjectNavigator(navigator);
    } catch (failure) {
      setLocalError(humanError(failure));
    }
    return result;
  };

  // A graph response summarizes the Project state. Keep explicitly loaded scopes
  // keyed by immutable node revision so background map reads cannot replace them.
  const applyMastery = (
    node: GraphVersion["nodes"][number],
    detail: MasteryDetail,
  ) => {
    const key = `${node.node_revision_id}:${detail.scope}`;
    setMasteryByScope((current) =>
      (current[key]?.revision ?? -1) > detail.state.revision
        ? current
        : { ...current, [key]: detail.state },
    );
  };

  const maySwitchMain = () => mode !== "work" || (
    !busy && !mainSendingRef.current && !composerSavingRef.current &&
    (!draftDirty || window.confirm("主会话草稿尚未保存，切换会放弃修改。确定继续吗？")));
  const loadSession = async (sessionId: string, resume: boolean, restoring = false, retainedActivity = false) => {
    // URL transitions already passed the navigation guard; do not ask twice.
    // A panel's own history selection keeps its local drafts mounted under the same Activity key.
    if (!restoring && (!confirmWorkspaceDrafts() || !maySwitchMain() || (!retainedActivity && !nodeLeaveGuard.current()))) return;
    invalidateNodeBinding();
    if (restoring) setSessionRestoreError("");
    if (mode === "work" && auxiliaryId.current === sessionId) {
      const message = "此会话正在右侧辅助讨论中使用，请选择其他主会话。";
      if (restoring) setSessionRestoreError(message);
      else setLocalError(message);
      return;
    }
    const sequence = ++sessionLoadEpoch.current;
    sessionLoadController.current?.abort();
    const controller = new AbortController();
    sessionLoadController.current = controller;
    const deadline = window.setTimeout(() => controller.abort(), 10000);
    setSessionLoading(true);
    try {
      let detail = await domainApi.session(sessionId, controller.signal);
      if (sequence !== sessionLoadEpoch.current) return;
      if (detail.session.project_id !== project.id || detail.session.space_id !== space.id)
        throw new Error("会话不属于当前项目和 Space，请重新选择。");
      let focusedNode: { version: GraphVersion; node: GraphNode } | undefined;
      if (mode === "learning" && detail.focus.kind === "node") {
        const focus = detail.focus;
        const graphDetail = graph || await domainApi.graph(space.id);
        if (sequence !== sessionLoadEpoch.current) return;
        const version = graphDetail.versions.find(item => item.id === focus.graph_version_id && item.status === "confirmed");
        const node = version?.nodes.find(item => matchesSavedNodeFocus(focus, version, item));
        if (!version || !node) throw new Error("节点或已确认地图版本不属于当前 Space，无法恢复。");
        focusedNode = { version, node };
        setGraph(graphDetail);
        const normalized = normalizeSavedNodeSession(detail, version, node);
        if (!normalized) throw new Error("历史节点会话与已确认地图版本不匹配。");
        detail = normalized;
      }
      // Opening node history is read-only. Its Tutor owns explicit continuation.
      if (!focusedNode && !detail.session.learning_activity_id && resume && detail.session.status === "paused" && detail.session.lifecycle_state !== "archived")
        detail = await domainApi.resumeSession(detail.session);
      const [rows, draft] = await Promise.all([
        domainApi.messages(sessionId, controller.signal),
        domainApi.draft(sessionId, "message_composer", "default", controller.signal),
      ]);
      if (sequence !== sessionLoadEpoch.current) return;
      // The auxiliary selection may have completed while this read was pending.
      if (mode === "work" && auxiliaryId.current === sessionId)
        throw new Error("此会话已在辅助讨论中使用，主工作区保持原会话。");
      if (!restoring && !visit(focusedNode ? {
        ...mapHome(project.id, space.id), session: sessionId, node: focusedNode.node.node_id,
        version: focusedNode.version.id, nodeRevision: focusedNode.node.node_revision_id,
      } : {...root, session: sessionId, tab: "session"})) return;
      mainSessionRef.current = sessionId;
      setActiveSession(detail);
      setMessages(rows);
      setComposer(draft.content);
      setDraftRevision(draft.revision);
      setReferences(draft.references || []);
      setReferencesRevision(draft.references_revision ?? 0);
      setDraftDirty(false);
      setNodeKey(focusedNode ? `${focusedNode.version.id}:${focusedNode.node.node_id}` : "");
      setTab(focusedNode ? "map" : restoring && initialMaterialId ? "resources" : "session");
      if (mode === "work") {
        localStorage.setItem(workSessionKey, sessionId);
        if (window.matchMedia("(max-width: 1050px)").matches) setDiscussionOpen(false);
      }
      if (!restoring) onHistoryNavigate?.();
    } catch (failure) {
      if (sequence === sessionLoadEpoch.current) {
        if (restoring) setSessionRestoreError(humanError(failure));
        else setLocalError(humanError(failure));
      }
    } finally {
      window.clearTimeout(deadline);
      if (sequence === sessionLoadEpoch.current) {
        sessionLoadController.current = undefined;
        setSessionLoading(false);
      }
    }
  };

  useEffect(() => () => {sessionLoadEpoch.current++; sessionLoadController.current?.abort(); nodeOperationEpoch.current++;}, []);
  useEffect(() => {
    if (mode !== "work" || initialSessionId || onLocationChange) return;
    const saved = localStorage.getItem(workSessionKey);
    if (saved) void loadSession(saved, false);
  }, [mode, initialSessionId, workSessionKey]);
  useEffect(() => {
    if (mode !== "work") return;
    const protect = (event: BeforeUnloadEvent) => {
      if (draftDirty || mainSending || composerSaving) {event.preventDefault(); event.returnValue = "";}
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [mode, draftDirty, mainSending, composerSaving]);

  useEffect(() => {
    setSessionRestoreError("");
    if (planningRoute || !initialSessionId || initialNode || activeSession?.session.id === initialSessionId) return;
    void loadSession(initialSessionId, false, true).catch((failure) =>
      setLocalError(humanError(failure)),
    );
  }, [initialSessionId, planningRoute]);

  useEffect(() => {
    let alive = true;
    const sequence = ++nodeOperationEpoch.current;
    const isCurrent = () => alive && sequence === nodeOperationEpoch.current;
    setRestoreError("");
    if (!initialNode) { setNodeKey(""); setNodeRestoring(false); return; }
    if (!graph) return;
    const {nodeId, versionId} = initialNode;
    const version = graph.versions.find((entry) => entry.id === versionId && entry.status === "confirmed");
    const node = version?.nodes.find((entry) => entry.node_id === nodeId);
    if (!version || !node || initialNode.revisionId && node.node_revision_id !== initialNode.revisionId) {setRestoreError("节点或已确认地图版本不属于当前 Space，无法恢复。"); return;}
    setNodeKey(`${versionId}:${nodeId}`);
    setTab("map");
    if (focusMatchesNode(activeSession?.focus, version, node) && activeSession?.session.id === routeSessionId) {
      setNodeRestoring(false);
      return;
    }
    // A route change must not leave the previous node's Session writable while
    // the new exact Session is still being read.
    setActiveSession(undefined);
    setMessages([]);
    setComposer("");
    setDraftRevision(0);
    setDraftDirty(false);
    // A node URL without an exact Session is an explicit chooser/start state.
    // Never select the most recent matching Session and pretend it was restored.
    if (!routeSessionId) {
      setActiveSession(undefined);
      setMessages([]);
      setNodeRestoring(false);
      return;
    }
    setNodeRestoring(true);
    void (async () => {
      try {
        const sessions = await domainApi.spaceSessions(space.id);
        if (!isCurrent()) return;
        const routed = sessions.find(entry => entry.id === routeSessionId);
        if (routed?.current_focus.kind === "practice" && initialPracticeId &&
            routed.current_focus.practice_id === initialPracticeId) {
          const practice = await domainApi.practice(initialPracticeId);
          if (!isCurrent()) return;
          if (practice.space_id !== space.id || practice.node_id !== node.node_id ||
              practice.node_revision_id !== node.node_revision_id)
            throw new Error("旧练习讨论与此节点版本不匹配。");
          locationCallback.current?.({session: undefined, practiceSession: routed.id}, true);
          return;
        }
        if (!routed || !(matchesSavedNodeFocus(routed.current_focus, version, node) || allowsHistoricalNodeSession(routed, version, node)))
          throw new Error("会话不属于此节点的指定版本，无法恢复。");
        const loaded = await domainApi.session(routed.id);
        if (!isCurrent()) return;
        const detail = normalizeSavedNodeSession(loaded, version, node) ||
          (allowsHistoricalNodeSession(loaded.session, version, node) ? loaded : undefined);
        if (loaded.session.project_id !== project.id || loaded.session.space_id !== space.id || !detail)
          throw new Error("节点会话上下文不匹配，无法恢复。");
        const rows = await domainApi.messages(routed.id);
        if (isCurrent()) {setActiveSession(detail);setMessages(rows);}
      } catch (failure) {if (isCurrent()) setRestoreError(humanError(failure));}
      finally {if (isCurrent()) setNodeRestoring(false);}
    })();
    return () => {alive = false;};
  }, [initialNode?.nodeId, initialNode?.versionId, initialNode?.revisionId, graph?.graph.id, graph?.versions.map((entry) => entry.id).join(","), space.id, routeSessionId]);

  const createSession = async (title: string, focus?: Focus) => {
    if (!maySwitchMain() || sessionLoading || !nodeLeaveGuard.current()) return;
    if (mode === "learning" && (!focus || focus.kind === "space")) {
      const result = await mutate(() => activityApi.act(space.id, {kind: "exploration", title}, "reuse_or_start", 0, crypto.randomUUID()), "学习讨论已开始");
      if (result?.session) await loadSession(result.session.id, false);
      return;
    }
    if (mode === "learning" && focus && (focus.kind === "material" || focus.kind === "node")) {
      const target = focus.kind === "material" ? {kind: "material" as const, material_id: focus.material_id!}
        : {kind: "node" as const, graph_version_id: focus.graph_version_id!, node_id: focus.node_id!, node_revision_id: focus.node_revision_id!};
      const current = await activityApi.current(space.id, target);
      const chosen = await mutate(() => activityApi.act(space.id, target, "reuse_or_start", current.revision, crypto.randomUUID()), "已打开准确活动讨论");
      if (chosen?.session) {
        if (focus.kind === "material" && focus.path && chosen.session.status !== "completed")
          await mutate(() => domainApi.patchSession(chosen.session!, {focus}), "已选择该资料中的准确文件位置");
        await loadSession(chosen.session.id, false);
      }
      return;
    }
    invalidateNodeBinding();
    const result = await mutate(
      () => domainApi.createSession(space.id, title, focus),
      "Session 已创建",
    );
    if (result && visit({...root, session: result.session.id, tab: "session"})) {
      mainSessionRef.current = result.session.id;
      setActiveSession(result);
      setMessages([]);
      setComposer("");
      setDraftRevision(0);
      setDraftDirty(false);
      setTab("session");
      if (mode === "work") {
        localStorage.setItem(workSessionKey, result.session.id);
        if (window.matchMedia("(max-width: 1050px)").matches) setDiscussionOpen(false);
      }
      onHistoryNavigate?.();

    }
  };

  const focusNode = async (
    version: GraphVersion,
    node: GraphVersion["nodes"][number],
  ) => {
    if (activeSession?.session.learning_activity_id) {await openNodeLearning(version, node, true); return;}
    const focus: Focus = {
      kind: "node",
      graph_version_id: version.id,
      node_id: node.node_id,
      node_revision_id: node.node_revision_id,
    };
    if (activeSession && activeSession.session.status !== "completed") {
      const updated = await mutate(
        () => domainApi.patchSession(activeSession.session, { focus }),
        `已将 Session 焦点切到“${node.title}”`,
      );
      if (updated) await loadSession(activeSession.session.id, false);
    } else {
      await createSession(node.title, focus);
    }
  };

  /**
   * Node learning keeps the Session focus on one confirmed node revision. An
   * existing Session already bound to that revision is reused, so re-entering a
   * node never opens a second Session for the same node.
   */
  const openNodeLearning = async (
    version: GraphVersion,
    node: GraphVersion["nodes"][number],
    startDiscussion = false,
  ) => {
    const key = `${version.id}:${node.node_id}`;
    if (bindingNode.current === key) return;
    if (!confirmWorkspaceDrafts() || !nodeLeaveGuard.current()) return;
    if (!startDiscussion) void resumeWriter.write({kind: "node", graph_version_id: version.id,
      node_id: node.node_id, node_revision_id: node.node_revision_id}, undefined,
      matchesSavedNodeFocus(activeSession?.focus, version, node) && activeSession ?
        {node: {id: activeSession.session.id, revision: activeSession.session.revision}} : undefined);
    const sequence = ++nodeOperationEpoch.current;
    const isCurrent = () => sequence === nodeOperationEpoch.current;
    bindingNode.current = key;
    setNodeRestoring(true);
    userNavigated.current = false;
    setNodeKey(key);
    const exact = matchesSavedNodeFocus(activeSession?.focus, version, node) ? activeSession : undefined;
    let openedSessionId = exact?.session.id;
    try {
      if (startDiscussion && (!exact || exact.session.learning_activity_id || exact.session.status === "completed")) {
        const target = {kind: "node" as const, graph_version_id: version.id, node_id: node.node_id, node_revision_id: node.node_revision_id};
        const current = await activityApi.current(space.id, target);
        if (!isCurrent()) return;
        const selected = exact?.session.learning_activity_id ? current.history.find(item => item.id === exact.session.id) : undefined;
        const reply = await activityApi.act(space.id, target, selected?.status === "completed" ? "new_round"
          : selected ? "continue_existing" : "reuse_or_start", current.revision, crypto.randomUUID(),
          selected && selected.status !== "completed" ? selected : undefined);
        if (!isCurrent() || !reply.session) return;
        const [created, rows] = await Promise.all([domainApi.session(reply.session.id), domainApi.messages(reply.session.id)]);
        if (!isCurrent()) return;
        openedSessionId = created.session.id; mainSessionRef.current = created.session.id; setActiveSession(created); setMessages(rows);
      } else if (!exact) {
        // Opening a node is a workspace choice, not permission to select a
        // recent historical Session. Only the explicit discussion button creates.
        setActiveSession(undefined);
        setMessages([]);
        if (startDiscussion) {
          const created = await domainApi.createSession(
            space.id,
            `${node.title} · 节点学习`.slice(0, 200),
            nodeFocus(version, node),
          );
          if (!isCurrent()) return;
          openedSessionId = created.session.id;
          mainSessionRef.current = created.session.id;
          setActiveSession(created);
          setMessages([]);
          setComposer("");
          setDraftRevision(0);
          setDraftDirty(false);
        }
      } else if (startDiscussion && exact.session.status === "completed") {
        const created = await domainApi.createSession(
          space.id,
          `${node.title} · 节点学习`.slice(0, 200),
          nodeFocus(version, node),
        );
        if (!isCurrent()) return;
        openedSessionId = created.session.id;
        mainSessionRef.current = created.session.id;
        setActiveSession(created);
        setMessages([]);
        setComposer("");
        setDraftRevision(0);
        setDraftDirty(false);
      } else if (startDiscussion && exact.session.status === "paused" && exact.session.lifecycle_state !== "archived") {
        const resumed = await domainApi.resumeSession(exact.session);
        if (!isCurrent()) return;
        const normalized = normalizeSavedNodeSession(resumed, version, node);
        if (!normalized) throw new Error("节点会话上下文与已确认地图版本不匹配。");
        openedSessionId = normalized.session.id;
        setActiveSession(normalized);
      } else if (startDiscussion) {
        const normalized = normalizeSavedNodeSession(exact, version, node);
        if (!normalized) throw new Error("节点会话上下文与已确认地图版本不匹配。");
        setActiveSession(normalized);
      }
      if (isCurrent() && !userNavigated.current) {
        if (visit({...mapHome(project.id, space.id), node: node.node_id, version: version.id,
          session: openedSessionId, nodeRevision: node.node_revision_id})) setTab("map");
      }
    } catch (failure) {
      if (!isCurrent()) return;
      setNodeKey((current) => (current === key ? "" : current));
      setLocalError(humanError(failure));
    } finally {
      if (isCurrent()) {
        bindingNode.current = "";
        setNodeRestoring(false);
      }
    }
  };

  const closeNodeLearning = () => {
    if (!confirmWorkspaceDrafts() || !nodeLeaveGuard.current() || !visit(mapHome(project.id, space.id))) return;
    invalidateNodeBinding();
    userNavigated.current = true;
    setNodeKey("");
    setTab("map");
  };

  const openNodeExercise = async (exerciseId: string) => {
    if (!exerciseId) return;
    if (interactionDirty && !window.confirm("练习工作区尚有未保存内容，切换练习会放弃修改。确定继续吗？")) return;
    if (exerciseId && nodeLearning) {
      const sequence = nodeOperationEpoch.current;
      try {
        const practice = await domainApi.practice(exerciseId);
        if (sequence !== nodeOperationEpoch.current) return;
        if (practice.interaction_config && practice.space_id === space.id && practice.node_id === nodeLearning.node.node_id && practice.node_revision_id === nodeLearning.node.node_revision_id && (!practice.node_focus || practice.node_focus.graph_version_id === nodeLearning.version.id)) {
          setSpaceData(current => current ? {...current, practices: [...current.practices.filter(item => item.id !== practice.id), practice]} : current);
          setSelectedPracticeId(practice.id);
          void resumeWriter.write({kind: "practice", practice_id: practice.id}, undefined,
            nodeSession ? {node: {id: nodeSession.session.id, revision: nodeSession.session.revision}} : undefined,
            {kind: "node", graph_version_id: nodeLearning.version.id, node_id: nodeLearning.node.node_id,
              node_revision_id: nodeLearning.node.node_revision_id});
          locationCallback.current?.({tab: "map", node: nodeLearning.node.node_id, version: nodeLearning.version.id,
            nodeRevision: nodeLearning.node.node_revision_id, practice: practice.id, practiceSession: undefined,
            material: undefined, position: undefined, path: undefined});
          return;
        }
      } catch (failure) {setLocalError(humanError(failure)); return;}
    }
    if (!nodeLeaveGuard.current() || !visit({...root, tab: "practice", practice: exerciseId})) return;
    invalidateNodeBinding();
    userNavigated.current = true;
    setNodeKey("");
    setTab("practice");
    sessionLoadEpoch.current++;
    sessionLoadController.current?.abort();
    // Keep an already bound Session for its existing practice draft contract.
    // Opening a Practice itself never creates or resumes a Session.
    setRevealedSolution("");
    setSelectedPracticeId(exerciseId);
    void resumeWriter.write({kind: "practice", practice_id: exerciseId});
  };

  const sendChatQuestion = async (
    content: string,
    options: { fromComposer?: boolean; reuseAttempt?: boolean; newRequest?: boolean } = {},
  ) => {
    const target = activeSession?.session;
    const fromComposer = Boolean(options.fromComposer);
    if (!target || !content.trim() || target.status !== "active" || target.lifecycle_state === "archived" ||
        mainSendingRef.current || composerSavingRef.current || sessionLoading) return;
    let attempt = options.reuseAttempt ? chatSubmissionAttempt.current : undefined;
    if (!attempt && !options.newRequest && chatSubmissionAttempt.current?.session.id === target.id &&
        chatSubmissionAttempt.current.content === content.trim()) {
      attempt = chatSubmissionAttempt.current;
    }
    if (!attempt && fromComposer && chatSubmissionAttempt.current) {
      const proceed = window.confirm(
        "上次提交结果尚未确认，服务器可能已收到。编辑后发送会创建新的一轮问题，原请求仍可能继续。确定继续吗？",
      );
      if (!proceed) return;
      chatSubmissionAttempt.current = undefined;
      setChatSubmissionState(undefined);
    }

    mainSendingRef.current = true;
    sessionLoadEpoch.current++;
    setMainSending(true);
    setLocalError("");
    setChatSubmissionState("sending");
    try {
      if (!attempt) {
        let expectedDraftRevision: number | undefined;
        if (fromComposer) {
          expectedDraftRevision = draftRevision;
          if (draftDirty) {
            const saved = await domainApi.saveDraft(
              target.id, "message_composer", "default", composer, draftRevision,
            );
            expectedDraftRevision = saved.revision;
            setDraftRevision(saved.revision);
            setDraftDirty(false);
          }
        }
        attempt = {
          session: target,
          content: content.trim(),
          requestId: crypto.randomUUID(),
          expectedDraftRevision,
          sourceReferences: references.length ? references.map(referenceInput) : undefined,
          expectedReferencesRevision: references.length || referencesRevision > 0 ? referencesRevision : undefined,
          clearsDraft: fromComposer,
          referenceSelection: await prepareReferenceSelection(target.id, referenceSelection),
        };
        chatSubmissionAttempt.current = attempt;
      }
      const reply = await domainApi.send(
        attempt.session, attempt.content, attempt.requestId, attempt.expectedDraftRevision,
        attempt.sourceReferences, attempt.expectedReferencesRevision,
        attempt.referenceSelection,
      );
      watchRun(reply.run);
      chatSubmissionAttempt.current = undefined;
      setChatSubmissionState(undefined);
      setMessages((previous) => [
        ...previous.filter((message) => message.id !== reply.message.id), reply.message,
      ]);
      setActiveSession((previous) => previous?.session.id !== target.id ? previous : {
        ...previous,
        runs: [reply.run, ...previous.runs.filter((run) => run.id !== reply.run.id)].slice(0, 20),
      });
      if (attempt.clearsDraft) {
        setComposer(reply.draft_state.content);
        setDraftRevision(reply.draft_state.revision);
        setReferences(reply.draft_state.references || []);
        setReferencesRevision(reply.draft_state.references_revision ?? 0);
        setDraftDirty(false);
      }
      void refresh().catch((failure) => setLocalError(`消息已提交；刷新工作区失败：${humanError(failure)}`));
    } catch (failure) {
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) {
        setReferencePlanCounter(value => value + 1);
        chatSubmissionAttempt.current = undefined;
        setChatSubmissionState(undefined);
      } else {
        setChatSubmissionState("uncertain");
      }
      setLocalError(humanError(failure));
    } finally {
      mainSendingRef.current = false;
      setMainSending(false);
    }
  };

  const removeReference = async (index: number) => {
    const session = activeSession?.session;
    if (!session) return;
    try {
      const next = references.filter((_item, position) => position !== index);
      const saved = await domainApi.saveReferences(session.id, next.map(referenceInput), referencesRevision);
      setReferences(saved.references || []);
      setReferencesRevision(saved.references_revision ?? referencesRevision);
      setLocalError("");
    } catch (failure) {
      setLocalError(humanError(failure));
    }
  };

  const sendMessage = (event: React.FormEvent) => {
    event.preventDefault();
    void sendChatQuestion(composer, { fromComposer: true });
  };

  /**
   * Send one tutor message from the node learning view. The focus is re-checked
   * here so the message always lands in the Session bound to the open node.
   */
  const sendNodeMessage = async (
    content: string,
    requestId: string,
    expectedDraftRevision?: number,
    sourceReferences?: SourceReferenceInput[],
    expectedReferencesRevision?: number,
    referenceSelection?: ReferenceSelection,
  ) => {
    if (!nodeLearning || !activeSession || nodeRestoring) return undefined;
    const { version, node } = nodeLearning;
    if (!focusMatchesNode(activeSession.focus, version, node)) {
      setLocalError("Session 焦点已改为其他节点，请重新打开这个节点。");
      return undefined;
    }
    setLocalError("");
    try {
      const reply = await domainApi.send(
        activeSession.session,
        content,
        requestId,
        expectedDraftRevision,
        sourceReferences,
        expectedReferencesRevision,
        referenceSelection,
      );
      setMessages((previous) => [
        ...previous.filter((message) => message.id !== reply.message.id),
        reply.message,
      ]);
      const detail = await domainApi.session(activeSession.session.id);
      const normalized = mode === "learning" && nodeLearning &&
        matchesSavedNodeFocus(activeSession.focus, nodeLearning.version, nodeLearning.node)
        ? normalizeSavedNodeSession(detail, nodeLearning.version, nodeLearning.node) ?? detail
        : detail;
      setActiveSession(normalized);
      return reply;
    } catch (failure) {
      setLocalError(humanError(failure));
      throw failure;
    }
  };

  const refreshNodeEvidence = async () => {
    if (!nodeLearning) return;
    const updated = await domainApi.graph(space.id);
    setGraph(updated);
    await refresh();
  };

  useEffect(() => {
    if (!selectedPractice) {
      setPracticeAttempts([]);
      return;
    }
    let active = true;
    void domainApi
      .attempts(selectedPractice.id)
      .then((rows) => {
        if (active) {
          setPracticeAttempts(rows);
          if (!practiceEdited.current && !activeSession) {
            const latest = rows[rows.length - 1];
            setPracticeCode(latest?.submission.text ?? latest?.submission.code ?? selectedPractice.coding_config?.starter_code ?? "");
          }
        }
      })
      .catch((failure) => {
        if (active) setLocalError(humanError(failure));
      });
    return () => {
      active = false;
    };
  }, [selectedPractice?.id, overview.runs]);
  const runPractice = async () => {
    if (!selectedPractice?.coding_config || !executionEnabled) return;
    if (activeSession && practiceDraftDirty) {
      try {
        const saved = await domainApi.saveDraft(
          activeSession.session.id,
          "practice_code",
          selectedPractice.id,
          practiceCodeValue,
          practiceDraftRevision,
        );
        setPracticeDraftRevision(saved.revision);
        setPracticeDraftDirty(false);
      } catch (failure) {
        setLocalError(humanError(failure));
        return;
      }
    }
    await mutate(
      () =>
        domainApi.attempt(
          selectedPractice.id,
          practiceCodeValue,
          activeSession?.session.id,
        ),
      "练习测试已排队",
      (submitted) => watchRun(submitted.run),
    );
  };

  const latestRunForTask = (taskId: string) =>
    recentRuns.find((run) => run.task_id === taskId);
  const candidateGoal = (version: GraphVersion) =>
    String(
      (version as GraphVersion & {goal?: string | null}).goal ??
      recentRuns.find((run) => run.result?.graph_version_id === version.id)
        ?.result?.goal ?? goal,
    );

  const saveAnnotation = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedMaterialId || !selectedFile || !annotation.trim()) return;
    const request = snapshotRequest.current;
    const saved = await mutate(
      () =>
        api.annotate(selectedMaterialId, {
          path: selectedFile.path,
          start_line: lineStart,
          end_line: lineEnd,
          note: annotation.trim(),
        }),
      "标注已保存",
    );
    if (saved) {
      const notes = await api.annotations(selectedMaterialId);
      if (snapshotRequest.current !== request) return;
      setAnnotation("");
      setAnnotations(notes);
    }
  };

  const createProposal = async (event: React.FormEvent) => {
    event.preventDefault();
    const saved = await mutate(
      () =>
        domainApi.proposal(project.id, {
          space_id: space.id,
          title: proposalTitle.trim(),
          goal: proposalGoal.trim(),
          acceptance_criteria: proposalCriteria.trim(),
          material_id: proposalMaterialId || null,
        }),
      "Proposal 草稿已保存",
    );
    if (saved) {
      setProposalTitle("");
      setProposalGoal("");
      setProposalCriteria("");
    }
  };

  const generateProposal = async (event: React.FormEvent) => {
    event.preventDefault();
    const sourceSpaceId = proposalSourceSpaceId || defaultProposalSourceSpaceId;
    if (!sourceSpaceId || !proposalGenerationGoal.trim()) return;
    await mutate(
      () =>
        domainApi.generateProposal(project.id, {
          space_id: sourceSpaceId,
          material_id: proposalGenerationMaterialId || null,
          goal: proposalGenerationGoal.trim(),
        }),
      "AI 方案生成已排队",
      watchRun,
    );
  };

  const confirmProposal = async (proposal: DomainProposal) => {
    const destination =
      deliverySpaceId ||
      workSpaces.find((item) => item.id === space.id)?.id ||
      workSpaces[0]?.id;
    if (!destination) return;
    await mutate(
      () => domainApi.proposalDecision(proposal, "confirm", destination),
      "Proposal 已确认并创建 Task",
    );
  };

  const createMemory = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!memoryContent.trim()) return;
    const candidate = await mutate(
      () => memoryWrites.submit("create", {layer: "project" as const, content: memoryContent.trim(),
        context_space_id: memoryScope === "topic" ? space.id : null},
      (data, request_id) => domainApi.createMemoryCandidate(project.id, {...data, request_id})),
      "已保存为待确认记忆",
    );
    if (candidate) {
      setMemoryContent("");
      if (!candidate.context_space_id) setProjectPicker(current => ({ ...current, memory: true }));
    }
  };

  const [materialSequence, setMaterialSequence] = useState(0);
  const snapshotRequest = useRef(0);
  const materialIntent = useRef<{id: string; path?: string; sequence: number} | undefined>(undefined);
  const materialTarget = !initialNode && initialMaterialId
    ? materials.find(item => item.id === initialMaterialId && item.lifecycle_state !== "deleted") : undefined;
  const uploadedId = materialTarget?.uploaded && !initialMaterialPath ? materialTarget.id : undefined;
  const locatorKey = JSON.stringify(initialResumeLocator || null);
  const finishMaterial = (id: string, success: boolean, path?: string, sha?: string) => {
    const intent = materialIntent.current;
    if (!intent || intent.sequence !== materialSequence || intent.id !== id || intent.path !== path) return;
    materialIntent.current = undefined;
    if (!success || mode !== "learning") return;
    if (!path) void resumeWriter.write({kind: "material", material_id: id});
    else if (sha) void resumeWriter.write({kind: "material", material_id: id},
      {kind: "text", source_sha256: sha, path, start_line: 1});
  };
  const openMaterial = (material: Material, path?: string) => {
    if (!readingEnabled || !materials.some(item => item.id === material.id && item.lifecycle_state !== "deleted")) {
      setLocalError("当前空间无法读取此资料。");
      return;
    }
    if (!material.uploaded && (!path || !Object.prototype.hasOwnProperty.call(material.manifest || {}, path))) {
      setLocalError("快照没有可读取的清单文件。");
      return;
    }
    const file = material.uploaded ? undefined : path;
    if (!maySelectTab("resources") || !visit({...root, tab: "resources", material: material.id, path: file})) return;
    materialIntent.current = {id: material.id, path: file, sequence: materialSequence + 1};
    setMaterialSequence(materialSequence + 1);
    setLocalError("");
    setTab("resources");
  };

  // Only a matching explicit selection can advance resume. History restores have no intent.
  useLayoutEffect(() => {
    snapshotRequest.current++;
    const intent = materialIntent.current;
    if (intent && (intent.id !== initialMaterialId || intent.path !== initialMaterialPath || tab !== "resources" || initialNode))
      materialIntent.current = undefined;
    setSelectedMaterialId("");
    setSelectedFile(undefined);
    setAnnotation("");
    setAnnotations([]);
  }, [initialMaterialId, initialMaterialPath, locatorKey, tab, materialSequence, initialNode?.nodeId]);

  const [materialError, setMaterialError] = useState("");
  useEffect(() => {
    setMaterialError("");
    if (tab !== "resources" || initialNode || !initialMaterialId || !spaceData) return;
    const fail = (message: string) => {
      materialIntent.current = undefined;
      setMaterialError(message);
    };
    if (!materialTarget) return fail("原资料不存在、不可见或不属于当前 Space；未替换为其他资料。");
    if (materialTarget.uploaded) {
      if (initialMaterialPath) fail("上传资料不能使用旧快照文件地址。");
      return;
    }
    const locator = initialResumeLocator?.kind === "text" ? initialResumeLocator : undefined;
    const path = initialMaterialPath || locator?.path;
    const manifest = materialTarget.manifest || {};
    if (!path || !Object.prototype.hasOwnProperty.call(manifest, path) || locator && locator.path !== path)
      return fail("原资料文件不在该资料的不可变清单中；未改为读取其他文件。");
    const sha = (manifest[path] as {sha256?: string} | undefined)?.sha256;
    if (initialResumeLocator && (!locator || locator.source_sha256 !== sha))
      return fail("原快照摘要或位置不匹配，请重新选择文件。");
    const request = snapshotRequest.current;
    let current = true;
    void Promise.all([api.file(initialMaterialId, path), api.annotations(initialMaterialId)]).then(([file, notes]) => {
      if (!current || request !== snapshotRequest.current) return;
      const line = locator?.start_line ?? 1;
      if (!Number.isInteger(line) || line < 1 || line > file.content.split("\n").length)
        return fail("原文本行已不可读取，请重新选择阅读位置。");
      setSelectedMaterialId(initialMaterialId);
      setSelectedFile({path, content: file.content, language: file.language});
      setLineStart(line);
      setLineEnd(line);
      setAnnotations(notes);
      finishMaterial(initialMaterialId, true, path, sha);
    }).catch(failure => {if (current && request === snapshotRequest.current) fail(humanError(failure));});
    return () => {current = false;};
  }, [tab, initialMaterialId, initialMaterialPath, initialNode?.nodeId, locatorKey, materialTarget, !!spaceData, materialSequence]);

  const importMaterial = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!materialPath.trim()) return;
    const imported = await mutate(
      () => domainApi.importSpaceMaterial(space.id, materialPath.trim()),
      "項目快照已导入",
    );
    if (imported) {
      setMaterialPath("");
      const material = imported as Material;
      const path = Object.keys(material.manifest || {}).find((item) =>
        item.endsWith(".py"),
      );
      if (path && visit({...root, tab: "resources", material: material.id, path})) {
        materialIntent.current = {id: material.id, path, sequence: materialSequence + 1};
        setMaterialSequence(materialSequence + 1);
      }
    }
  };

  const allSessions = spaceData?.sessions || [];
  const visibleMemory = overview.memory_entries.filter(item =>
    item.context_space_id ? belongsToSpace(item) : item.layer === "personal" || item.layer === "project" || belongsToSpace(item));
  const activeChatTurn = latestChatTurn(messages, activeSession?.runs || []);
  const toggleDiscussion = () => {
    const next = !discussionOpen;
    setUiPreference("workDiscussionOpen", next);
    setDiscussionOpen(next);
  };
  const tabTarget = (next: Tab, planningVersionId?: string, practiceId?: string): PageRoute => {
    if (next === "planning") return {...mapHome(project.id, space.id), mode: "planning", version: planningVersionId};
    if (next === "map") return mapHome(project.id, space.id);
    if (next === "practice") return {...root, view: "learning", tab: next, practice: practiceId};
    const view = next === "overview" || next === "records" ? "learning" : entryView;
    return {...root, view, tab: next};
  };

  const maySelectTab = (next: Tab, practiceId?: string) => {
    const leavingAnswer = practiceDraftDirty && (next !== tab || practiceId !== selectedPracticeId);
    const confirmed = leavingAnswer
      ? window.confirm("回答尚未保存，切换页面或练习会放弃修改。确定继续吗？")
      : confirmWorkspaceDrafts();
    return confirmed && nodeLeaveGuard.current();
  };

  const selectTab = (next: Tab, planningVersionId?: string, practiceId = selectedPractice?.id) => {
    const target = tabTarget(next, planningVersionId, practiceId);
    const allowed = target.view !== entryView && leaveGuard ? leaveGuard.current() : maySelectTab(next, practiceId);
    if (!allowed || !visit(target)) return false;
    userNavigated.current = true;
    invalidateNodeBinding();
    sessionLoadEpoch.current++;
    sessionLoadController.current?.abort();
    sessionLoadController.current = undefined;
    setSessionLoading(false);
    setNodeKey("");
    setPlanningMode(next === "planning");
    setTab(next === "planning" ? "map" : next);
    return true;
  };

  const openOverviewPractice = (practice?: Practice) => {
    const id = practice?.id;
    if (practice && (!id || !practices.some(item => item.id === id && item.space_id === space.id))) {
      setLocalError("练习不存在或不属于当前 Space，无法打开。");
      return;
    }
    if (!selectTab("practice", undefined, id) || !id) return;
    setSelectedPracticeId(id);
    setRevealedSolution("");
    void resumeWriter.write({kind: "practice", practice_id: id});
  };

  const navigationRestoreError = restoreError || sessionRestoreError;
  const workspaceNavigation = mode === "work" ? (
    <nav className="domain-tabs" aria-label="Work 工作区">
      {readingEnabled && <button className={tab === "resources" ? "active" : ""} onClick={() => selectTab("resources")}>项目阅读</button>}
      <button className={tab === "session" ? "active" : ""} onClick={() => selectTab("session")}>讨论</button>
      {workEnabled && <button className={tab === "work" ? "active" : ""} onClick={() => selectTab("work")}>Proposal 与 Task</button>}
      <button className={tab === "memory" ? "active" : ""} onClick={() => selectTab("memory")}>记忆与成果</button>
    </nav>
  ) : learningEnabled ? (
    <nav className="domain-tabs" aria-label="Learning 主入口">
      {entryView === "explore" && <>
        <button className={tab === "resources" ? "active" : ""} aria-current={tab === "resources" ? "page" : undefined} onClick={() => selectTab("resources")}>资料工作区</button>
        <button className={tab === "session" ? "active" : ""} aria-current={tab === "session" ? "page" : undefined} onClick={() => selectTab("session")}>阅读讨论</button>
      </>}
      <button className={tab === "overview" ? "active" : ""} aria-current={tab === "overview" ? "page" : undefined} onClick={() => selectTab("overview")}>学习概览</button>
      <button className={tab === "map" ? "active" : ""} aria-current={tab === "map" ? "page" : undefined} onClick={() => selectTab("map")}>学习地图</button>
      <button className={tab === "records" ? "active" : ""} aria-current={tab === "records" ? "page" : undefined} onClick={() => selectTab("records")}>学习记录</button>
      <button className={tab === "memory" ? "active" : ""} aria-current={tab === "memory" ? "page" : undefined} onClick={() => selectTab("memory")}>记忆管理</button>
      {tab === "map" && <button className="new-learning-session" onClick={() => void createSession("学习 Session")}>新建 Session</button>}
    </nav>
  ) : (
    <nav className="domain-tabs" aria-label="阅读工作区">
      <button className={tab === "resources" ? "active" : ""} aria-current={tab === "resources" ? "page" : undefined} onClick={() => selectTab("resources")}>资料工作区</button>
      <button className={tab === "session" ? "active" : ""} aria-current={tab === "session" ? "page" : undefined} onClick={() => selectTab("session")}>阅读讨论</button>
      <button className={tab === "memory" ? "active" : ""} aria-current={tab === "memory" ? "page" : undefined} onClick={() => selectTab("memory")}>记忆管理</button>
    </nav>
  );

  return (
    <div className={`domain-workspace ${mode === "work" ? `work-project-layout ${discussionOpen ? "discussion-open" : "discussion-closed"}` : ""}`} onInputCapture={(event) => {
      const target = event.target as HTMLElement;
      if (!target.matches("input, textarea, select")) return;
      // Composer and practice code use their existing autosave dirty states.
      if (target.getAttribute("aria-label") === "Python 代码" || target.getAttribute("aria-label") === "你的回答" ||
        target.closest(".composer-form, .work-discussion, .practice-ai-panel")) return;
      editedExitForm.current = true;
    }}>
      {mode === "work" && historyHost && createPortal(
        <nav aria-label="Work 会话历史" className="work-session-history">
          <div className="sidebar-label"><span>会话 · {space.name}</span></div>
          <button className="work-new-session" disabled={busy || sessionLoading || mainSending || composerSaving}
            onClick={() => void createSession("新的工作会话")}>新建主会话</button>
          {!spaceData && <p role="status">正在读取会话…</p>}
          {allSessions.map(item => <button key={item.id}
            className={`work-history-entry ${activeSession?.session.id === item.id ? "active" : ""}`}
            aria-label={`打开主会话 ${sessionTitle(item)}`}
            aria-current={activeSession?.session.id === item.id ? "true" : undefined}
            disabled={busy || sessionLoading || mainSending || composerSaving || auxiliarySessionId === item.id}
            onClick={() => void loadSession(item.id, false)}>
            <span>{sessionTitle(item)}</span><small>{item.lifecycle_state === "archived" ? "已归档" : auxiliarySessionId === item.id ? "辅助讨论中" : item.status === "completed" ? "已完成" : item.status === "paused" ? "已暂停" : ""}</small>
          </button>)}
          {spaceData && !allSessions.length && <p className="fine-print">还没有工作会话。</p>}
        </nav>, historyHost)}
      <section className={`domain-primary ${mode === "work" ? "work-primary" : ""}`}
        aria-label={mode === "work" ? "主工作区" : undefined}>
        {resumeWriter.error && <p role="status">{resumeWriter.error}</p>}
        {resumeWriter.pendingConfirmation && <button type="button" onClick={() => void resumeWriter.retry()}>确认原续学位置</button>}
      {navigationRestoreError ? <><PageIntro eyebrow="导航" title="无法打开此页面" /><p role="alert" className="error-text">{navigationRestoreError}</p><button onClick={() => {
        const target = entryView === "learning" ? mapHome(project.id, space.id)
          : {...root, tab: mode === "work" ? "session" : "resources"};
        if (!maySelectTab(target.tab as Tab) || !visit(target, true)) return;
        invalidateNodeBinding();
        setNodeKey("");
        setRestoreError("");
        setSessionRestoreError("");
      }}>{entryView === "learning" ? "返回能力地图" : "返回工作区"}</button></> : sessionRoutePending ? <p role="status">正在校验并恢复会话…</p> : <>
      {mode === "work" && <header className="work-primary-toolbar">
        <div><span className="eyebrow">WORK · {space.name}</span><h1>{activeSession ? sessionTitle(activeSession.session) : "开始工作"}</h1></div>
        <button className="quiet" aria-label="切换辅助讨论" aria-expanded={discussionOpen}
          title={discussionOpen ? "收起辅助讨论" : "展开辅助讨论"}
          onClick={toggleDiscussion}>{discussionOpen ? "收起讨论" : "辅助讨论"}</button>
      </header>}
      {mode !== "work" && !nodeLearning && !["overview", "map", "records", "memory", "resources", "practice"].includes(tab) && <PageIntro
        eyebrow={`LEARNING / ${space.name.toUpperCase()}`}
        title="围绕能力节点学习与实践"
        actions={
          <button
            className="primary"
            onClick={() =>
              void createSession(
                "学习 Session",
              )
            }
          >
            新建 Session
          </button>
        }
      >
        {project.goal ||
          "每个 Session 固定当前 Space、焦点和已确认上下文；项目视图切换不会改变项目阶段。"}
      </PageIntro>}

      {localError && (
        <div className="alert error" role="alert">
          <span>{localError}</span>
          <button onClick={() => setLocalError("")}>×</button>
        </div>
      )}

      {mode === "work" ? <details className="workspace-tools-menu">
        <summary>工作区工具 · {tab === "resources" ? "项目阅读" : tab === "work" ? "Proposal 与 Task" : tab === "memory" ? "记忆与成果" : "讨论"}</summary>
        {workspaceNavigation}
      </details> : !nodeLearning && workspaceNavigation}

      {tab === "overview" && learningEnabled && (
        <LearningOverview
          onResume={target => {
            if (confirmWorkspaceDrafts() && nodeLeaveGuard.current()) visit(target);
          }}
          project={project}
          space={space}
          graph={graph}
          spaceData={spaceData}
          onOpenMap={() => selectTab("map")}
          onStartPlanning={() => selectTab("planning")}
          onOpenRecords={() => selectTab("records")}
          onContinueSession={(sessionId) => void loadSession(sessionId, false)}
          onOpenMaterial={openMaterial}
          onOpenLibrary={() => selectTab("resources")}
          onOpenPractice={openOverviewPractice}
        />
      )}

      {tab === "records" && learningEnabled && (
        <LearningRecords projectId={project.id} spaceId={space.id} onOpenRun={openHistoryRun}
          onNavigate={(target) => {
            if (!confirmWorkspaceDrafts() || !nodeLeaveGuard.current()) return;
            visit(target);
          }} />
      )}

      {tab === "map" && learningEnabled && nodeLearning && (
        <LearningNode
          key={`${nodeLearning.version.id}:${nodeLearning.node.node_revision_id}`}
          action={action}
          busy={busy}
          openRun={openRun}
          watchRun={watchRun}
          executionEnabled={executionEnabled}
          version={nodeLearning.version}
          node={nodeLearning.node}
          projectId={project.id}
          spaceId={space.id}
          session={nodeSession}
          messages={nodeSession ? messages : []}
          binding={nodeBinding}
          selectExercise={setSelectedPracticeId}
          openExercise={openNodeExercise}
          practiceRuns={overview.runs}
          activePracticeId={initialPracticeId}
          initialMaterialId={initialMaterialId}
          initialReadingLocator={initialResumeLocator?.kind !== "practice" ? initialResumeLocator : undefined}
          practiceContent={nodePracticeError ? <p role="alert" className="error-text">{nodePracticeError}</p> : nodeInteractivePractice
            ? (assistanceHost, showPracticeEntry) => <PracticeWorkspace practice={nodeInteractivePractice} watchRun={watchRun}
              openRun={openRun} onDirtyChange={setInteractionDirty} assistanceHost={assistanceHost}
              initialSessionId={initialPracticeSessionId} initialPosition={initialResumeLocator?.kind === "practice" ? initialResumeLocator : undefined}
              onSessionChange={id => locationCallback.current?.({practiceSession: id})}
              onReturn={() => {
                if (!confirmWorkspaceDrafts()) return;
                setSelectedPracticeId("");
                locationCallback.current?.({practice: undefined, practiceSession: undefined, position: undefined});
                showPracticeEntry();
              }} />
            : undefined}
          onSend={sendNodeMessage}
          onLeave={closeNodeLearning}
          leaveGuard={nodeLeaveGuard}
          onStartDiscussion={() => void openNodeLearning(nodeLearning.version, nodeLearning.node, true)}
          handoffEnabled={nodeLearning.version.id === graph?.graph.active_version_id}
          onHandoffSession={sessionId => locationCallback.current?.({session: sessionId}, true)}
          onChanged={() => void refreshNodeEvidence()}
        />
      )}

      {tab === "map" && learningEnabled && !nodeLearning && planningMode && graph && (
        <section className="learning-planning-mode" aria-label="路线共创模式">
          <LearningPlanner onBack={() => selectTab("map")} graphId={graph.graph.id} initialSessionId={initialSessionId} initialVersionId={initialPlanningVersionId}
            onDirtyChange={setPlanningDirty} onRun={watchRun}
            onChanged={async () => {setGraph(await domainApi.graph(space.id)); await refresh();}} />
        </section>
      )}

      {tab === "map" && learningEnabled && !nodeLearning && !planningMode && (
        <div className="learning-map-page">
          <div className="domain-main-column">
            <Panel className="map-panel"
              title="学习目标与能力地图"
              actions={<div className="map-actions">
                <button className="primary" onClick={() => selectTab("planning")}>{activeVersion ? "调整这份地图" : "路线共创"}</button>
                {readingEnabled && <button onClick={() => selectTab("resources")}>资料工作区</button>}
                <button onClick={() => selectTab("practice")}>练习工作区</button>
                <button
                  className="quiet"
                  onClick={() =>
                    graph &&
                    void mutate(
                      () => domainApi.graph(space.id).then(setGraph),
                      "地图已刷新",
                    )
                  }
                >
                  刷新
                </button>
              </div>}
            >
              {activeVersion && <LearningMap version={activeVersion} onOpenNode={(node, versionId) => {
                const version = graph?.versions.find(item => item.id === versionId);
                if (version) return openNodeLearning(version, node);
              }} />}
              {activeVersion?.nodes.length ? (
                <details className="map-node-tools"><summary>掌握度与节点操作</summary><div className="capability-list">
                  {activeVersion.nodes.map((node) => {
                    const nodeScope =
                      masteryScope[node.node_id] ||
                      node.mastery.scope ||
                      projectMasteryScope(project.id);
                    const cachedMastery =
                      masteryByScope[`${node.node_revision_id}:${nodeScope}`];
                    const graphMastery =
                      node.mastery.scope === nodeScope
                        ? node.mastery
                        : undefined;
                    const selectedMastery =
                      graphMastery &&
                      (!cachedMastery ||
                        graphMastery.revision > cachedMastery.revision)
                        ? graphMastery
                        : cachedMastery;
                    return (
                      <article className="capability-node" key={node.node_id}>
                        <div className="capability-node-heading">
                          <div>
                            <span className="eyebrow">能力节点</span>
                            <h3>{node.title}</h3>
                          </div>
                          {selectedMastery ? (
                            <Badge status={selectedMastery.level} />
                          ) : (
                            <span className="fine-print">正在读取状态…</span>
                          )}
                        </div>
                        <p>{node.objective}</p>
                        {!!node.knowledge_points.length && (
                          <div className="tag-list">
                            {node.knowledge_points.map((point) => (
                              <span key={point}>{point}</span>
                            ))}
                          </div>
                        )}
                        <div className="capability-node-actions">
                          <label className="mastery-select">
                            <span>状态范围</span>
                            <select
                              value={nodeScope}
                              disabled={busy}
                              onChange={(event) => {
                                const next = event.target.value as MasteryScope;
                                setMasteryScope((current) => ({
                                  ...current,
                                  [node.node_id]: next,
                                }));
                                void mutate(
                                  () =>
                                    domainApi
                                      .mastery(
                                        node.node_id,
                                        node.node_revision_id,
                                        next,
                                      )
                                      .then((detail) =>
                                        applyMastery(node, detail),
                                      ),
                                  next === GENERAL_MASTERY_SCOPE
                                    ? "已切换到通用状态"
                                    : "已切换到本 Project 状态",
                                );
                              }}
                            >
                              <option value={GENERAL_MASTERY_SCOPE}>
                                通用
                              </option>
                              <option value={projectMasteryScope(project.id)}>
                                本 Project
                              </option>
                            </select>
                          </label>
                          <label className="mastery-select">
                            <span>我的掌握度</span>
                            <select
                              value={selectedMastery?.level || ""}
                              disabled={busy || !selectedMastery}
                              onChange={(event) =>
                                void mutate(
                                  () =>
                                    domainApi
                                      .selfReport(
                                        node.node_id,
                                        node.node_revision_id,
                                        event.target.value as MasteryLevel,
                                        "",
                                        selectedMastery!.revision,
                                        nodeScope,
                                      )
                                      .then((detail) =>
                                        applyMastery(node, detail),
                                      ),
                                  "掌握度已记录",
                                )
                              }
                            >
                              {!selectedMastery && (
                                <option value="">正在读取…</option>
                              )}
                              {masteryLevels.map((level) => (
                                <option key={level} value={level}>
                                  {masteryNames[level]}
                                </option>
                              ))}
                            </select>
                          </label>
                          <button
                            className="node-enter"
                            onClick={() =>
                              void openNodeLearning(activeVersion, node)
                            }
                          >
                            进入节点学习 <span aria-hidden="true">↗</span>
                          </button>
                          <button
                            onClick={() => void focusNode(activeVersion, node)}
                          >
                            围绕此能力继续
                          </button>
                        </div>
                      </article>
                    );
                  })}
                </div></details>
              ) : (
                <Empty title="还没有已确认的能力地图">
                  先讨论目标并预览路线。明确确认前，当前地图不会被替换。
                </Empty>
              )}
            </Panel>
            {draftVersions.length > 0 && (
              <Panel title="待你决定的地图修改">
                {draftVersions.map((version) => {
                  const proposedGoal = candidateGoal(version);
                  const sourceRun = recentRuns.find(run => run.result?.graph_version_id === version.id);
                  return (
                    <article className="candidate-version" key={version.id}>
                      <div className="row-between">
                        <div>
                          <Badge status="draft" />
                          <span className="fine-print">
                            候选 v{version.version} · {time(version.created_at)}
                          </span>
                        </div>
                        {sourceRun && <button onClick={() => openRun(sourceRun.id)}>
                          查看生成记录
                        </button>}
                      </div>
                      <p>{proposedGoal}</p>
                      {version.nodes.map((node) => (
                        <div className="candidate-node" key={node.node_id}>
                          <strong>{node.title}</strong>
                          <span>{node.objective}</span>
                        </div>
                      ))}
                      <div className="row-actions">
                        {version.planning_managed ? <button className="primary" onClick={() => selectTab("planning", version.id)}>打开路线共创</button> : <><button
                          className="primary"
                          disabled={busy}
                          onClick={() =>
                            void mutate(
                              () =>
                                domainApi
                                  .graphDecision(
                                    version.id,
                                    "confirm",
                                    graph?.graph.active_version_id || null,
                                    proposedGoal,
                                  )
                                  .then(async (confirmed) => {
                                    setGraph(await domainApi.graph(space.id));
                                    return confirmed;
                                  }),
                              "地图版本已确认",
                            )
                          }
                        >
                          确认并启用
                        </button>
                        <button
                          disabled={busy}
                          onClick={() =>
                            void mutate(
                              () =>
                                domainApi
                                  .graphDecision(
                                    version.id,
                                    "reject",
                                    graph?.graph.active_version_id || null,
                                  )
                                  .then(async (rejected) => {
                                    setGraph(await domainApi.graph(space.id));
                                    return rejected;
                                  }),
                              "候选已拒绝",
                            )
                          }
                        >
                          拒绝
                        </button></>}
                      </div>
                    </article>
                  );
                })}
              </Panel>
            )}
          </div>
          <aside className="domain-side-column">
            <Panel title="学习如何留下证据">
              <ol className="process-list">
                <li>确认能力地图</li>
                <li>围绕节点学习和练习</li>
                <li>用自评或练习记录掌握变化</li>
                <li>需要时请导师评估，再由你确认</li>
              </ol>
            </Panel>
            <Panel title="最近 Session">
              {allSessions.slice(0, 6).map((item) => (
                <button
                  className="session-link"
                  key={item.id}
                  onClick={() => void loadSession(item.id, false)}
                >
                  <span>{sessionTitle(item)}</span>
                  <Badge status={item.status} />
                </button>
              ))}
              {!allSessions.length && (
                <p className="muted">讨论会按项目 Space 保存。</p>
              )}
            </Panel>
          </aside>
        </div>
      )}

      {tab === "practice" && learningEnabled && (
        <div className={`domain-columns${selectedPractice?.interaction_config ? " domain-practice-interactive" : ""}`}>
          <div className="domain-main-column">
            <Panel
              title="节点练习"
              actions={
                !executionEnabled ? (
                  <span className="fine-print">
                    代码测试暂不可用；文本 AI 点评不受影响
                  </span>
                ) : undefined
              }
            >
              {practices.length ? (
                <div className="practice-picker">
                  {practices.map((item) => (
                    <button
                      key={item.id}
                      className={
                        selectedPractice?.id === item.id ? "active" : ""
                      }
                      onClick={() => openOverviewPractice(item)}
                    >
                      {item.title}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  从学习节点生成目标练习，已有练习仍可在这里继续。
                </p>
              )}
              {initialPracticeId && spaceData && !selectedPractice && <p role="alert" className="error-text">练习不存在或不属于当前 Space，无法恢复。请选择当前 Space 的练习。</p>}
              {selectedPractice?.interaction_config ? <PracticeWorkspace practice={selectedPractice} watchRun={watchRun} openRun={openRun} onDirtyChange={setInteractionDirty}
                initialSessionId={initialPracticeSessionId} initialPosition={initialResumeLocator?.kind === "practice" ? initialResumeLocator : undefined}
                onSessionChange={id => locationCallback.current?.({practiceSession: id})} /> : selectedPractice && (
                <div className="practice-editor">
                  <h3>{selectedPractice.title}</h3>
                  {selectedPractice.node_focus && <button className="quiet" onClick={() => {
                    if (practiceDraftDirty && !window.confirm("回答尚未保存，返回节点会放弃修改。确定继续吗？")) return;
                    visit({...mapHome(project.id, space.id), node: selectedPractice.node_focus!.node_id, version: selectedPractice.node_focus!.graph_version_id});
                  }}>返回学习节点</button>}
                  <Markdown>{selectedPractice.instructions}</Markdown>
                  <Field label={selectedPractice.coding_config ? "Python 代码" : "你的回答"}>
                    <textarea
                      className="code-editor"
                      spellCheck={false}
                      value={practiceCodeValue}
                      onChange={(event) => {
                        practiceEdited.current = true;
                        setPracticeCode(event.target.value);
                        setPracticeDraftDirty(true);
                      }}
                    />
                  </Field>
                  <div className="row-actions">
                    {selectedPractice.coding_config && <>
                    <button
                      className="primary"
                      disabled={!executionEnabled || busy}
                      onClick={() => void runPractice()}
                    >
                      运行测试
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void mutate(
                          () =>
                            domainApi
                              .hint(
                                selectedPractice.id,
                                practiceCodeValue,
                                1,
                                activeSession?.session.id,
                              )
                              .then((run) => {
                                watchRun(run);
                                return run;
                              }),
                          "已请求导师给出分级提示",
                        )
                      }
                    >
                      给我一个提示
                    </button>
                    <button
                      onClick={async () => {
                        const answer = await domainApi.practiceSolution(
                          selectedPractice.id,
                        );
                        setRevealedSolution(answer.solution);
                      }}
                    >
                      展开参考答案
                    </button>
                    </>}
                  </div>
                  <PracticeReview key={selectedPractice.id} practice={selectedPractice} answer={practiceCodeValue}
                    attempts={practiceAttempts} onSaved={submittedAnswer => {
                      if (currentDrafts.current.practiceId === selectedPractice.id && currentDrafts.current.practiceCode === submittedAnswer)
                        setPracticeDraftDirty(false);
                    }} watchRun={watchRun} openRun={openRun}
                    onChanged={async () => {
                      const practiceId = selectedPractice.id;
                      const rows = await domainApi.attempts(practiceId);
                      if (currentDrafts.current.practiceId === practiceId) setPracticeAttempts(rows);
                      await refresh();
                    }} />
                  {revealedSolution && (
                    <div className="solution-reveal">
                      <strong>你主动展开了参考答案</strong>
                      <pre>{revealedSolution}</pre>
                    </div>
                  )}
                  {selectedPractice.coding_config && <div className="practice-history">
                    <h4>这道练习的提交记录</h4>
                    {practiceAttempts.length ? (
                      <div className="record-list">
                        {practiceAttempts.slice().reverse().map((attempt) => (
                          <button
                            className="session-link"
                            key={attempt.id}
                            onClick={() => openRun(attempt.run_id)}
                          >
                            <span>
                              {attempt.created_at
                                ? time(attempt.created_at)
                                : "练习提交"}
                            </span>
                            <Badge status={attempt.status} />
                            <span>查看报告 ↗</span>
                          </button>
                        ))}
                      </div>
                    ) : (
                      <p className="muted">完成一次运行后，提交和报告会保留在这里。</p>
                    )}
                  </div>}
                </div>
              )}
            </Panel>
          </div>
          <aside className="domain-side-column">
            <Panel title="测试与掌握分开记录">
              <p>
                测试通过说明这次代码满足当前断言。能力掌握度由你自评，AI
                的评估也需要你确认。
              </p>
            </Panel>
            <Panel title="最近练习运行">
              {overview.runs
                .filter((run) => ["exercise", "node_practice_generate", "practice_review"].includes(run.kind) && run.project_id === project.id)
                .slice(0, 5)
                .map((run) => (
                  <button
                    className="session-link"
                    key={run.id}
                    onClick={() => openRun(run)}
                  >
                    <span>
                      {run.created_at ? time(run.created_at) : "练习运行"}
                    </span>
                    <Badge status={run.status} />
                  </button>
                ))}
            </Panel>
          </aside>
        </div>
      )}

      {tab === "resources" && readingEnabled && (
        <div className="domain-columns">
          <div className="domain-main-column">
            <Panel title="上传资料库">
              {materialError && <p role="alert" className="error-text">{materialError}</p>}
              {initialMaterialId && !spaceData ? <p role="status">正在核对资料来源…</p> :
                <MaterialLibraryPanel key={initialMaterialId && !uploadedId ? "snapshot" : "uploads"}
                  spaceId={space.id} initialMaterialId={uploadedId} autoSelectFirst={!initialMaterialId}
                  initialDiscussionSessionId={uploadedId ? initialSessionId : undefined}
                  initialLocator={uploadedId && initialResumeLocator?.kind !== "practice" ? initialResumeLocator : undefined}
                  onInitialRead={finishMaterial}
                  onLibraryChanged={() => {
                    void domainApi.spaceOverview(space.id).then(setSpaceData).catch(error => setLocalError(humanError(error)));
                  }}
                  onSelectMaterial={item => {
                    materialIntent.current = undefined;
                    if (initialMaterialId && initialMaterialId !== item.id)
                      visit({...root, tab: "resources", material: item.id});
                  }} />}
            </Panel>
            <Panel title="导入本地项目快照">
              <form
                className="domain-inline-form"
                onSubmit={(event) => void importMaterial(event)}
              >
                <Field label="本地项目目录">
                  <input
                    value={materialPath}
                    onChange={(event) => setMaterialPath(event.target.value)}
                    placeholder="D:\\projects\\python-agent"
                  />
                </Field>
                <button
                  className="primary"
                  disabled={busy || !materialPath.trim()}
                >
                  导入快照
                </button>
              </form>
              <p className="fine-print">
                阅读基于导入时的不可变快照；解释引用对应的快照文件与行号。
              </p>
            </Panel>
            <Panel
              title="项目文件"
              actions={
                selectedFile && (
                  <span className="mono">{selectedFile.path}</span>
                )
              }
            >
              {materials.length > 0 && (
                <div className="material-list">
                  {materials.map((material) => (
                    <div key={material.id} className="material-row">
                      <strong>{material.title}</strong>
                      <div>
                        {material.manifest ? Object.keys(material.manifest)
                          .slice(0, 8)
                          .map((path) => (
                            <button
                              key={path}
                              className="file-link"
                              onClick={() => void openMaterial(material, path)}
                            >
                              {path}
                            </button>
                          )) : <span className="fine-print">上传资料 · 在上方资料库中读取</span>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {selectedFile ? (
                <div className="reading-layout">
                  <div className="source-view">
                    <pre>
                      {selectedFile.content.split("\n").map((line, index) => (
                        <button
                          key={index}
                          className={`source-line ${lineStart === index + 1 ? "selected" : ""}`}
                          aria-label={`选择第 ${index + 1} 行`}
                          onClick={() => {
                            setLineStart(index + 1);
                            setLineEnd(index + 1);
                          }}
                        >
                          <span>{index + 1}</span>
                          <code>{line || " "}</code>
                        </button>
                      ))}
                    </pre>
                    <div className="row-actions">
                      <button
                        onClick={() =>
                          void (async () => {
                            const run = await domainApi.explain(
                              selectedMaterialId,
                              {
                                path: selectedFile.path,
                                start_line: lineStart,
                                end_line: lineEnd,
                                question:
                                  "请解释所选代码的职责、调用关系和需要注意的边界。",
                                space_id: space.id,
                                session_id: activeSession?.session.id,
                              },
                            );
                            watchRun(run);
                          })()
                        }
                      >
                        让代码导师解释所选行
                      </button>
                      <button
                        onClick={() => {
                          const material = materials.find(
                            (item) => item.id === selectedMaterialId,
                          );
                          if (material && selectedFile.path.endsWith(".py"))
                            void mutate(
                              () =>
                                domainApi
                                  .generatePractice(
                                    material.id,
                                    space.id,
                                    selectedFile.path,
                                    "练习理解当前代码的关键能力",
                                  )
                                  .then((run) => {
                                    watchRun(run);
                                    return run;
                                  }),
                              "已请求从当前代码生成练习",
                            );
                        }}
                      >
                        从当前文件生成练习
                      </button>
                    </div>
                  </div>
                  <div className="annotation-view">
                    <form onSubmit={(event) => void saveAnnotation(event)}>
                      <Field label="标注内容">
                        <textarea
                          rows={3}
                          value={annotation}
                          onChange={(event) =>
                            setAnnotation(event.target.value)
                          }
                        />
                      </Field>
                      <button disabled={busy || !annotation.trim()}>
                        保存 L{lineStart}–L{lineEnd} 标注
                      </button>
                    </form>
                    {annotations.map((item) => (
                      <article className="annotation-item" key={item.id}>
                        <span className="fine-print">
                          {item.path}:L{item.start_line}–L{item.end_line}
                        </span>
                        <p>{item.note}</p>
                      </article>
                    ))}
                  </div>
                </div>
              ) : (
                <Empty title="选择一个文件开始阅读">
                  从本地快照读取代码、查看静态结构、做行级标注，再把问题带入当前
                  Session。
                </Empty>
              )}
            </Panel>
          </div>
          <aside className="domain-side-column">
            <Panel title="当前阅读上下文">
              {selectedFile ? (
                <>
                  <strong>{selectedFile.path}</strong>
                  <p>
                    {selectedFile.content.split("\n").length} 行 ·{" "}
                    {selectedFile.language}
                  </p>
                  <button
                    onClick={() =>
                      void createSession(`阅读 ${selectedFile.path}`, {
                        kind: "material",
                        material_id: selectedMaterialId,
                        path: selectedFile.path,
                        start_line: lineStart,
                        end_line: lineEnd,
                      })
                    }
                  >
                    在 Session 中讨论此文件
                  </button>
                </>
              ) : (
                <p className="muted">
                  阅读材料归属当前 Project，可被多个 Space 共享。
                </p>
              )}
            </Panel>
            <Panel title="阅读中的 Session">
              {allSessions
                .filter(
                  (item) =>
                    item.id === activeSession?.session.id ||
                    item.status !== "completed",
                )
                .slice(0, 5)
                .map((item) => (
                  <button
                    className="session-link"
                    key={item.id}
                    onClick={() => void loadSession(item.id, false)}
                  >
                    <span>{item.title}</span>
                    <Badge status={item.status} />
                  </button>
                ))}
            </Panel>
          </aside>
        </div>
      )}

      {tab === "session" && (
        <div className="domain-columns session-layout">
          {mode !== "work" && <aside className="domain-side-column">
            <Panel
              title="当前 Space 的 Session"
              actions={
                <button onClick={() => void createSession("新的学习讨论")}>
                  ＋ 新建
                </button>
              }
            >
              {allSessions.map((item) => (
                <button
                  className={`session-link ${activeSession?.session.id === item.id ? "active" : ""}`}
                  key={item.id}
                  onClick={() => void loadSession(item.id, false)}
                >
                  <span>{sessionTitle(item)}</span>
                  <Badge status={item.status} />
                </button>
              ))}
              {!allSessions.length && (
                <p className="muted">
                  尚无 Session。它会持续保存焦点、对话和草稿。
                </p>
              )}
            </Panel>
          </aside>}
          <section className="domain-main-column">
            {mode === "learning" && activeSession?.session.activity_target ? <LearningActivityPanel
              key={activeSession.session.learning_activity_id || activeSession.session.id} spaceId={space.id}
              target={activeSession.session.activity_target} selectedSessionId={activeSession.session.id}
              title={sessionTitle(activeSession.session)} watchRun={watchRun}
              practice={activeSession.session.activity_target.kind === "practice"}
              leaveGuard={nodeLeaveGuard}
              onSessionChange={id => void loadSession(id, false, false, true)} /> : activeSession ? (
              <Panel
                className="assistant-panel"
                title={sessionTitle(activeSession.session)}
                actions={
                  <>
                    <Badge status={activeSession.session.status} />
                    {activeSession.session.status === "paused" && activeSession.session.lifecycle_state !== "archived" && (
                      <button
                        onClick={() =>
                          void loadSession(activeSession.session.id, true)
                        }
                      >
                        恢复
                      </button>
                    )}
                  </>
                }
              >
                <div className="session-context">
                  {activeSession.session.lifecycle_state === "archived" && <p className="fine-print">此会话已归档，只读查看。请先在设置与用量 → 历史与运行记录中恢复归档，再继续讨论。</p>}
                  <span>当前焦点</span>
                  <strong>
                    {focusLabel(activeSession.focus, graph, practices)}
                  </strong>
                </div>
                <div className="conversation-history">
                <ConversationTimeline messages={messages} scrollRef={messageScrollRef} />
                <div className="domain-messages" aria-live="polite" ref={messageScrollRef}>
                  {messages.map((message) => (
                    <article
                      className={`domain-message ${message.role === "user" ? "message-user" : "message-assistant"}`}
                      key={message.id}
                      data-message-id={message.id}
                      data-role={message.role}
                    >
                      <div className="domain-message-meta">
                        <strong>
                          {message.role === "user"
                            ? "你"
                            : message.role === "assistant"
                              ? "AI 导师"
                              : "系统"}
                        </strong>
                        <span>{time(message.created_at)}</span>
                      </div>
                      <div className="domain-message-body">
                        {message.role === "assistant" ? (
                          <Markdown>{message.content}</Markdown>
                        ) : (
                          <p>{message.content}</p>
                        )}
                      </div>
                      <ReferenceChips references={message.source_references || []} spaceId={space.id} />
                      {message.future_context?.available === false && <p className="fine-print">此回答保留供历史查看；来源已失效或无法核实，将不用于后续请求。</p>}
                      {mode === "learning" && <MemoryConfirmation session={activeSession.session} message={message} />}
                      {activeChatTurn.message?.id === message.id && activeChatTurn.run && (
                        <ChatRunStatus
                          run={activeChatTurn.run}
                          hasAssistantReply={activeChatTurn.hasAssistantReply}
                          canRetry={activeSession.session.status === "active"}
                          retryQuestion={activeChatTurn.message.content}
                          onRetry={(question) => sendChatQuestion(question, { newRequest: true })}
                        />
                      )}
                    </article>
                  ))}
                  {!messages.length && (
                    <div className="session-empty">
                      <span className="eyebrow">{mode === "work" ? "WORK AGENT" : "TUTOR"} / 当前上下文已绑定</span>
                      <h3>{mode === "work" ? "在讨论区分析当前工作" : "把问题留在你正在学习的位置"}</h3>
                      <p>
                        {mode === "work"
                          ? "工作 Agent 只使用当前 Project / Space 的授权上下文；方案、Task、Run 和成果仍由你确认。"
                          : "导师会结合当前节点、项目材料与已确认记忆。候选路线不会自动生效，AI 也不会替你改变学习方向。"}
                      </p>
                    </div>
                  )}
                  {chatSubmissionState && (
                    <ChatRunStatus
                      submission={{
                        state: chatSubmissionState,
                        onRetry: () => {
                          const attempt = chatSubmissionAttempt.current;
                          if (attempt) return sendChatQuestion(attempt.content, { reuseAttempt: true });
                        },
                      }}
                    />
                  )}
                </div>
                </div>
                <form
                  className="composer-form"
                  onSubmit={(event) => void sendMessage(event)}
                >
                  <ReferenceChips references={references} onRemove={removeReference} disabled={mainSending} />
                   <ReferenceContext sessionId={activeSession.session.id} spaceId={space.id} refreshKey={`${referencesRevision}:${messages.length}:${referencePlanCounter}`}
                    disabled={mainSending || activeSession.session.status !== "active"} onSelection={setReferenceSelection} />
                  <Field label={mode === "work" ? "和 Work Agent 讨论" : "给当前导师留言"}>
                    <textarea
                      rows={3}
                      value={composer}
                      disabled={mainSending || sessionLoading || activeSession.session.status !== "active"}
                      onChange={(event) => {
                        setComposer(event.target.value);
                        setDraftDirty(true);
                      }}
                      placeholder={mode === "work" ? "描述任务、方案或技术问题；讨论不会自动执行文件修改。" : "描述哪里卡住了。即使只输入“?”，导师也会参考当前能力节点来搭建提示。"}
                    />
                  </Field>
                  <div className="composer-footer">
                    <span className="fine-print">
                      {draftDirty ? "草稿保存中…" : "草稿会保存在当前 Session"}
                    </span>
                    <button
                      className="primary"
                      disabled={
                        busy ||
                        mainSending || composerSaving || sessionLoading ||
                        !composer.trim() ||
                        activeSession.session.status !== "active"
                      }
                    >
                      发送
                    </button>
                  </div>
                </form>
              </Panel>
            ) : (
              <Panel title={mode === "work" ? "主会话" : "恢复或开始一段 Session"}>
                <Empty title={mode === "work" ? "从一段工作对话开始" : "选择一个历史 Session"}>
                  {mode === "work" ? "从左侧恢复历史，或新建主会话。方案、任务和材料可从上方切换。" : "Session 固定当前学习焦点和对话上下文，离开页面后可以继续。"}
                </Empty>
                <button
                  className="primary"
                  onClick={() => void createSession(mode === "work" ? "新的工作会话" : "新的学习讨论")}
                >
                  {mode === "work" ? "开始主会话" : "开始新的 Session"}
                </button>
              </Panel>
            )}
          </section>
        </div>
      )}

      {tab === "work" && workEnabled && (
        <div className="domain-columns">
          <div className="domain-main-column">
            <Panel title="用 AI 起草 Proposal">
              <p className="fine-print">
                Tutor 会结合目标与所选来源 Space 起草方案，材料可选。保存目标不调用 AI；生成的方案仍由你审阅和确认后才会创建 Task。
              </p>
              <form
                className="domain-form"
                onSubmit={(event) => void generateProposal(event)}
              >
                <div className="domain-form-grid">
                  <Field label="AI 方案来源 Space">
                    <select
                      required
                      value={proposalSourceSpaceId || defaultProposalSourceSpaceId}
                      onChange={(event) =>
                        setProposalSourceSpaceId(event.target.value)
                      }
                    >
                      {!proposalSourceSpaces.length && (
                        <option value="">没有可用的学习或阅读 Space</option>
                      )}
                      {proposalSourceSpaces.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="AI 方案关联材料">
                    <select
                      value={proposalGenerationMaterialId}
                      onChange={(event) =>
                        setProposalGenerationMaterialId(event.target.value)
                      }
                    >
                      <option value="">不关联材料，按目标起草</option>
                      {overview.materials.map((material) => (
                        <option key={material.id} value={material.id}>
                          {material.title}
                        </option>
                      ))}
                    </select>
                  </Field>
                </div>
                {!overview.materials.length && (
                  <div className="fine-print">
                    <p>当前项目尚未导入材料。材料是本地项目的代码快照，目标、会话和方案不会自动列为材料。</p>
                    <p>可以不关联材料，直接按目标起草方案。</p>
                    {readingEnabled ? (
                      <button type="button" disabled={busy}
                        onClick={() => selectTab("resources")}>导入项目材料</button>
                    ) : (
                      <p>如需材料，请在同一项目启用阅读的 Space 中打开“项目阅读”导入快照。</p>
                    )}
                  </div>
                )}
                <Field label="AI 方案目标">
                  <textarea
                    required
                    rows={2}
                    maxLength={100000}
                    disabled={proposalRequest.loading || !proposalRequest.writable}
                    value={proposalGenerationGoal}
                    onChange={(event) =>
                      setProposalGenerationGoal(event.target.value)
                    }
                    placeholder="说明想完成的工作；可选材料补充上下文"
                  />
                </Field>
                <Field label="AI 目标草稿会话">
                  <select value={proposalRequest.ownerId}
                    disabled={proposalRequest.loading || proposalRequest.saving || busy}
                    onChange={(event) => proposalRequest.choose(event.target.value)}>
                    <option value="">新建工作会话保存目标</option>
                    {proposalRequest.ownerId && !proposalRequest.owner &&
                      <option value={proposalRequest.ownerId}>上次选择的草稿会话</option>}
                    {proposalRequest.owner && !spaceData?.sessions.some(item => item.id === proposalRequest.ownerId) &&
                      <option value={proposalRequest.ownerId}>{proposalRequest.owner.title}</option>}
                    {spaceData?.sessions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
                  </select>
                </Field>
                <p role="status" className="fine-print">
                  {proposalRequest.loading ? "正在读取目标草稿…" : proposalRequest.saving ? "正在保存目标草稿…" :
                    proposalRequest.error ? "目标草稿尚未确认保存" : proposalRequest.dirty ? "目标草稿未保存" : proposalRequest.ownerId ? "目标草稿已保存" : "保存目标不调用 AI"}
                </p>
                {proposalRequest.error && <p role="alert" className="alert error">{proposalRequest.error}</p>}
                {proposalRequest.ownerId && <button type="button" disabled={busy || proposalRequest.loading || proposalRequest.saving}
                  onClick={() => proposalRequest.choose(proposalRequest.ownerId)}>重新读取已保存目标</button>}
                {!proposalRequest.writable && <p className="fine-print">此会话已完成，选择新工作会话可继续起草。</p>}
                <button type="button" disabled={busy || proposalRequest.loading || proposalRequest.saving ||
                  !proposalRequest.writable || (!proposalRequest.ownerId && !proposalGenerationGoal.trim())}
                  onClick={async () => {
                    const owner = await proposalRequest.save();
                    if (owner) {
                      try { setSpaceData(await domainApi.spaceOverview(space.id)); }
                      catch (failure) { setLocalError(humanError(failure)); }
                    }
                  }}>
                  {proposalRequest.ownerId ? "保存目标草稿" : "保存到新工作会话"}
                </button>
                <button
                  className="primary"
                  disabled={
                    busy ||
                    !(proposalSourceSpaceId || defaultProposalSourceSpaceId) ||
                    proposalRequest.loading || proposalRequest.saving ||
                    !proposalGenerationGoal.trim()
                  }
                >
                  生成 AI 方案草稿
                </button>
              </form>
            </Panel>
            <Panel title="创建 Proposal">
              <form
                className="domain-form"
                onSubmit={(event) => void createProposal(event)}
              >
                <div className="domain-form-grid">
                  <Field label="方案标题">
                    <input
                      required
                      value={proposalTitle}
                      onChange={(event) => setProposalTitle(event.target.value)}
                    />
                  </Field>
                  <Field label="关联阅读材料">
                    <select
                      value={proposalMaterialId}
                      onChange={(event) =>
                        setProposalMaterialId(event.target.value)
                      }
                    >
                      <option value="">先选择材料</option>
                      {overview.materials.map((material) => (
                        <option key={material.id} value={material.id}>
                          {material.title}
                        </option>
                      ))}
                    </select>
                  </Field>
                </div>
                <Field label="目标">
                  <textarea
                    required
                    rows={2}
                    value={proposalGoal}
                    onChange={(event) => setProposalGoal(event.target.value)}
                  />
                </Field>
                <Field label="验收标准">
                  <textarea
                    required
                    rows={2}
                    value={proposalCriteria}
                    onChange={(event) =>
                      setProposalCriteria(event.target.value)
                    }
                  />
                </Field>
                <button
                  className="primary"
                  disabled={
                    busy || !proposalTitle.trim() || !proposalGoal.trim() || !proposalCriteria.trim()
                  }
                >
                  保存 Proposal 草稿
                </button>
              </form>
            </Panel>
            <Panel title="方案与交付">
              <button type="button" disabled={busy} onClick={() => void toggleProjectPicker("proposals")}>
                {projectPicker.proposals ? "仅看当前 Space" : "从本项目选择"}
              </button>
              {projectPicker.proposals && <p className="fine-print">本项目跨 Space 方案候选；确认后交付到下方选定的 Work Space。</p>}
              <div className="delivery-selector">
                <Field label="Work 交付 Space">
                  <select
                    value={deliverySpaceId}
                    onChange={(event) => setDeliverySpaceId(event.target.value)}
                  >
                    {workSpaces.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              {proposals.map((proposal) => (
                <article className="work-object" key={proposal.id}>
                  <div className="row-between">
                    <h3>{proposal.title}</h3>
                    <Badge status={proposal.status} />
                  </div>
                  <p className="fine-print">
                    来源：
                    {overview.spaces.find((item) => item.id === proposal.space_id)
                      ?.name || "项目 Space"}
                  </p>
                  <p>{proposal.goal}</p>
                  {proposal.background && <p>{proposal.background}</p>}
                  {proposal.hypothesis && (
                    <p>假设：{proposal.hypothesis}</p>
                  )}
                  {proposal.method && <p>方法：{proposal.method}</p>}
                  {proposal.risks && <p>风险：{proposal.risks}</p>}
                  <p className="fine-print">
                    验收：{proposal.acceptance_criteria}
                  </p>
                  {proposal.status === "draft" && (
                    <div className="row-actions">
                      <button
                        className="primary"
                        disabled={busy || !deliverySpaceId}
                        onClick={() => void confirmProposal(proposal)}
                      >
                        确认并创建 Task
                      </button>
                      <button
                        disabled={busy}
                        onClick={() =>
                          void mutate(
                            () =>
                              domainApi.proposalDecision(proposal, "reject"),
                            "Proposal 已拒绝",
                          )
                        }
                      >
                        拒绝
                      </button>
                    </div>
                  )}
                </article>
              ))}
              {!proposals.length && (
                <Empty title="还没有 Proposal">
                  将学习或阅读中形成的想法整理为有验收标准的方案。
                </Empty>
              )}
            </Panel>
            {!!spaceData?.task_items.length && <Panel title="关联的独立任务">
              {spaceData.task_items.map(item => <article className="work-object" key={item.id}>
                <h3>{item.title}</h3><p>{item.instructions}</p>
                <p className="fine-print">来源：独立 Work · 明确关联到 {space.name}</p>
                <button type="button" disabled={!onLocationChange || busy} onClick={() => {
                  if (leaveGuard ? !leaveGuard.current() : !nodeLeaveGuard.current() || !maySwitchMain()) return;
                  visit({view: "work", item: item.id,
                    fromProject: project.id, fromSpace: space.id});
                }}>打开独立任务 {item.title}</button>
              </article>)}
            </Panel>}
            <Panel title="Task 执行与验收">
              {runtime && !executionEnabled && (
                <p className="alert" role="status">
                  Codex 尚未通过当前原生沙箱执行验证，执行入口保持停用。你仍可查看任务和重开已有运行记录。
                </p>
              )}
              {tasks.map((task) => {
                const run = latestRunForTask(task.id);
                const proposal = localProposals.find(item => item.id === task.proposal_id)
                  ?? overview.proposals.find(item => item.id === task.proposal_id);
                const executable = Boolean(proposal?.material_id) && workSpaces.some(item => item.id === task.space_id);
                return (
                  <article className="work-object" key={task.id}>
                    <div className="row-between">
                      <h3>{task.title}</h3>
                      <Badge status={task.status} />
                    </div>
                    <p>{task.acceptance_criteria}</p>
                    {task.status !== "completed" && !proposal?.material_id && (
                      <p className="fine-print">此任务未关联代码快照。需要执行时，请在新方案中选择可写的本地代码来源。</p>
                    )}
                    <div className="row-actions">
                      {task.status !== "completed" && (
                        <button
                          className="primary"
                          disabled={
                            busy ||
                            !executionEnabled || !executable ||
                            Boolean(
                              run &&
                                [
                                  "queued",
                                  "running",
                                  "awaiting_approval",
                                  "awaiting_review",
                                ].includes(run.status),
                            )
                          }
                          onClick={async () => {
                            await mutate(
                              () =>
                                domainApi.startTask(
                                  task.id,
                                  1,
                                  false,
                                  activeSession?.session.id,
                                ),
                              "Codex Task 已排队",
                              watchRun,
                            );
                          }}
                        >
                          在隔离副本执行
                        </button>
                      )}
                      {run && (
                        <button onClick={() => openRun(run)}>
                          查看运行差异
                        </button>
                      )}
                    </div>
                    {run && (
                      <p className="fine-print">
                        Run <Badge status={run.status} /> · 测试{" "}
                        {String(run.result?.test_status || "尚无结果")}
                      </p>
                    )}
                  </article>
                );
              })}
              {!tasks.length && (
                <Empty title="还没有交付 Task">
                  确认一个 Proposal 后，系统会在选定的 Work Space 创建 Task。
                </Empty>
              )}
            </Panel>
          </div>
          <aside className="domain-side-column">
            <Panel title="协作规则">
              <ol className="process-list">
                <li>Proposal 先确认，才会形成 Task。</li>
                <li>Codex 只在任务副本中工作。</li>
                <li>差异与测试通过你验收后才应用。</li>
                <li>默认关闭任务网络；每次运行使用 L1 项目副本写权限。</li>
              </ol>
            </Panel>
            <Panel title="已验收成果">
              <button type="button" disabled={busy} onClick={() => void toggleProjectPicker("artifacts")}>
                {projectPicker.artifacts ? "仅看当前 Space" : "从本项目选择"}
              </button>
              {artifacts
                .filter((item) => item.status === "accepted")
                .map((artifact) => (
                  <div className="artifact-item" key={artifact.id}>
                    <p className="fine-print">来源：{spaceData?.artifact_items.find(item => item.content.id === artifact.id)?.origin.space_title || sourceSpaceName(artifact.origin_space_id)}</p>
                    <button
                      onClick={async () => {
                        const versions = await domainApi.artifactVersions(
                          artifact.id,
                        );
                        setArtifactVersions((current) => ({
                          ...current,
                          [artifact.id]: versions
                            .map((version) => `v${version.version}\n${version.content || ""}`)
                            .join("\n\n--- 历史版本 ---\n\n"),
                        }));
                      }}
                    >
                      {artifact.title}
                      {artifact.current_version && ` · v${artifact.current_version.version}`}
                    </button>
                    {artifact.kind === "work_delivery" && artifact.source_run_id && (
                      <button type="button" onClick={() => openRun(artifact.source_run_id!)}>查看原运行的差异和测试报告</button>
                    )}
                    {artifactVersions[artifact.id] && (
                      <pre>{artifactVersions[artifact.id]}</pre>
                    )}
                  </div>
                ))}
              {!artifacts.some((item) => item.status === "accepted") && (
                <p className="muted">
                  验收成果会作为带版本 Artifact 保存在项目中。
                </p>
              )}
            </Panel>
          </aside>
        </div>
      )}

      {tab === "memory" && (
        <section className="learning-memory" aria-labelledby="learning-memory-title">
          <header className="learning-overview-heading">
            <div>
              <span className="eyebrow">LEARNING / 记忆</span>
              <h1 id="learning-memory-title">记忆管理</h1>
              <p>确认、修改或删除记忆，查看每条记忆的来源和使用范围。</p>
            </div>
          </header>
          <div className="domain-columns">
          <div className="domain-main-column">
            <Panel title="待确认记忆">
              <MemoryWriteNotice pending={memoryWrites.pending} onRetry={async () => {
                const key = memoryWrites.pending?.key;
                const saved = await mutate(memoryWrites.retry, "原提交已确认");
                if (saved && key === "create") setMemoryContent("");
                if (saved && key?.startsWith("edit:")) setMemoryEdit(current => {
                  const next = {...current}; delete next[key.slice(5)]; return next;
                });
              }} />
              <button type="button" disabled={busy} onClick={() => void toggleProjectPicker("memory")}>
                {projectPicker.memory ? "仅看当前空间" : "从本项目选择"}
              </button>
              <p className="fine-print">默认只显示当前空间的讨论和节点中待确认的记忆。也可以从整个项目中选择。</p>
              <form
                className="domain-inline-form"
                onSubmit={(event) => void createMemory(event)}
              >
                <Field label="记忆范围">
                  <select value={memoryScope} disabled={memoryWrites.locked} onChange={event => setMemoryScope(event.target.value as typeof memoryScope)}>
                    <option value="project">项目</option><option value="topic">本主题</option>
                  </select>
                </Field>
                <Field label="记忆候选">
                  <input
                    value={memoryContent}
                    disabled={memoryWrites.locked}
                    onChange={(event) => setMemoryContent(event.target.value)}
                    placeholder="例如：当前优先掌握 FastAPI 依赖注入"
                  />
                </Field>
                <button
                  className="primary"
                  disabled={busy || memoryWrites.blocked("create") || !memoryContent.trim()}
                >
                  提交候选
                </button>
              </form>
              {visibleCandidates
                .filter((item) => item.status === "pending")
                .map((item) => (
                  <article className="memory-row" key={item.id}>
                    <p>{item.content}</p>
                    <p className="fine-print">来源：{memorySourceName(item)}</p>
                    <div className="row-actions">
                      <button
                        className="primary"
                        disabled={busy || memoryWrites.blocked(`confirm:${item.id}`)}
                        onClick={() =>
                          void mutate(
                            () => memoryWrites.submit(`confirm:${item.id}`, {expected_revision: item.revision},
                              (data, request_id) => domainApi.decideMemory(item.id, {...data, request_id, decision: "confirm"})),
                            "记忆已确认",
                          )
                        }
                      >
                        确认进入长期记忆
                      </button>
                      <button
                        disabled={busy || memoryWrites.blocked(`reject:${item.id}`)}
                        onClick={() =>
                          void mutate(
                            () => memoryWrites.submit(`reject:${item.id}`, {expected_revision: item.revision},
                              (data, request_id) => domainApi.decideMemory(item.id, {...data, request_id, decision: "reject"})),
                            "候选已拒绝",
                          )
                        }
                      >
                        拒绝
                      </button>
                    </div>
                  </article>
                ))}
              {!visibleCandidates.some((item) => item.status === "pending") && (
                <p className="muted">暂无待确认记忆。</p>
              )}
            </Panel>
            <Panel title="已确认的记忆">
              {visibleMemory.map((item) => (
                <article className="memory-row" key={item.id}>
                  <div className="row-between">
                    <Badge status={item.context_space_id ? "本主题" : item.layer} />
                    <span className="fine-print">来源：{item.source === "message" ? "讨论消息" : item.source === "user" ? "手动添加" : item.source}</span>
                  </div>
                  <textarea
                    aria-label="记忆内容"
                    value={memoryEdit[item.id]?.content ?? item.content}
                    disabled={memoryWrites.locked || item.source_available === false}
                    onChange={(event) =>
                      setMemoryEdit((current) => ({
                        ...current,
                        [item.id]: {content: event.target.value, revision: current[item.id]?.revision ?? item.revision},
                      }))
                    }
                  />
                  <div className="row-actions">
                    <button
                      disabled={busy || memoryWrites.blocked(`edit:${item.id}`) || item.source_available === false}
                      onClick={async () => {
                        const draft = memoryEdit[item.id] ?? item;
                        const saved = await mutate(() => memoryWrites.submit(`edit:${item.id}`,
                          {content: draft.content, expected_revision: draft.revision},
                          (data, request_id) => domainApi.updateMemory(item.id, {...data, request_id})), "记忆已更新");
                        if (saved) setMemoryEdit(current => {const next = {...current}; delete next[item.id]; return next;});
                      }}
                    >
                      保存修改
                    </button>
                    <button
                      className="danger"
                      disabled={busy || memoryWrites.blocked(`delete:${item.id}`)}
                      onClick={() => {
                        if (
                          memoryWrites.pending?.key === `delete:${item.id}` || window.confirm("删除此记忆？其内容及历史会被清除。")
                        )
                          void mutate(
                            () => memoryWrites.submit(`delete:${item.id}`, {expected_revision: item.revision},
                              (data, request_id) => domainApi.deleteMemory(item.id, {...data, request_id})),
                            "记忆已删除",
                          );
                      }}
                    >
                      删除
                    </button>
                  </div>
                  {item.source_available === false && <p className="fine-print">来源已不可用。</p>}
                  <MemoryAudit memoryId={item.id} />
                </article>
              ))}
              {!visibleMemory.length && (
                <p className="muted">
                  长期记忆只会收录你确认的内容，可以随时修改或删除。
                </p>
              )}
            </Panel>
          </div>
          <aside className="domain-side-column">
            <Panel title="Navigator">
              <button type="button" disabled={busy} onClick={() => void toggleProjectPicker("navigator")}>
                {projectPicker.navigator ? "仅看当前 Space" : "从本项目选择"}
              </button>
              <p>
                Navigator
                只读当前项目对象与已确认的学习证据，建议不会自动启动任务或修改路线。
              </p>
              {navigatorResult?.run ? <p className="fine-print">来源：{sourceSpaceName(typeof navigatorResult.run.input_data.space_id === "string" ? navigatorResult.run.input_data.space_id : undefined)}</p>
                : <p className="fine-print">当前记录窗口内暂无{projectPicker.navigator ? "项目" : "此 Space"}的已完成建议。</p>}
              <button
                className="primary"
                disabled={busy}
                onClick={async () => {
                  await mutate(
                    () =>
                      domainApi.requestNavigator(
                        project.id,
                        space.id,
                        [],
                        crypto.randomUUID(),
                      ),
                    "Navigator 建议已请求",
                    watchRun,
                  );
                }}
              >
                给我一个下一步建议
              </button>
              {navigatorResult?.is_stale && (
                <p className="fine-print">
                  此建议基于旧的路线版本，已标记为陈旧。
                </p>
              )}
              {navigatorResult?.suggestions?.map((suggestion, index) => (
                <article className="navigator-suggestion" key={index}>
                  <strong>
                    {suggestion.title || suggestion.label || "下一步"}
                  </strong>
                  <p>{suggestion.reason}</p>
                </article>
              ))}
              {navigatorResult?.recommendations?.map((suggestion, index) => (
                <article className="navigator-suggestion" key={index}>
                  <strong>{suggestion.title}</strong>
                  <p>{suggestion.reason}</p>
                </article>
              ))}
            </Panel>
          </aside>
          </div>
        </section>
      )}
      </>}
      </section>
      {mode === "work" && <WorkDiscussion key={`${project.id}:${space.id}`}
        projectId={project.id} spaceId={space.id} spaceName={space.name}
        sessions={allSessions} mainSessionId={activeSession?.session.id} mainSelection={mainSessionRef}
        opened={discussionOpen} close={() => {
          setUiPreference("workDiscussionOpen", false);
          setDiscussionOpen(false);
        }} guard={auxiliaryGuard} selected={id => {auxiliaryId.current = id; setAuxiliarySessionId(id);}}
        historyChanged={async () => {
          try {setSpaceData(await domainApi.spaceOverview(space.id));}
          catch (failure) {setLocalError(humanError(failure));}
        }} watchRun={watchRun} />}
    </div>
  );
}
