import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { domainApi } from "./domainApi";
import type { LifecycleImpact, SessionLifecycle, Space } from "./domainTypes";
import type { Project } from "./types";
import { Field, Modal, humanError } from "./ui";

type Target = { kind: "project"; item: Project } | { kind: "space"; item: Space }
  | { kind: "session"; item: {id: string; title: string} };
type Operation = "archive" | "restore" | "delete";
const names = {project: "项目", space: "Space", session: "会话"};
const operationNames = {archive: "归档", restore: "恢复", delete: "标记删除"};
const stateNames: Record<string, string> = {
  active: "可用", archived: "已归档", deleted_pending: "已标记删除", deleted: "已删除", redacted: "正文已隐藏",
};

export function readableSessionTitle(title: string, date?: string) {
  const plain = title.trim();
  if (plain && !/^(?:对话|会话|session)\s*[·#-]?\s*[a-f0-9-]{6,}$/i.test(plain) && !/^[a-f0-9-]{20,}$/i.test(plain)) return plain;
  const when = date ? new Date(date).toLocaleDateString("zh-CN") : "";
  return when ? `${when} 的会话` : "未命名会话";
}

export function LifecycleManagement({target, close, onChanged}: {
  target: Target; close: () => void; onChanged: () => Promise<void> | void;
}) {
  const [name, setName] = useState(target.kind === "space" ? target.item.name : target.item.title);
  const [savedName, setSavedName] = useState(name);
  const [space, setSpace] = useState(target.kind === "space" ? target.item : undefined);
  const [project, setProject] = useState(target.kind === "project" ? target.item : undefined);
  const [sessionState, setSessionState] = useState<SessionLifecycle>();
  const [operation, setOperation] = useState<Operation>();
  const [impact, setImpact] = useState<LifecycleImpact>();
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const mounted = useRef(true);
  const state = target.kind === "session" ? sessionState?.state
    : target.kind === "space" ? space?.lifecycle_state || "active" : project?.lifecycle_state || "active";
  const label = names[target.kind];
  const deleteName = target.kind === "session" ? "删除" : operationNames.delete;

  useEffect(() => {
    mounted.current = true;
    if (target.kind === "session") {
      setBusy(true);
      void domainApi.sessionLifecycle(target.item.id).then(value => {
        if (mounted.current) setSessionState(value);
      }).catch(failure => { if (mounted.current) setError(humanError(failure)); })
        .finally(() => { if (mounted.current) setBusy(false); });
    }
    return () => { mounted.current = false; };
  }, [target.kind, target.item.id]);

  const closeDialog = () => {
    if (busy) return;
    if (name !== savedName && !window.confirm("名称尚未保存，关闭会放弃修改。确定关闭吗？")) return;
    close();
  };
  const saveName = async () => {
    if (!name.trim() || busy) return;
    setBusy(true); setError(""); setNotice(""); setImpact(undefined); setOperation(undefined);
    try {
      if (target.kind === "project") setProject(await api.updateProject(target.item.id, {title: name.trim()}));
      else if (target.kind === "space" && space) setSpace(await domainApi.patchSpace(space, {name: name.trim()}));
      else if (target.kind === "session" && sessionState) {
        const saved = await domainApi.renameSession(target.item.id, {title: name.trim(), expected_revision: sessionState.session_revision});
        setSessionState({...sessionState, session_revision: saved.revision});
      }
      if (!mounted.current) return;
      setName(name.trim()); setSavedName(name.trim()); setNotice("名称已保存");
      await onChanged();
    } catch (failure) { if (mounted.current) setError(humanError(failure)); }
    finally { if (mounted.current) setBusy(false); }
  };

  const reload = async () => {
    setBusy(true); setError(""); setImpact(undefined); setOperation(undefined); setConfirmed(false);
    try {
      if (target.kind === "session") setSessionState(await domainApi.sessionLifecycle(target.item.id));
      else if (target.kind === "project") {
        const latest = (await api.projects()).find(item => item.id === target.item.id);
        if (!latest) throw new Error("项目不存在或不可用");
        setProject(latest); setSavedName(latest.title);
      } else {
        const latest = (await domainApi.spaces(target.item.project_id)).find(item => item.id === target.item.id);
        if (!latest) throw new Error("Space 不存在或不可用");
        setSpace(latest); setSavedName(latest.name);
      }
      if (mounted.current) setNotice("已读取最新管理状态，尚未保存的名称仍保留。");
    } catch (failure) { if (mounted.current) setError(humanError(failure)); }
    finally { if (mounted.current) setBusy(false); }
  };

  const preview = async (next: Operation) => {
    setBusy(true); setError(""); setNotice(""); setImpact(undefined); setConfirmed(false); setOperation(next);
    try {
      const op = next === "delete" ? "request_delete" : "archive";
      const value = target.kind === "project" ? await domainApi.lifecycleImpact(target.item.id, op)
        : target.kind === "space" ? await domainApi.spaceLifecycleImpact(target.item.id, op)
        : await domainApi.sessionLifecycleImpact(target.item.id, op);
      if (mounted.current) setImpact(value);
    } catch (failure) { if (mounted.current) setError(humanError(failure)); }
    finally { if (mounted.current) setBusy(false); }
  };
  const confirm = async () => {
    if (!operation || !impact || impact.blockers.length || (operation === "delete" && !confirmed)) return;
    setBusy(true); setError("");
    try {
      const next = operation === "archive" ? "archived" : operation === "delete"
        ? target.kind === "session" ? "redacted" : "deleted_pending"
        : state === "deleted_pending" ? "archived" : "active";
      if (target.kind === "session" && sessionState) {
        setSessionState(await domainApi.changeSessionLifecycle(target.item.id, {
          state: next, expected_revision: sessionState.revision,
          expected_session_revision: sessionState.session_revision, dependency_digest: impact.dependency_digest,
        }));
      } else {
        const data = {state: next, dependency_digest: impact.dependency_digest,
          expected_lifecycle_revision: (target.kind === "project" ? project?.lifecycle_revision : space?.lifecycle_revision) || 1};
        if (target.kind === "project") setProject(await domainApi.projectLifecycle(target.item.id, data));
        else setSpace(await domainApi.spaceLifecycle(target.item.id, data));
      }
      if (!mounted.current) return;
      setImpact(undefined); setOperation(undefined); setConfirmed(false); setNotice("管理操作已完成");
      await onChanged();
    } catch (failure) {
      if (mounted.current) { setError(humanError(failure)); setImpact(undefined); }
    } finally { if (mounted.current) setBusy(false); }
  };

  return <Modal title={`管理${label}`} close={closeDialog}>
    <div className="lifecycle-management" aria-busy={busy}>
      <p>状态：<strong>{state ? stateNames[state] || state : "正在读取…"}</strong></p>
      {target.kind === "session" && <p className="fine-print">归档会保留消息、草稿、证据、快照和用量；活动会话将在无阻断时暂停。恢复后需另行继续，已完成会话保持完成。</p>}
      {state === "deleted_pending" && <p className="fine-print">已标记删除，历史保留；可恢复为归档。本入口不会完成最终逻辑删除或物理清理。</p>}
      {state === "redacted" && <p className="fine-print">正文入口已关闭，保留历史索引与审计；此操作不能从页面恢复。</p>}
      <Field label="名称"><input value={name} maxLength={200} disabled={busy || !state || state === "redacted" || (target.kind !== "session" && state !== "active")}
        onChange={event => setName(event.target.value)} /></Field>
      <button type="button" disabled={busy || !name.trim() || name.trim() === savedName || state === "redacted" || (target.kind !== "session" && state !== "active")}
        onClick={() => void saveName()}>保存名称</button>
      <div className="card-meta">
        {state === "active" && <button type="button" disabled={busy || name !== savedName} onClick={() => void preview("archive")}>归档</button>}
        {(state === "archived" || state === "deleted_pending") && <button type="button" disabled={busy || name !== savedName} onClick={() => void preview("restore")}>恢复</button>}
        {state === "archived" && <button type="button" disabled={busy || name !== savedName} onClick={() => void preview("delete")}>{deleteName}</button>}
      </div>
      {operation && impact && <section aria-label="生命周期影响预览">
        <h3>影响范围</h3>
        <p>本次{operation === "delete" ? deleteName : operationNames[operation]}：{savedName}</p>
        <p>预览涉及 {impact.nodes.length} 条对象、{impact.runs.length} 条运行和 {impact.usage.length} 条用量。消息、草稿、证据、快照及账本均保留。</p>
        {target.kind === "session" && <p className="fine-print">依赖核对包含所属项目记录；阻断与本次操作仅针对当前会话。</p>}
        {operation === "delete" && <>
          <p>{target.kind === "session" ? "确认后隐藏会话正文；历史索引仍保留，页面不能恢复正文。" : "确认后标记删除并保留历史，可恢复为归档；不会物理删除数据。"}</p>
          <label><input type="checkbox" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} />我已了解影响并确认</label>
        </>}
        {impact.blockers.length > 0 && <div role="alert" className="error-text">{impact.blockers.map(blocker => <p key={`${blocker.code}:${blocker.id}`}>{blocker.reason}</p>)}</div>}
        <button type="button" className="primary" disabled={busy || impact.blockers.length > 0 || (operation === "delete" && !confirmed)} onClick={() => void confirm()}>
          确认{operation === "delete" ? deleteName : operationNames[operation]}
        </button>
        <button type="button" disabled={busy} onClick={() => {setOperation(undefined); setImpact(undefined);}}>取消操作</button>
      </section>}
      {busy && <p role="status">正在处理…</p>}
      {notice && <p role="status">{notice}</p>}
      {error && <><p className="error-text" role="alert">{error} 请重新读取管理状态后重试。</p>
        <button type="button" disabled={busy} onClick={() => void reload()}>重新读取管理状态</button></>}
      <button type="button" disabled={busy} onClick={closeDialog}>关闭</button>
    </div>
  </Modal>;
}
