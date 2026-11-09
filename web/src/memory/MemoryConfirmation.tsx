import {useCallback, useEffect, useState, useSyncExternalStore} from "react";
import {ApiError} from "../api";
import {domainApi} from "../domainApi";
import type {Session, SessionMessage} from "../domainTypes";
import type {MemoryAuditPage, MemoryConfirmationInput, MemoryEntry} from "../types";
import {Field, humanError, time} from "../ui";

type PendingWrite = {key: string; input: unknown; running: boolean; execute: () => Promise<unknown>};
// Only unresolved submissions live here. Keeping them across view remounts prevents
// an unknown acknowledgement from being retried with a new identity or payload.
// This is tab-local memory, never browser storage or a second Memory Store.
const pendingWrites = new Map<string, PendingWrite>();
const listeners = new Set<() => void>();
const publish = () => listeners.forEach(listener => listener());
const subscribe = (listener: () => void) => {listeners.add(listener); return () => {listeners.delete(listener);};};
export function useMemoryWrites(owner: string) {
  const snapshot = useCallback(() => pendingWrites.get(owner), [owner]);
  const pending = useSyncExternalStore(subscribe, snapshot);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {if (pendingWrites.has(owner)) event.preventDefault();};
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [owner]);
  const send = async (request: PendingWrite) => {
    if (request.running) throw new Error("记忆正在提交，请稍候。");
    pendingWrites.set(owner, {...request, running: true}); publish();
    try {
      const result = await request.execute();
      pendingWrites.delete(owner); publish();
      return result;
    } catch (failure) {
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500 && failure.status !== 408)
        pendingWrites.delete(owner);
      else pendingWrites.set(owner, {...request, running: false});
      publish(); throw failure;
    }
  };
  const submit = async <I, T,>(key: string, input: I, execute: (frozen: I, requestId: string) => Promise<T>): Promise<T> => {
    const previous = pendingWrites.get(owner);
    if (previous) {
      if (previous.key !== key) throw new Error("上次记忆提交结果尚未确认，请先确认原操作。");
      return await send(previous) as T;
    }
    const frozen = structuredClone(input);
    const requestId = crypto.randomUUID();
    return await send({key, input: frozen, running: false, execute: () => execute(frozen, requestId)}) as T;
  };
  const retry = async () => {
    const previous = pendingWrites.get(owner);
    if (previous) return send(previous);
  };
  return {submit, retry, pending, locked: Boolean(pending), blocked: (key: string) => Boolean(pending && (pending.running || pending.key !== key))};
}

export function MemoryWriteNotice({pending, onRetry}: {pending?: PendingWrite; onRetry?: () => void}) {
  if (!pending) return null;
  return <div>
    <p role="status">{pending.running ? "正在提交记忆…" : "上次提交结果未知。请确认原请求。"}</p>
    {!pending.running && onRetry && <button type="button" onClick={onRetry}>确认原记忆提交</button>}
  </div>;
}

