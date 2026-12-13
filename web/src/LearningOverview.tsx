import type { GraphDetail, Practice, Session, Space, SpaceOverview } from "./domainTypes";
import type { Material, Project } from "./types";
import { Badge, Empty, Panel, time } from "./ui";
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
  onOpenMemory,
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
  onOpenMemory: () => void;
  onContinueSession: (sessionId: string) => void;
  onOpenMaterial: (material: Material, path?: string) => void;
  onOpenLibrary: () => void;
  onOpenPractice: (practice?: Practice) => void;
  onResume?: (route: PageRoute) => void;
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
        <span className="eyebrow">LEARNING / {space.name}</span>
        <h1 id="learning-overview-title">学习概览</h1>
        <p>{project.goal || "从当前已启用路线继续，或打开真实学习记录。"}</p>
      </div>
      <div className="row-actions">
        <button type="button" className="primary" onClick={onOpenMap}>打开学习地图</button>
        <button type="button" onClick={onOpenRecords}>查看学习记录</button>
      </div>
    </header>

    <div className="learning-overview-grid">
      {onResume && <LearningResume projectId={project.id} spaceId={space.id} onOpen={onResume} />}
      <Panel title="当前学习路线">
        {active ? <>
          <div className="row-between"><strong>{graph?.graph.goal || "已启用路线"}</strong><Badge status="confirmed" /></div>
          <p className="fine-print">地图版本 {active.version} · {active.nodes.length} 个节点 · {active.edges.length} 条关系</p>
          <p>{active.nodes.slice(0, 3).map(node => node.title).join("、") || "此版本还没有节点。"}</p>
          <div className="row-actions">
            <button type="button" onClick={onOpenMap}>继续当前路线</button>
            <button type="button" onClick={onStartPlanning}>{active ? "调整路线" : "路线共创"}</button>
          </div>
        </> : <>
          <Empty title="还没有已启用路线">打开学习地图，或主动进入路线共创后确认一份候选。</Empty>
          <div className="row-actions"><button type="button" className="primary" onClick={onStartPlanning}>路线共创</button></div>
        </>}
      </Panel>

      <Panel title="继续最近学习">
        {recent.length ? <div className="record-list">
          {recent.slice(0, 6).map(session => <button type="button" className="record-button" key={session.id}
            onClick={() => onContinueSession(session.id)}>
            <span>{session.title || "历史讨论"}<small>{sessionLabel(session)} · {time(session.updated_at)}</small></span>
            <span className="tiny">查看原会话</span>
          </button>)}
        </div> : <Empty title="尚无真实会话">首次开始讨论或练习后，这里才会出现可恢复来源。</Empty>}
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
        </div> : <Empty title="尚无练习">练习作为独立可寻址工作区，不会因导航入口减少而消失。</Empty>}
        <div className="row-actions"><button type="button" onClick={() => onOpenPractice()}>打开练习工作区</button></div>
      </Panel>

      <Panel title="记录与记忆职责">
        <p><strong>学习记录</strong>承接真实活动、会话、练习结果与来源恢复。</p>
        <p><strong>记忆管理</strong>独立承接待确认候选、项目与个人长期记忆及其作用域。</p>
        <div className="row-actions">
          <button type="button" onClick={onOpenRecords}>进入学习记录</button>
          <button type="button" onClick={onOpenMemory}>进入记忆管理</button>
        </div>
        <p className="fine-print">概览不自动恢复暂停会话，不后台生成摘要，也不会仅因打开页面调用模型。</p>
      </Panel>
    </div>
  </section>;
}
