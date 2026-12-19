import {useCallback, useEffect, useLayoutEffect, useRef, useState} from "react";
import {createPortal} from "react-dom";
import {ApiError} from "../api";
import {ChatRunStatus, latestChatTurn} from "../ChatRunStatus";
import {domainApi} from "../domainApi";
import type {Draft, SessionDetail, SessionMessage} from "../domainTypes";
import type {Run} from "../types";
import {Markdown} from "../Markdown";
import {ReferenceChips} from "../materials/ReferenceChips";
import {prepareReferenceSelection, ReferenceContext, type ReferenceSelection} from "../materials/referenceContext";
import {MemoryConfirmation} from "../memory/MemoryConfirmation";
import {humanError, time} from "../ui";
import type {ActivityTarget} from "./activityApi";
import {DiscussionTextarea} from "./DiscussionComposer";
import {LearningHandoff} from "./LearningHandoff";
import type {HandoffTarget} from "./handoffApi";
import {useLearningActivity} from "./useLearningActivity";

function matchesNodeTarget(focus: SessionDetail["focus"] | undefined, target: HandoffTarget) {
  return focus?.kind === "node" && focus.graph_version_id === target.graph_version_id &&
    focus.node_id === target.node_id && focus.node_revision_id === target.node_revision_id;
}

