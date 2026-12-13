import type { GraphDetail, Practice, Session, Space, SpaceOverview } from "./domainTypes";
import type { Material, Project } from "./types";
import { Empty, Panel, time } from "./ui";
import {LearningResume} from "./learning/LearningResume";
import type {PageRoute} from "./navigation";

function sessionLabel(session: Session) {
  if (session.status === "completed") return "已完成，可只读查看";
  if (session.status === "paused") return "已暂停，打开后需显式继续";
  return "可继续";
}

export function LearningOverview({
  project,
  space,
  graph,
  spaceData,
  onOpenMap,
  onStartPlanning,
  onOpenRecords,
  onContinueSession,
  onOpenMaterial,
  onOpenLibrary,
  onOpenPractice,
  onResume,
}: {
  project: Project;
  space: Space;
  graph?: GraphDetail;
  spaceData?: SpaceOverview;
  onOpenMap: () => void;
  onStartPlanning: () => void;
  onOpenRecords: () => void;
  onContinueSession: (sessionId: string) => void;
  onOpenMaterial: (material: Material, path?: string) => void;
  onOpenLibrary: () => void;
  onOpenPractice: (practice?: Practice) => void;
  onResume: (route: PageRoute) => void;
}) {
  const active = graph?.active_version;
  const recent = [...(spaceData?.sessions || [])]
    .filter(session => session.lifecycle_state !== "redacted")
    .sort((left, right) => Date.parse(right.updated_at || right.created_at || "") - Date.parse(left.updated_at || left.created_at || ""));
  const materials = spaceData?.materials || [];
  const practices = spaceData?.practices || [];

  return <section className="learning-overview" aria-labelledby="learning-overview-title">
    <header className="learning-overview-heading">
      <div>
        <h1 id="learning-overview-title">学习概览</h1>
        <p>{project.goal || space.name}</p>
      </div>
    </header>
    <div className="learning-overview-grid">
      <section className="learning-overview-lead" aria-label="下一步">
        <LearningResume projectId={project.id} spaceId={space.id} onOpen={onResume}
          next={{loading: !graph, onMap: onOpenMap, onPlan: onStartPlanning, onRecords: onOpenRecords,
            route: active ? {version: active.version, goal: graph?.graph.goal || "", count: active.nodes.length} : undefined}} />
      </section>

      <Panel title="继续最近学习">
        {recent.length ? <div className="record-list">
          {recent.slice(0, 6).map(session => <button type="button" className="record-button" key={session.id}
            onClick={() => onContinueSession(session.id)}>
            <span>{session.title || "历史讨论"}<small>{sessionLabel(session)} · {time(session.updated_at)}</small></span>
            <span className="tiny">查看原会话</span>
          </button>)}
        </div> : <Empty title="还没有讨论">开始讨论后，可以在这里继续。</Empty>}
        <div className="row-actions"><button onClick={onOpenRecords}>进入学习记录</button></div>
      </Panel>

      <Panel title="资料工作区">
        {!space.capabilities.includes("reading") ? <p>当前空间未启用阅读，无法打开资料。</p> : <>
        {materials.length ? <div className="record-list">
          {materials.slice(0, 6).map(material => {
            const manifest = material.manifest || {};
            const path = material.uploaded ? undefined : Object.keys(manifest)[0];
            const count = material.files?.length ?? Object.keys(manifest).length;
            return <button type="button" className="record-button" key={material.id}
              aria-label={`打开资料 ${material.title}`} onClick={() => onOpenMaterial(material, path)}>
              <span>{material.title}<small>{count} 个文件{material.uploaded ? " · 资料库上传" : ""}</small></span>
              <span className="tiny">{material.uploaded || path ? "打开阅读" : "查看详情"}</span>
            </button>;
          })}
        </div> : <Empty title="还没有资料">可在资料库上传文件或导入项目快照。</Empty>}
        <button type="button" onClick={onOpenLibrary}>打开资料库</button>
        </>}
      </Panel>

      <Panel title="练习工作区">
        {practices.length ? <div className="record-list">
          {practices.slice(0, 6).map(practice => <button type="button" className="record-button" key={practice.id}
            onClick={() => onOpenPractice(practice)}>
            <span>{practice.title}<small>{practice.type || "练习"}</small></span>
            <span className="tiny">打开练习</span>
          </button>)}
        </div> : <Empty title="尚无练习">可以在学习节点生成练习，或进入练习工作区。</Empty>}
        <div className="row-actions"><button type="button" onClick={() => onOpenPractice()}>打开练习工作区</button></div>
      </Panel>

    </div>
  </section>;
}
