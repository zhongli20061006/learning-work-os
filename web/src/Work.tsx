import { useState } from "react";
import { api } from "./api";
import type { Proposal } from "./types";
import { Badge, Empty, Field, Modal, Panel, time } from "./ui";
import type { WorkspaceProps } from "./ui";

export function Work(
  props: WorkspaceProps & {
    section: string;
    navigate: (section: string) => void;
  },
) {
  const { overview, section, navigate } = props;
  if (section === "proposals") return <Proposals {...props} />;
  if (section === "tasks") return <Tasks {...props} />;
  return (
    <>
      <div className="feature-grid work-grid">
        <Panel title="方案先于执行">
          <p className="muted">
            写清目标、假设、方法、风险和验收标准。确认方案后才创建任务。
          </p>
          <div className="actual-count">
            <strong>
              {
                overview.proposals.filter(
                  (proposal) => proposal.status === "draft",
                ).length
              }
            </strong>
            <span>份待确认方案</span>
          </div>
          <button onClick={() => navigate("proposals")}>查看与编写方案</button>
        </Panel>
        <Panel title="逐项交付">
          <p className="muted">
            为每次运行选择权限，在本机沙箱中执行。检查差异并验收成果。
          </p>
          <div className="actual-count">
            <strong>
              {overview.tasks.filter((task) => task.status !== "done").length}
            </strong>
            <span>个待验收任务</span>
          </div>
          <button onClick={() => navigate("tasks")}>查看任务与运行</button>
        </Panel>
      </div>
      <Panel title="工作约定">
        <ol className="principles">
          <li>
            <span>01</span>
            <div>
              <h3>先确认方案</h3>
              <p>草稿由你审核，确认时明确验收标准。</p>
            </div>
          </li>
          <li>
            <span>02</span>
            <div>
              <h3>按权限运行</h3>
              <p>L0 只读；L1 允许在任务副本中修改。额外权限由运行审批处理。</p>
            </div>
          </li>
          <li>
            <span>03</span>
            <div>
              <h3>检查后验收</h3>
              <p>执行结束后查看文件差异。验收并应用才会更新导入源项目。</p>
            </div>
          </li>
        </ol>
      </Panel>
    </>
  );
}
const blankProposal = {
  title: "",
  goal: "",
  background: "",
  hypothesis: "",
  method: "",
  risks: "",
  acceptance_criteria: "",
  material_id: "",
};
function Proposals({ overview, action, busy, openRun }: WorkspaceProps) {
  const [editing, setEditing] = useState<Partial<Proposal>>();
  const [goal, setGoal] = useState(overview.project.goal);
  const [materialId, setMaterialId] = useState("");
  return (
    <>
      <Panel
        title="从目标形成方案"
        actions={
          <button
            onClick={() =>
              setEditing({ ...blankProposal, goal: overview.project.goal })
            }
          >
            新建方案
          </button>
        }
      >
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            const run = await action(() =>
              api.generateProposal(
                overview.project.id,
                goal.trim(),
                materialId || undefined,
              ),
            );
            if (run) openRun(run);
          }}
        >
          <div className="form-grid">
            <Field label="方案生成目标">
              <input
                required
                value={goal}
                onChange={(event) => setGoal(event.target.value)}
              />
            </Field>
            <Field label="关联本地材料">
              <select
                value={materialId}
                onChange={(event) => setMaterialId(event.target.value)}
              >
                <option value="">不关联材料</option>
                {overview.materials.map((material) => (
                  <option key={material.id} value={material.id}>
                    {material.title}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <button disabled={busy || !goal.trim()}>AI 生成方案草稿</button>
        </form>
        <p className="fine-print">
          AI 生成消耗 API 额度。也可以手动新建和编辑方案。
        </p>
      </Panel>
      {overview.proposals.length ? (
        <div className="stack">
          {overview.proposals.map((proposal) => (
            <Panel key={proposal.id}>
              <div className="card-meta">
                <span>
                  方案版本 {proposal.version} · {time(proposal.created_at)}
                </span>
                <Badge status={proposal.status} />
              </div>
              <h2>{proposal.title}</h2>
              <dl className="proposal-details">
                {(
                  [
                    "goal",
                    "background",
                    "hypothesis",
                    "method",
                    "risks",
                    "acceptance_criteria",
                  ] as const
                ).map((key) => (
                  <div key={key}>
                    <dt>
                      {
                        {
                          goal: "目标",
                          background: "背景",
                          hypothesis: "假设",
                          method: "方法",
                          risks: "风险",
                          acceptance_criteria: "验收标准",
                        }[key]
                      }
                    </dt>
                    <dd>{proposal[key] || "未填写"}</dd>
                  </div>
                ))}
              </dl>
              {proposal.material_id && (
                <p className="fine-print">
                  关联材料：
                  {overview.materials.find(
                    (material) => material.id === proposal.material_id,
                  )?.title || proposal.material_id}
                </p>
              )}
              {proposal.status === "draft" && (
                <div className="row-actions">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      void action(
                        () => api.proposalDecision(proposal.id, "confirm"),
                        "方案已确认，任务已创建",
                      )
                    }
                  >
                    确认方案并创建任务
                  </button>
                  <button onClick={() => setEditing({ ...proposal })}>
                    编辑方案
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void action(
                        () => api.proposalDecision(proposal.id, "reject"),
                        "方案草稿已拒绝",
                      )
                    }
                  >
                    拒绝方案
                  </button>
                </div>
              )}
            </Panel>
          ))}
        </div>
      ) : (
        <Empty
          title="把一个想法写成可验证的方案"
          action={
            <button
              onClick={() =>
                setEditing({ ...blankProposal, goal: overview.project.goal })
              }
            >
              新建方案
            </button>
          }
        >
          明确验收标准后，再决定是否执行。
        </Empty>
      )}
      {editing && (
        <Modal
          title={editing.id ? "编辑方案" : "新建方案"}
          close={() => setEditing(undefined)}
        >
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const data = {
                title: editing.title,
                goal: editing.goal,
                background: editing.background,
                hypothesis: editing.hypothesis,
                method: editing.method,
                risks: editing.risks,
                acceptance_criteria: editing.acceptance_criteria,
                material_id: editing.material_id || null,
              };
              const proposal = await action(
                () =>
                  editing.id
                    ? api.updateProposal(editing.id, data)
                    : api.proposal(overview.project.id, data),
                "方案草稿已保存",
              );
              if (proposal) setEditing(undefined);
            }}
          >
            {(
              [
                "title",
                "goal",
                "background",
                "hypothesis",
                "method",
                "risks",
                "acceptance_criteria",
              ] as const
            ).map((key) => (
              <Field
                key={key}
                label={
                  {
                    title: "方案标题",
                    goal: "方案目标",
                    background: "背景",
                    hypothesis: "假设",
                    method: "方法",
                    risks: "风险",
                    acceptance_criteria: "验收标准",
                  }[key]
                }
              >
                {key === "title" ? (
                  <input
                    required
                    value={editing[key] || ""}
                    onChange={(event) =>
                      setEditing({ ...editing, [key]: event.target.value })
                    }
                  />
                ) : (
                  <textarea
                    required={key === "goal" || key === "acceptance_criteria"}
                    rows={key === "acceptance_criteria" ? 3 : 2}
                    value={editing[key] || ""}
                    onChange={(event) =>
                      setEditing({ ...editing, [key]: event.target.value })
                    }
                  />
                )}
              </Field>
            ))}
            <Field label="关联材料">
              <select
                value={editing.material_id || ""}
                onChange={(event) =>
                  setEditing({ ...editing, material_id: event.target.value })
                }
              >
                <option value="">不关联材料</option>
                {overview.materials.map((material) => (
                  <option key={material.id} value={material.id}>
                    {material.title}
                  </option>
                ))}
              </select>
            </Field>
            <div className="form-actions">
              <button type="button" onClick={() => setEditing(undefined)}>
                取消
              </button>
              <button className="primary" disabled={busy}>
                保存方案草稿
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
function Tasks({
  overview,
  action,
  busy,
  openRun,
  executionEnabled,
}: WorkspaceProps) {
  const [permissions, setPermissions] = useState<Record<string, 0 | 1>>({});
  return (
    <>
      <div className="section-toolbar">
        <div>
          <h2>任务与运行</h2>
          <p className="muted">
            确认方案产生任务。运行成果须经过差异检查与验收。
          </p>
        </div>
      </div>
      {!executionEnabled && (
        <div className="runtime-blocked" role="status">
          原生沙箱尚未通过检测，Codex
          执行已停用。请到「设置与用量」检测本机执行环境。
        </div>
      )}
      {overview.tasks.length ? (
        <div className="stack">
          {overview.tasks.map((task) => {
            const runs = overview.runs.filter((run) => run.task_id === task.id);
            const active = runs.some((run) =>
              [
                "queued",
                "running",
                "awaiting_approval",
                "awaiting_review",
              ].includes(run.status),
            );
            return (
              <Panel key={task.id}>
                <div className="card-meta">
                  <span>任务</span>
                  <Badge status={task.status} />
                </div>
                <h2>{task.title}</h2>
                <p className="pre-wrap">{task.instructions}</p>
                <div className="acceptance">
                  <span className="eyebrow">验收标准</span>
                  <p className="pre-wrap">{task.acceptance_criteria}</p>
                </div>
                {task.status !== "done" && (
                  <div className="row-actions">
                    <Field label={`${task.title}的执行权限`}>
                      <select
                        value={permissions[task.id] || 0}
                        onChange={(event) =>
                          setPermissions({
                            ...permissions,
                            [task.id]: Number(event.target.value) as 0 | 1,
                          })
                        }
                      >
                        <option value={0}>L0 · 只读分析</option>
                        <option value={1}>L1 · 任务副本内修改</option>
                      </select>
                    </Field>
                    <button
                      className="primary"
                      disabled={busy || active || !executionEnabled}
                      onClick={async () => {
                        const run = await action(() =>
                          api.startTask(task.id, permissions[task.id] || 0),
                        );
                        if (run) openRun(run);
                      }}
                    >
                      {active ? "已有活动运行" : "启动 Codex 执行"}
                    </button>
                  </div>
                )}
                {runs.length > 0 && (
                  <div className="record-list">
                    {runs.map((run) => (
                      <button
                        key={run.id}
                        className="record-button"
                        onClick={() => openRun(run)}
                      >
                        <span>
                          运行 {run.id.slice(0, 8)}
                          <small>
                            {time(run.created_at)} · L{run.permission_level}
                          </small>
                        </span>
                        <Badge status={run.status} />
                      </button>
                    ))}
                  </div>
                )}
              </Panel>
            );
          })}
        </div>
      ) : (
        <Empty title="还没有执行任务">
          在方案分区确认一份草稿后，对应任务会出现在这里。
        </Empty>
      )}
      {overview.runs.length > 0 && (
        <Panel title="全部项目运行">
          <div className="record-list">
            {overview.runs.map((run) => (
              <button
                key={run.id}
                className="record-button"
                onClick={() => openRun(run)}
              >
                <span>
                  {run.kind} · {run.id.slice(0, 8)}
                  <small>{time(run.created_at)}</small>
                </span>
                <Badge status={run.status} />
              </button>
            ))}
          </div>
        </Panel>
      )}
    </>
  );
}