export type ActivityController = ReturnType<typeof useLearningActivity>;
export function ActivityControls({activity, locked = false}: {activity: ActivityController; locked?: boolean}) {
  return <div className="activity-controls">
    {activity.loading ? <p role="status">正在读取活动讨论…</p> : <>
      <button type="button" disabled={locked || activity.busy || !activity.state?.legal_actions.includes("reuse_or_start")} onClick={() => void activity.act("reuse_or_start")}>{activity.state?.current_session_id ? "打开当前讨论" : "开始讨论"}</button>
      {activity.state?.activity && <button type="button" disabled={locked || activity.busy || !activity.state.legal_actions.includes("new_round")} onClick={() => void activity.act("new_round")}>开启新一轮</button>}
      {!!activity.state?.history.length && <label>讨论历史<select aria-label="查看活动讨论历史" value={activity.selected?.id || ""}
        disabled={locked || activity.busy} onChange={event => activity.setSelected(activity.state?.history.find(item => item.id === event.target.value))}>
        {activity.state.history.map(session => <option key={session.id} value={session.id}>{session.title} · {session.status}{session.id === activity.state?.current_session_id ? " · 当前" : ""}</option>)}
      </select></label>}
      {activity.selected && !activity.canSend && activity.selected.status !== "completed" && <button type="button" disabled={locked || activity.busy || !activity.selected.legal_actions?.includes("continue_existing")}
        onClick={() => void activity.act("continue_existing", activity.selected)}>继续此讨论</button>}
      {activity.selected && !activity.canSend && <p className="fine-print">正在只读查看历史；查看历史不会选择或恢复讨论。</p>}
    </>}
    {activity.error && <p role="alert">{activity.error}</p>}
  </div>;
}
export function LearningActivityPanel({spaceId, target, selectedSessionId, onSessionChange, enableHandoff, ...props}: {
  spaceId: string; target: ActivityTarget; title: string; watchRun?: (run: Run | string) => void;
  onWritableSession?: (sessionId?: string) => void;
  referenceDraftUpdate?: {sessionId: string; draft: Draft; focusTutor?: boolean};
  pageImageUpdate?: {sessionId: string; message: SessionMessage; run: Run | null};
  practice?: boolean;
  selectedSessionId?: string;
  onSessionChange?: (sessionId: string) => void;
  enableHandoff?: boolean;
  onHandoffSession?: (sessionId: string) => void;
  leaveGuard?: {current: () => boolean};
}) {
  const activity = useLearningActivity(spaceId, target, selectedSessionId);
  const initialized = useRef("");
  const selectionKey = JSON.stringify([spaceId, target, selectedSessionId]);
  useEffect(() => {
    if (!activity.state || activity.loading || initialized.current === selectionKey) return;
    if (selectedSessionId && activity.selected?.id !== selectedSessionId) {
      const session = activity.state.history.find(item => item.id === selectedSessionId);
      if (session) activity.setSelected(session);
      return;
    }
    initialized.current = selectionKey;
  }, [selectionKey, selectedSessionId, activity.state, activity.loading, activity.selected?.id]);
  useEffect(() => {
    // The lookup's default current Session is not a user history selection.
    if (initialized.current === selectionKey && activity.selected && activity.selected.id !== selectedSessionId)
      onSessionChange?.(activity.selected.id);
  }, [selectionKey, selectedSessionId, activity.selected?.id]);
  return <ActivityDiscussion {...props} spaceId={spaceId} activity={activity}
    nodeTarget={target.kind === "node" ? target : undefined} enableHandoff={enableHandoff} />;
}
export function ActivityDiscussion({activity, spaceId, title, watchRun, onWritableSession, referenceDraftUpdate, pageImageUpdate, leaveGuard, practice = false,
  nodeTarget, enableHandoff, onHandoffSession, practiceRefresh, practiceActionBusy}: {
  activity: ActivityController; spaceId: string; title: string; watchRun?: (run: Run | string) => void;
  onWritableSession?: (sessionId?: string) => void; practice?: boolean;
  referenceDraftUpdate?: {sessionId: string; draft: Draft; focusTutor?: boolean};
  pageImageUpdate?: {sessionId: string; message: SessionMessage; run: Run | null};
  leaveGuard?: {current: () => boolean};
  nodeTarget?: HandoffTarget;
  enableHandoff?: boolean;
  onHandoffSession?: (sessionId: string) => void;
  practiceRefresh?: {sessionId: string};
  practiceActionBusy?: boolean;
}) {
  const compact = Boolean(nodeTarget) && !practice;
  const sessionId = activity.selected?.id || "";
  const [detail, setDetail] = useState<SessionDetail>();
  const [messages, setMessages] = useState<SessionMessage[]>([]);
  const [draft, setDraft] = useState<Draft>();
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedText, setSavedText] = useState("");
  const [selection, setSelection] = useState<ReferenceSelection>();
  const [requiresConfirmation, setRequiresConfirmation] = useState(false);
  const [referenceRecovery, setReferenceRecovery] = useState<{retryQuestion?: string}>();
  const [planCounter, setPlanCounter] = useState(0);
  const [pendingSend, setPendingSend] = useState(false);
  const [handoffPending, setHandoffPending] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [menuHost, setMenuHost] = useState<HTMLDivElement | null>(null);
  const menu = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const stream = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const appliedReferenceUpdate = useRef<typeof referenceDraftUpdate>(undefined);
  const [readError, setReadError] = useState("");
  const messageRevision = useRef(0);
  const readDiscussion = useRef<() => Promise<void>>(undefined);
  const handoffBlocked = useRef(false);
  const onHandoffBlockingChange = useCallback((blocking: boolean) => {
    handoffBlocked.current = blocking; setHandoffPending(blocking);
  }, []);
  const input = useRef<HTMLTextAreaElement>(null);
  const epoch = useRef(0);
  const textRef = useRef(""); textRef.current = text;
  const localDrafts = useRef(new Map<string, string>());
  const savedDrafts = useRef(new Map<string, string>());
  const saveFlight = useRef<Promise<Draft> | undefined>(undefined);
  const attempted = useRef<{id: string; text: string; session: SessionDetail["session"]; activityRevision: number;
    fromComposer: boolean; draftRevision?: number; referencesRevision?: number; selection: ReferenceSelection} | undefined>(undefined);
  const sendingRef = useRef(false);
  const viewedDiscussion = detail?.session.id === sessionId ? detail.session : activity.selected;
  const historicalNode = nodeTarget && viewedDiscussion && !matchesNodeTarget(viewedDiscussion.current_focus, nodeTarget) &&
    viewedDiscussion.prior_activity_targets?.some(prior => matchesNodeTarget(prior, nodeTarget)) ? nodeTarget : undefined;
  const writable = activity.canSend && draft?.session_id === sessionId && detail?.session.id === sessionId &&
    detail.session.status === "active" &&
    detail.session.learning_activity_id === activity.state?.activity?.id && !activity.busy && !handoffPending && !historicalNode;
  const writableCallback = useRef(onWritableSession); writableCallback.current = onWritableSession;
  useEffect(() => {writableCallback.current?.(writable ? sessionId : undefined); return () => writableCallback.current?.(undefined);}, [sessionId, writable]);
  useEffect(() => {
    const ticket = ++epoch.current; let alive = true;
    setReadError(""); setDetail(undefined); setMessages([]); setDraft(undefined); setText(localDrafts.current.get(sessionId) || ""); setSavedText(""); setError(""); attempted.current = undefined; setPendingSend(false);
    setSelection(undefined); setRequiresConfirmation(false); setReferenceRecovery(undefined); atBottom.current = true;
    appliedReferenceUpdate.current = undefined;
    if (!sessionId) return;
    let controller: AbortController | undefined;
    let draftLoaded = false;
    let refreshPending = false;
    const read = async () => {
      if (controller) return;
      controller = new AbortController();
      const {signal} = controller;
      const deadline = window.setTimeout(() => controller?.abort(), 10000);
      const revision = messageRevision.current;
      try {
        const [next, rows, composer] = await Promise.all([
          domainApi.session(sessionId, signal),
          domainApi.messages(sessionId, signal),
          draftLoaded ? undefined : domainApi.draft(sessionId, "message_composer", "default", signal),
        ]);
        if (!alive || signal.aborted || ticket !== epoch.current) return;
        if (revision === messageRevision.current) {setDetail(next); setMessages(rows);}
        if (composer) {
          draftLoaded = true;
          savedDrafts.current.set(sessionId, composer.content);
          setDraft(composer); setText(localDrafts.current.get(sessionId) ?? composer.content); setSavedText(composer.content);
        }
        setReadError("");
      } catch (failure) {
        if (alive && ticket === epoch.current) setReadError(signal.aborted ? "读取讨论超时" : humanError(failure));
        controller.abort();
      } finally {
        window.clearTimeout(deadline);
        controller = undefined;
        if (alive && refreshPending) {refreshPending = false; void read();}
      }
    };
    readDiscussion.current = async () => {
      if (controller) refreshPending = true;
      else await read();
    };
    void read();
    const timer = window.setInterval(() => {
      void read();
      void activity.refresh(true).catch(() => undefined);
    }, 1800);
    return () => {
      alive = false; epoch.current++; controller?.abort(); readDiscussion.current = undefined; window.clearInterval(timer);
    };
  }, [sessionId]);
  useEffect(() => {
    if (practiceRefresh?.sessionId === sessionId) void readDiscussion.current?.();
  }, [practiceRefresh, sessionId]);
  useEffect(() => {
    if (!menuOpen) return;
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !menu.current?.contains(event.target)) setMenuOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.stopPropagation(); setMenuOpen(false); menuButton.current?.focus();
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape, {capture: true});
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape, {capture: true});
    };
  }, [menuOpen]);
  useEffect(() => {
    if (!pageImageUpdate || pageImageUpdate.sessionId !== sessionId) return;
    messageRevision.current++;
    setMessages(rows => rows.some(item => item.id === pageImageUpdate.message.id) ? rows : [...rows, pageImageUpdate.message]);
    if (pageImageUpdate.run) watchRun?.(pageImageUpdate.run);
  }, [pageImageUpdate, sessionId]);
  const draftLoaded = Boolean(draft);
  useEffect(() => {
    if (!referenceDraftUpdate || appliedReferenceUpdate.current === referenceDraftUpdate ||
        referenceDraftUpdate.sessionId !== sessionId || draft?.session_id !== sessionId ||
        (referenceDraftUpdate.focusTutor && !writable)) return;
    appliedReferenceUpdate.current = referenceDraftUpdate;
    const next = referenceDraftUpdate.draft;
    if ((next.references_revision || 0) < (draft.references_revision || 0)) return;
    setDraft(previous => previous ? {...previous, references: next.references, references_revision: next.references_revision} : previous);
    setPlanCounter(value => value + 1);
    if (referenceDraftUpdate.focusTutor && writable) {
      if (!textRef.current.trim() && !next.content.trim()) {localDrafts.current.set(sessionId, "请解释这段内容。"); setText("请解释这段内容。");}
      input.current?.focus();
    }
  }, [referenceDraftUpdate, sessionId, draftLoaded, writable]);
  const save = async (base = draft) => {
    const ticket = epoch.current;
    if (saveFlight.current) base = await saveFlight.current;
    if (!base || ticket !== epoch.current || !writable || textRef.current === base.content) return base;
    const content = textRef.current;
    const operation = domainApi.saveDraft(sessionId, "message_composer", "default", content, base.revision);
    saveFlight.current = operation; setSaving(true);
    try {
      const next = await operation;
      savedDrafts.current.set(sessionId, content);
      if (ticket === epoch.current) {
        setDraft(previous => (previous?.references_revision || 0) > (next.references_revision || 0)
          ? {...next, references: previous?.references, references_revision: previous?.references_revision} : next);
        setSavedText(content);
      }
      return next;
    }
    finally {saveFlight.current = undefined; setSaving(false);}
  };
  useEffect(() => {
    if (!writable || sending || pendingSend || text === savedText || !draft) return;
    const timer = window.setTimeout(() => {void save().catch(failure => setError(humanError(failure)));}, 650);
    return () => window.clearTimeout(timer);
  }, [text, savedText, draft?.revision, writable, sending, pendingSend]);
  const hasUnsavedDraft = () => textRef.current !== savedText || [...localDrafts.current].some(([id, value]) => value !== savedDrafts.current.get(id));
  useLayoutEffect(() => {
    if (!leaveGuard) return;
    leaveGuard.current = () => !sending && !pendingSend && !saveFlight.current && !handoffBlocked.current &&
      (!hasUnsavedDraft() || window.confirm("活动讨论草稿尚未保存，离开会放弃修改。确定继续吗？"));
    return () => {leaveGuard.current = () => true;};
  }, [leaveGuard, text, savedText, sending, pendingSend, saving]);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {if (hasUnsavedDraft() || sending || pendingSend || saveFlight.current || handoffBlocked.current) event.preventDefault();};
    window.addEventListener("beforeunload", protect); return () => window.removeEventListener("beforeunload", protect);
  }, [text, savedText, sending, pendingSend]);
  const send = async (retryQuestion?: string, syncReferences = false) => {
    const pending = attempted.current;
    const question = (retryQuestion ?? textRef.current).trim();
    if (!detail || !draft || !writable || sendingRef.current || (!pending && !question) || practice) return;
    if (pending?.fromComposer && pending.text !== question) {setError("上次消息结果未确认，请先用原问题确认提交。"); return;}
    sendingRef.current = true;
    setSending(true); setError(""); setReferenceRecovery(undefined);
    const ticket = epoch.current;
    try {
      if (!attempted.current) {
        const fromComposer = retryQuestion === undefined;
        const latestDraft = syncReferences ? await domainApi.draft(sessionId, "message_composer", "default") : draft;
        if (ticket !== epoch.current) return;
        if (syncReferences) {
          setDraft(latestDraft); setSavedText(latestDraft.content); savedDrafts.current.set(sessionId, latestDraft.content);
        }
        const saved = fromComposer ? await save(latestDraft) : undefined;
        const prepared = await prepareReferenceSelection(sessionId, selection);
        if (ticket !== epoch.current) return;
        attempted.current = {id: crypto.randomUUID(), text: question, session: detail.session, activityRevision: activity.state!.revision,
          fromComposer, draftRevision: fromComposer ? (saved?.revision ?? draft.revision) : undefined,
          referencesRevision: fromComposer ? (saved?.references_revision ?? latestDraft.references_revision) : undefined, selection: prepared};
      }
      const request = attempted.current;
      const reply = await domainApi.send(request.session, request.text, request.id, request.draftRevision, undefined, request.referencesRevision,
        {expected_activity_revision: request.activityRevision, ...request.selection});
      if (ticket !== epoch.current) return;
      messageRevision.current++;
      attempted.current = undefined; setPendingSend(false); setMessages(rows => rows.some(item => item.id === reply.message.id) ? rows : [...rows, reply.message]);
      if (request.fromComposer) {
        if (localDrafts.current.get(sessionId)?.trim() === request.text) localDrafts.current.set(sessionId, reply.draft_state?.content || "");
        savedDrafts.current.set(sessionId, reply.draft_state?.content || "");
        setText(current => current.trim() === request.text ? reply.draft_state?.content || "" : current); setSavedText(reply.draft_state?.content || "");
      }
      if (reply.draft_state) setDraft(reply.draft_state);
      if (reply.run) setDetail(current => current && ({...current, runs: [reply.run, ...current.runs.filter(run => run.id !== reply.run.id)]}));
      setPlanCounter(value => value + 1); watchRun?.(reply.run);
      try {
        const next = await domainApi.session(sessionId); if (ticket === epoch.current) setDetail(next);
      } catch (failure) {
        if (ticket === epoch.current) setError(`消息已提交；刷新讨论失败：${humanError(failure)}`);
      }
    } catch (failure) {
      if (ticket !== epoch.current) return;
      if (failure instanceof ApiError && failure.status < 500) {
        const retry = attempted.current?.fromComposer === false ? attempted.current.text : retryQuestion;
        attempted.current = undefined; setPendingSend(false); setPlanCounter(value => value + 1);
        void activity.refresh().catch(() => undefined);
        if (failure.status === 409 && ["REFERENCE_SET_CHANGED", "REFERENCE_CONFIRMATION_REQUIRED"].includes(failure.code))
          setReferenceRecovery({retryQuestion: retry});
      } else setPendingSend(Boolean(attempted.current));
      setError(humanError(failure));
    } finally {
      sendingRef.current = false;
      if (ticket === epoch.current) setSending(false);
    }
  };
  const visibleMessages = messages.filter(message => !historicalNode || matchesNodeTarget(message.context_snapshot?.focus, historicalNode));
  const lastMessageId = visibleMessages.at(-1)?.id;
  useLayoutEffect(() => {
    if (lastMessageId && stream.current && atBottom.current)
      stream.current.scrollTo({top: stream.current.scrollHeight, behavior: "smooth"});
  }, [sessionId, lastMessageId]);
  const latestTurn = latestChatTurn(visibleMessages, detail?.runs || []);
  const locked = sending || pendingSend || saving || handoffPending || practiceActionBusy;
  const canReuse = !locked && !activity.busy && activity.state?.legal_actions.includes("reuse_or_start");
  const canSend = writable && !sending && (pendingSend || Boolean(text.trim() && (!requiresConfirmation || selection?.reference_plan_token)));
  const startDiscussion = () => {setMenuOpen(false); void activity.act("reuse_or_start");};
  const draftReferences = <ReferenceChips references={draft?.references || []} spaceId={spaceId} disabled={!writable || sending || pendingSend} onRemove={async index => {
    if (!draft || !writable) return;
    try {
      const {referenceInput} = await import("../materials/references");
      const next = await domainApi.saveReferences(sessionId, (draft.references || []).filter((_, position) => position !== index).map(referenceInput), draft.references_revision || 0);
      setDraft(previous => previous ? {...previous, references: next.references, references_revision: next.references_revision} : previous);
      setPlanCounter(value => value + 1);
    } catch (failure) {setError(humanError(failure));}
  }} />;
  return <section className={`conversation-panel activity-discussion${compact ? " activity-discussion-compact" : ""}`} aria-label={`${title}讨论`}>
    {compact ? <header className="activity-discussion-header">
      <select aria-label="查看活动讨论历史" title={activity.selected?.title || title} value={activity.selected?.id || ""}
        disabled={locked || activity.busy || !activity.state?.history.length}
        onChange={event => activity.setSelected(activity.state?.history.find(item => item.id === event.target.value))}>
        {!activity.selected && <option value="" disabled>{activity.loading ? "正在读取讨论…" : title}</option>}
        {activity.state?.history.map(session => <option key={session.id} value={session.id}>
          {session.title} · {({active: "进行中", paused: "已暂停", completed: "已完成"} as Record<string, string>)[session.status] || session.status}
          {session.id === activity.state?.current_session_id ? " · 当前" : ""}
        </option>)}
      </select>
      <button type="button" className="activity-icon-button" aria-label="开启新一轮" title="开启新一轮"
        disabled={locked || activity.busy || !activity.state?.legal_actions.includes("new_round")} onClick={() => void activity.act("new_round")}>+</button>
      <div className="activity-discussion-menu" ref={menu}>
        <button type="button" ref={menuButton} className="activity-icon-button" aria-label="更多讨论操作" title="更多讨论操作"
          aria-expanded={menuOpen} onClick={() => setMenuOpen(value => !value)}>⋯</button>
        <div className="activity-discussion-actions" hidden={!menuOpen}>
          <button type="button" disabled={!canReuse} onClick={startDiscussion}>{activity.state?.current_session_id ? "打开当前讨论" : "开始讨论"}</button>
          {activity.selected && !activity.canSend && activity.selected.status !== "completed" &&
            <button type="button" disabled={locked || activity.busy || !activity.selected.legal_actions?.includes("continue_existing")}
              onClick={() => {setMenuOpen(false); void activity.act("continue_existing", activity.selected);}}>继续此讨论</button>}
          <div ref={setMenuHost} />
        </div>
      </div>
    </header> : <><h3>{title}</h3><ActivityControls activity={activity} locked={locked} /></>}
    <div className="domain-messages" aria-live="polite" ref={stream} onScroll={event => {
      const element = event.currentTarget;
      atBottom.current = element.scrollHeight - element.clientHeight - element.scrollTop < 64;
    }}>
    {enableHandoff && nodeTarget && !activity.loading && <LearningHandoff spaceId={spaceId} target={nodeTarget}
      preferredSessionId={activity.selected?.id} activity={activity.state}
      blocked={activity.busy || activity.hasPendingAction || sending || pendingSend || saving}
      renderActions={compact ? actions => menuHost && createPortal(actions, menuHost) : undefined}
      onPanelOpen={() => {setMenuOpen(false); stream.current?.scrollTo({top: 0});}}
      beforeSwitch={() => !saveFlight.current && (!hasUnsavedDraft() || window.confirm("当前讨论草稿尚未保存。继续切换讨论？"))}
      onBlockingChange={onHandoffBlockingChange} onRefreshActivity={() => void activity.refresh().catch(() => undefined)} onApply={result => {
        activity.applySelection(result);
        if (result.session) onHandoffSession?.(result.session.id);
      }} />}
    {historicalNode && <p className="fine-print">正在只读查看这条讨论留在当前路线版本的消息。</p>}
    {compact && activity.selected && !activity.canSend && !historicalNode && <p className="fine-print">正在只读查看历史。切换历史不会恢复讨论。</p>}
    {sessionId && readError && <p role="alert">{readError}，将自动重试。
      <button type="button" onClick={() => void readDiscussion.current?.()}>重新读取讨论</button>
    </p>}
    {sessionId && !draft && !readError && <p role="status">正在读取讨论和草稿…</p>}
    {compact && activity.error && <p role="alert">{activity.error}</p>}
    {compact && !activity.loading && !sessionId && !menuOpen && <button type="button" className="activity-start"
      disabled={!canReuse} onClick={startDiscussion}>{activity.state?.current_session_id ? "打开当前讨论" : "开始讨论"}</button>}
    {visibleMessages.map(message => <article key={message.id} className={`domain-message message-${message.role}`} data-message-id={message.id}>
      <div className="domain-message-meta"><strong>{message.role === "user" ? "你" : "AI 导师"}</strong><small>{time(message.created_at)}</small></div>
      {message.page_image && <div className="page-image-badge">
        <strong>{({pending: "页面图片待发送", sent: "已发送页面图片", not_sent: "页面图片未发送", unknown: "页面图片发送结果未知"})[message.page_image.delivery_status || "unknown"]}</strong>
        <span>{message.page_image.material_title} · {message.page_image.source_kind === "pdf_page"
          ? `第 ${String(message.page_image.locator.page)} 页`
          : message.page_image.source_kind === "image_region" ? "框选区域" : "整张图片"} · {message.page_image.width}×{message.page_image.height}</span>
        {message.page_image.hidden && <span>· 来源已关闭</span>}
      </div>}
      {message.role === "assistant" ? <Markdown>{message.content}</Markdown> : <p className="pre-wrap">{message.content}</p>}
      <ReferenceChips references={message.source_references || []} spaceId={spaceId} />
      {message.role === "user" && message.memory_coverage && <p className="fine-print">{
        message.memory_coverage.status === "unavailable" ? "记忆索引暂不可用，本轮未纳入检索记忆。" :
        message.memory_coverage.included_count ? `本轮上下文纳入 ${message.memory_coverage.included_count} 条记忆。` :
        "本轮未检索到可用记忆。"
      }</p>}
      {message.future_context?.available === false && <p className="fine-print">此回答保留供历史查看；来源已失效或无法核实，将不用于后续请求。</p>}
      {!historicalNode && detail?.session.id === sessionId && <MemoryConfirmation session={detail.session} message={message} />}
    </article>)}
    {!practice && !historicalNode && <ChatRunStatus run={latestTurn.run} hasAssistantReply={latestTurn.hasAssistantReply}
      canRetry={writable && !sending && !pendingSend && (!requiresConfirmation || Boolean(selection?.reference_plan_token))}
      retryQuestion={latestTurn.message?.content} onRetry={question => send(question)} />}
    </div>
    {sessionId && <>{practice ? <p className="fine-print">在练习区输入问题并点击解释、提示或修改建议，消息会持续保存在此讨论。</p> : <form className="composer-form" onSubmit={event => {event.preventDefault(); void send();}}>
      {!compact && draftReferences}
      <ReferenceContext key={sessionId} sessionId={sessionId} spaceId={spaceId}
        refreshKey={`${draft?.revision}:${draft?.references_revision}:${messages.length}:${planCounter}`}
        disabled={!writable || sending || pendingSend} onSelection={setSelection} onConfirmationRequired={setRequiresConfirmation}
        compact={compact} draftReferences={compact && Boolean(draft?.references?.length) ? draftReferences : undefined} />
      <div className={compact ? "discussion-capsule" : "activity-composer-fields"}>
        <DiscussionTextarea aria-label="给当前导师留言" placeholder={compact ? "给当前导师留言" : undefined}
          inputRef={input} value={text} disabled={!writable || sending || pendingSend}
          onChange={event => {localDrafts.current.set(sessionId, event.target.value); setText(event.target.value);}}
          onEnter={() => {if (canSend) void send();}} />
        <button type="submit" className={compact ? "discussion-send" : undefined} disabled={!canSend}
          aria-label={sending ? "发送中…" : pendingSend ? "确认原消息提交" : "发送"}
          title={pendingSend ? "确认原消息提交" : "发送"}>{sending ? "…" : pendingSend ? "确认原消息提交" :
            compact ? <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 19V5m-6 6 6-6 6 6" />
            </svg> : "发送"}</button>
      </div>
      {referenceRecovery && selection && !requiresConfirmation && <button type="button" className="quiet"
        disabled={!writable || sending} onClick={() => void send(referenceRecovery.retryQuestion, true)}>同步最新引用并重发</button>}
      {referenceRecovery?.retryQuestion && <button type="button" className="quiet" disabled={!writable || sending} onClick={() => {
        const question = referenceRecovery.retryQuestion!;
        if (text.trim() && text.trim() !== question && !window.confirm("用原问题替换当前输入，重新核对引用？")) return;
        localDrafts.current.set(sessionId, question); setText(question); setReferenceRecovery(undefined);
        input.current?.focus();
      }}>将原问题放回输入框</button>}
      {error && <p role="alert">{error}</p>}
    </form>}</>}
    {error && (!sessionId || practice) && <p role="alert">{error}</p>}
  </section>;
}
