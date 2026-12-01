import { useEffect, useState } from "react";
import { domainApi } from "./domainApi";
import type {
  GraphCandidate,
  GraphDetail,
  GraphVersion,
  Space,
} from "./domainTypes";
import { Field, Panel, humanError } from "./ui";
import type { Action } from "./ui";
import type { OpenOriginSession } from "./SharedContentPanel";

export function SpaceCreationPanel({
  space,
  action,
  busy,
  onChanged,
  openOrigin,
  refreshKey,
  onFormSettled,
}: {
  space: Space;
  action: Action;
  busy: boolean;
  onChanged: () => void;
  openOrigin: OpenOriginSession;
  refreshKey: number;
  onFormSettled: (form: HTMLFormElement) => void;
}) {
  const [taskTitle, setTaskTitle] = useState("");
  const [taskInstructions, setTaskInstructions] = useState("");
  const [taskCriteria, setTaskCriteria] = useState("");
  const [materialPath, setMaterialPath] = useState("");
  const [sessionTitle, setSessionTitle] = useState("");
  const [nodeTitle, setNodeTitle] = useState("");
  const [nodeObjective, setNodeObjective] = useState("");
  const [nodePoints, setNodePoints] = useState("");
  const [graph, setGraph] = useState<GraphDetail>();
  const [candidate, setCandidate] = useState<GraphVersion>();
  const [error, setError] = useState("");
  const learning = space.capabilities.includes("learning");
  useEffect(() => {
    let alive = true;
    setGraph(undefined);
    setCandidate(undefined);
    setError("");
    setTaskTitle("");
    setTaskInstructions("");
    setTaskCriteria("");
    setMaterialPath("");
    setSessionTitle("");
    setNodeTitle("");
    setNodeObjective("");
    setNodePoints("");
    if (learning)
      domainApi
        .graph(space.id)
        .then((result) => {
          if (alive) setGraph(result);
        })
        .catch((failure) => {
          if (alive) setError(humanError(failure));
        });
    return () => {
      alive = false;
    };
  }, [space.id, learning]);

  const saveNode = async (form: HTMLFormElement) => {
    if (!graph || !nodeTitle.trim() || !nodeObjective.trim()) return;
    const active = graph.active_version;
    const nodes: GraphCandidate["nodes"] = (active?.nodes || []).map(
      (node) => ({
        client_key: node.node_id,
        node_id: node.node_id,
        title: node.title,
        objective: node.objective,
        knowledge_points: node.knowledge_points,
      }),
    );
    nodes.push({
      client_key: `new-${crypto.randomUUID()}`,
      node_id: null,
      title: nodeTitle.trim(),
      objective: nodeObjective.trim(),
      knowledge_points: nodePoints
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean),
    });
    const saved = await action(
      () =>
        domainApi.candidate(graph.graph.id, {
          base_version_id: graph.graph.active_version_id,
          nodes,
          edges: (active?.edges || []).map((edge) => ({
            source_key: edge.source_node_id,
            target_key: edge.target_node_id,
            kind: edge.kind,
          })),
        }),
      "节点候选已保存，等待确认",
    );
    if (saved) {
      setCandidate(saved);
      onFormSettled(form);
      onChanged();
    }
  };
  const confirmNode = async (form?: HTMLFormElement) => {
    if (!candidate || !graph) return;
    const confirmed = await action(
      () =>
        domainApi.graphDecision(
          candidate.id,
          "confirm",
          candidate.base_version_id,
        ),
      "节点候选已确认",
    );
    if (!confirmed) return;
    if (form) onFormSettled(form);
    setCandidate(undefined);
    setNodeTitle("");
    setNodeObjective("");
    setNodePoints("");
    try {
      setGraph(await domainApi.graph(space.id));
    } catch (failure) {
      setError(humanError(failure));
    }
    onChanged();
  };

  return (
    <Panel title="在此 Space 创建内容" className="project-structure-form-area">
      <p className="fine-print">
        创建不自动启动 AI 或执行器。任务仍可在独立 Work 中管理，材料只关联当前
        Space，Session 保留此 Space 来源。
      </p>
      {error && (
        <div role="alert" className="alert error">
          {error}
        </div>
      )}
      {space.status !== "active" ? (
        <p className="muted">此 Space 已归档，不能新建内容。</p>
      ) : (
        <>
          <form
            className="domain-form"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              if (!taskTitle.trim()) return;
              const created = await action(
                () =>
                  domainApi.createSpaceTask(space.id, {
                    title: taskTitle.trim(),
                    instructions: taskInstructions,
                    acceptance_criteria: taskCriteria,
                    status: "planned",
                  }),
                "Space 任务已创建",
              );
              if (created) {
                setTaskTitle("");
                setTaskInstructions("");
                setTaskCriteria("");
                onFormSettled(form);
                onChanged();
              }
            }}
          >
            <h3>手工任务</h3>
            <Field label="Space 新任务名称">
              <input
                required
                value={taskTitle}
                onChange={(event) => setTaskTitle(event.target.value)}
              />
            </Field>
            <Field label="Space 任务说明">
              <textarea
                rows={2}
                value={taskInstructions}
                onChange={(event) => setTaskInstructions(event.target.value)}
              />
            </Field>
            <Field label="Space 任务完成标准">
              <textarea
                rows={2}
                value={taskCriteria}
                onChange={(event) => setTaskCriteria(event.target.value)}
              />
            </Field>
            <button className="primary" disabled={busy || !taskTitle.trim()}>
              在此 Space 创建任务
            </button>
          </form>
          {learning && (
            <form
              className="domain-form"
              onSubmit={(event) => {
                event.preventDefault();
                void saveNode(event.currentTarget);
              }}
            >
              <h3>手工学习节点</h3>
              <p className="fine-print">
                保留已有节点与关系，先保存候选，确认后才成为当前能力地图。
              </p>
              <Field label="Space 新节点名称">
                <input
                  required
                  value={nodeTitle}
                  disabled={!!candidate}
                  onChange={(event) => setNodeTitle(event.target.value)}
                />
              </Field>
              <Field label="Space 节点目标">
                <textarea
                  required
                  rows={2}
                  value={nodeObjective}
                  disabled={!!candidate}
                  onChange={(event) => setNodeObjective(event.target.value)}
                />
              </Field>
              <Field label="Space 节点知识点" hint="每行一个知识点">
                <textarea
                  rows={2}
                  value={nodePoints}
                  disabled={!!candidate}
                  onChange={(event) => setNodePoints(event.target.value)}
                />
              </Field>
              <button
                className="primary"
                disabled={
                  busy ||
                  !graph ||
                  !!candidate ||
                  !nodeTitle.trim() ||
                  !nodeObjective.trim()
                }
              >
                保存节点候选
              </button>
              {candidate && (
                <div className="candidate-version">
                  <h3>待确认节点：{candidate.nodes.at(-1)?.title}</h3>
                  <p>
                    候选包含 {candidate.nodes.length} 个节点、
                    {candidate.edges.length} 条关系。
                  </p>
                  <div className="row-actions">
                    <button
                      type="button"
                      className="primary"
                      disabled={busy}
                      onClick={(event) => void confirmNode(event.currentTarget.closest("form") || undefined)}
                    >
                      确认节点候选
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={async (event) => {
                        const form = event.currentTarget.closest("form");
                        const rejected = await action(
                          () =>
                            domainApi.graphDecision(
                              candidate.id,
                              "reject",
                              candidate.base_version_id,
                            ),
                          "节点候选已拒绝",
                        );
                        if (rejected) {
                          setCandidate(undefined);
                          if (form instanceof HTMLFormElement) onFormSettled(form);
                          onChanged();
                        }
                      }}
                    >
                      拒绝节点候选
                    </button>
                  </div>
                </div>
              )}
            </form>
          )}
          <form
            className="domain-form"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              if (!materialPath.trim()) return;
              const created = await action(
                () =>
                  domainApi.importSpaceMaterial(space.id, materialPath.trim()),
                "材料已导入当前 Space",
              );
              if (created) {
                setMaterialPath("");
                onFormSettled(form);
                onChanged();
              }
            }}
          >
            <h3>材料快照</h3>
            <Field label="Space 材料目录">
              <input
                required
                value={materialPath}
                onChange={(event) => setMaterialPath(event.target.value)}
                placeholder="本机已有项目目录"
              />
            </Field>
            <button className="primary" disabled={busy || !materialPath.trim()}>
              导入到当前 Space
            </button>
          </form>
          <form
            className="domain-form"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              if (!sessionTitle.trim()) return;
              const created = await action(
                () =>
                  domainApi.createSession(space.id, sessionTitle.trim(), {
                    kind: "space",
                    space_id: space.id,
                  }),
                "Session 已创建，未发送消息",
              );
              if (created) {
                setSessionTitle("");
                onFormSettled(form);
                onChanged();
              }
            }}
          >
            <h3>Session</h3>
            <Field label="Space 新 Session 名称">
              <input
                required
                value={sessionTitle}
                onChange={(event) => setSessionTitle(event.target.value)}
              />
            </Field>
            <button className="primary" disabled={busy || !sessionTitle.trim()}>
              在此 Space 创建 Session
            </button>
          </form>
          <SpaceSessionList
            space={space}
            openOrigin={openOrigin}
            busy={busy}
            refreshKey={refreshKey}
          />
        </>
      )}
    </Panel>
  );
}

function SpaceSessionList({
  space,
  openOrigin,
  busy,
  refreshKey,
}: {
  space: Space;
  openOrigin: OpenOriginSession;
  busy: boolean;
  refreshKey: number;
}) {
  const [sessions, setSessions] = useState<
    Awaited<ReturnType<typeof domainApi.spaceOverview>>["sessions"]
  >([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    domainApi
      .spaceOverview(space.id)
      .then((result) => {
        if (alive) setSessions(result.sessions);
      })
      .catch((failure) => {
        if (alive) setError(humanError(failure));
      });
    return () => {
      alive = false;
    };
  }, [space.id, refreshKey]);
  return (
    <div>
      {error && <p role="alert">{error}</p>}
      {sessions.map((session) => (
        <div key={session.id} className="association-row">
          <span>{session.title}</span>
          <button
            disabled={busy}
            onClick={() =>
              void openOrigin(space.project_id, space.id, session.id, "view").catch(
                (failure) => setError(humanError(failure)),
              )
            }
          >
            在原 Space 打开 {session.title}
          </button>
        </div>
      ))}
    </div>
  );
}
