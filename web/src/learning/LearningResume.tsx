import {useEffect, useState} from "react";
import {routeError, type PageRoute} from "../navigation";
import {humanError, time} from "../ui";
import {resumeApi, type ResumeState} from "./resumeApi";

export function resumeRoute(project: string, space: string, value: ResumeState): PageRoute | undefined {
  const target = value.target;
  if (!value.available || !target) return;
  const node = target.kind === "node" ? target : value.node_target;
  return {view: "learning", project, space,
    node: node?.node_id, version: node?.graph_version_id, nodeRevision: node?.node_revision_id,
    session: value.sessions.node?.id || value.sessions.discussion?.id,
    practiceSession: value.sessions.practice?.id,
    practice: target.kind === "practice" ? target.practice_id : undefined,
    material: target.kind === "material" ? target.material_id : undefined,
    position: value.locator ? JSON.stringify(value.locator) : undefined,
    tab: node ? "map" : target.kind === "practice" ? "practice" : target.kind === "material" ? "resources" : "session"};
}

interface NextStep {
  loading: boolean;
  route?: {version: number; goal: string; count: number};
  onMap: () => void;
  onPlan: () => void;
  onRecords: () => void;
}

const reasons: Record<string, string> = {
  RESUME_SOURCE_CHANGED: "原资料版本或练习步骤已变化，请重新选择。",
  RESUME_TARGET_MISMATCH: "原练习和当前节点版本不匹配，请从记录查看原来的练习。",
  RESUME_SESSION_MISMATCH: "原讨论已无法在这个空间打开，可从学习记录查看来源。",
};

export function LearningResume({projectId, spaceId, onOpen, next}: {
  projectId: string; spaceId: string; onOpen: (route: PageRoute) => void; next?: NextStep;
}) {
  const [state, setState] = useState<ResumeState>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState(undefined); setError("");
    // StrictMode can immediately dispose the first effect. Do not start a duplicate read.
    void Promise.resolve().then(async () => {
      if (controller.signal.aborted) return;
      const value = await resumeApi.get(spaceId, controller.signal);
      if (!controller.signal.aborted) setState(value);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(humanError(failure));
    });
    return () => controller.abort();
  }, [spaceId, attempt]);

  const target = state && resumeRoute(projectId, spaceId, state);
  const route = target && !routeError(target) ? target : undefined;
  const reason = state?.reason;
  const active = next?.route;
  const secondary = next && (active || !next.loading) && <button onClick={active ? next.onMap : next.onPlan}>
    {active ? "打开学习地图" : "路线共创"}
  </button>;
  if (error) return <div role="status"><p>续学位置暂不可读取。{error}</p>
    <button onClick={() => setAttempt(value => value + 1)}>重试读取</button></div>;
  if (!state || (!state.target && next?.loading)) return <p role="status">正在读取续学位置…</p>;
  if (route) return <>
    <span className="lead-label">继续上次学习</span>
    <h2>{state.title || "已保存的学习位置"}</h2>
    {state.updated_at && <p>{time(state.updated_at)}</p>}
    <div className="row-actions">
      <button type="button" className="primary" onClick={() => onOpen(route)}>打开上次学习位置</button>
      {secondary}
    </div>
  </>;
  if (state.target) return <>
    <span className="lead-label">继续上次学习</span>
    <h2>原位置已不可恢复</h2>
    <p>{reason && reasons[reason] || "请从资料库或学习记录中重新选择。"}</p>
    {reason && !reasons[reason] && <details><summary>查看详情</summary>{reason}</details>}
    {next && <div className="row-actions"><button className="primary" onClick={next.onRecords}>查看学习记录</button>{secondary}</div>}
  </>;
  if (!next) return <p>阅读、讨论或保存练习后，这里会保留续学位置。</p>;
  return <>
    <span className="lead-label">{active ? `当前路线 · 版本 ${active.version} · ${active.count} 个节点` : "开始学习"}</span>
    <h2>{active?.goal || (active ? "从学习地图选择节点" : "还没有已启用路线")}</h2>
    <p>{active ? "选择一个节点，开始阅读、讨论或练习。" : "说说学习目标和已有基础，预览路线后由你确认启用。"}</p>
    <div className="row-actions">
      <button type="button" className="primary" onClick={active ? next.onMap : next.onPlan}>{active ? "打开学习地图" : "路线共创"}</button>
      <button type="button" onClick={active ? next.onPlan : next.onRecords}>{active ? "调整路线" : "查看学习记录"}</button>
    </div>
  </>;
}
