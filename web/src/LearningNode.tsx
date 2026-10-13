import { useEffect, useRef, useState, type FormEvent } from "react";
import { domainApi } from "./domainApi";
import { Markdown } from "./Markdown";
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
import type { Run, RuntimeStatus } from "./types";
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
    selectExercise: (id: string) => void;
    /** Opening with a node pre-binds the practice this view will create. */
    openExercise: (id: string, node?: GraphNode) => void;
    onSend: (
      content: string,
      requestId: string,
      expectedDraftRevision: number,
    ) => Promise<{
      message: SessionMessage;
      run: Run | null;
      draft_cleared?: boolean;
      draft_state?: Draft;
    } | undefined>;
    onLeave: () => void;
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
    executionEnabled,
    selectExercise,
    openExercise,
    onSend,
    onLeave,
    onChanged,
  } = props;
  const [mastery, setMastery] = useState<MasteryDetail>();
  const [practices, setPractices] = useState<Practice[]>([]);
  const [localError, setLocalError] = useState("");
  const [level, setLevel] = useState<MasteryLevel>(node.mastery.level);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const scope = projectMasteryScope(projectId);

  useEffect(() => {
    let active = true;
    setLocalError("");
    Promise.all([
      domainApi.mastery(node.node_id, node.node_revision_id, scope),
      domainApi.spaceOverview(spaceId),
    ])
      .then(([detail, space]) => {
        if (!active) return;
        setMastery(detail);
        setLevel(detail.state.level);
        setNotes(String(detail.assessments[0]?.findings?.notes || ""));
        setPractices(
          space.practices.filter(
            (item) => item.node_revision_id === node.node_revision_id,
          ),
        );
      })
      .catch((failure) => {
        if (active) setLocalError(humanError(failure));
      });
    return () => {
      active = false;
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
      onChanged();
    } catch (failure) {
      setLocalError(humanError(failure));
    } finally {
      setSaving(false);
    }
  };

  const latest = mastery?.assessments[0];

  return (
    <div className="learning-node-layout">
      <Panel
        title="当前节点目标"
        className="node-goal"
        actions={
          <button className="quiet" onClick={onLeave}>
            返回能力地图
          </button>
        }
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

      <NodeTutorPane
        nodeTitle={node.title}
        session={session}
        messages={messages}
        binding={binding}
        busy={busy}
        openRun={openRun}
        onSend={onSend}
      />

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

      <Panel title="在练习中应用" className="node-practice">
        <div className="node-content">
          {practices.length ? (
            <div className="record-list">
              {practices.map((practice) => (
                <button
                  key={practice.id}
                  className="record-button"
                  aria-label={practice.title}
                  onClick={() => {
                    selectExercise(practice.id);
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
              <button
                onClick={() => {
                  selectExercise("");
                  openExercise("", node);
                }}
              >
                创建节点练习
              </button>
            </>
          )}
          <p className="fine-print">
            {executionEnabled
              ? "练习会在本机沙箱中运行测试。"
              : "本机沙箱未就绪，练习运行已停用。"}
          </p>
        </div>
      </Panel>
    </div>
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
  onSend,
}: {
  nodeTitle: string;
  session?: SessionDetail;
  messages: SessionMessage[];
  binding: boolean;
  busy: boolean;
  openRun: (run: Run | string) => void;
  onSend: (
    content: string,
    requestId: string,
    expectedDraftRevision: number,
  ) => Promise<{
    message: SessionMessage;
    run: Run | null;
    draft_cleared?: boolean;
    draft_state?: Draft;
  } | undefined>;
}) {
  const sessionId = session?.session.id || "";
  const [composer, setComposer] = useState("");
  const [draftRevision, setDraftRevision] = useState(0);
  const [draftDirty, setDraftDirty] = useState(false);
  const localDraftEdited = useRef(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!sessionId) return;
    localDraftEdited.current = false;
    let active = true;
    domainApi
      .draft(sessionId, "message_composer", "default")
      .then((draft) => {
        if (!active || localDraftEdited.current) return;
        setComposer(draft.content);
        setDraftRevision(draft.revision);
        setDraftDirty(false);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId || !draftDirty) return;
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
        setError(humanError(failure));
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [sessionId, composer, draftDirty, draftRevision]);

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!session || sending || busy || !composer.trim()) return;
    setSending(true);
    setError("");
    try {
      let expectedRevision = draftRevision;
      if (draftDirty) {
        const saved = await domainApi.saveDraft(
          sessionId,
          "message_composer",
          "default",
          composer,
          draftRevision,
        );
        expectedRevision = saved.revision;
        setDraftRevision(saved.revision);
        setDraftDirty(false);
      }
      const reply = await onSend(
        composer.trim(),
        crypto.randomUUID(),
        expectedRevision,
      );
      if (reply) {
        localDraftEdited.current = true;
        setComposer(reply.draft_state?.content || "");
        setDraftRevision(reply.draft_state?.revision ?? expectedRevision);
        setDraftDirty(false);
        if (reply.run) openRun(reply.run);
      }
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setSending(false);
    }
  };

  return (
    <Panel
      className="conversation-panel"
      title={session ? session.session.title : "AI 导师"}
      actions={session && <Badge status={session.session.status} />}
    >
      {session ? (
        <>
          <div className="session-context">
            <span>当前焦点</span>
            <strong>{nodeTitle}</strong>
          </div>
          <div className="domain-messages" aria-live="polite">
            {messages.map((message) => (
              <article
                className={`domain-message ${message.role === "user" ? "message-user" : "message-assistant"}`}
                key={message.id}
              >
                <div className="domain-message-meta">
                  <strong>{message.role === "user" ? "你" : "AI 导师"}</strong>
                  <span>{time(message.created_at)}</span>
                </div>
                <div className="domain-message-body">
                  {message.role === "assistant" ? (
                    <Markdown>{message.content}</Markdown>
                  ) : (
                    <p className="pre-wrap">{message.content}</p>
                  )}
                </div>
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
          </div>
          <form className="composer-form" onSubmit={(event) => void send(event)}>
            <Field label="给当前导师留言">
              <textarea
                rows={3}
                value={composer}
                disabled={sending}
                onChange={(event) => {
                  localDraftEdited.current = true;
                  setComposer(event.target.value);
                  setDraftDirty(true);
                }}
                placeholder={`关于「${nodeTitle}」，你哪里还不理解？也可以直接输入 ?`}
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
                  sending ||
                  !composer.trim() ||
                  session.session.status !== "active"
                }
              >
                发送
              </button>
            </div>
            {session.session.status !== "active" && (
              <p className="fine-print">
                Session 当前为「{session.session.status}
                」，恢复后才能继续提问。
              </p>
            )}
          </form>
        </>
      ) : (
        <p className="muted" role="status">
          {binding ? "正在为这个节点建立 Session…" : "正在读取这个节点的 Session…"}
        </p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {!!session?.runs.length && (
        <div className="row-actions">
          {session.runs.slice(0, 3).map((run) => (
            <button
              key={run.id}
              className="small-text"
              onClick={() => openRun(run.id)}
            >
              查看运行 {run.kind} <Badge status={run.status} />
            </button>
          ))}
        </div>
      )}
    </Panel>
  );
}
