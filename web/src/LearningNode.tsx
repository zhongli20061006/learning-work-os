import {MemoryConfirmation} from "./memory/MemoryConfirmation";
import type {ReadingLocator} from "./learning/resumeApi";
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "./api";
import { domainApi } from "./domainApi";
import { ChatRunStatus, latestChatTurn } from "./ChatRunStatus";
import { ConversationTimeline } from "./ConversationTimeline";
import { Markdown } from "./Markdown";
import { LearningWorkspace, type PracticeContent } from "./LearningWorkspace";
import { NodeResourcePanel } from "./NodeResourcePanel";
import { NodePracticeGeneration } from "./NodePractice";
import { projectMasteryScope } from "./domainTypes";
import type {
  Draft,
  Focus,
  GraphVersion,
  MasteryDetail,
  MasteryLevel,
  Practice,
  SessionDetail,
  SessionMessage,
} from "./domainTypes";
import type { Run, RuntimeStatus, SourceReference, SourceReferenceInput } from "./types";
import { ReferenceChips } from "./materials/ReferenceChips";
import {LearningActivityPanel} from "./learning/ActivityDiscussion";
import {DiscussionTextarea} from "./learning/DiscussionComposer";
import {ReferenceContext, prepareReferenceSelection, type ReferenceSelection} from "./materials/referenceContext";
import { referenceInput } from "./materials/references";
import { Badge, Field, Panel, humanError, time } from "./ui";
import type { Action } from "./ui";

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

export type GraphNode = GraphVersion["nodes"][number];
export type GraphNodeFocus = Extract<Focus, { kind: "node" }>;

/** The only focus shape the node view accepts: one immutable node revision. */
export function nodeFocus(version: GraphVersion, node: GraphNode): GraphNodeFocus {
  return {
    kind: "node",
    graph_version_id: version.id,
    node_id: node.node_id,
    node_revision_id: node.node_revision_id,
  };
}

export function focusMatchesNode(
  current: Focus | undefined | null,
  version: GraphVersion,
  node: GraphNode,
) {
  return (
    current?.kind === "node" &&
    current.graph_version_id === version.id &&
    current.node_id === node.node_id &&
    current.node_revision_id === node.node_revision_id
  );
}

/**
 * Node learning view. It reads its node from a confirmed graph version
 * (`learning_node` / `learning_node_revision` + `competency_version`) and keeps
 * the tutor Session focus bound to that node instead of the current Space.
 */
