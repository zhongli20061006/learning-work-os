import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { domainApi } from "./domainApi";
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
  SessionDetail,
  SessionMessage,
  Space,
  SpaceOverview,
} from "./domainTypes";
import type { Material, Project, Run, RuntimeStatus } from "./types";
import { Badge, Empty, Field, PageIntro, Panel, humanError, time } from "./ui";
import type { Action } from "./ui";
import { Markdown } from "./Markdown";
import {
  LearningNode,
  focusMatchesNode,
  nodeFocus,
} from "./LearningNode";
import type { GraphNode } from "./LearningNode";

type Mode = "learning" | "work";
type Tab = "map" | "practice" | "reading" | "session" | "work" | "memory";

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

export function DomainWorkspace({
  project,
  overview,
  space,
  mode,
  startTab,
  initialSessionId,
  action,
  busy,
  runtime,
  openRun,
  refresh,
}: {
  project: Project;
  overview: DomainOverview;
  space: Space;
  mode: Mode;
  startTab?: Tab;
  initialSessionId?: string;
  action: Action;
  busy: boolean;
  runtime?: RuntimeStatus;
  openRun: (run: Run | string) => void;
  refresh: () => Promise<void>;
}) {
  const learningEnabled = space.capabilities.includes("learning");
  const readingEnabled = space.capabilities.includes("reading");
  const workEnabled = space.capabilities.includes("work");
  const [tab, setTab] = useState<Tab>(mode === "work" ? "work" : "map");
  // "graph_version_id:node_id" of the node whose learning view is open.
  const [nodeKey, setNodeKey] = useState("");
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
  const initialSessionHandled = useRef<string | undefined>(undefined);
  const bindingNode = useRef("");
  const [messages, setMessages] = useState<SessionMessage[]>([]);
  const [composer, setComposer] = useState("");
  const [draftRevision, setDraftRevision] = useState(0);
  const [draftDirty, setDraftDirty] = useState(false);
  const [localError, setLocalError] = useState("");
  const [goal, setGoal] = useState(project.goal);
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
  const [selectedPracticeId, setSelectedPracticeId] = useState("");
  const [practiceAttempts, setPracticeAttempts] = useState<PracticeAttempt[]>([]);
  const [practiceCode, setPracticeCode] = useState("");
  const [practiceDraftRevision, setPracticeDraftRevision] = useState(0);
  const [practiceDraftDirty, setPracticeDraftDirty] = useState(false);
  const [revealedSolution, setRevealedSolution] = useState("");
  const [practiceTitle, setPracticeTitle] = useState("");
  const [practiceInstructions, setPracticeInstructions] = useState("");
  /**
   * A node opened from 「创建节点练习」 pre-binds the practice this form will
   * create. It is cleared as soon as another practice is selected, so a manual
   * practice is never bound to a node the user is no longer looking at.
   */
  const [practiceNodeBinding, setPracticeNodeBinding] = useState<{
    node_id: string;
    node_revision_id: string;
  }>();
  const [practiceStarter, setPracticeStarter] = useState(
    "def solve(value):\n    pass\n",
  );
  const [practiceSolution, setPracticeSolution] = useState(
    "def solve(value):\n    return value\n",
  );
  const [practiceTests, setPracticeTests] = useState(
    "import unittest\nfrom solution import solve\n\nclass TestSolve(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(solve(2), 2)\n",
  );
  const [proposalTitle, setProposalTitle] = useState("");
  const [proposalGoal, setProposalGoal] = useState("");
  const [proposalCriteria, setProposalCriteria] = useState("");
  const [proposalMaterialId, setProposalMaterialId] = useState("");
  const [proposalSourceSpaceId, setProposalSourceSpaceId] = useState("");
  const [proposalGenerationGoal, setProposalGenerationGoal] = useState("");
  const [proposalGenerationMaterialId, setProposalGenerationMaterialId] =
    useState("");
  const [deliverySpaceId, setDeliverySpaceId] = useState(space.id);
  const [memoryContent, setMemoryContent] = useState("");
  const [memoryCandidates, setMemoryCandidates] = useState(
    overview.memory_candidates,
  );
  const [memoryEdit, setMemoryEdit] = useState<Record<string, string>>({});
  const [artifacts, setArtifacts] = useState<DomainArtifact[]>([]);
  const [artifactVersions, setArtifactVersions] = useState<
    Record<string, string>
  >({});
  const [navigatorResult, setNavigatorResult] =
    useState<Awaited<ReturnType<typeof domainApi.navigator>>>();

  const materials = spaceData?.materials || [];
  const practices = spaceData?.practices || [];
  const proposals = overview.proposals;
  const tasks =
    spaceData?.tasks ||
    overview.tasks.filter((item) => item.space_id === space.id);
  const workSpaces = overview.spaces.filter(
    (item) => item.capabilities.includes("work") && item.status === "active",
  );
  const proposalSourceSpaces = overview.spaces.filter(
    (item) =>
      item.status === "active" &&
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
  const recentRuns = overview.runs;
  const executionEnabled =
    runtime?.execution_enabled === true && runtime?.sandbox_ready === true;
  // The requested node key is resolved against the confirmed active version only,
  // so a node that is no longer in the active version cannot be opened.
  const nodeLearning = (() => {
    if (!nodeKey || !activeVersion) return undefined;
    const node = activeVersion.nodes.find(
      (item) => `${activeVersion.id}:${item.node_id}` === nodeKey,
    );
    return node ? { version: activeVersion, node } : undefined;
  })();
  const nodeBinding = Boolean(
    nodeKey &&
      (!nodeLearning || !focusMatchesNode(activeSession?.focus, nodeLearning.version, nodeLearning.node)),
  );
  const userNavigated = useRef(false);

  useEffect(() => {
    setTab(startTab || (mode === "work" ? "work" : "map"));
  }, [mode, space.id, startTab]);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const detail = await domainApi.spaceOverview(space.id);
        if (!alive) return;
        setSpaceData(detail);
        if (detail.materials[0])
          setSelectedMaterialId((current) => current || detail.materials[0].id);
        if (detail.practices[0])
          setSelectedPracticeId((current) => current || detail.practices[0].id);
        if (learningEnabled) setGraph(await domainApi.graph(space.id));
        else setGraph(undefined);
        setMemoryCandidates(await domainApi.memoryCandidates(project.id));
        setArtifacts(await domainApi.artifacts(project.id));
        setNavigatorResult(await domainApi.navigator(project.id));
      } catch (failure) {
        if (alive) setLocalError(humanError(failure));
      }
    };
    void load();
    return () => {
      alive = false;
    };
  }, [space.id, project.id, overview.runs, learningEnabled]);

  useEffect(() => {
    if (!activeSession) return;
    let alive = true;
    const load = async () => {
      try {
        const [detail, rows, draft] = await Promise.all([
          domainApi.session(activeSession.session.id),
          domainApi.messages(activeSession.session.id),
          domainApi.draft(
            activeSession.session.id,
            "message_composer",
            "default",
          ),
        ]);
        if (!alive) return;
        setActiveSession(detail);
        setMessages(rows);
        if (!draftDirty) {
          setComposer(draft.content);
          setDraftRevision(draft.revision);
        }
      } catch (failure) {
        if (alive) setLocalError(humanError(failure));
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 1800);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [activeSession?.session.id, draftDirty]);

  useEffect(() => {
    if (!activeSession || !draftDirty) return;
    const sessionId = activeSession.session.id;
    const timer = window.setTimeout(async () => {
      try {
        const saved = await domainApi.saveDraft(
          sessionId,
          "message_composer",
          "default",
          composer,
          draftRevision,
        );
        setDraftRevision(saved.revision);
        setDraftDirty(false);
      } catch (failure) {
        setLocalError(humanError(failure));
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [activeSession?.session.id, composer, draftDirty, draftRevision]);

  useEffect(() => {
    if (!activeSession || !selectedPracticeId) return;
    let alive = true;
    void domainApi
      .draft(activeSession.session.id, "practice_code", selectedPracticeId)
      .then((draft) => {
        if (alive) {
          setPracticeDraftRevision(draft.revision);
          if (draft.content) setPracticeCode(draft.content);
          else
            setPracticeCode(
              practices.find((item) => item.id === selectedPracticeId)
                ?.coding_config.starter_code || "",
            );
          setPracticeDraftDirty(false);
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [activeSession?.session.id, selectedPracticeId, practices]);

  useEffect(() => {
    if (!activeSession || !selectedPracticeId || !practiceDraftDirty) return;
    const timer = window.setTimeout(async () => {
      try {
        const saved = await domainApi.saveDraft(
          activeSession.session.id,
          "practice_code",
          selectedPracticeId,
          practiceCode,
          practiceDraftRevision,
        );
        setPracticeDraftRevision(saved.revision);
        setPracticeDraftDirty(false);
      } catch (failure) {
        setLocalError(humanError(failure));
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [
    activeSession?.session.id,
    selectedPracticeId,
    practiceCode,
    practiceDraftRevision,
    practiceDraftDirty,
  ]);

  const mutate = async <T,>(
    operation: () => Promise<T>,
    success?: string,
  ): Promise<T | undefined> => {
    setLocalError("");
    const result = await action(operation, success);
    if (result === undefined) return undefined;
    try {
      const [detail, graphDetail, candidates, ownedArtifacts, navigator] =
        await Promise.all([
          domainApi.spaceOverview(space.id),
          learningEnabled
            ? domainApi.graph(space.id)
            : Promise.resolve(undefined),
          domainApi.memoryCandidates(project.id),
          domainApi.artifacts(project.id),
          domainApi.navigator(project.id),
        ]);
      setSpaceData(detail);
      if (graphDetail) setGraph(graphDetail);
      setMemoryCandidates(candidates);
      setArtifacts(ownedArtifacts);
      setNavigatorResult(navigator);
      await refresh();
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

  const loadSession = async (sessionId: string) => {
    let detail = await domainApi.session(sessionId);
    if (detail.session.status === "paused")
      detail = await domainApi.resumeSession(detail.session);
    setActiveSession(detail);
    setMessages(await domainApi.messages(sessionId));
    const draft = await domainApi.draft(
      sessionId,
      "message_composer",
      "default",
    );
    setComposer(draft.content);
    setDraftRevision(draft.revision);
    setDraftDirty(false);
    setTab("session");
  };

  useEffect(() => {
    if (!initialSessionId || initialSessionHandled.current === initialSessionId)
      return;
    initialSessionHandled.current = initialSessionId;
    void loadSession(initialSessionId).catch((failure) =>
      setLocalError(humanError(failure)),
    );
  }, [initialSessionId]);

  const createSession = async (title: string, focus?: Focus) => {
    const result = await mutate(
      () => domainApi.createSession(space.id, title, focus),
      "Session 已创建",
    );
    if (result) {
      setActiveSession(result);
      setMessages([]);
      setComposer("");
      setDraftRevision(0);
      setDraftDirty(false);
      setTab("session");
    }
  };

  const focusNode = async (
    version: GraphVersion,
    node: GraphVersion["nodes"][number],
  ) => {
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
      if (updated) await loadSession(activeSession.session.id);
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
  ) => {
    const key = `${version.id}:${node.node_id}`;
    if (bindingNode.current === key) return;
    bindingNode.current = key;
    // Binding a node takes several round trips (list sessions, create or resume,
    // load messages). Track whether the user picks a different workspace section
    // while that is in flight — for example 「创建节点练习」 opens the practice tab.
    // The late continuation must then leave their choice alone.
    userNavigated.current = false;
    setNodeKey((current) => current || key);
    try {
      if (!focusMatchesNode(activeSession?.focus, version, node)) {
        const sessions = await domainApi.spaceSessions(space.id);
        const existing = sessions
          .filter((item) => focusMatchesNode(item.current_focus, version, node))
          .sort((left, right) =>
            String(right.updated_at || "").localeCompare(
              String(left.updated_at || ""),
            ),
          )[0];
        if (existing) {
          const detail =
            existing.status === "paused"
              ? await domainApi.resumeSession(existing)
              : await domainApi.session(existing.id);
          setActiveSession(detail);
          setMessages(await domainApi.messages(detail.session.id));
        } else {
          const created = await domainApi.createSession(
            space.id,
            `${node.title} · 节点学习`.slice(0, 200),
            nodeFocus(version, node),
          );
          setActiveSession(created);
          setMessages([]);
          setDraftRevision(0);
          setDraftDirty(false);
        }
      }
      if (!userNavigated.current) setTab("map");
    } catch (failure) {
      setNodeKey((current) => (current === key ? "" : current));
      setLocalError(humanError(failure));
    } finally {
      bindingNode.current = "";
    }
  };

  const closeNodeLearning = () => {
    bindingNode.current = "";
    userNavigated.current = true;
    setNodeKey("");
    setTab("map");
  };

  const openNodeExercise = (exerciseId: string, node?: GraphNode) => {
    userNavigated.current = true;
    setNodeKey("");
    setTab("practice");
    setRevealedSolution("");
    // 「创建节点练习」 opens the form with no practice selected: pre-bind the
    // node the user was learning so the created practice lands in its panel.
    setPracticeNodeBinding(
      node
        ? { node_id: node.node_id, node_revision_id: node.node_revision_id }
        : undefined,
    );
    if (exerciseId) setSelectedPracticeId(exerciseId);
  };

  const sendMessage = async (event: React.FormEvent) => {
    event.preventDefault();
    if (
      !activeSession ||
      !composer.trim() ||
      activeSession.session.status !== "active"
    )
      return;
    const content = composer.trim();
    let expectedDraftRevision = draftRevision;
    if (draftDirty) {
      try {
        const saved = await domainApi.saveDraft(
          activeSession.session.id,
          "message_composer",
          "default",
          composer,
          draftRevision,
        );
        expectedDraftRevision = saved.revision;
        setDraftRevision(saved.revision);
        setDraftDirty(false);
      } catch (failure) {
        setLocalError(humanError(failure));
        return;
      }
    }
    const reply = await mutate(
      () =>
        domainApi.send(
          activeSession.session,
          content,
          crypto.randomUUID(),
          expectedDraftRevision,
        ),
      "问题已加入当前 Session",
    );
    if (reply) {
      setMessages((previous) => [
        ...previous.filter((message) => message.id !== reply.message.id),
        reply.message,
      ]);
      setComposer(reply.draft_state.content);
      setDraftRevision(reply.draft_state.revision);
      setDraftDirty(false);
      openRun(reply.run);
    }
  };

  /**
   * Send one tutor message from the node learning view. The focus is re-checked
   * here so the message always lands in the Session bound to the open node.
   */
  const sendNodeMessage = async (
    content: string,
    requestId: string,
    expectedDraftRevision: number,
  ) => {
    if (!nodeLearning || !activeSession) return undefined;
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
      );
      setMessages((previous) => [
        ...previous.filter((message) => message.id !== reply.message.id),
        reply.message,
      ]);
      const detail = await domainApi.session(activeSession.session.id);
      setActiveSession(detail);
      return reply;
    } catch (failure) {
      setLocalError(humanError(failure));
      return undefined;
    }
  };

  const refreshNodeEvidence = async () => {
    if (!nodeLearning) return;
    const updated = await domainApi.graph(space.id);
    setGraph(updated);
    await refresh();
  };

  const createPractice = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!practiceTitle.trim() || !practiceInstructions.trim()) return;
    const created = await mutate(
      () =>
        domainApi.createPractice(space.id, {
          title: practiceTitle.trim(),
          instructions: practiceInstructions.trim(),
          type: "coding",
          node_id: practiceNodeBinding?.node_id,
          node_revision_id: practiceNodeBinding?.node_revision_id,
          coding_config: {
            language: "python",
            starter_code: practiceStarter,
            solution: practiceSolution,
            test_code: practiceTests,
          },
        }),
      practiceNodeBinding ? "节点练习已创建" : "练习已创建",
    );
    if (created) {
      setPracticeTitle("");
      setPracticeInstructions("");
      setSelectedPracticeId((created as Practice).id);
      setPracticeCode(practiceStarter);
    }
  };

  const selectedPractice =
    practices.find((item) => item.id === selectedPracticeId) || practices[0];
  useEffect(() => {
    if (!selectedPractice) {
      setPracticeAttempts([]);
      return;
    }
    let active = true;
    void domainApi
      .attempts(selectedPractice.id)
      .then((rows) => {
        if (active) setPracticeAttempts(rows);
      })
      .catch((failure) => {
        if (active) setLocalError(humanError(failure));
      });
    return () => {
      active = false;
    };
  }, [selectedPractice?.id, overview.runs]);
  const runPractice = async () => {
    if (!selectedPractice || !executionEnabled) return;
    if (activeSession && practiceDraftDirty) {
      try {
        const saved = await domainApi.saveDraft(
          activeSession.session.id,
          "practice_code",
          selectedPractice.id,
          practiceCode,
          practiceDraftRevision,
        );
        setPracticeDraftRevision(saved.revision);
        setPracticeDraftDirty(false);
      } catch (failure) {
        setLocalError(humanError(failure));
        return;
      }
    }
    const response = await mutate(
      () =>
        domainApi.attempt(
          selectedPractice.id,
          practiceCode,
          activeSession?.session.id,
        ),
      "练习测试已排队",
    );
    if (response) openRun(response.run);
  };

  const latestRunForTask = (taskId: string) =>
    recentRuns.find((run) => run.task_id === taskId);
  const candidateGoal = (version: GraphVersion) =>
    String(
      recentRuns.find((run) => run.result?.graph_version_id === version.id)
        ?.result?.goal || goal,
    );

  const saveAnnotation = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedMaterialId || !selectedFile || !annotation.trim()) return;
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
      setAnnotation("");
      setAnnotations(await api.annotations(selectedMaterialId));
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
    if (!sourceSpaceId || !proposalGenerationMaterialId) return;
    const started = await mutate(
      () =>
        domainApi.generateProposal(project.id, {
          space_id: sourceSpaceId,
          material_id: proposalGenerationMaterialId,
          goal: proposalGenerationGoal.trim(),
        }),
      "AI 方案生成已排队",
    );
    if (started) openRun(started);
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
      () =>
        domainApi.createMemoryCandidate(project.id, {
          layer: "project",
          content: memoryContent.trim(),
        }),
      "已保存为待确认记忆",
    );
    if (candidate) setMemoryContent("");
  };

  const openMaterial = async (material: Material, path: string) => {
    try {
      const content = await api.file(material.id, path);
      setSelectedMaterialId(material.id);
      setSelectedFile({
        path,
        content: content.content,
        language: content.language,
      });
      const count = content.content.split("\n").length;
      setLineStart(1);
      setLineEnd(Math.min(count, 1));
      setAnnotations(await api.annotations(material.id));
    } catch (failure) {
      setLocalError(humanError(failure));
    }
  };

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
      const path = Object.keys(material.manifest).find((item) =>
        item.endsWith(".py"),
      );
      if (path) await openMaterial(material, path);
    }
  };

  const allSessions = spaceData?.sessions || [];
  const visibleMemory = overview.memory_entries;

  return (
    <div className="domain-workspace">
      <PageIntro
        eyebrow={`${mode === "work" ? "WORK" : "LEARNING"} / ${space.name.toUpperCase()}`}
        title={
          mode === "work"
            ? "把已确认的想法推进为交付"
            : "围绕能力节点学习与实践"
        }
        actions={
          <button
            className="primary"
            onClick={() =>
              void createSession(
                mode === "work" ? "Work Session" : "学习 Session",
              )
            }
          >
            新建 Session
          </button>
        }
      >
        {project.goal ||
          "每个 Session 固定当前 Space、焦点和已确认上下文；项目视图切换不会改变项目阶段。"}
      </PageIntro>

      {localError && (
        <div className="alert error" role="alert">
          <span>{localError}</span>
          <button onClick={() => setLocalError("")}>×</button>
        </div>
      )}

      <nav className="domain-tabs" aria-label="Space 工作区">
        {mode === "learning" && learningEnabled && (
          <button
            className={tab === "map" ? "active" : ""}
            onClick={() => setTab("map")}
          >
            能力地图
          </button>
        )}
        {mode === "learning" && learningEnabled && (
          <button
            className={tab === "practice" ? "active" : ""}
            onClick={() => setTab("practice")}
          >
            练习
          </button>
        )}
        {readingEnabled && mode === "learning" && (
          <button
            className={tab === "reading" ? "active" : ""}
            onClick={() => setTab("reading")}
          >
            项目阅读
          </button>
        )}
        <button
          className={tab === "session" ? "active" : ""}
          onClick={() => setTab("session")}
        >
          {mode === "work" ? "讨论" : "Session 与导师"}
        </button>
        {mode === "work" && workEnabled && (
          <button
            className={tab === "work" ? "active" : ""}
            onClick={() => setTab("work")}
          >
            Proposal 与 Task
          </button>
        )}
        <button
          className={tab === "memory" ? "active" : ""}
          onClick={() => setTab("memory")}
        >
          记忆与成果
        </button>
      </nav>

      {mode === "work" && (
        <div className="work-ai-workspace" aria-label="Work AI Workspace">
          <Panel title="Context">
            <div className="card-meta"><Badge status="active"/><span>{project.title}</span></div>
            <p className="muted">{project.goal || "当前项目上下文"}</p>
            <p className="tiny">Space：{space.name} · 文件、材料、Task、Run 和 Artifact 会在此上下文中保留。</p>
          </Panel>
          <Panel title="Work Surface">
            <p className="muted">在这里提出方案、确认 Task，并通过受控 Run 完成工作。运行详情和应用仍需显式审批。</p>
            <button className="primary" onClick={() => setTab("work")}>打开方案与交付</button>
          </Panel>
          <Panel title="Discussion">
            <p className="muted">临时技术讨论不会打断主工作流，历史会话保存在当前 Space。</p>
            <button onClick={() => setTab("session")}>打开讨论</button>
          </Panel>
        </div>
      )}

      {tab === "map" && learningEnabled && nodeLearning && (
        <LearningNode
          key={`${nodeLearning.version.id}:${nodeLearning.node.node_revision_id}`}
          action={action}
          busy={busy}
          openRun={openRun}
          executionEnabled={executionEnabled}
          version={nodeLearning.version}
          node={nodeLearning.node}
          projectId={project.id}
          spaceId={space.id}
          session={activeSession}
          messages={messages}
          binding={nodeBinding}
          selectExercise={setSelectedPracticeId}
          openExercise={openNodeExercise}
          onSend={sendNodeMessage}
          onLeave={closeNodeLearning}
          onChanged={() => void refreshNodeEvidence()}
        />
      )}

      {tab === "map" && learningEnabled && !nodeLearning && (
        <div className="domain-columns">
          <div className="domain-main-column">
            <Panel
              title="学习目标与能力地图"
              actions={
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
              }
            >
              <form
                className="domain-inline-form"
                onSubmit={async (event) => {
                  event.preventDefault();
                  if (!graph || !goal.trim()) return;
                  const run = await mutate(
                    () =>
                      domainApi.generateGraph(
                        graph.graph.id,
                        goal.trim(),
                        graph.graph.active_version_id,
                        activeSession?.session.id,
                      ),
                    "候选地图生成已提交，等待执行完成",
                  );
                  if (run) openRun(run);
                }}
              >
                <Field label="目标能力">
                  <input
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    placeholder="例如：能够开发带数据库的 FastAPI 应用"
                  />
                </Field>
                <button
                  className="primary"
                  disabled={busy || !graph || !goal.trim()}
                >
                  生成候选地图
                </button>
              </form>
              {activeVersion?.nodes.length ? (
                <div className="capability-list">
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
                </div>
              ) : (
                <Empty title="还没有已确认的能力地图">
                  输入目标后生成候选。确认前，当前地图不会被替换。
                </Empty>
              )}
            </Panel>
            {draftVersions.length > 0 && (
              <Panel title="待你决定的地图修改">
                {draftVersions.map((version) => {
                  const proposedGoal = candidateGoal(version);
                  return (
                    <article className="candidate-version" key={version.id}>
                      <div className="row-between">
                        <div>
                          <Badge status="draft" />
                          <span className="fine-print">
                            候选 v{version.version} · {time(version.created_at)}
                          </span>
                        </div>
                        <button
                          onClick={() =>
                            openRun(
                              recentRuns.find(
                                (run) =>
                                  run.result?.graph_version_id === version.id,
                              )?.id || "",
                            )
                          }
                        >
                          查看生成记录
                        </button>
                      </div>
                      <p>{proposedGoal}</p>
                      {version.nodes.map((node) => (
                        <div className="candidate-node" key={node.node_id}>
                          <strong>{node.title}</strong>
                          <span>{node.objective}</span>
                        </div>
                      ))}
                      <div className="row-actions">
                        <button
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
                        </button>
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
                  onClick={() => void loadSession(item.id)}
                >
                  <span>{item.title}</span>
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
        <div className="domain-columns">
          <div className="domain-main-column">
            <Panel
              title="Python 练习"
              actions={
                !executionEnabled ? (
                  <span className="fine-print">
                    本机沙箱未就绪，练习执行已停用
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
                      onClick={() => {
                        setSelectedPracticeId(item.id);
                        setPracticeCode(item.coding_config.starter_code);
                        setRevealedSolution("");
                        setPracticeNodeBinding(undefined);
                      }}
                    >
                      {item.title}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  为当前能力创建一个可以运行和检查的练习。
                </p>
              )}
              {selectedPractice && (
                <div className="practice-editor">
                  <h3>{selectedPractice.title}</h3>
                  <p>{selectedPractice.instructions}</p>
                  <Field label="Python 代码">
                    <textarea
                      className="code-editor"
                      spellCheck={false}
                      value={
                        practiceCode ||
                        selectedPractice.coding_config.starter_code
                      }
                      onChange={(event) => {
                        setPracticeCode(event.target.value);
                        setPracticeDraftDirty(true);
                      }}
                    />
                  </Field>
                  <div className="row-actions">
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
                                practiceCode,
                                1,
                                activeSession?.session.id,
                              )
                              .then((run) => {
                                openRun(run);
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
                  </div>
                  {revealedSolution && (
                    <div className="solution-reveal">
                      <strong>你主动展开了参考答案</strong>
                      <pre>{revealedSolution}</pre>
                    </div>
                  )}
                  <div className="practice-history">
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
                  </div>
                </div>
              )}
            </Panel>
            <Panel title="创建能力练习">
              <form
                className="domain-form"
                onSubmit={(event) => void createPractice(event)}
              >
                <Field label="练习名称">
                  <input
                    required
                    value={practiceTitle}
                    onChange={(event) => setPracticeTitle(event.target.value)}
                  />
                </Field>
                <Field label="练习目标">
                  <textarea
                    required
                    rows={2}
                    value={practiceInstructions}
                    onChange={(event) =>
                      setPracticeInstructions(event.target.value)
                    }
                  />
                </Field>
                <div className="domain-form-grid">
                  <Field label="起始代码">
                    <textarea
                      className="code-editor"
                      spellCheck={false}
                      value={practiceStarter}
                      onChange={(event) =>
                        setPracticeStarter(event.target.value)
                      }
                    />
                  </Field>
                  <Field label="参考答案">
                    <textarea
                      className="code-editor"
                      spellCheck={false}
                      value={practiceSolution}
                      onChange={(event) =>
                        setPracticeSolution(event.target.value)
                      }
                    />
                  </Field>
                </div>
                <Field label="自动测试代码">
                  <textarea
                    className="code-editor"
                    spellCheck={false}
                    value={practiceTests}
                    onChange={(event) => setPracticeTests(event.target.value)}
                  />
                </Field>
                <button
                  className="primary"
                  disabled={busy || !practiceTitle.trim()}
                >
                  保存练习
                </button>
              </form>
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
                .filter((run) => run.kind === "exercise")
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

      {tab === "reading" && readingEnabled && (
        <div className="domain-columns">
          <div className="domain-main-column">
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
                        {Object.keys(material.manifest)
                          .slice(0, 8)
                          .map((path) => (
                            <button
                              key={path}
                              className="file-link"
                              onClick={() => void openMaterial(material, path)}
                            >
                              {path}
                            </button>
                          ))}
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
                            openRun(run);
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
                                    openRun(run);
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
                    onClick={() => void loadSession(item.id)}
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
          <aside className="domain-side-column">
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
                  onClick={() => void loadSession(item.id)}
                >
                  <span>{item.title}</span>
                  <Badge status={item.status} />
                </button>
              ))}
              {!allSessions.length && (
                <p className="muted">
                  尚无 Session。它会持续保存焦点、对话和草稿。
                </p>
              )}
            </Panel>
          </aside>
          <section className="domain-main-column">
            {activeSession ? (
              <Panel
                className="assistant-panel"
                title={activeSession.session.title}
                actions={
                  <>
                    <Badge status={activeSession.session.status} />
                    {activeSession.session.status === "paused" && (
                      <button
                        onClick={() =>
                          void loadSession(activeSession.session.id)
                        }
                      >
                        恢复
                      </button>
                    )}
                  </>
                }
              >
                <div className="session-context">
                  <span>当前焦点</span>
                  <strong>
                    {focusLabel(activeSession.focus, graph, practices)}
                  </strong>
                </div>
                <div className="domain-messages" aria-live="polite">
                  {messages.map((message) => (
                    <article
                      className={`domain-message ${message.role === "user" ? "message-user" : "message-assistant"}`}
                      key={message.id}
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
                </div>
                <form
                  className="composer-form"
                  onSubmit={(event) => void sendMessage(event)}
                >
                  <Field label={mode === "work" ? "和 Work Agent 讨论" : "给当前导师留言"}>
                    <textarea
                      rows={3}
                      value={composer}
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
              <Panel title="恢复或开始一段 Session">
                <Empty title="选择一个历史 Session">
                  Session 固定当前学习焦点和对话上下文，离开页面后可以继续。
                </Empty>
                <button
                  className="primary"
                  onClick={() => void createSession("新的学习讨论")}
                >
                  开始新的 Session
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
                Tutor 会结合所选来源 Space 与材料整理方案草稿。草稿保存后仍由你审阅；只有明确确认后才会创建 Task。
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
                      required
                      value={proposalGenerationMaterialId}
                      onChange={(event) =>
                        setProposalGenerationMaterialId(event.target.value)
                      }
                    >
                      <option value="">先选择项目材料</option>
                      {overview.materials.map((material) => (
                        <option key={material.id} value={material.id}>
                          {material.title}
                        </option>
                      ))}
                    </select>
                  </Field>
                </div>
                <Field label="AI 方案目标">
                  <textarea
                    required
                    rows={2}
                    value={proposalGenerationGoal}
                    onChange={(event) =>
                      setProposalGenerationGoal(event.target.value)
                    }
                    placeholder="说明希望基于材料解决什么问题"
                  />
                </Field>
                <button
                  className="primary"
                  disabled={
                    busy ||
                    !defaultProposalSourceSpaceId ||
                    !proposalGenerationMaterialId ||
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
                    busy || !proposalTitle.trim() || !proposalMaterialId
                  }
                >
                  保存 Proposal 草稿
                </button>
              </form>
            </Panel>
            <Panel title="方案与交付">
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
            <Panel title="Task 执行与验收">
              {runtime && !executionEnabled && (
                <p className="alert" role="status">
                  Codex 尚未通过当前原生沙箱执行验证，执行入口保持停用。你仍可查看任务和重开已有运行记录。
                </p>
              )}
              {tasks.map((task) => {
                const run = latestRunForTask(task.id);
                return (
                  <article className="work-object" key={task.id}>
                    <div className="row-between">
                      <h3>{task.title}</h3>
                      <Badge status={task.status} />
                    </div>
                    <p>{task.acceptance_criteria}</p>
                    <div className="row-actions">
                      {task.status !== "completed" && (
                        <button
                          className="primary"
                          disabled={
                            busy ||
                            !executionEnabled ||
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
                            const started = await mutate(
                              () =>
                                domainApi.startTask(
                                  task.id,
                                  1,
                                  false,
                                  activeSession?.session.id,
                                ),
                              "Codex Task 已排队",
                            );
                            if (started) openRun(started);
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
              {artifacts
                .filter((item) => item.status === "accepted")
                .map((artifact) => (
                  <div className="artifact-item" key={artifact.id}>
                    <button
                      onClick={async () => {
                        const versions = await domainApi.artifactVersions(
                          artifact.id,
                        );
                        setArtifactVersions((current) => ({
                          ...current,
                          [artifact.id]: versions
                            .map((version) => version.content || "")
                            .join("\n\n--- 历史版本 ---\n\n"),
                        }));
                      }}
                    >
                      {artifact.title} · v
                      {artifact.current_version?.version || 1}
                    </button>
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
        <div className="domain-columns">
          <div className="domain-main-column">
            <Panel title="待确认记忆">
              <form
                className="domain-inline-form"
                onSubmit={(event) => void createMemory(event)}
              >
                <Field label="项目记忆候选">
                  <input
                    value={memoryContent}
                    onChange={(event) => setMemoryContent(event.target.value)}
                    placeholder="例如：当前优先掌握 FastAPI 依赖注入"
                  />
                </Field>
                <button
                  className="primary"
                  disabled={busy || !memoryContent.trim()}
                >
                  提交候选
                </button>
              </form>
              {memoryCandidates
                .filter((item) => item.status === "pending")
                .map((item) => (
                  <article className="memory-row" key={item.id}>
                    <p>{item.content}</p>
                    <div className="row-actions">
                      <button
                        className="primary"
                        onClick={() =>
                          void mutate(
                            () => domainApi.decideMemory(item.id, "confirm"),
                            "记忆已确认",
                          )
                        }
                      >
                        确认进入长期记忆
                      </button>
                      <button
                        onClick={() =>
                          void mutate(
                            () => domainApi.decideMemory(item.id, "reject"),
                            "候选已拒绝",
                          )
                        }
                      >
                        拒绝
                      </button>
                    </div>
                  </article>
                ))}
              {!memoryCandidates.some((item) => item.status === "pending") && (
                <p className="muted">没有待确认项目。</p>
              )}
            </Panel>
            <Panel title="已确认的项目与个人记忆">
              {visibleMemory.map((item) => (
                <article className="memory-row" key={item.id}>
                  <div className="row-between">
                    <Badge status={item.layer} />
                    <span className="fine-print">{item.source}</span>
                  </div>
                  <textarea
                    value={memoryEdit[item.id] ?? item.content}
                    onChange={(event) =>
                      setMemoryEdit((current) => ({
                        ...current,
                        [item.id]: event.target.value,
                      }))
                    }
                  />
                  <div className="row-actions">
                    <button
                      onClick={() =>
                        void mutate(
                          () =>
                            domainApi.updateMemory(
                              item.id,
                              memoryEdit[item.id] ?? item.content,
                            ),
                          "记忆已更新",
                        )
                      }
                    >
                      保存修改
                    </button>
                    <button
                      className="danger"
                      onClick={() => {
                        if (
                          window.confirm("删除此记忆？其内容及历史会被清除。")
                        )
                          void mutate(
                            () => domainApi.deleteMemory(item.id),
                            "记忆已删除",
                          );
                      }}
                    >
                      删除
                    </button>
                  </div>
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
              <p>
                Navigator
                只读当前项目对象与已确认的学习证据，建议不会自动启动任务或修改路线。
              </p>
              <button
                className="primary"
                disabled={busy}
                onClick={async () => {
                  const run = await mutate(
                    () =>
                      domainApi.requestNavigator(
                        project.id,
                        space.id,
                        [],
                        crypto.randomUUID(),
                      ),
                    "Navigator 建议已请求",
                  );
                  if (run) openRun(run);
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
      )}
    </div>
  );
}
