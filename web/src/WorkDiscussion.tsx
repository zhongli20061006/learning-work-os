import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { domainApi } from "./domainApi";
import { ApiError } from "./api";
import type { Session, SessionDetail, SessionMessage } from "./domainTypes";
import type { Run } from "./types";
import { Markdown } from "./Markdown";
import { Badge, Field, humanError, time } from "./ui";
import { ChatRunStatus, latestChatTurn } from "./ChatRunStatus";

interface State {
  detail?: SessionDetail;
  messages: SessionMessage[];
  content: string;
  revision: number;
  dirty: boolean;
  saving: boolean;
  loading: boolean;
  sending: boolean;
  submissionUncertain: boolean;
  error: string;
}
const empty: State = {messages: [], content: "", revision: 0, dirty: false,
  saving: false, loading: false, sending: false, submissionUncertain: false, error: ""};

/** An independently selected existing Session; opening the panel creates nothing. */
export function WorkDiscussion({projectId, spaceId, spaceName, sessions, mainSessionId, mainSelection,
  opened, close, guard, selected, historyChanged, watchRun}: {
  projectId: string; spaceId: string; spaceName: string; sessions: Session[];
  mainSessionId?: string; mainSelection: {current: string | undefined}; opened: boolean; close: () => void;
  guard: {current: () => boolean}; selected: (id: string) => void;
  historyChanged: () => Promise<void>; watchRun: (run: Run | string) => void;
}) {
  const key = `learning-os-work-discussion:${projectId}:${spaceId}`;
  const [state, setState] = useState<State>(empty);
  const current = useRef(state);
  const mainId = mainSelection;
  const alive = useRef(true);
  const epoch = useRef(0);
  const readController = useRef<AbortController | undefined>(undefined);
  const messagesElement = useRef<HTMLDivElement | null>(null);
  const messageReadPosition = useRef({messageId: "", offset: 0, scrollTop: 0});
  const saving = useRef<Promise<void> | null>(null);
  const callbacks = useRef({selected, historyChanged});
  callbacks.current = {selected, historyChanged};
  const attempted = useRef<{session: Session; content: string; raw: string; id: string; revision?: number} | undefined>(undefined);
  const update = useCallback((change: Partial<State> | ((previous: State) => State)) => {
    if (!alive.current) return;
    const next = typeof change === "function" ? change(current.current) : {...current.current, ...change};
    current.current = next;
    setState(next);
  }, []);
  const canLeave = useCallback(() => {
    const value = current.current;
    if (value.saving || value.sending || value.loading) return false;
    return !value.dirty || window.confirm("辅助讨论草稿尚未保存，切换会放弃修改。确定继续吗？");
  }, []);
  useLayoutEffect(() => {
    guard.current = canLeave;
    return () => {guard.current = () => true;};
  }, [guard, canLeave]);
  useEffect(() => {
    alive.current = true;
    return () => {alive.current = false; epoch.current++; readController.current?.abort();};
  }, []);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {
      const value = current.current;
      if (value.dirty || value.saving || value.sending) {event.preventDefault(); event.returnValue = "";}
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, []);

  const load = useCallback(async (id: string, restore = false) => {
    if (!restore && !canLeave()) return;
    const request = ++epoch.current;
    readController.current?.abort();
    const controller = new AbortController();
    readController.current = controller;
    const deadline = window.setTimeout(() => controller.abort(), 10000);
    update({loading: true, error: ""});
    try {
      if (!id) {
        update({...empty});
        localStorage.removeItem(key);
        callbacks.current.selected("");
        return;
      }
      const detail = await domainApi.session(id, controller.signal);
      if (detail.session.project_id !== projectId || detail.session.space_id !== spaceId)
        throw new Error("辅助会话不属于当前项目和 Space，请重新选择。");
      if (id === mainId.current) throw new Error("主会话正在中间使用，请为辅助讨论选择另一个会话。");
      const [messages, draft] = await Promise.all([
        domainApi.messages(id, controller.signal),
        domainApi.draft(id, "message_composer", "default", controller.signal),
      ]);
      if (!alive.current || request !== epoch.current || id === mainId.current) return;
      update({...empty, detail, messages, content: draft.content, revision: draft.revision});
      attempted.current = undefined;
      localStorage.setItem(key, id);
      callbacks.current.selected(id);
    } catch (failure) {
      if (alive.current && request === epoch.current) {
        update({error: humanError(failure)});
        if (restore) localStorage.removeItem(key);
      }
    } finally {
      window.clearTimeout(deadline);
      if (request === epoch.current) update({loading: false});
    }
  }, [canLeave, key, projectId, spaceId, update]);
  useEffect(() => {
    const id = localStorage.getItem(key);
    if (id) void load(id, true);
  }, [key, load]);
  useEffect(() => {
    if (state.detail?.session.id && state.detail.session.id === mainSessionId) {
      epoch.current++;
      readController.current?.abort();
      update({...empty, error: "此会话正在中间使用，请为辅助讨论选择另一个会话。"});
      localStorage.removeItem(key);
      callbacks.current.selected("");
    }
  }, [mainSessionId, state.detail?.session.id, key, update]);

  const save = useCallback(async function saveCurrent(): Promise<void> {
    if (saving.current) {
      await saving.current;
      if (current.current.dirty) return saveCurrent();
      return;
    }
    const value = current.current;
    if (!value.dirty || !value.detail || value.detail.session.status !== "active") return;
    const id = value.detail.session.id;
    const sequence = epoch.current;
    update({saving: true});
    const pending = (async () => {
      try {
        const draft = await domainApi.saveDraft(id, "message_composer", "default", value.content, value.revision);
        if (sequence === epoch.current && current.current.detail?.session.id === id)
          update(previous => ({...previous, revision: draft.revision,
            dirty: previous.content !== value.content, saving: false}));
      } catch (failure) {
        if (sequence === epoch.current) update({saving: false, error: humanError(failure)});
        throw failure;
      }
    })();
    saving.current = pending;
    try {await pending;} finally {if (saving.current === pending) saving.current = null;}
  }, [update]);
  useEffect(() => {
    if (!state.dirty || state.error || state.saving || state.sending || state.loading) return;
    const timer = window.setTimeout(() => void save().catch(() => undefined), 650);
    return () => window.clearTimeout(timer);
  }, [state.content, state.dirty, state.error, state.saving, state.sending, state.loading, save]);

  useEffect(() => {
    const id = state.detail?.session.id;
    if (!opened || !id) return;
    let stopped = false;
    let controller: AbortController | undefined;
    let timer: number | undefined;
    let inFlight = false;
    const poll = async () => {
      if (inFlight || current.current.loading || current.current.sending || current.current.saving) return;
      inFlight = true;
      controller = new AbortController();
      const deadline = window.setTimeout(() => controller?.abort(), 10000);
      try {
        const [detail, messages] = await Promise.all([
          domainApi.session(id, controller.signal), domainApi.messages(id, controller.signal),
        ]);
        if (!stopped && current.current.detail?.session.id === id)
          update({detail, messages});
      } catch (failure) {
        if (!stopped) update({error: humanError(failure)});
      } finally {
        window.clearTimeout(deadline);
        inFlight = false;
      }
    };
    timer = window.setInterval(() => void poll(), 1800);
    return () => {stopped = true; window.clearInterval(timer); controller?.abort();};
  }, [opened, state.detail?.session.id, update]);

  const captureMessageReadPosition = useCallback((element: HTMLDivElement) => {
    const viewportTop = element.getBoundingClientRect().top;
    const visibleMessage = Array.from(
      element.querySelectorAll<HTMLElement>("[data-message-id]"),
    ).find(message => message.getBoundingClientRect().bottom > viewportTop);
    messageReadPosition.current = {
      messageId: visibleMessage?.dataset.messageId || "",
      offset: visibleMessage
        ? visibleMessage.getBoundingClientRect().top - viewportTop
        : 0,
      scrollTop: element.scrollTop,
    };
  }, []);
  useLayoutEffect(() => {
    const element = messagesElement.current;
    if (!element || !opened) return;
    const saved = messageReadPosition.current;
    const anchor = saved.messageId
      ? Array.from(element.querySelectorAll<HTMLElement>("[data-message-id]"))
          .find(message => message.dataset.messageId === saved.messageId)
      : undefined;
    if (anchor) {
      element.scrollTop += anchor.getBoundingClientRect().top -
        element.getBoundingClientRect().top - saved.offset;
    } else {
      element.scrollTop = saved.scrollTop;
    }
  }, [opened, captureMessageReadPosition]);

  const create = async () => {
    if (!canLeave()) return;
    update({loading: true, error: ""});
    try {
      const detail = await domainApi.createSession(spaceId, "辅助讨论");
      if (!alive.current) return;
      epoch.current++;
      update({...empty, detail});
      attempted.current = undefined;
      localStorage.setItem(key, detail.session.id);
      callbacks.current.selected(detail.session.id);
      await callbacks.current.historyChanged();
    } catch (failure) {update({loading: false, error: humanError(failure)});}
  };
  const send = async (event?: React.FormEvent, retryQuestion?: string) => {
    event?.preventDefault();
    const fromComposer = retryQuestion === undefined;
    let value = current.current;
    const raw = fromComposer ? value.content : retryQuestion!;
    if (value.sending || value.loading || !raw.trim() || value.detail?.session.status !== "active") return;
    update({sending: true, error: "", submissionUncertain: false});
    try {
      let request = fromComposer && attempted.current?.session.id === value.detail!.session.id &&
        attempted.current.raw === value.content ? attempted.current : undefined;
      if (!request && fromComposer && attempted.current) {
        if (!window.confirm("上次提交结果尚未确认，服务器可能已收到。编辑后发送会创建新的一轮问题，原请求仍可能继续。确定继续吗？")) {
          update({sending: false});
          return;
        }
        attempted.current = undefined;
      }
      if (!request) {
        if (fromComposer) {
          await save();
          value = current.current;
        }
        request = {session: value.detail!.session, raw: fromComposer ? value.content : "", content: raw.trim(),
          revision: fromComposer ? value.revision : undefined, id: crypto.randomUUID()};
        attempted.current = request;
      }
      const submitted = request;
      const reply = await domainApi.send(submitted.session, submitted.content, submitted.id, submitted.revision);
      watchRun(reply.run);
      if (!alive.current || current.current.detail?.session.id !== submitted.session.id) return;
      update(previous => ({...previous,
        messages: [...previous.messages.filter(m => m.id !== reply.message.id), reply.message],
        detail: previous.detail ? {...previous.detail, runs: [reply.run, ...previous.detail.runs.filter(run => run.id !== reply.run.id)].slice(0, 20)} : previous.detail,
        content: fromComposer && previous.content === submitted.raw ? reply.draft_state.content : previous.content,
        revision: fromComposer ? reply.draft_state.revision : previous.revision,
        dirty: fromComposer ? previous.content !== submitted.raw : previous.dirty,
        sending: false, submissionUncertain: false}));
      attempted.current = undefined;
    } catch (failure) {
      const rejected = failure instanceof ApiError && failure.status >= 400 && failure.status < 500;
      if (rejected) attempted.current = undefined;
      update({sending: false, dirty: fromComposer ? true : current.current.dirty,
        submissionUncertain: !rejected, error: humanError(failure)});
    }
  };
  const resume = async () => {
    const session = current.current.detail?.session;
    if (!session || session.status !== "paused" || !canLeave()) return;
    update({loading: true, error: ""});
    try {update({detail: await domainApi.resumeSession(session), loading: false});}
    catch (failure) {update({loading: false, error: humanError(failure)});}
  };
  const selectedId = state.detail?.session.id || "";
  const activeChatTurn = latestChatTurn(state.messages, state.detail?.runs || []);
  const options = sessions.filter(s => s.id !== mainSessionId);
  const active = state.detail?.session.status === "active";
  const closePanel = () => {
    if (messagesElement.current) captureMessageReadPosition(messagesElement.current);
    close();
  };
  return <aside className="work-discussion" aria-label="辅助讨论" hidden={!opened}>
    <header className="work-discussion-heading">
      <div><h2>辅助讨论</h2><small>独立会话 · {spaceName}</small></div>
      <button className="quiet" onClick={closePanel} aria-label="收起辅助讨论">×</button>
    </header>
    <div className="work-discussion-picker">
      <Field label="辅助讨论会话"><select value={selectedId} disabled={state.loading || state.sending || state.saving}
        onChange={event => void load(event.target.value)}>
        <option value="">选择历史会话</option>
        {selectedId && !options.some(s => s.id === selectedId) && <option value={selectedId}>{state.detail?.session.title}</option>}
        {options.map(session => <option key={session.id} value={session.id}>{session.title}{session.status === "completed" ? "（已完成）" : ""}</option>)}
      </select></Field>
      <button disabled={state.loading || state.sending || state.saving} onClick={() => void create()}>新建辅助讨论</button>
      {state.detail && <Badge status={state.detail.session.status} />}
      {state.detail?.session.status === "paused" && <button onClick={() => void resume()}>恢复辅助会话</button>}
      {state.error && <div role="alert" className="alert error">{state.error}
        <button disabled={state.loading || state.sending || state.saving} onClick={() => {update({error: ""}); void save().catch(() => undefined);}}>重试保存辅助草稿</button>
        <button disabled={state.loading || state.sending || state.saving} onClick={() => void load(selectedId)}>重新读取辅助会话</button>
      </div>}
    </div>
    <div ref={messagesElement} onScroll={event => captureMessageReadPosition(event.currentTarget)}
      className="domain-messages work-discussion-messages" aria-live="polite">
      {state.messages.map(message => <article data-message-id={message.id} key={message.id} className={`domain-message ${message.role === "user" ? "message-user" : "message-assistant"}`}>
        <div className="domain-message-meta"><strong>{message.role === "user" ? "你" : "AI"}</strong><span>{time(message.created_at)}</span></div>
        <div className="domain-message-body">{message.role === "assistant" ? <Markdown>{message.content}</Markdown> : <p>{message.content}</p>}</div>
        {activeChatTurn.message?.id === message.id && activeChatTurn.run && <ChatRunStatus
          run={activeChatTurn.run} hasAssistantReply={activeChatTurn.hasAssistantReply}
          canRetry={state.detail?.session.status === "active"} retryQuestion={activeChatTurn.message.content}
          onRetry={question => send(undefined, question)} />}
      </article>)}
      {!state.detail && <div className="session-empty"><h3>另开一段讨论</h3><p>选择历史或新建辅助会话，在这里讨论技术问题。中间的工作和草稿会保留。</p></div>}
      {(state.sending || state.submissionUncertain) && <ChatRunStatus
        submission={{state: state.submissionUncertain ? "uncertain" : "sending", onRetry: () => send()}} />}
    </div>
    <form className="composer-form" onSubmit={event => void send(event)}>
      <Field label="辅助讨论消息"><textarea rows={3} maxLength={100000} value={state.content}
        disabled={!active || state.loading || state.sending}
        onChange={event => update({content: event.target.value, dirty: true})}
        placeholder={state.detail ? "输入这段辅助讨论的问题" : "先选择或新建辅助会话"} /></Field>
      <div className="composer-footer"><span role="status" className="fine-print">{state.loading ? "正在读取辅助会话…" : state.saving ? "正在保存辅助草稿…" : state.dirty || state.error ? "辅助草稿未确认保存" : state.detail ? "辅助草稿已保存" : "发送时才调用 AI"}</span>
        <button className="primary" disabled={!active || state.loading || state.sending || !state.content.trim()}>发送辅助消息</button></div>
    </form>
  </aside>;
}