export function LearningNode(
  props: {
    projectId: string;
    spaceId: string;
    version: GraphVersion;
    node: GraphNode;
    session?: SessionDetail;
    messages: SessionMessage[];
    binding: boolean;
    action: Action;
    busy: boolean;
    runtime?: RuntimeStatus;
    executionEnabled: boolean;
    openRun: (run: Run | string) => void;
    watchRun?: (run: Run | string) => void;
    selectExercise: (id: string) => void;
    /** Opening with a node pre-binds the practice this view will create. */
    openExercise: (id: string) => void;
    practiceRuns: Run[];
    practiceContent?: PracticeContent;
    activePracticeId?: string;
    initialMaterialId?: string;
    initialReadingLocator?: ReadingLocator;
    onSend: (
      content: string,
      requestId: string,
      expectedDraftRevision?: number,
      sourceReferences?: SourceReferenceInput[],
      expectedReferencesRevision?: number,
      referenceSelection?: ReferenceSelection,
    ) => Promise<{
      message: SessionMessage;
      run: Run | null;
      draft_cleared?: boolean;
      draft_state?: Draft;
    } | undefined>;
    onLeave: () => void;
    leaveGuard?: {current: () => boolean};
    onStartDiscussion?: () => void;
    handoffEnabled?: boolean;
    onHandoffSession?: (sessionId: string) => void;
    onChanged: () => void;
  },
) {
  const {
    version,
    node,
    projectId,
    spaceId,
    session,
    messages,
    binding,
    busy,
    openRun,
    watchRun,
    openExercise,
    onSend,
    onLeave,
    leaveGuard,
    onStartDiscussion,
    onChanged,
  } = props;
  const [mastery, setMastery] = useState<MasteryDetail>();
  const [practices, setPractices] = useState<Practice[]>([]);
  const [localError, setLocalError] = useState("");
  const [level, setLevel] = useState<MasteryLevel>(node.mastery.level);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [referenceDraftUpdate, setReferenceDraftUpdate] = useState<{sessionId: string; draft: Draft; focusTutor?: boolean}>();
  const [pageImageUpdate, setPageImageUpdate] = useState<{sessionId: string; message: SessionMessage; run: Run | null}>();
  const [activityTutorSessionId, setActivityTutorSessionId] = useState<string>();
  const tutorLeaveGuard = useRef<() => boolean>(() => true);
  const savedNotes = useRef({notes: "", level: node.mastery.level});
  const notesDirty = Boolean(mastery) && (notes !== savedNotes.current.notes || level !== savedNotes.current.level);
  useEffect(() => {
    if (!leaveGuard) return;
    leaveGuard.current = () => tutorLeaveGuard.current() && (!notesDirty || window.confirm("节点状态与笔记尚未保存，离开会放弃修改。确定继续吗？"));
    return () => {leaveGuard.current = () => true;};
  }, [leaveGuard, notesDirty]);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {if (notesDirty || saving) {event.preventDefault(); event.returnValue = "";}};
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [notesDirty, saving]);
  const scope = projectMasteryScope(projectId);

  const practicesEpoch = useRef(0);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      practicesEpoch.current++;
    };
  }, []);
  const filterNodePractices = (rows: Practice[], revisionId: string) =>
    rows.filter((item) => item.node_revision_id === revisionId);
  const refreshPractices = async () => {
    const seq = ++practicesEpoch.current;
    const targetRevisionId = node.node_revision_id;
    try {
      const space = await domainApi.spaceOverview(spaceId);
      if (!mountedRef.current || seq !== practicesEpoch.current) return;
      setPractices(filterNodePractices(space.practices, targetRevisionId));
    } catch (failure) {
      if (mountedRef.current && seq === practicesEpoch.current) {
        setLocalError(humanError(failure));
      }
    }
  };
  useEffect(() => {
    let active = true;
    const seq = ++practicesEpoch.current;
    setLocalError("");
    Promise.all([
      domainApi.mastery(node.node_id, node.node_revision_id, scope),
      domainApi.spaceOverview(spaceId),
    ])
      .then(([detail, space]) => {
        if (!active) return;
        setMastery(detail);
        setLevel(detail.state.level);
        const selfReport = detail.assessments.find(assessment => assessment.kind === "self_report" &&
          (assessment.findings.scope === scope ||
            (assessment.findings.scope == null && assessment.project_id === projectId)));
        // Old self reports without scope belong to their original Project.
        // Newer AI evidence must never replace the user's saved note.
        const savedNote = String(selfReport?.findings.notes || "");
        savedNotes.current = {notes: savedNote, level: detail.state.level};
        setNotes(savedNote);
        if (seq === practicesEpoch.current) {
          setPractices(filterNodePractices(space.practices, node.node_revision_id));
        }
      })
      .catch((failure) => {
        if (active) setLocalError(humanError(failure));
      });
    return () => {
      active = false;
      practicesEpoch.current++;
    };
  }, [node.node_id, node.node_revision_id, scope, spaceId]);

  const saveMastery = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving || !mastery) return;
    setSaving(true);
    setLocalError("");
    try {
      const detail = await domainApi.selfReport(
        node.node_id,
        node.node_revision_id,
        level,
        notes,
        mastery.state.revision,
        scope,
      );
      setMastery(detail);
      setLevel(detail.state.level);
      savedNotes.current = {notes, level: detail.state.level};
      onChanged();
    } catch (failure) {
      setLocalError(humanError(failure));
    } finally {
      setSaving(false);
    }
  };

  const latest = mastery?.assessments[0];
  const legacyTutorSessionId = session && !binding && !busy && focusMatchesNode(session.focus, version, node) &&
    session.session.status === "active" && session.session.lifecycle_state !== "archived" &&
    session.session.lifecycle_state !== "redacted" ? session.session.id : undefined;
  const legacyTutor = Boolean(session && !session.session.learning_activity_id);
  const tutorSessionId = legacyTutor ? legacyTutorSessionId : activityTutorSessionId;

  return (
    <LearningWorkspace nodeId={node.node_id} title={node.title} onLeave={onLeave} activePracticeId={props.activePracticeId}
      activateTutorRequest={referenceDraftUpdate?.focusTutor && referenceDraftUpdate.sessionId === tutorSessionId
        ? referenceDraftUpdate : undefined}
      resources={(selectedId, onSelect, controls) => <NodeResourcePanel nodeId={node.node_id} spaceId={props.spaceId}
        initialMaterialId={props.initialMaterialId} initialLocator={props.initialReadingLocator}
        nodeTarget={{kind: "node", graph_version_id: version.id, node_id: node.node_id, node_revision_id: node.node_revision_id}}
        selectedId={selectedId} onSelect={onSelect} managementOpen={controls.managementOpen}
        onManagementOpenChange={controls.onManagementOpenChange} focusReading={controls.focusReading}
        tutorSessionId={tutorSessionId} tutorBusy={binding || busy}
        onReferencesSaved={(sessionId, draft, focusTutor) => setReferenceDraftUpdate({sessionId, draft, focusTutor})}
        onPageImageSent={(sessionId, result) => {setPageImageUpdate({sessionId, ...result}); if (result.run) watchRun?.(result.run);}} />}
      tutor={legacyTutor ? <NodeTutorPane
        key={session?.session.id || "unbound"}
        nodeTitle={node.title}
        session={session}
        messages={messages}
        binding={binding}
        busy={busy}
        openRun={openRun}
        watchRun={watchRun}
        onSend={onSend}
        leaveGuard={tutorLeaveGuard}
        onStartDiscussion={onStartDiscussion}
        referenceDraftUpdate={referenceDraftUpdate}
      /> : <LearningActivityPanel spaceId={spaceId} target={{kind: "node", graph_version_id: version.id,
        node_id: node.node_id, node_revision_id: node.node_revision_id}} title={`${node.title} · 节点导师`}
        selectedSessionId={session?.session.id}
        enableHandoff={props.handoffEnabled} onHandoffSession={props.onHandoffSession}
        watchRun={watchRun} onWritableSession={setActivityTutorSessionId} referenceDraftUpdate={referenceDraftUpdate} pageImageUpdate={pageImageUpdate} leaveGuard={tutorLeaveGuard} />}
      notes={<>
      <Panel
        title="当前节点目标"
        className="node-goal"
      >
        <div className="card-meta">
          <Badge status={mastery?.state.level || node.mastery.level} />
          <span>
            已确认能力地图 · 地图版本 {version.version} · 能力版本{" "}
            {node.competency_version}
          </span>
        </div>
        <h2>{node.title}</h2>
        <div className="node-objective">
          <p className="pre-wrap">
            {node.objective || "从导师讲解开始，在练习中检验自己的理解。"}
          </p>
        </div>
        {!!node.knowledge_points.length && (
          <div className="tag-list">
            {node.knowledge_points.map((point) => (
              <span key={point}>{point}</span>
            ))}
          </div>
        )}
        {localError && (
          <p className="error-text" role="alert">
            {localError}
          </p>
        )}
      </Panel>



      <Panel title="学习状态与笔记" className="node-progress">
        <form onSubmit={(event) => void saveMastery(event)}>
          <Field
            label={`${node.title}的学习状态`}
            hint={`状态范围：本 Project（${scope}）`}
          >
            <select
              value={level}
              disabled={!mastery || saving}
              onChange={(event) => setLevel(event.target.value as MasteryLevel)}
            >
              {masteryLevels.map((item) => (
                <option key={item} value={item}>
                  {masteryNames[item]}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label={`${node.title}的学习笔记`}
            hint="笔记作为一条自评证据保存，不会自动提高掌握度。"
          >
            <textarea
              rows={4}
              maxLength={20000}
              value={notes}
              disabled={!mastery || saving}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="你理解了什么？哪里还不确定？"
            />
          </Field>
          <button disabled={!mastery || saving || busy}>
            {saving ? "保存中…" : "保存状态与笔记"}
          </button>
        </form>
        <p className="fine-print">
          {latest
            ? `最新证据：${latest.kind} · ${time(latest.created_at)}。练习通过不会自动标记为已掌握。`
            : "这个节点还没有学习证据。练习通过不会自动标记为已掌握。"}
        </p>
        {!!mastery?.assessments.length && (
          <details className="test-details">
            <summary>这个节点的学习证据（{mastery.assessments.length}）</summary>
            {mastery.assessments.slice(0, 5).map((assessment) => (
              <article key={assessment.id}>
                <div className="card-meta">
                  <Badge status={assessment.kind} />
                  <span>{time(assessment.created_at)}</span>
                </div>
                <p className="fine-print">
                  {String(assessment.findings?.notes || "（无笔记）")}
                </p>
              </article>
            ))}
          </details>
        )}
      </Panel>

      </>}
      practice={props.practiceContent}
      practiceEntry={(closePracticeEntry) => <Panel title="在练习中应用" className="node-practice">
        <div className="node-content">
          {practices.length ? (
            <div className="record-list">
              {practices.map((practice) => (
                <button
                  key={practice.id}
                  className="record-button"
                  aria-label={practice.title}
                  onClick={() => {
                    closePracticeEntry();
                    openExercise(practice.id);
                  }}
                >
                  <span>{practice.title}</span>
                  <span aria-hidden="true">↗</span>
                </button>
              ))}
            </div>
          ) : (
            <>
              <p className="muted">
                当前节点还没有关联练习。先让导师给出一个小问题，或创建练习来检验理解。
              </p>
            </>
          )}
          <NodePracticeGeneration spaceId={spaceId} versionId={version.id} nodeId={node.node_id}
            revisionId={node.node_revision_id} runs={props.practiceRuns} watchRun={watchRun || openRun}
            openRun={run => {
              closePracticeEntry();
              openRun(run);
            }}
            onCreated={id => {
              void refreshPractices();
              closePracticeEntry();
              openExercise(id);
            }} />
        </div>
      </Panel>}
    />
  );
}

/** Node-scoped tutor discussion. It only ever writes to the node-bound Session. */
function NodeTutorPane({
  nodeTitle,
  session,
  messages,
  binding,
  busy,
  openRun,
  watchRun,
  onSend,
  leaveGuard,
  onStartDiscussion,
  referenceDraftUpdate,
}: {
  nodeTitle: string;
  session?: SessionDetail;
  messages: SessionMessage[];
  binding: boolean;
  busy: boolean;
  openRun: (run: Run | string) => void;
  watchRun?: (run: Run | string) => void;
  onSend: (
    content: string,
    requestId: string,
    expectedDraftRevision?: number,
    sourceReferences?: SourceReferenceInput[],
    expectedReferencesRevision?: number,
    referenceSelection?: ReferenceSelection,
  ) => Promise<{
    message: SessionMessage;
    run: Run | null;
    draft_cleared?: boolean;
    draft_state?: Draft;
  } | undefined>;
  leaveGuard?: {current: () => boolean};
  onStartDiscussion?: () => void;
  referenceDraftUpdate?: {sessionId: string; draft: Draft; focusTutor?: boolean};
}) {
  const sessionId = session?.session.id || "";
  const [composer, setComposer] = useState("");
  const [draftRevision, setDraftRevision] = useState(0);
  const [draftLoaded, setDraftLoaded] = useState(false);
  const [draftLoadCounter, setDraftLoadCounter] = useState(0);
  const [draftDirty, setDraftDirty] = useState(false);
  const [references, setReferences] = useState<SourceReference[]>([]);
  const [referencesRevision, setReferencesRevision] = useState(0);
  const [referenceSelection, setReferenceSelection] = useState<ReferenceSelection>();
  const [requiresConfirmation, setRequiresConfirmation] = useState(false);
  const [referenceRecovery, setReferenceRecovery] = useState<{retryQuestion?: string}>();
  const [referencePlanCounter, setReferencePlanCounter] = useState(0);
  const currentReferencesRevision = useRef(0);
  currentReferencesRevision.current = referencesRevision;
  const localDraftEdited = useRef(false);
  const appliedReferenceUpdate = useRef<typeof referenceDraftUpdate>(undefined);
  const [sending, setSending] = useState(false);
  const [submissionState, setSubmissionState] = useState<"sending" | "uncertain">();
  const [error, setError] = useState("");
  const messageScrollRef = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const pendingSaves = useRef(0);
  const draftSave = useRef<Promise<Draft> | undefined>(undefined);
  const savedComposer = useRef("");
  const currentDraft = useRef({sessionId, composer});
  currentDraft.current = {sessionId, composer};
  const attempted = useRef<{sessionId: string; content: string; requestId: string; fromComposer: boolean; expectedDraftRevision?: number;
    sourceReferences?: SourceReferenceInput[]; expectedReferencesRevision?: number; referenceSelection?: ReferenceSelection} | undefined>(undefined);
  const canEdit = draftLoaded && !binding && !sending && !busy && session?.session.status === "active" &&
    session.session.lifecycle_state !== "archived" && session.session.lifecycle_state !== "redacted";
  useEffect(() => {
    if (!leaveGuard) return;
    leaveGuard.current = () => !sending && !pendingSaves.current && (composer === savedComposer.current || window.confirm("节点讨论草稿尚未保存，离开会放弃修改。确定继续吗？"));
    return () => {leaveGuard.current = () => true;};
  }, [leaveGuard, sending, composer]);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {if (draftDirty || sending || pendingSaves.current) {event.preventDefault(); event.returnValue = "";}};
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [draftDirty, sending]);

  useEffect(() => {
    if (!sessionId) return;
    localDraftEdited.current = false;
    let active = true;
    domainApi
      .draft(sessionId, "message_composer", "default")
      .then((draft) => {
        if (!active) return;
        setDraftRevision(draft.revision);
        savedComposer.current = draft.content;
        if (!localDraftEdited.current) {
          setComposer(draft.content);
          setDraftDirty(false);
        }
        if ((draft.references_revision ?? 0) >= currentReferencesRevision.current) {
          setReferences(draft.references || []);
          setReferencesRevision(draft.references_revision ?? 0);
        }
        setDraftLoaded(true);
      })
      .catch(failure => {if (active) setError(humanError(failure));});
    return () => {
      active = false;
    };
  }, [sessionId, draftLoadCounter]);

  useEffect(() => {
    if (!referenceDraftUpdate || appliedReferenceUpdate.current === referenceDraftUpdate ||
        referenceDraftUpdate.sessionId !== sessionId || (referenceDraftUpdate.focusTutor && !canEdit)) return;
    appliedReferenceUpdate.current = referenceDraftUpdate;
    const draft = referenceDraftUpdate.draft;
    const revision = draft.references_revision ?? 0;
    if (revision < currentReferencesRevision.current) return;
    currentReferencesRevision.current = revision;
    setReferences(draft.references || []);
    setReferencesRevision(revision);
    if (!referenceDraftUpdate.focusTutor) return;
    if (!currentDraft.current.composer.trim() && !draft.content.trim()) {
      localDraftEdited.current = true;
      setComposer("请解释这段内容。");
      setDraftDirty(true);
    }
    const frame = window.requestAnimationFrame(() => composerRef.current?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [referenceDraftUpdate, sessionId, canEdit]);

  const saveComposer = async (content: string, expectedRevision: number) => {
    if (draftSave.current) {
      const saved = await draftSave.current;
      if (saved.content === content) return saved;
      expectedRevision = saved.revision;
    }
    const operation = domainApi.saveDraft(sessionId, "message_composer", "default", content, expectedRevision);
    draftSave.current = operation;
    pendingSaves.current++;
    try {
      const saved = await operation;
      if (currentDraft.current.sessionId === sessionId) {
        setDraftRevision(saved.revision);
        savedComposer.current = content;
        setDraftDirty(currentDraft.current.composer !== content);
      }
      return saved;
    } finally {
      if (draftSave.current === operation) draftSave.current = undefined;
      pendingSaves.current--;
    }
  };
  useEffect(() => {
    if (!sessionId || !canEdit || !draftDirty) return;
    const timer = window.setTimeout(() => {
      void saveComposer(composer, draftRevision).catch(failure => {
        if (currentDraft.current.sessionId === sessionId) setError(humanError(failure));
      });
    }, 650);
    return () => window.clearTimeout(timer);
  }, [sessionId, canEdit, composer, draftDirty, draftRevision]);

  const removeReference = async (index: number) => {
    if (!sessionId) return;
    try {
      const next = references.filter((_item, position) => position !== index);
      const saved = await domainApi.saveReferences(sessionId, next.map(referenceInput), referencesRevision);
      setReferences(saved.references || []);
      setReferencesRevision(saved.references_revision ?? referencesRevision);
      setError("");
    } catch (failure) {
      setError(humanError(failure));
    }
  };

  const send = async (event?: FormEvent<HTMLFormElement>, retryQuestion?: string, reuseAttempt = false, syncReferences = false) => {
    event?.preventDefault();
    const fromComposer = retryQuestion === undefined;
    const question = fromComposer ? composer.trim() : retryQuestion!.trim();
    if (!session || !canEdit || !question) return;
    setSending(true);
    setSubmissionState("sending");
    setError("");
    setReferenceRecovery(undefined);
    try {
      let request = reuseAttempt ? attempted.current : undefined;
      if (!request && fromComposer && attempted.current?.sessionId === sessionId && attempted.current.content === question) {
        request = attempted.current;
      }
      if (!request && fromComposer && attempted.current) {
        if (!window.confirm("上次提交结果尚未确认，服务器可能已收到。编辑后发送会创建新的一轮问题，原请求仍可能继续。确定继续吗？")) {
          setSending(false);
          setSubmissionState(undefined);
          return;
        }
        attempted.current = undefined;
      }
      if (!request) {
        let expectedDraftRevision: number | undefined;
        const latest = syncReferences ? await domainApi.draft(sessionId, "message_composer", "default") : undefined;
        let expectedReferencesRevision = latest?.references_revision ?? referencesRevision;
        if (latest) {
          setReferences(latest.references || []);
          setReferencesRevision(expectedReferencesRevision);
        }
        if (fromComposer) {
          expectedDraftRevision = latest?.revision ?? draftRevision;
          if (latest ? latest.content !== composer : draftDirty) {
            const saved = await saveComposer(composer, expectedDraftRevision);
            expectedDraftRevision = saved.revision;
            expectedReferencesRevision = saved.references_revision ?? expectedReferencesRevision;
            setDraftRevision(saved.revision);
            savedComposer.current = composer;
            setDraftDirty(false);
          }
        }
        request = {
          sessionId, content: question, requestId: crypto.randomUUID(), expectedDraftRevision, fromComposer,
          expectedReferencesRevision: fromComposer ? expectedReferencesRevision : undefined,
          referenceSelection: await prepareReferenceSelection(sessionId, referenceSelection),
        };
        attempted.current = request;
      }
      const reply = await onSend(request.content, request.requestId, request.expectedDraftRevision,
        request.sourceReferences, request.expectedReferencesRevision, request.referenceSelection);
      if (reply) {
        attempted.current = undefined;
        setSubmissionState(undefined);
        localDraftEdited.current = true;
        if (request.fromComposer) {
          setComposer(reply.draft_state?.content || "");
          savedComposer.current = reply.draft_state?.content || "";
          setDraftRevision(reply.draft_state?.revision ?? request.expectedDraftRevision ?? draftRevision);
          setReferences(reply.draft_state?.references || []);
          setReferencesRevision(reply.draft_state?.references_revision ?? 0);
          setDraftDirty(false);
        }
        if (reply.run) watchRun?.(reply.run);
      } else setSubmissionState("uncertain");
    } catch (failure) {
      setReferencePlanCounter(value => value + 1);
      const rejected = failure instanceof ApiError && failure.status >= 400 && failure.status < 500;
      if (rejected) attempted.current = undefined;
      setSubmissionState(!rejected && attempted.current ? "uncertain" : undefined);
      if (failure instanceof ApiError && failure.status === 409 && ["REFERENCE_SET_CHANGED", "REFERENCE_CONFIRMATION_REQUIRED"].includes(failure.code))
        setReferenceRecovery({retryQuestion});
      setError(humanError(failure));
    } finally {
      setSending(false);
    }
  };

  const activeChatTurn = latestChatTurn(messages, session?.runs || []);
  const lastMessageId = messages.at(-1)?.id;
  useLayoutEffect(() => {
    const stream = messageScrollRef.current;
    if (lastMessageId && stream && atBottom.current) stream.scrollTo({top: stream.scrollHeight, behavior: "smooth"});
  }, [lastMessageId]);
  return (
    <Panel
      className="conversation-panel node-tutor-legacy"
      title={session ? session.session.title : "AI 导师"}
      actions={session && <Badge status={session.session.status} />}
    >

      {session ? (
        <>
          <div className="conversation-history">
          <ConversationTimeline messages={messages} scrollRef={messageScrollRef} />
          <div className="domain-messages" aria-live="polite" ref={messageScrollRef} onScroll={event => {
            const stream = event.currentTarget;
            atBottom.current = stream.scrollHeight - stream.clientHeight - stream.scrollTop < 64;
          }}>
            {messages.map((message) => (
              <article
                className={`domain-message ${message.role === "user" ? "message-user" : "message-assistant"}`}
                key={message.id}
                data-message-id={message.id}
                data-role={message.role}
              >
                <div className="domain-message-meta">
                  <strong>{message.role === "user" ? "你" : "AI 导师"}</strong>
                  <span>{time(message.created_at)}</span>
                </div>
                <ReferenceChips references={message.source_references || []} spaceId={session.session.space_id} />
                {message.future_context?.available === false && <p className="fine-print">此回答保留供历史查看；来源已失效或无法核实，将不用于后续请求。</p>}
                <div className="domain-message-body">
                  {message.role === "assistant" ? (
                    <Markdown>{message.content}</Markdown>
                  ) : (
                    <p className="pre-wrap">{message.content}</p>
                  )}
                </div>
                <MemoryConfirmation session={session.session} message={message} />
                {activeChatTurn.message?.id === message.id && activeChatTurn.run && (
                  <ChatRunStatus
                    run={activeChatTurn.run}
                    hasAssistantReply={activeChatTurn.hasAssistantReply}
                    canRetry={session.session.status === "active" && session.session.lifecycle_state !== "archived"}
                    retryQuestion={activeChatTurn.message.content}
                    onRetry={(question) => send(undefined, question)}
                  />
                )}
              </article>
            ))}
            {!messages.length && (
              <div className="session-empty">
                <span className="eyebrow">TUTOR / 当前节点已绑定</span>
                <h3>把问题留在你正在学习的位置</h3>
                <p>
                  导师会结合这个节点的目标、知识要点、学习状态和已确认记忆回应。
                </p>
              </div>
            )}
            {submissionState && (
              <ChatRunStatus
                submission={{
                  state: submissionState,
                  onRetry: () => {
                    const pending = attempted.current;
                    if (pending) return send(undefined, pending.content, true);
                  },
                }}
              />
            )}
            {!!session.runs.length && <details className="legacy-tutor-runs">
              <summary>最近运行</summary>
              <div className="row-actions">
                {session.runs.slice(0, 3).map(run => <button key={run.id} type="button" className="small-text" onClick={() => openRun(run.id)}>
                  查看运行 {run.kind} <Badge status={run.status} />
                </button>)}
              </div>
            </details>}
          </div>
          </div>
          <form className="composer-form" onSubmit={(event) => void send(event)}>
            <ReferenceChips references={references} onRemove={removeReference} disabled={binding || sending} />
            <ReferenceContext compact sessionId={sessionId} spaceId={session.session.space_id} refreshKey={`${draftRevision}:${referencesRevision}:${messages.length}:${referencePlanCounter}`}
              disabled={!canEdit} onSelection={setReferenceSelection} onConfirmationRequired={setRequiresConfirmation} />
            <div className="composer-footer node-tutor-composer">
            <div className="discussion-capsule">
              <DiscussionTextarea
                aria-label="给当前导师留言"
                inputRef={composerRef}
                value={composer}
                disabled={!canEdit}
                onEnter={() => {if (!requiresConfirmation || referenceSelection?.reference_plan_token) void send();}}
                onChange={(event) => {
                  localDraftEdited.current = true;
                  setComposer(event.target.value);
                  setDraftDirty(true);
                }}
                placeholder={`关于「${nodeTitle}」，你哪里还不理解？也可以直接输入 ?`}
              />
              <button
                type="submit"
                className="primary discussion-send"
                aria-label="发送"
                title="发送"
                disabled={!canEdit || !composer.trim() || (requiresConfirmation && !referenceSelection?.reference_plan_token)}
              >
                <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 19V5m-6 6 6-6 6 6" />
                </svg>
              </button>
            </div>
            <span className="fine-print">{draftDirty ? "草稿保存中…" : "草稿会保存在当前 Session"}</span>
            </div>
            {!draftLoaded && error && <button type="button" onClick={() => {
              setError(""); setDraftLoadCounter(value => value + 1);
            }}>重新读取草稿</button>}
            {referenceRecovery && referenceSelection && !requiresConfirmation && <button type="button" className="quiet"
              disabled={!canEdit} onClick={() => void send(undefined, referenceRecovery.retryQuestion, false, true)}>同步最新引用并重发</button>}
            {referenceRecovery?.retryQuestion && <button type="button" className="quiet" disabled={!canEdit} onClick={() => {
              const question = referenceRecovery.retryQuestion!;
              if (composer.trim() && composer.trim() !== question && !window.confirm("用原问题替换当前输入，重新核对引用？")) return;
              localDraftEdited.current = true; setComposer(question); setDraftDirty(true); setReferenceRecovery(undefined);
              composerRef.current?.focus();
            }}>将原问题放回输入框</button>}
            {session.session.status !== "active" && (
              <p className="fine-print">
                Session 当前为「{session.session.status}
                」，恢复后才能继续提问。
              </p>
            )}
            {session.session.lifecycle_state === "archived" ? <p className="fine-print">此会话已归档，只读查看。请先在设置与用量 → 历史与运行记录中恢复归档。</p> : session.session.status === "paused" && onStartDiscussion && <button type="button" onClick={onStartDiscussion}>继续节点讨论</button>}
          </form>
        </>
      ) : (
        <><p className="muted" role="status">{binding ? "正在读取这个节点的 Session…" : "此节点尚无讨论。打开或刷新页面不会自动建立会话。"}</p>
        {!binding && onStartDiscussion && <button onClick={onStartDiscussion}>开始节点讨论</button>}</>
      )}

      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </Panel>
  );
}
