import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { domainApi } from "./domainApi";
import { ConversationTimeline } from "./ConversationTimeline";
import { ChatRunStatus, latestChatTurn } from "./ChatRunStatus";
import { Markdown } from "./Markdown";
import { humanError } from "./ui";
import type { Draft, SessionDetail, SessionMessage } from "./domainTypes";
import type { Run } from "./types";
import { learningPlanningApi as planningApi } from "./learningPlanningApi";
import { versionToDraft, type PlanDraft, type PlanningState, type PlanningVersion } from "./learningPlanningTypes";
import "./learningPlanner.css";

interface Props {
  graphId: string;
  initialSessionId?: string;
  initialVersionId?: string;
  onChanged?: () => void | Promise<void>;
  onRun?: (run: Run) => void;
  onDirtyChange?: (dirty: boolean) => void;
}

const emptyDraft = (): PlanDraft => ({ goal: "", nodes: [], edges: [] });
const terminal = new Set(["succeeded", "failed", "cancelled", "interrupted"]);

/** Planning is one existing Session and immutable graph versions, never chat-parsed state. */
export function LearningPlanner({ graphId, initialSessionId, initialVersionId, onChanged, onRun, onDirtyChange }: Props) {
  const [state, setState] = useState<PlanningState>();
  const [versions, setVersions] = useState<PlanningVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<PlanDraft>(emptyDraft);
  const [savedDraft, setSavedDraft] = useState("");
  const [sessionId, setSessionId] = useState(initialSessionId ?? "");
  const [detail, setDetail] = useState<SessionDetail>();
  const [messages, setMessages] = useState<SessionMessage[]>([]);
  const [composer, setComposer] = useState("");
  const [remoteDraft, setRemoteDraft] = useState<Draft>();
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [generation, setGeneration] = useState<Run>();
  const [notice, setNotice] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const editCounter = useRef(0);
  const scopeKey = JSON.stringify([graphId, initialSessionId ?? null, initialVersionId ?? null]);
  const ownerRef = useRef({ key: scopeKey, alive: true });
  if (ownerRef.current.key !== scopeKey) {
    ownerRef.current.alive = false;
    ownerRef.current = { key: scopeKey, alive: true };
    editCounter.current += 1;
  }
  const owner = ownerRef.current;
  const stateOwner = useRef<typeof owner | null>(null);
  const isCurrent = () => owner.alive && ownerRef.current === owner;
  const scope = useRef(graphId);
  const sessionScope = useRef(sessionId);
  sessionScope.current = sessionId;
  const pendingRequests = useRef(new Map<string, string>());
  const composerRef = useRef(composer);
  composerRef.current = composer;
  const dirty = savedDraft !== "" && JSON.stringify(draft) !== savedDraft;
  const composerDirty = composer !== (remoteDraft?.content ?? "");
  const membershipReady = stateOwner.current === owner && Boolean(state);
  const belongs = membershipReady && Boolean(state?.sessions.some(item => item.session.id === sessionId));
  const readOnly = !belongs || !state?.workspace || !detail || detail.session.status !== "active" ||
    (detail.session.lifecycle_state ?? "active") !== "active" || sessionId !== state.workspace.session_id;
  const selected = versions.find(version => version.id === selectedId) ??
    (state?.candidate?.id === selectedId ? state.candidate : null);

  function requestId(operation: string, body: unknown) {
    const key = JSON.stringify([graphId, operation, body]);
    let value = pendingRequests.current.get(key);
    if (!value) { value = crypto.randomUUID(); pendingRequests.current.set(key, value); }
    return value;
  }

  function edit(next: PlanDraft) { editCounter.current += 1; setDraft(next); }

  function adopt(value: PlanningState, replaceDraft = true) {
    if (!isCurrent() || scope.current !== graphId) return;
    stateOwner.current = owner;
    setState(value);
    if (replaceDraft) {
      const next = versionToDraft(value.candidate);
      setSelectedId(value.candidate?.id ?? null);
      setDraft(next);
      setSavedDraft(JSON.stringify(next));
    }
    setSessionId(previous => previous || initialSessionId || value.session?.id || "");
  }

  async function reload(replaceDraft = false) {
    if (!isCurrent()) return;
    const currentGraph = graphId;
    const counter = editCounter.current;
    const [value, allVersions] = await Promise.all([planningApi.get(graphId), domainApi.graphVersions(graphId)]);
    if (!isCurrent() || scope.current !== currentGraph) return;
    adopt(value, replaceDraft && editCounter.current === counter);
    setVersions(allVersions as PlanningVersion[]);
    return value;
  }

  async function perform(action: () => Promise<void>) {
    if (busy || !isCurrent()) return;
    setBusy(true); setError(""); setNotice("");
    try { await action(); } catch (reason) { if (isCurrent()) setError(humanError(reason)); }
    finally { if (isCurrent()) setBusy(false); }
  }

  useEffect(() => {
    owner.alive = true;
    scope.current = graphId;
    stateOwner.current = null;
    editCounter.current += 1;
    const controller = new AbortController();
    setState(undefined); setVersions([]); setSelectedId(null); setDraft(emptyDraft()); setSavedDraft("");
    setDetail(undefined); setMessages([]); setComposer(""); setRemoteDraft(undefined);
    setSessionId(initialSessionId ?? ""); setError(""); setGeneration(undefined); setFeedback(""); setBusy(false);
    pendingRequests.current.clear();
    Promise.all([planningApi.get(graphId, controller.signal), domainApi.graphVersions(graphId, controller.signal)])
      .then(([value, allVersions]) => {
        if (controller.signal.aborted || !isCurrent()) return;
        adopt(value); setVersions(allVersions as PlanningVersion[]);
        if (initialVersionId) {
          const version = (allVersions as PlanningVersion[]).find(item => item.id === initialVersionId) ?? null;
          const initial = versionToDraft(version);
          setSelectedId(version?.id ?? null); setDraft(initial); setSavedDraft(JSON.stringify(initial));
          if (!version) setNotice("原候选版本已不可读，未替换为其他版本。");
        }
      }).catch(reason => { if (!controller.signal.aborted && isCurrent()) setError(humanError(reason)); });
    return () => { controller.abort(); owner.alive = false; };
    // The planning scope resets only when the graph or requested historical Session changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphId, initialSessionId, initialVersionId]);

  useEffect(() => {
    const controller = new AbortController();
    setDetail(undefined); setMessages([]); setComposer(""); setRemoteDraft(undefined);
    if (!sessionId || !membershipReady) return () => controller.abort();
    if (!belongs) {
      setError("请求的讨论不属于当前路线；未读取其正文，也未回退到其他讨论。");
      return () => controller.abort();
    }
    Promise.all([domainApi.session(sessionId, controller.signal), domainApi.messages(sessionId, controller.signal),
      domainApi.draft(sessionId, "message_composer", "default", controller.signal)])
      .then(([next, nextMessages, nextDraft]) => {
        if (controller.signal.aborted || !isCurrent() || sessionScope.current !== sessionId) return;
        setDetail(next); setMessages(nextMessages); setRemoteDraft(nextDraft); setComposer(nextDraft.content);
        setGeneration(next.runs.find(run => run.kind === "graph_generate" && !terminal.has(run.status)));
      }).catch(reason => { if (!controller.signal.aborted && isCurrent()) setError(humanError(reason)); });
    return () => controller.abort();
    // Membership is a boolean gate, so unrelated planning refreshes cannot clear a composer's new edits.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, scopeKey, membershipReady, belongs]);

  useEffect(() => {
    onDirtyChange?.(dirty || composerDirty || Boolean(feedback.trim()));
    const protect = (event: BeforeUnloadEvent) => {
      if (dirty || composerDirty || feedback.trim()) { event.preventDefault(); event.returnValue = ""; }
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [dirty, composerDirty, feedback, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);

  const pendingChat = detail?.runs.some(run => run.kind === "chat" && !terminal.has(run.status));
  const pendingGeneration = generation && !terminal.has(generation.status);
  useEffect(() => {
    if (!sessionId || !belongs || (!pendingChat && !pendingGeneration)) return;
    let cancelled = false;
    let fetching = false;
    const timer = window.setInterval(async () => {
      if (fetching) return;
      fetching = true;
      try {
        const [next, nextMessages, nextRun] = await Promise.all([
          domainApi.session(sessionId), domainApi.messages(sessionId),
          pendingGeneration ? api.run(generation!.id) : Promise.resolve(undefined),
        ]);
        if (cancelled || !isCurrent() || sessionScope.current !== sessionId) return;
        setDetail(next); setMessages(nextMessages);
        if (nextRun) {
          setGeneration(nextRun);
          if (terminal.has(nextRun.status)) {
            await reload(!dirty);
            if (cancelled || !isCurrent()) return;
            if (nextRun.status === "succeeded") setNotice(dirty ? "AI 候选已保存；本地编辑保留，可手动选择新候选。" : "AI 候选已保存，请预览后明确确认。");
          }
        }
      } catch (reason) { if (!cancelled && isCurrent()) setError(humanError(reason)); }
      finally { fetching = false; }
    }, 1200);
    return () => { cancelled = true; window.clearInterval(timer); };
    // Polling observes server Run state; it never generates or resumes work.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, scopeKey, belongs, pendingChat, pendingGeneration, generation?.id, dirty]);

  async function begin(newSession = false) {
    if ((dirty || composerDirty || feedback.trim()) && !window.confirm("本地修改尚未保存。放弃这些修改并开始讨论？")) return;
    const revision = state?.workspace?.revision ?? 0;
    const value = await planningApi.start(graphId, revision, requestId("start", [revision, newSession]), newSession);
    if (!isCurrent() || scope.current !== graphId) return;
    adopt(value); setSessionId(value.session!.id); setFeedback("");
    await reload(true);
  }

  async function save() {
    if (!state?.workspace) return;
    const counter = editCounter.current;
    const value = await planningApi.save(graphId, state.workspace.revision, selectedId,
      requestId("save", [state.workspace.revision, selectedId, draft]), draft);
    if (!isCurrent()) return;
    adopt(value, editCounter.current === counter);
    await reload(false);
    if (isCurrent()) setNotice("已保存新候选；当前启用地图保持，确认后才切换。");
  }

  async function saveComposer() {
    if (!sessionId || !remoteDraft) return;
    const content = composerRef.current;
    const next = await domainApi.saveDraft(sessionId, "message_composer", "default", content, remoteDraft.revision);
    if (isCurrent() && scope.current === graphId && sessionScope.current === sessionId) setRemoteDraft(next);
    return next;
  }

  async function send() {
    if (!detail || !composer.trim()) return;
    const content = composerRef.current;
    const saved = composerDirty ? await saveComposer() : remoteDraft;
    if (!isCurrent() || sessionScope.current !== sessionId) return;
    const result = await domainApi.send(detail.session, content,
      requestId("chat", [sessionId, detail.session.revision, content]), saved?.revision);
    if (!isCurrent() || scope.current !== graphId || sessionScope.current !== sessionId) return;
    setRemoteDraft(result.draft_state);
    if (composerRef.current === content && result.draft_cleared) setComposer("");
    const [next, nextMessages] = await Promise.all([domainApi.session(sessionId), domainApi.messages(sessionId)]);
    if (!isCurrent() || scope.current !== graphId || sessionScope.current !== sessionId) return;
    setDetail(next); setMessages(nextMessages); onRun?.(result.run);
  }

  function selectVersion(id: string) {
    if (dirty && !window.confirm("本地候选尚未保存。放弃编辑并预览所选版本？")) return;
    const version = versions.find(value => value.id === id) ?? null;
    const next = versionToDraft(version);
    setSelectedId(id || null); setDraft(next); setSavedDraft(JSON.stringify(next)); editCounter.current += 1;
  }

  const baseNodes = new Map(state?.active_version?.nodes.map(node => [node.node_id, node]));
  const added = draft.nodes.filter(node => !node.node_id || !baseNodes.has(node.node_id)).length;
  const changed = draft.nodes.filter(node => {
    const base = node.node_id ? baseNodes.get(node.node_id) : undefined;
    return base && (base.title !== node.title || base.objective !== node.objective ||
      JSON.stringify(base.knowledge_points) !== JSON.stringify(node.knowledge_points));
  }).length;
  const removed = [...baseNodes.keys()].filter(id => !draft.nodes.some(node => node.node_id === id)).length;
  const turn = latestChatTurn(messages, detail?.runs ?? []);

  if (stateOwner.current !== owner) return <section className="learning-planner" aria-label="路线共创">
    <h2>路线共创</h2>{error ? <p role="alert">{error}</p> : <p>正在读取规划状态…</p>}
  </section>;

  return <section className="learning-planner" aria-label="路线共创">
    <header className="planner-heading"><div><h2>路线共创</h2><p>先讨论，再预览和修改；明确确认后才启用路线。</p></div>
      <div className="button-row"><button disabled={busy} onClick={() => void perform(() => reload(false).then(() => undefined))}>刷新状态（保留编辑）</button>
        {state?.workspace && <button disabled={busy} onClick={() => void perform(() => begin(true))}>开始新一轮讨论</button>}</div>
    </header>
    {error && <div role="alert" className="error">{error}<p>本地编辑仍保留。可刷新状态后继续保存，或选择服务器版本重新读取。</p></div>}
    {notice && <p role="status">{notice}</p>}
    {!state ? <p>正在读取规划状态…</p> : !state.workspace ? <div className="empty"><p>当前主题尚未开始路线讨论。</p>
      <button className="primary" disabled={busy} onClick={() => void perform(() => begin())}>开始路线讨论</button></div> : <div className="planner-columns">
      <section className="planner-discussion" aria-label="路线讨论">
        <label>讨论记录<select aria-label="规划讨论记录" value={sessionId} onChange={event => {
          if (composerDirty && !window.confirm("讨论输入尚未保存，放弃后切换？")) return;
          setSessionId(event.target.value);
        }}>{state.sessions.map(item => <option key={item.session.id} value={item.session.id}>{item.session.title} · {item.session.status}{item.session.id === state.workspace?.session_id ? " · 当前" : " · 历史"}</option>)}</select></label>
        {readOnly && <p className="muted">此讨论只读。暂停讨论可显式继续，已完成讨论可开始新一轮。</p>}
        {detail?.session.status === "paused" && sessionId === state.workspace.session_id &&
          (detail.session.lifecycle_state ?? "active") === "active" && <button disabled={busy} onClick={() => void perform(async () => {
            const resumed = await domainApi.resumeSession(detail.session);
            if (!isCurrent() || sessionScope.current !== sessionId) return;
            setDetail(resumed); await reload(false);
          })}>继续当前讨论</button>}
        <div className="conversation-shell planner-conversation"><ConversationTimeline messages={messages} scrollRef={scrollRef} />
          <div className="planner-messages" ref={scrollRef}>{messages.length ? messages.map(message => <article key={message.id} data-message-id={message.id} className={`message ${message.role}`}>
            <strong>{message.role === "user" ? "你" : "AI"}</strong><Markdown>{message.content}</Markdown></article>) : <p className="muted">说明你的基础、用途与时间；讨论不会自动生成地图。</p>}</div></div>
        <ChatRunStatus run={turn.run} hasAssistantReply={turn.hasAssistantReply} />
        <label>讨论输入<textarea aria-label="路线讨论输入" value={composer} disabled={readOnly} maxLength={100000} onChange={event => setComposer(event.target.value)} /></label>
        <div className="button-row"><button disabled={busy || readOnly || !composerDirty} onClick={() => void perform(async () => { await saveComposer(); if (isCurrent()) setNotice("讨论输入已保存。"); })}>保存讨论输入</button>
          <button className="primary" disabled={busy || readOnly || !composer.trim() || pendingChat} onClick={() => void perform(send)}>发送讨论</button></div>
      </section>
      <section className="planner-candidate" aria-label="候选路线编辑">
        <div className="button-row"><label>版本预览<select aria-label="路线版本预览" value={selectedId ?? ""} onChange={event => selectVersion(event.target.value)}>
          <option value="">空白候选</option>{versions.map(version => <option key={version.id} value={version.id}>v{version.version} · {version.status}{version.id === state.workspace?.candidate_version_id ? " · 当前候选" : ""}</option>)}</select></label>
          <span>工作区 revision {state.workspace.revision}</span>{dirty && <span className="badge">未保存编辑</span>}</div>
        {selected && <p className="muted">预览 v{selected.version} · {selected.status}；预览不会切换当前候选指针。{selected.goal === null && " 历史目标未保存。"}</p>}
        <label>候选目标<textarea aria-label="候选目标" disabled={readOnly} maxLength={20000} value={draft.goal} onChange={event => edit({ ...draft, goal: event.target.value })} /></label>
        <div className="planner-node-list">{draft.nodes.map((node, index) => <fieldset key={node.client_key} disabled={readOnly}>
          <legend>节点 {index + 1}</legend><label>标题<input aria-label={`节点 ${index + 1} 标题`} maxLength={200} value={node.title} onChange={event => edit({ ...draft, nodes: draft.nodes.map((value, i) => i === index ? { ...value, title: event.target.value } : value) })} /></label>
          <label>学习目标<textarea aria-label={`节点 ${index + 1} 目标`} maxLength={20000} value={node.objective} onChange={event => edit({ ...draft, nodes: draft.nodes.map((value, i) => i === index ? { ...value, objective: event.target.value } : value) })} /></label>
          <label>知识点（每行一项）<textarea aria-label={`节点 ${index + 1} 知识点`} value={node.knowledge_points.join("\n")} onChange={event => edit({ ...draft, nodes: draft.nodes.map((value, i) => i === index ? { ...value, knowledge_points: event.target.value.split("\n") } : value) })} /></label>
          <div className="button-row"><button disabled={index === 0} onClick={() => {
            const nodes = [...draft.nodes]; [nodes[index - 1], nodes[index]] = [nodes[index], nodes[index - 1]]; edit({ ...draft, nodes });
          }}>上移节点 {index + 1}</button><button onClick={() => edit({ ...draft, nodes: draft.nodes.filter((_, i) => i !== index),
            edges: draft.edges.filter(edge => edge.source_key !== node.client_key && edge.target_key !== node.client_key) })}>删除节点 {index + 1}</button></div>
        </fieldset>)}</div>
        <button disabled={busy || readOnly || draft.nodes.length >= 200} onClick={() => edit({ ...draft, nodes: [...draft.nodes,
          { client_key: crypto.randomUUID(), node_id: null, title: "新节点", objective: "", knowledge_points: [] }] })}>添加节点</button>
        <details className="planner-relations"><summary>关系编辑（{draft.edges.length}）</summary>{draft.edges.map((edge, index) => <div className="planner-edge" key={index}>
          <select aria-label={`关系 ${index + 1} 起点`} disabled={readOnly} value={edge.source_key} onChange={event => edit({ ...draft, edges: draft.edges.map((value, i) => i === index ? { ...value, source_key: event.target.value } : value) })}>{draft.nodes.map(node => <option key={node.client_key} value={node.client_key}>{node.title}</option>)}</select>
          <select aria-label={`关系 ${index + 1} 类型`} disabled={readOnly} value={edge.kind} onChange={event => edit({ ...draft, edges: draft.edges.map((value, i) => i === index ? { ...value, kind: event.target.value as "contains" | "prerequisite" } : value) })}><option value="contains">包含</option><option value="prerequisite">前置</option></select>
          <select aria-label={`关系 ${index + 1} 终点`} disabled={readOnly} value={edge.target_key} onChange={event => edit({ ...draft, edges: draft.edges.map((value, i) => i === index ? { ...value, target_key: event.target.value } : value) })}>{draft.nodes.map(node => <option key={node.client_key} value={node.client_key}>{node.title}</option>)}</select>
          <button disabled={readOnly} onClick={() => edit({ ...draft, edges: draft.edges.filter((_, i) => i !== index) })}>删除关系 {index + 1}</button></div>)}
          <button disabled={readOnly || draft.nodes.length < 2 || draft.edges.length >= 500} onClick={() => edit({ ...draft, edges: [...draft.edges, { source_key: draft.nodes[0].client_key, target_key: draft.nodes[1].client_key, kind: "prerequisite" }] })}>添加关系</button></details>
        <details className="planner-diff"><summary>与启用路线对比：新增 {added}、修改 {changed}、移除 {removed}</summary>
          <p>启用目标：{state.active_version?.goal ?? "历史目标未保存"}</p><p>候选目标：{draft.goal || "未填写"}</p>
          <div className="planner-diff-columns"><div><h4>当前启用路线</h4>{state.active_version?.nodes.map(node => <article key={node.node_id}><strong>{node.title}</strong><p>{node.objective}</p><p>{node.knowledge_points.join("、")}</p></article>) ?? <p>尚无启用路线</p>}</div>
            <div><h4>候选路线</h4>{draft.nodes.map(node => <article key={node.client_key}><strong>{node.title}</strong><p>{node.objective}</p><p>{node.knowledge_points.join("、")}</p></article>)}</div></div>
          <p>启用关系 {state.active_version?.edges.length ?? 0} 条；候选关系 {draft.edges.length} 条。移除节点仅影响新候选，旧历史仍保留。</p></details>
        <div className="button-row"><button className="primary" disabled={busy || readOnly || !draft.goal.trim() || !draft.nodes.length} onClick={() => void perform(save)}>保存为新候选</button>
          <button disabled={busy || !selected} onClick={() => { if (!dirty || window.confirm("放弃编辑并重新读取此版本？")) selectVersion(selectedId ?? ""); }}>重新读取所选版本</button></div>
        <label>给 AI 的路线修改意见<textarea aria-label="路线修改意见" maxLength={20000} value={feedback} disabled={readOnly} onChange={event => setFeedback(event.target.value)} /></label>
        <button disabled={busy || readOnly || dirty || !feedback.trim() || Boolean(pendingGeneration)} onClick={() => void perform(async () => {
          const run = await planningApi.generate(graphId, state.workspace!.revision, selectedId, feedback,
            requestId("generate", [state.workspace!.revision, selectedId, feedback]));
          if (!isCurrent()) return;
          setGeneration(run); setFeedback(""); onRun?.(run);
        })}>请求 AI 生成或修订候选</button>
        {dirty && <p className="muted">先保存手工修改，AI 才能依据这份候选继续调整。</p>}
        {generation && <div><ChatRunStatus run={generation} /><button onClick={() => onRun?.(generation)}>查看路线生成记录</button></div>}
        <div className="button-row planner-decision"><button className="primary" disabled={busy || readOnly || dirty || !selected || selected.status !== "draft" || selectedId !== state.workspace.candidate_version_id} onClick={() => void perform(async () => {
          if (!window.confirm("确认启用这份候选路线？旧版本和学习记录会保留。")) return;
          const value = await planningApi.decide(graphId, state.workspace!.revision, selectedId!, state.workspace!.base_active_version_id, "confirm");
          if (!isCurrent()) return;
          adopt(value); await reload(false);
          if (!isCurrent()) return;
          await onChanged?.(); if (isCurrent()) setNotice("候选路线已确认启用。");
        })}>确认启用候选</button><button disabled={busy || readOnly || dirty || !selected || selected.status !== "draft" || selectedId !== state.workspace.candidate_version_id} onClick={() => void perform(async () => {
          const value = await planningApi.decide(graphId, state.workspace!.revision, selectedId!, state.workspace!.base_active_version_id, "reject");
          if (!isCurrent()) return;
          adopt(value); await reload(false); if (isCurrent()) setNotice("候选已拒绝并保留只读预览；可显式保存新候选继续修改。");
        })}>拒绝此候选</button></div>
      </section>
    </div>}
  </section>;
}
