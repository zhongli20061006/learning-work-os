import { useEffect, useState } from "react";
import { api } from "./api";
import type {
  Exercise,
  ExerciseAttempt,
  LearningState,
  MemoryEntry,
  MemoryLayer,
  NodeContext,
} from "./types";
import { Badge, Empty, Field, Modal, Panel, time } from "./ui";
import type { WorkspaceProps } from "./ui";
import { LearningNode } from "./LearningNode";

interface LearningProps extends WorkspaceProps {
  section: string;
  navigate: (section: string) => void;
  selectedNode?: NodeContext;
  openNode: (context: NodeContext) => void;
  exerciseId: string;
  selectExercise: (id: string) => void;
  openExercise: (id: string, origin?: NodeContext) => void;
  exerciseOrigin?: NodeContext;
  conversationId: string;
  selectConversation: (id: string) => void;
}

export function Learning(props: LearningProps) {
  const { overview, section, navigate } = props;
  if (section === "roadmap" && props.selectedNode) {
    const roadmap = overview.roadmaps.find(
      (item) => item.id === props.selectedNode!.roadmap_id,
    );
    const node = roadmap?.nodes.find(
      (item) => item.id === props.selectedNode!.node_id,
    );
    return roadmap && node ? (
      <LearningNode
        key={`${roadmap.id}:${node.id}`}
        {...props}
        roadmap={roadmap}
        node={node}
      />
    ) : (
      <Empty
        title="这个学习节点已不可用"
        action={
          <button onClick={() => navigate("roadmap")}>返回学习路线</button>
        }
      >
        返回路线查看当前版本。
      </Empty>
    );
  }
  if (section === "roadmap") return <Roadmaps {...props} />;
  if (section === "exercises") return <Exercises {...props} />;
  const confirmed =
    overview.roadmaps.find(
      (roadmap) => roadmap.id === overview.project.active_roadmap_id,
    ) || overview.roadmaps.find((roadmap) => roadmap.status === "confirmed");
  const states = overview.learning_states;
  return (
    <>
      <div className="feature-grid">
        <Panel
          title="学习路线"
          actions={
            <button className="small-text" onClick={() => navigate("roadmap")}>
              查看路线 ↗
            </button>
          }
        >
          {confirmed ? (
            <>
              <div className="card-meta">
                <Badge status={confirmed.status} />
                <span>版本 {confirmed.version}</span>
              </div>
              <h3>{confirmed.title}</h3>
              <ol className="compact-nodes">
                {confirmed.nodes.slice(0, 5).map((node) => (
                  <li key={node.id}>
                    <button
                      className="small-text node-link"
                      onClick={() =>
                        props.openNode({
                          kind: "learning_node",
                          roadmap_id: confirmed.id,
                          node_id: node.id,
                        })
                      }
                    >
                      {node.title}
                    </button>
                    <Badge
                      status={
                        states.find((state) => state.node_id === node.id)
                          ?.status || "not_started"
                      }
                    />
                  </li>
                ))}
              </ol>
            </>
          ) : (
            <div className="inset-empty">
              <p>一条路线，帮助你把目标拆成可以练习的步骤。</p>
              <button onClick={() => navigate("roadmap")}>
                建立第一条路线
              </button>
            </div>
          )}
        </Panel>
        <Panel
          title="练习与检验"
          actions={<span className="tiny">PYTHON</span>}
        >
          <p className="muted">写下代码，通过测试，再用分级提示补上理解。</p>
          <div className="actual-count">
            <strong>{overview.exercises.length}</strong>
            <span>个已保存练习</span>
          </div>
          <button onClick={() => navigate("exercises")}>进入练习</button>
        </Panel>
        <Panel title="从真实项目中学习">
          <p className="muted">
            阅读本地代码，选中行号，留下标注并提出具体问题。
          </p>
          {overview.materials.length > 0 && (
            <p>{overview.materials.length} 份已导入材料</p>
          )}
          <button onClick={() => navigate("materials")}>阅读项目</button>
        </Panel>
        <Panel title="记住经过确认的理解">
          <p className="muted">
            偏好、项目决策和学习状态先作为候选，由你确认保留。
          </p>
          <button onClick={() => navigate("memory")}>查看记忆</button>
        </Panel>
      </div>
      {overview.runs.length > 0 && (
        <Panel title="最近运行">
          <div className="record-list">
            {overview.runs.slice(0, 5).map((run) => (
              <button
                className="record-button"
                key={run.id}
                onClick={() => props.openRun(run)}
              >
                <span>
                  {(
                    {
                      chat: "对话",
                      roadmap: "路线生成",
                      hint: "练习提示",
                      explain: "代码解释",
                      proposal: "方案生成",
                      exercise: "代码测试",
                      coding: "任务执行",
                    } as Record<string, string>
                  )[run.kind] || run.kind}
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

function Roadmaps({
  overview,
  action,
  busy,
  openRun,
  openNode,
}: LearningProps) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("Python 起步路线");
  const [nodes, setNodes] = useState(
    "函数与边界 | 编写并测试一个简单函数\n列表与字典 | 组织数据，明确输入和输出\n文件处理 | 从本地文件读取数据并处理异常",
  );
  const [goal, setGoal] = useState(overview.project.goal);
  return (
    <>
      <Panel
        title="路线草稿"
        actions={<button onClick={() => setEditing(true)}>编辑起步路线</button>}
      >
        <p className="muted">
          手动编辑一份起步模板，或根据目标生成草稿。草稿确认后才成为当前路线。
        </p>
        <form
          className="inline-form"
          onSubmit={async (event) => {
            event.preventDefault();
            const run = await action(() =>
              api.generateRoadmap(overview.project.id, goal),
            );
            if (run) openRun(run);
          }}
        >
          <Field label="路线生成目标">
            <input
              required
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
            />
          </Field>
          <button disabled={busy || !goal.trim()}>AI 生成路线</button>
        </form>
        <p className="fine-print">
          AI 生成使用设置中的 DeepSeek API Key 与预算。
        </p>
      </Panel>
      {overview.roadmaps.length ? (
        <div className="stack">
          {overview.roadmaps.map((roadmap) => (
            <Panel key={roadmap.id}>
              <div className="card-meta">
                <span>
                  路线版本 {roadmap.version} ·{" "}
                  {roadmap.source === "manual" ? "手动编写" : "AI 草稿"}
                </span>
                <Badge status={roadmap.status} />
              </div>
              <h2>{roadmap.title}</h2>
              <ol className="roadmap-nodes">
                {roadmap.nodes.map((node, index) => (
                  <RoadmapNodeView
                    key={node.id}
                    node={node}
                    index={index}
                    state={overview.learning_states.find(
                      (state) => state.node_id === node.id,
                    )}
                    enabled={roadmap.status === "confirmed"}
                    save={(status, notes) =>
                      action(
                        () =>
                          api.learningState(
                            overview.project.id,
                            node.id,
                            status,
                            notes,
                          ),
                        "学习状态已保存",
                      )
                    }
                    busy={busy}
                    open={
                      roadmap.status === "confirmed"
                        ? () =>
                            openNode({
                              kind: "learning_node",
                              roadmap_id: roadmap.id,
                              node_id: node.id,
                            })
                        : undefined
                    }
                  />
                ))}
              </ol>
              {roadmap.status === "draft" && (
                <div className="row-actions">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      void action(
                        () => api.roadmapDecision(roadmap.id, "confirm"),
                        "路线已确认",
                      )
                    }
                  >
                    确认路线
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void action(
                        () => api.roadmapDecision(roadmap.id, "reject"),
                        "路线草稿已拒绝",
                      )
                    }
                  >
                    拒绝草稿
                  </button>
                </div>
              )}
            </Panel>
          ))}
        </div>
      ) : (
        <Empty title="尚未建立路线">
          起步模板可编辑后保存，不需要 API Key。
        </Empty>
      )}
      {editing && (
        <Modal title="编辑起步路线" close={() => setEditing(false)}>
          <p className="muted">这是可修改的模板，保存后仍需你确认。</p>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const parsed = nodes
                .split("\n")
                .filter((line) => line.trim())
                .map((line) => {
                  const [nodeTitle, ...description] = line.split("|");
                  return {
                    id: crypto.randomUUID(),
                    title: nodeTitle.trim(),
                    description: description.join("|").trim(),
                  };
                });
              const roadmap = await action(
                () =>
                  api.roadmap(overview.project.id, {
                    title: title.trim(),
                    nodes: parsed,
                  }),
                "路线草稿已保存",
              );
              if (roadmap) setEditing(false);
            }}
          >
            <Field label="路线标题">
              <input
                required
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </Field>
            <Field label="路线节点" hint="每行一个节点；用 | 分隔标题与说明。">
              <textarea
                required
                rows={8}
                value={nodes}
                onChange={(event) => setNodes(event.target.value)}
              />
            </Field>
            <div className="form-actions">
              <button type="button" onClick={() => setEditing(false)}>
                取消
              </button>
              <button className="primary" disabled={busy || !nodes.trim()}>
                保存路线草稿
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
function RoadmapNodeView({
  node,
  index,
  state,
  enabled,
  save,
  busy,
  open,
}: {
  node: { id: string; title: string; description: string };
  index: number;
  state?: LearningState;
  enabled: boolean;
  save: (status: string, notes: string) => Promise<unknown>;
  busy: boolean;
  open?: () => void;
}) {
  const [notes, setNotes] = useState(state?.notes || "");
  const [status, setStatus] = useState(state?.status || "not_started");
  useEffect(() => {
    setNotes(state?.notes || "");
    setStatus(state?.status || "not_started");
  }, [state?.notes, state?.status]);
  return (
    <li>
      <div className="node-index">{String(index + 1).padStart(2, "0")}</div>
      <div className="node-content">
        <h3>{node.title}</h3>
        <p>{node.description}</p>
        {open && (
          <button className="node-enter" onClick={open}>
            进入节点学习 <span aria-hidden="true">↗</span>
          </button>
        )}
        {enabled && (
          <details>
            <summary>
              记录学习状态 <Badge status={state?.status || "not_started"} />
            </summary>
            <form
              className="node-form"
              onSubmit={(event) => {
                event.preventDefault();
                void save(status, notes);
              }}
            >
              <Field label={`${node.title}的学习状态`}>
                <select
                  value={status}
                  onChange={(event) => setStatus(event.target.value)}
                >
                  <option value="not_started">未开始</option>
                  <option value="in_progress">学习中</option>
                  <option value="mastered">已掌握</option>
                  <option value="needs_review">需要复习</option>
                  <option value="completed">已完成</option>
                </select>
              </Field>
              <Field label={`${node.title}的学习笔记`}>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                />
              </Field>
              <button disabled={busy}>保存状态</button>
            </form>
          </details>
        )}
      </div>
    </li>
  );
}

const initialExercise = {
  title: "函数练习：计算两个数的和",
  instructions: "实现 add(a, b)，返回两个数的和。思考负数与零的情况。",
  starter_code: "def add(a, b):\n    # 在这里完成你的实现\n    pass\n",
  solution: "def add(a, b):\n    return a + b\n",
  test_code:
    'assert add(2, 3) == 5\nassert add(-2, 2) == 0\nassert add(0, 0) == 0\nprint("3 个测试通过")\n',
};
function Exercises(props: LearningProps) {
  const { overview, action, busy } = props;
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ ...initialExercise });
  const [draftNodeId, setDraftNodeId] = useState(
    props.exerciseOrigin?.node_id || "",
  );
  const availableNodes = Array.from(
    new Map(
      overview.roadmaps
        .filter((item) => item.status === "confirmed")
        .flatMap((item) => item.nodes)
        .map((node) => [node.id, node]),
    ).values(),
  );
  const selected =
    overview.exercises.find((exercise) => exercise.id === props.exerciseId) ||
    overview.exercises[0];
  return (
    <>
      <div className="section-toolbar">
        <div>
          <h2>Python 练习</h2>
          <p className="muted">独立练习代码，在本机沙箱中运行测试。</p>
        </div>
        <button
          onClick={() => {
            setDraft({ ...initialExercise });
            setDraftNodeId(props.exerciseOrigin?.node_id || "");
            setCreating(true);
          }}
        >
          编辑起步练习
        </button>
      </div>
      {overview.exercises.length ? (
        <div className="exercise-layout">
          <nav className="item-nav" aria-label="练习列表">
            {overview.exercises.map((exercise) => (
              <button
                key={exercise.id}
                className={selected?.id === exercise.id ? "active" : ""}
                onClick={() => props.selectExercise(exercise.id)}
              >
                {exercise.title}
              </button>
            ))}
          </nav>
          {selected && (
            <ExerciseEditor key={selected.id} exercise={selected} {...props} />
          )}
        </div>
      ) : (
        <Empty
          title="用一小段代码检验理解"
          action={
            <button onClick={() => setCreating(true)}>编辑起步练习</button>
          }
        >
          从可编辑的函数练习开始，或替换为你自己的题目。模板可手动保存。
        </Empty>
      )}
      {creating && (
        <Modal title="编辑起步练习" close={() => setCreating(false)}>
          <p className="muted">
            下面是手动练习模板。参考答案在练习中默认隐藏。
          </p>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const exercise = await action(
                () =>
                  api.exercise(overview.project.id, {
                    ...draft,
                    ...(draftNodeId ? { node_id: draftNodeId } : {}),
                  }),
                "练习已保存",
              );
              if (exercise) {
                props.selectExercise(exercise.id);
                setCreating(false);
              }
            }}
          >
            <Field label="关联学习节点">
              <select
                value={draftNodeId}
                onChange={(event) => setDraftNodeId(event.target.value)}
              >
                <option value="">独立练习</option>
                {availableNodes.map((node) => (
                  <option key={node.id} value={node.id}>
                    {node.title}
                  </option>
                ))}
              </select>
            </Field>
            {(
              [
                "title",
                "instructions",
                "starter_code",
                "test_code",
                "solution",
              ] as const
            ).map((key) => (
              <Field
                key={key}
                label={
                  {
                    title: "练习标题",
                    instructions: "题目说明",
                    starter_code: "起始代码",
                    test_code: "测试代码",
                    solution: "参考答案",
                  }[key]
                }
              >
                {key === "title" ? (
                  <input
                    required
                    value={draft[key]}
                    onChange={(event) =>
                      setDraft({ ...draft, [key]: event.target.value })
                    }
                  />
                ) : (
                  <textarea
                    required
                    rows={key === "instructions" ? 3 : 5}
                    className={
                      key.includes("code") || key === "solution"
                        ? "code-input"
                        : ""
                    }
                    spellCheck={false}
                    value={draft[key]}
                    onChange={(event) =>
                      setDraft({ ...draft, [key]: event.target.value })
                    }
                  />
                )}
              </Field>
            ))}
            <div className="form-actions">
              <button type="button" onClick={() => setCreating(false)}>
                取消
              </button>
              <button className="primary" disabled={busy}>
                保存练习
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
function ExerciseEditor({
  exercise,
  action,
  busy,
  openRun,
  overview,
  executionEnabled,
}: WorkspaceProps & { exercise: Exercise }) {
  const [code, setCode] = useState(
    () =>
      localStorage.getItem(`learning-os-code-${exercise.id}`) ||
      exercise.starter_code,
  );
  const [attempts, setAttempts] = useState<ExerciseAttempt[]>([]);
  const [solution, setSolution] = useState("");
  const [reveal, setReveal] = useState(false);
  const [hintLevel, setHintLevel] = useState(1);
  const runStatuses = overview.runs.map((run) => run.status).join(",");
  useEffect(() => {
    let active = true;
    api
      .attempts(exercise.id)
      .then((data) => {
        if (active) setAttempts(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [exercise.id, runStatuses]);
  useEffect(() => {
    localStorage.setItem(`learning-os-code-${exercise.id}`, code);
  }, [code, exercise.id]);
  return (
    <div className="stack">
      <Panel>
        <div className="card-meta">
          <span>PYTHON / 本地练习</span>
          <span>草稿自动保存在浏览器</span>
        </div>
        <h2>{exercise.title}</h2>
        <p className="pre-wrap">{exercise.instructions}</p>
        <Field label="Python 代码">
          <textarea
            className="code-input editor"
            spellCheck={false}
            rows={15}
            value={code}
            onChange={(event) => setCode(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Tab") {
                event.preventDefault();
                const editor = event.currentTarget;
                const start = editor.selectionStart;
                const end = editor.selectionEnd;
                setCode(code.slice(0, start) + "    " + code.slice(end));
                requestAnimationFrame(() => {
                  editor.setSelectionRange(start + 4, start + 4);
                });
              }
            }}
          />
        </Field>
        <div className="row-actions">
          <button
            className="primary"
            disabled={busy || !executionEnabled}
            onClick={async () => {
              const result = await action(() => api.attempt(exercise.id, code));
              if (result) openRun(result.run);
            }}
          >
            运行测试
          </button>
          <Field label="提示层级">
            <select
              value={hintLevel}
              onChange={(event) => setHintLevel(Number(event.target.value))}
            >
              <option value={1}>1 · 思路方向</option>
              <option value={2}>2 · 关键步骤</option>
              <option value={3}>3 · 具体线索</option>
            </select>
          </Field>
          <button
            disabled={busy}
            onClick={async () => {
              const run = await action(() =>
                api.hint(exercise.id, code, hintLevel),
              );
              if (run) openRun(run);
            }}
          >
            获取提示
          </button>
          <button className="quiet" onClick={() => setReveal(true)}>
            查看参考答案
          </button>
        </div>
        {!executionEnabled && (
          <p className="runtime-blocked" role="status">
            原生沙箱尚未通过检测，运行测试已停用。请到「设置与用量」检测本机执行环境。
          </p>
        )}
        <details className="test-details">
          <summary>查看测试代码</summary>
          <pre>{exercise.test_code}</pre>
        </details>
        {solution && (
          <details open className="test-details">
            <summary>已揭示的参考答案</summary>
            <pre>{solution}</pre>
          </details>
        )}
      </Panel>
      <Panel title="测试记录">
        {attempts.length ? (
          <div className="attempts">
            {attempts.map((attempt) => (
              <article key={attempt.id}>
                <div className="card-meta">
                  <Badge status={attempt.status} />
                  <span>
                    {time(attempt.created_at)}
                    {attempt.exit_code !== null &&
                      ` · 退出码 ${attempt.exit_code}`}
                  </span>
                  {attempt.run_id && (
                    <button
                      className="small-text"
                      onClick={() => openRun(attempt.run_id!)}
                    >
                      运行详情
                    </button>
                  )}
                </div>
                {attempt.stdout && <pre>{attempt.stdout}</pre>}
                {attempt.stderr && (
                  <pre className="error-text">{attempt.stderr}</pre>
                )}
                {!attempt.stdout && !attempt.stderr && (
                  <p className="fine-print">尚无测试输出。</p>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="muted">还没有运行过测试。</p>
        )}
      </Panel>
      {reveal && (
        <Modal title="揭示参考答案" close={() => setReveal(false)}>
          <p>
            先独立尝试和查看分级提示，有助于发现理解中的缺口。揭示后可以对照自己的实现。
          </p>
          <div className="form-actions">
            <button onClick={() => setReveal(false)}>继续尝试</button>
            <button
              disabled={busy}
              onClick={async () => {
                const result = await action(() => api.solution(exercise.id));
                if (result) {
                  setSolution(result.solution);
                  setReveal(false);
                }
              }}
            >
              确认揭示答案
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

export function Memory({ overview, action, busy }: WorkspaceProps) {
  const [layer, setLayer] = useState<MemoryLayer>("project");
  const [content, setContent] = useState("");
  const [source, setSource] = useState("用户记录");
  const [editing, setEditing] = useState<MemoryEntry>();
  const candidates = overview.memory_candidates.filter(
    (candidate) => candidate.status === "pending",
  );
  const entries = overview.memory_entries.filter((entry) => !entry.deleted);
  const layers = {
    personal: "个人",
    project: "项目",
    conversation: "对话",
    learning: "学习状态",
  };
  return (
    <>
      <Panel title="提出一条候选记忆">
        <p className="muted">
          只有经过确认的内容才进入长期记忆。记录来源，保留修改历史。
        </p>
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            const candidate = await action(
              () =>
                api.memoryCandidate(
                  overview.project.id,
                  layer,
                  content.trim(),
                  source.trim(),
                ),
              "候选记忆已提交，等待确认",
            );
            if (candidate) setContent("");
          }}
        >
          <div className="form-grid">
            <Field label="记忆层级">
              <select
                value={layer}
                onChange={(event) =>
                  setLayer(event.target.value as MemoryLayer)
                }
              >
                {Object.entries(layers).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="记忆来源">
              <input
                required
                value={source}
                onChange={(event) => setSource(event.target.value)}
              />
            </Field>
          </div>
          <Field label="候选记忆内容">
            <textarea
              required
              rows={3}
              value={content}
              onChange={(event) => setContent(event.target.value)}
              placeholder="记录明确的偏好、决定或理解…"
            />
          </Field>
          <button className="primary" disabled={busy || !content.trim()}>
            提交候选
          </button>
        </form>
      </Panel>
      <div className="two-column">
        <Panel title={`待确认 · ${candidates.length}`}>
          {candidates.length ? (
            <div className="memory-list">
              {candidates.map((candidate) => (
                <article key={candidate.id}>
                  <div className="card-meta">
                    <span className="badge">{layers[candidate.layer]}</span>
                    <span>{time(candidate.created_at)}</span>
                  </div>
                  <p className="pre-wrap">{candidate.content}</p>
                  <p className="fine-print">来源：{candidate.source}</p>
                  <div className="row-actions">
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() =>
                        void action(
                          () => api.memoryDecision(candidate.id, "confirm"),
                          "记忆已确认",
                        )
                      }
                    >
                      确认记忆
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void action(
                          () => api.memoryDecision(candidate.id, "reject"),
                          "候选已拒绝",
                        )
                      }
                    >
                      拒绝
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="muted">没有待确认的记忆。</p>
          )}
        </Panel>
        <Panel title={`长期记忆 · ${entries.length}`}>
          {entries.length ? (
            <div className="memory-list">
              {entries.map((entry) => (
                <article key={entry.id}>
                  <div className="card-meta">
                    <span className="badge">{layers[entry.layer]}</span>
                    <span>{time(entry.updated_at)}</span>
                  </div>
                  <p className="pre-wrap">{entry.content}</p>
                  <p className="fine-print">来源：{entry.source}</p>
                  <div className="row-actions">
                    <button onClick={() => setEditing({ ...entry })}>
                      编辑记忆
                    </button>
                    <button
                      className="quiet danger"
                      disabled={busy}
                      onClick={() => {
                        if (
                          window.confirm(
                            "删除这条长期记忆？它将不再用于后续上下文。",
                          )
                        )
                          void action(
                            () => api.deleteMemory(entry.id),
                            "记忆已删除",
                          );
                      }}
                    >
                      删除记忆
                    </button>
                  </div>
                  {entry.history && entry.history.length > 0 && (
                    <details>
                      <summary>修改历史</summary>
                      <pre>{JSON.stringify(entry.history, null, 2)}</pre>
                    </details>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <p className="muted">确认候选后，记忆会出现在这里。</p>
          )}
        </Panel>
      </div>
      {editing && (
        <Modal title="编辑长期记忆" close={() => setEditing(undefined)}>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const updated = await action(
                () => api.updateMemory(editing.id, editing.content),
                "记忆已更新",
              );
              if (updated) setEditing(undefined);
            }}
          >
            <Field label="记忆内容">
              <textarea
                required
                rows={6}
                value={editing.content}
                onChange={(event) =>
                  setEditing({ ...editing, content: event.target.value })
                }
              />
            </Field>
            <div className="form-actions">
              <button
                className="primary"
                disabled={busy || !editing.content.trim()}
              >
                保存记忆
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