export function MemoryConfirmation({session, message, onPendingChange}: {
  session: Session; message: SessionMessage; onPendingChange?: (key: string, pending: boolean) => void;
}) {
  const key = `${session.id}:${message.id}`;
  const writes = useMemoryWrites(`message-memory:${key}`);
  const pendingInput = writes.pending?.input as Omit<MemoryConfirmationInput, "request_id"> | undefined;
  const [open, setOpen] = useState(Boolean(pendingInput));
  const [content, setContent] = useState(pendingInput?.content ?? message.content);
  const [scope, setScope] = useState<"topic" | "personal">(pendingInput?.scope ?? "topic");
  const [basis, setBasis] = useState<"source" | "independent">(pendingInput?.source_message_id === null ? "independent" : "source");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<MemoryEntry>();
  useEffect(() => {onPendingChange?.(key, writes.locked); return () => onPendingChange?.(key, false);}, [key, writes.locked, onPendingChange]);
  if (message.session_id !== session.id || !["user", "assistant"].includes(message.role) || !message.content.trim() ||
      message.future_context?.available === false || (session.lifecycle_state && session.lifecycle_state !== "active")) return null;
  return <div className="memory-confirmation">
    {!open && <button type="button" onClick={() => {setOpen(true); setError(""); setSaved(undefined);}}>记住这段内容</button>}
    {saved && <p role="status">{saved.deleted || saved.status !== "confirmed" || saved.source_available === false ? "原提交已确认，这条记忆现已失效。" : saved.context_space_id ? "已保存到本主题。" : "已保存到个人记忆。"}</p>}
    {open && <form aria-label="确认记忆" onSubmit={async event => {
      event.preventDefault(); setError("");
      if (!writes.pending && basis === "source" && !message.content.includes(content.trim())) {
        setError("来源选段必须与原消息一致。改写内容请明确选择“我的独立记录”。"); return;
      }
      try {
        const entry = await writes.submit("confirm", {source_message_id: basis === "source" ? message.id : null,
          content: content.trim(), scope, expected_session_revision: session.revision},
        (input, request_id) => domainApi.confirmMemory(session.id, {...input, request_id}));
        setSaved(entry); setOpen(false);
      } catch (failure) {setError(humanError(failure));}
    }}>
      <Field label="记忆内容"><textarea required value={content} disabled={writes.locked} onChange={event => setContent(event.target.value)} /></Field>
      <Field label="记录依据"><select value={basis} disabled={writes.locked} onChange={event => setBasis(event.target.value as typeof basis)}>
        <option value="source">原消息选段</option><option value="independent">我的独立记录</option>
      </select></Field>
      <p className="fine-print">{basis === "source" ? "来源：当前讨论中的这条消息；可保留全文或选取原文片段。" : "这段内容由你独立确认，不再标记为原消息引用。"}</p>
      <Field label="记忆范围"><select value={scope} disabled={writes.locked} onChange={event => setScope(event.target.value as typeof scope)}>
        <option value="topic">本主题</option><option value="personal">个人</option>
      </select></Field>
      <p className="fine-print">{scope === "topic" ? "保存到当前主题，可在记忆管理中修改或删除。" : "个人记忆可供其他项目使用，请确认其中没有仅适用于本主题的内容。"}</p>
      <div className="row-actions"><button type="submit" disabled={writes.pending?.running || !content.trim()}>{writes.pending ? "确认原记忆提交" : "确认保存记忆"}</button>
        <button type="button" disabled={writes.locked} onClick={() => setOpen(false)}>取消</button></div>
      <MemoryWriteNotice pending={writes.pending} />
      {error && <p role="alert">{error}</p>}
    </form>}
  </div>;
}

export function MemoryAudit({memoryId}: {memoryId: string}) {
  const [page, setPage] = useState<MemoryAuditPage>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const read = async (cursor?: string) => {
    setLoading(true); setError("");
    try {const next = await domainApi.memoryAudit(memoryId, cursor); setPage(previous => ({...next, items: cursor ? [...(previous?.items || []), ...next.items] : next.items}));}
    catch (failure) {setError(humanError(failure));}
    finally {setLoading(false);}
  };
  return <div className="memory-audit">
    <button type="button" disabled={loading} onClick={() => void read()}>查看记忆审计</button>
    {page && <ul>{page.items.map(event => <li key={event.id}>
      <span>{event.action} · {event.from_revision ?? "—"} → {event.to_revision ?? "—"} · {time(event.created_at)}</span>
      {event.content_sha256 && <small> 内容摘要：{event.content_sha256}</small>}
      {event.source_refs?.map((source, index) => <small key={index}> 来源：{source.session_id || source.project_id || "用户记录"}{source.message_id ? ` / ${source.message_id}` : ""}</small>)}
    </li>)}</ul>}
    {page?.next_cursor && <button type="button" disabled={loading} onClick={() => void read(page.next_cursor!)}>加载更多审计</button>}
    {page && !page.items.length && <p>暂无审计记录。</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
