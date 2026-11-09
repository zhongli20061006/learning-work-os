import {useEffect, useState} from "react";
import type {PageRoute} from "../navigation";
import {Panel, humanError, time} from "../ui";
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

export function LearningResume({projectId, spaceId, onOpen}: {
  projectId: string; spaceId: string; onOpen: (route: PageRoute) => void;
}) {
  const [state, setState] = useState<ResumeState>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setState(undefined); setError("");
    void resumeApi.get(spaceId, controller.signal).then(value => {
      if (!controller.signal.aborted) setState(value);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(humanError(failure));
    });
    return () => controller.abort();
  }, [spaceId]);
  const route = state && resumeRoute(projectId, spaceId, state);
  return <Panel title="继续上次学习">
    {error ? <p role="status">续学位置暂不可读取。{error}</p> : !state ? <p role="status">正在读取续学位置…</p> :
      route ? <><p>{state.title || "已保存的学习位置"} · {time(state.updated_at)}</p>
        <button type="button" onClick={() => onOpen(route)}>打开上次学习位置</button></> :
      state.target ? <p role="status">原位置已不可恢复，请从资料或学习记录中选择。{state.reason}</p> :
      <p className="muted">主动阅读、讨论或保存练习后，这里会保留续学位置。</p>}
  </Panel>;
}
