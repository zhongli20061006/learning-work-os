import {useCallback, useEffect, useLayoutEffect, useRef, useState} from "react";
import {ApiError} from "../api";
import {domainApi} from "../domainApi";
import type {Draft, SessionDetail, SessionMessage} from "../domainTypes";
import type {Run} from "../types";
import {Markdown} from "../Markdown";
import {ReferenceChips} from "../materials/ReferenceChips";
import {ReferenceContext, type ReferenceSelection} from "../materials/referenceContext";
import {MemoryConfirmation} from "../memory/MemoryConfirmation";
import {humanError, time} from "../ui";
import type {ActivityTarget} from "./activityApi";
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
  nodeTarget, enableHandoff, onHandoffSession}: {
  activity: ActivityController; spaceId: string; title: string; watchRun?: (run: Run | string) => void;
  onWritableSession?: (sessionId?: string) => void; practice?: boolean;
  referenceDraftUpdate?: {sessionId: string; draft: Draft; focusTutor?: boolean};
  pageImageUpdate?: {sessionId: string; message: SessionMessage; run: Run | null};
  leaveGuard?: {current: () => boolean};
  nodeTarget?: HandoffTarget;
  enableHandoff?: boolean;
  onHandoffSession?: (sessionId: string) => void;
}) {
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
  const [planCounter, setPlanCounter] = useState(0);
  const [pendingSend, setPendingSend] = useState(false);
  const [handoffPending, setHandoffPending] = useState(false);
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
  const attempted = useRef<{id: string; text: string; session: SessionDetail["session"]; activityRevision: number; draftRevision: number; referencesRevision?: number; selection: ReferenceSelection} | undefined>(undefined);
  const viewedDiscussion = detail?.session.id === sessionId ? detail.session : activity.selected;
  const historicalNode = nodeTarget && viewedDiscussion && !matchesNodeTarget(viewedDiscussion.current_focus, nodeTarget) &&
    viewedDiscussion.prior_activity_targets?.some(prior => matchesNodeTarget(prior, nodeTarget)) ? nodeTarget : undefined;
  const writable = activity.canSend && detail?.session.id === sessionId &&
    detail.session.learning_activity_id === activity.state?.activity?.id && !activity.busy && !handoffPending && !historicalNode;
  const writableCallback = useRef(onWritableSession); writableCallback.current = onWritableSession;
  useEffect(() => {writableCallback.current?.(writable ? sessionId : undefined); return () => writableCallback.current?.(undefined);}, [sessionId, writable]);
  useEffect(() => {
    const ticket = ++epoch.current; let alive = true;
    setDetail(undefined); setMessages([]); setDraft(undefined); setText(localDrafts.current.get(sessionId) || ""); setSavedText(""); setError(""); attempted.current = undefined; setPendingSend(false);
    if (!sessionId) return;
    const read = async (first = false) => {
      try {
        const [next, rows, composer] = await Promise.all([domainApi.session(sessionId), domainApi.messages(sessionId), first ? domainApi.draft(sessionId, "message_composer", "default") : Promise.resolve(undefined)]);
        if (!alive || ticket !== epoch.current) return;
        setDetail(next); setMessages(rows);
        if (composer) {savedDrafts.current.set(sessionId, composer.content); setDraft(composer); setText(localDrafts.current.get(sessionId) ?? composer.content); setSavedText(composer.content);}
      } catch (failure) {if (alive) setError(humanError(failure));}
    };
    void read(true); const timer = window.setInterval(() => {void read(); void activity.refresh().catch(() => undefined);}, 1800);
    return () => {alive = false; epoch.current++; window.clearInterval(timer);};
  }, [sessionId]);
  useEffect(() => {
    if (!pageImageUpdate || pageImageUpdate.sessionId !== sessionId) return;
    setMessages(rows => rows.some(item => item.id === pageImageUpdate.message.id) ? rows : [...rows, pageImageUpdate.message]);
    if (pageImageUpdate.run) watchRun?.(pageImageUpdate.run);
  }, [pageImageUpdate, sessionId]);
  useEffect(() => {
    if (referenceDraftUpdate?.sessionId !== sessionId || !draft) return;
    const next = referenceDraftUpdate.draft;
    if ((next.references_revision || 0) < (draft.references_revision || 0)) return;
    setDraft(previous => previous ? {...previous, references: next.references, references_revision: next.references_revision} : previous);
    setPlanCounter(value => value + 1);
    if (referenceDraftUpdate.focusTutor && writable) {
      if (!textRef.current.trim() && !next.content.trim()) {localDrafts.current.set(sessionId, "请解释这段内容。"); setText("请解释这段内容。");}
      input.current?.focus();
    }
  }, [referenceDraftUpdate]);
  const save = async () => {
    if (saveFlight.current) return saveFlight.current;
    if (!draft || !writable || textRef.current === savedText) return draft;
    const ticket = epoch.current; const content = textRef.current;
    const operation = domainApi.saveDraft(sessionId, "message_composer", "default", content, draft.revision);
    saveFlight.current = operation; setSaving(true);
    try {const next = await operation; savedDrafts.current.set(sessionId, content); if (ticket === epoch.current) {setDraft(next); setSavedText(content);} return next;}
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
  const send = async () => {
    if (!detail || !draft || !writable || sending || (!attempted.current && (!text.trim() || !selection)) || practice) return;
    if (attempted.current && attempted.current.text !== text.trim()) {setError("上次消息结果未确认，请先用原问题确认提交。"); return;}
    setSending(true); setError(""); const ticket = epoch.current;
    try {
      if (!attempted.current) {
        const saved = await save();
        // Composer revision participates in the preview token. Re-read after saving.
        if (saved?.revision !== draft.revision) {setPlanCounter(value => value + 1); setError("草稿已保存，请核对更新后的引用预览再发送。"); return;}
        attempted.current = {id: crypto.randomUUID(), text: text.trim(), session: detail.session, activityRevision: activity.state!.revision,
          draftRevision: saved!.revision, referencesRevision: draft.references_revision, selection: selection!};
      }
      const request = attempted.current;
      const reply = await domainApi.send(request.session, request.text, request.id, request.draftRevision, undefined, request.referencesRevision,
        {expected_activity_revision: request.activityRevision, ...request.selection});
      if (ticket !== epoch.current) return;
      attempted.current = undefined; setPendingSend(false); setMessages(rows => rows.some(item => item.id === reply.message.id) ? rows : [...rows, reply.message]);
      if (localDrafts.current.get(sessionId)?.trim() === request.text) localDrafts.current.set(sessionId, reply.draft_state?.content || "");
      savedDrafts.current.set(sessionId, reply.draft_state?.content || "");
      setText(current => current.trim() === request.text ? reply.draft_state?.content || "" : current); setSavedText(reply.draft_state?.content || "");
      if (reply.draft_state) setDraft(reply.draft_state); setPlanCounter(value => value + 1); watchRun?.(reply.run);
      try {
        const next = await domainApi.session(sessionId); if (ticket === epoch.current) setDetail(next);
      } catch (failure) {
        if (ticket === epoch.current) setError(`消息已提交；刷新讨论失败：${humanError(failure)}`);
      }
    } catch (failure) {
      if (ticket !== epoch.current) return;
      if (failure instanceof ApiError && failure.status < 500) {attempted.current = undefined; setPendingSend(false); setPlanCounter(value => value + 1); void activity.refresh();}
      else setPendingSend(true);
      setError(humanError(failure));
    } finally {if (ticket === epoch.current) setSending(false);}
  };
  return <section className="conversation-panel activity-discussion" aria-label={`${title}讨论`}>
    <h3>{title}</h3><ActivityControls activity={activity} locked={sending || pendingSend || saving || handoffPending} />
    {enableHandoff && nodeTarget && !activity.loading && <LearningHandoff spaceId={spaceId} target={nodeTarget}
      preferredSessionId={activity.selected?.id} activity={activity.state}
      blocked={activity.busy || activity.hasPendingAction || sending || pendingSend || saving}
      beforeSwitch={() => !saveFlight.current && (!hasUnsavedDraft() || window.confirm("当前讨论草稿尚未保存。继续切换讨论？"))}
      onBlockingChange={onHandoffBlockingChange} onRefreshActivity={() => void activity.refresh().catch(() => undefined)} onApply={result => {
        activity.applySelection(result);
        if (result.session) onHandoffSession?.(result.session.id);
      }} />}
    {historicalNode && <p className="fine-print">正在只读查看这条讨论留在当前路线版本的消息。</p>}
    <div className="domain-messages" aria-live="polite">{messages.filter(message => !historicalNode ||
      matchesNodeTarget(message.context_snapshot?.focus, historicalNode)).map(message => <article key={message.id} className={`domain-message message-${message.role}`} data-message-id={message.id}>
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
    </article>)}</div>
    {sessionId && <>{practice ? <p className="fine-print">在练习区输入问题并点击解释、提示或修改建议，消息会持续保存在此讨论。</p> : <form className="composer-form" onSubmit={event => {event.preventDefault(); void send();}}>
      <ReferenceChips references={draft?.references || []} spaceId={spaceId} disabled={!writable || sending || pendingSend} onRemove={async index => {
        if (!draft || !writable) return;
        try {const {referenceInput} = await import("../materials/references"); const next = await domainApi.saveReferences(sessionId, (draft.references || []).filter((_, position) => position !== index).map(referenceInput), draft.references_revision || 0); setDraft(previous => previous ? {...previous, references: next.references, references_revision: next.references_revision} : previous); setPlanCounter(value => value + 1);} catch (failure) {setError(humanError(failure));}
      }} />
      <ReferenceContext sessionId={sessionId} spaceId={spaceId} refreshKey={`${draft?.revision}:${draft?.references_revision}:${messages.length}:${planCounter}`} disabled={!writable || sending || pendingSend} onSelection={setSelection} />
      <label>给当前导师留言<textarea ref={input} value={text} rows={3} disabled={!writable || sending || pendingSend} onChange={event => {localDrafts.current.set(sessionId, event.target.value); setText(event.target.value);}} /></label>
      <button type="submit" disabled={!writable || sending || (!attempted.current && (!selection || !text.trim()))}>{sending ? "发送中…" : pendingSend ? "确认原消息提交" : "发送"}</button>
    </form>}</>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
