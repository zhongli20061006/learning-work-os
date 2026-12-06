import {useState} from "react";
import type {PlanDraft, PlanEdge, PlanNode, PlanningVersion} from "./learningPlanningTypes";

const statusNames: Record<string, string> = {draft: "候选", confirmed: "已确认", rejected: "已拒绝"};

export function PlanningCandidatePane({
  versions, selectedId, currentId, baseline, active, draft, dirty, expanded, editable, busy, canSave,
  onSelect, onEdit, onOpenEditor, onSave, onDiscard, onDecide,
}: {
  versions: PlanningVersion[]; selectedId: string | null; currentId?: string | null;
  baseline: PlanningVersion | null; active: PlanningVersion | null; draft: PlanDraft;
  dirty: boolean; expanded: boolean; editable: boolean; busy: boolean; canSave: boolean;
  onSelect: (id: string) => void; onEdit: (draft: PlanDraft) => void; onOpenEditor: () => void;
  onSave: () => void; onDiscard: () => void; onDecide: (decision: "confirm" | "reject") => void;
}) {
  const [editingKey, setEditingKey] = useState("");
  const selected = versions.find(item => item.id === selectedId);
  const known = new Map(baseline?.nodes.map(node => [node.node_id, node]));
  const draftIds = new Set(draft.nodes.map(node => node.node_id));
  const titles = new Map(draft.nodes.map(node => [node.client_key, node.title]));
  const removed = (baseline?.nodes ?? []).filter(node => !draftIds.has(node.node_id));
  const changes = draft.nodes.map(node => {
    const previous = node.node_id ? known.get(node.node_id) : undefined;
    if (!previous) return "新增";
    const changed = previous.title !== node.title || previous.objective !== node.objective ||
      JSON.stringify(previous.knowledge_points) !== JSON.stringify(node.knowledge_points);
    return changed ? "已修改" : "";
  });
  const added = changes.filter(change => change === "新增").length;
  const changed = changes.filter(change => change === "已修改").length;
  const statistics = `新增 ${added} · 修改 ${changed} · 移除 ${removed.length}`;
  const hasRoute = Boolean(draft.goal.trim() || draft.nodes.length);
  const canDecide = editable && !busy && !dirty && selected?.status === "draft" && selected.id === currentId;

  const updateNode = (index: number, edit: Partial<PlanNode>) => onEdit({...draft,
    nodes: draft.nodes.map((node, position) => position === index ? {...node, ...edit} : node),
  });
  const move = (index: number, offset: number) => {
    const nodes = [...draft.nodes];
    [nodes[index], nodes[index + offset]] = [nodes[index + offset], nodes[index]];
    onEdit({...draft, nodes});
  };
  const addNode = () => {
    const client_key = crypto.randomUUID();
    onEdit({...draft, nodes: [...draft.nodes, {client_key, node_id: null, title: "新节点", objective: "", knowledge_points: []}]});
    setEditingKey(client_key);
  };
  const removeNode = (node: PlanNode) => {
    onEdit({...draft, nodes: draft.nodes.filter(item => item.client_key !== node.client_key),
      edges: draft.edges.filter(edge => edge.source_key !== node.client_key && edge.target_key !== node.client_key)});
    setEditingKey("");
  };
  const updateEdge = (index: number, edit: Partial<PlanEdge>) => onEdit({...draft,
    edges: draft.edges.map((edge, position) => position === index ? {...edge, ...edit} : edge),
  });

  return <section className="planner-candidate" aria-label="候选路线编辑">
    <header className="planner-candidate-heading">
      <label>版本预览<select aria-label="路线版本预览" value={selectedId ?? ""}
        onChange={event => {onSelect(event.target.value); setEditingKey("");}}>
        <option value="">空白候选</option>
        {versions.map(version => <option key={version.id} value={version.id}>
          v{version.version} · {statusNames[version.status] || version.status}{version.id === currentId ? " · 当前候选" : ""}
        </option>)}
      </select></label>
      {hasRoute && <p className="planner-change-summary" aria-label="路线变更统计">{statistics}</p>}
      {selected?.status === "draft" && <div className="button-row planner-decision">
        <button className="primary" disabled={!canDecide} onClick={() => onDecide("confirm")}>确认启用此路线</button>
        <button className="quiet" disabled={!canDecide} onClick={() => onDecide("reject")}>拒绝此候选</button>
      </div>}
    </header>
    <div className="planner-candidate-body">
      {!hasRoute && !expanded ? <div className="planner-empty-route">
        <h3>在这里预览你的学习路线</h3>
        <p>告诉 AI 你想学什么，生成包含学习目标、节点和前置关系的初稿。</p>
        {editable && <button className="quiet" disabled={busy} onClick={onOpenEditor}>或从空白手动创建</button>}
      </div> : <>
        <label className="planner-goal">候选目标<textarea aria-label="候选目标" disabled={!editable} maxLength={20000}
          rows={2} value={draft.goal} onChange={event => onEdit({...draft, goal: event.target.value})} /></label>
        <div className="planner-node-list">
          {draft.nodes.map((node, index) => <article className="planner-node-card" key={node.client_key}>
            <header>
              <h3><span aria-hidden="true">{index + 1}. </span><span>{node.title || "未命名节点"}</span></h3>
              {changes[index] && <span className="planner-change-badge">{changes[index]}</span>}
              {editable && <button className="quiet" aria-expanded={editingKey === node.client_key}
                onClick={() => setEditingKey(editingKey === node.client_key ? "" : node.client_key)}>
                {editingKey === node.client_key ? "收起编辑" : "编辑"}
              </button>}
            </header>
            {node.objective && <p className="pre-wrap">{node.objective}</p>}
            <ul className="planner-node-tags">
              {node.knowledge_points.filter(point => point.trim()).map((point, index) => <li key={index}>{point}</li>)}
              {draft.edges.filter(edge => edge.kind === "prerequisite" && edge.target_key === node.client_key)
                .map(edge => <li className="planner-prerequisite" key={edge.source_key}>前置 · {titles.get(edge.source_key)}</li>)}
            </ul>
            {editable && editingKey === node.client_key && <div className="planner-node-form">
              <label>标题<input aria-label={`节点 ${index + 1} 标题`} maxLength={200} value={node.title}
                onChange={event => updateNode(index, {title: event.target.value})} /></label>
              <label>学习目标<textarea aria-label={`节点 ${index + 1} 目标`} maxLength={20000} rows={2} value={node.objective}
                onChange={event => updateNode(index, {objective: event.target.value})} /></label>
              <label>知识点（每行一项）<textarea aria-label={`节点 ${index + 1} 知识点`}
                rows={2} value={node.knowledge_points.join("\n")}
                onChange={event => updateNode(index, {knowledge_points: event.target.value.split("\n")})} /></label>
              <div className="button-row">
                <button disabled={index === 0} onClick={() => move(index, -1)}>上移节点 {index + 1}</button>
                <button disabled={index === draft.nodes.length - 1} onClick={() => move(index, 1)}>下移节点 {index + 1}</button>
                <button onClick={() => removeNode(node)}>删除节点 {index + 1}</button>
              </div>
            </div>}
          </article>)}
        </div>
        {editable && <button className="quiet" aria-label="手动添加节点" disabled={draft.nodes.length >= 200}
          onClick={addNode}>+ 手动添加节点</button>}
        {(editable || draft.edges.length > 0) && <details className="planner-relations">
          <summary>关系编辑（{draft.edges.length}）</summary>
          {draft.edges.map((edge, index) => <div className="planner-edge" key={index}>
            <select aria-label={`关系 ${index + 1} 起点`} disabled={!editable} value={edge.source_key}
              onChange={event => updateEdge(index, {source_key: event.target.value})}>
              {draft.nodes.map(node => <option key={node.client_key} value={node.client_key}>{node.title}</option>)}
            </select>
            <select aria-label={`关系 ${index + 1} 类型`} disabled={!editable} value={edge.kind}
              onChange={event => updateEdge(index, {kind: event.target.value as PlanEdge["kind"]})}>
              <option value="contains">包含</option><option value="prerequisite">前置</option>
            </select>
            <select aria-label={`关系 ${index + 1} 终点`} disabled={!editable} value={edge.target_key}
              onChange={event => updateEdge(index, {target_key: event.target.value})}>
              {draft.nodes.map(node => <option key={node.client_key} value={node.client_key}>{node.title}</option>)}
            </select>
            {editable && <button onClick={() => onEdit({...draft,
              edges: draft.edges.filter((_, position) => index !== position)})}>删除关系 {index + 1}</button>}
          </div>)}
          {editable && <button disabled={draft.nodes.length < 2 || draft.edges.length >= 500} onClick={() => onEdit({...draft,
            edges: [...draft.edges, {source_key: draft.nodes[0].client_key, target_key: draft.nodes[1].client_key, kind: "prerequisite"}],
          })}>添加关系</button>}
        </details>}
        {!!removed.length && <section className="planner-removed" aria-label="已移除节点">
          <h3>已移除节点</h3><ul>{removed.map(node => <li key={node.node_id}>{node.title}</li>)}</ul>
        </section>}
        <details className="planner-diff">
          <summary>完整对比 · {statistics}</summary>
          <div className="planner-diff-columns">
            <div><h4>{baseline?.id === active?.id && active ? "当前启用路线" : "生成前路线"}</h4>
              {baseline ? <><p>{baseline.goal || "历史目标未保存"}</p>
                {baseline.nodes.map(node => <article key={node.node_id}><strong>{node.title}</strong><p>{node.objective}</p>
                  <p>{node.knowledge_points.join("、")}</p></article>)}
                <p>{baseline.edges.length} 条关系</p></> : <p>尚无路线</p>}</div>
            <div><h4>当前预览</h4><p>{draft.goal || "未填写"}</p>
              {draft.nodes.map(node => <article key={node.client_key}><strong>{node.title}</strong><p>{node.objective}</p>
                <p>{node.knowledge_points.join("、")}</p></article>)}
              <p>{draft.edges.length} 条关系</p></div>
          </div>
        </details>
      </>}
    </div>
    {dirty && <footer className="button-row planner-edit-actions">
      <button className="primary" disabled={!editable || busy || !canSave} onClick={onSave}>保存为新候选</button>
      <button disabled={busy} onClick={onDiscard}>放弃修改</button>
      {!canSave && <small>保存前请填写候选目标和各节点标题、学习目标。</small>}
    </footer>}
  </section>;
}
