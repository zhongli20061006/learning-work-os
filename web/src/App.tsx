import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type {
  Conversation,
  Mode,
  NodeContext,
  Overview,
  Project,
  Run,
  RuntimeStatus,
} from "./types";
import {
  Badge,
  Breadcrumbs,
  Empty,
  Field,
  Icon,
  Modal,
  PageIntro,
  Panel,
  humanError,
} from "./ui";
import type { Action } from "./ui";
import { Learning, Memory } from "./Learning";
import { ConversationView } from "./Conversation";
import { Materials } from "./Materials";
import { Work } from "./Work";
import { SettingsView } from "./Settings";
import { RunPanel } from "./RunPanel";

type View = Mode | "projects" | "explore" | "settings";
const sections: Record<Mode, { id: string; label: string }[]> = {
  learning: [
    { id: "overview", label: "学习概览" },
    { id: "roadmap", label: "路线" },
    { id: "exercises", label: "Python 练习" },
    { id: "materials", label: "项目阅读" },
    { id: "memory", label: "记忆" },
    { id: "conversation", label: "项目讨论" },
  ],
  work: [
    { id: "overview", label: "工作概览" },
    { id: "proposals", label: "方案" },
    { id: "tasks", label: "任务与运行" },
    { id: "conversation", label: "项目讨论" },
    { id: "memory", label: "记忆" },
  ],
};

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState(
    () => localStorage.getItem("learning-os-project") || "",
  );
  const projectRef = useRef(projectId);
  projectRef.current = projectId;
  const [overview, setOverview] = useState<Overview>();
  const [runtime, setRuntime] = useState<RuntimeStatus>();
  const [view, setView] = useState<View>("learning");
  const [section, setSection] = useState("overview");
  const [conversationId, setConversationId] = useState("");
  const [selectedNode, setSelectedNode] = useState<NodeContext>();
  const [exerciseId, setExerciseId] = useState("");
  const [exerciseOrigin, setExerciseOrigin] = useState<NodeContext>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [runId, setRunId] = useState("");
  const [mobileMenu, setMobileMenu] = useState(false);
  const mode: Mode = view === "work" ? "work" : "learning";
  const refresh = useCallback(async () => {
    const [list, runtimeStatus] = await Promise.all([
      api.projects(),
      api.runtime(),
    ]);
    setRuntime(runtimeStatus);
    setProjects(list);
    const selected =
      list.find((project) => project.id === projectRef.current) || list[0];
    if (selected) {
      if (projectRef.current !== selected.id) setProjectId(selected.id);
      const data = await api.overview(selected.id);
      if (projectRef.current === selected.id) setOverview(data);
    } else {
      setOverview(undefined);
      setProjectId("");
    }
  }, []);
  const action: Action = useCallback(
    async (operation, success) => {
      setBusy(true);
      setError("");
      setNotice("");
      try {
        const value = await operation();
        await refresh();
        if (success) setNotice(success);
        return value;
      } catch (failure) {
        setError(humanError(failure));
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );
  useEffect(() => {
    let active = true;
    setLoading(true);
    refresh()
      .catch((failure) => {
        if (active) setError(humanError(failure));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refresh]);
  useEffect(() => {
    localStorage.setItem("learning-os-project", projectId);
    setConversationId("");
    setSelectedNode(undefined);
    setExerciseOrigin(undefined);
    setExerciseId("");
    setRunId("");
    if (!projectId) return;
    let active = true;
    setLoading(true);
    api
      .overview(projectId)
      .then((data) => {
        if (active) setOverview(data);
      })
      .catch((failure) => {
        if (active) setError(humanError(failure));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);
  const openRun = (run: Run | string) =>
    setRunId(typeof run === "string" ? run : run.id);
  const navigate = (next: View) => {
    setView(next);
    setSection("overview");
    setConversationId("");
    setSelectedNode(undefined);
    setExerciseOrigin(undefined);
    setExerciseId("");
    setMobileMenu(false);
  };
  const navigateSection = (next: string) => {
    setSection(next);
    setSelectedNode(undefined);
    setExerciseOrigin(undefined);
    setExerciseId("");
    setMobileMenu(false);
  };
  const openNode = (context: NodeContext) => {
    setView("learning");
    setSection("roadmap");
    setSelectedNode(context);
    setConversationId("");
    setExerciseOrigin(undefined);
    setExerciseId("");
    setMobileMenu(false);
  };
  const openExercise = (id: string, origin?: NodeContext) => {
    setView("learning");
    setSection("exercises");
    setSelectedNode(undefined);
    setExerciseOrigin(origin);
    setExerciseId(id);
  };
  const boundRoadmap = overview?.roadmaps.find(
    (item) => item.id === selectedNode?.roadmap_id,
  );
  const boundNode = boundRoadmap?.nodes.find(
    (item) => item.id === selectedNode?.node_id,
  );
  const originRoadmap = overview?.roadmaps.find(
    (item) => item.id === exerciseOrigin?.roadmap_id,
  );
  const originNode = originRoadmap?.nodes.find(
    (item) => item.id === exerciseOrigin?.node_id,
  );
  const activeRoadmap = overview?.roadmaps.find(
    (item) => item.id === overview.project.active_roadmap_id,
  );
  const continueNode =
    activeRoadmap?.nodes.find(
      (item) =>
        overview?.learning_states.find((state) => state.node_id === item.id)
          ?.status !== "mastered",
    ) || activeRoadmap?.nodes[0];
  const conversations: Conversation[] =
    overview?.conversations.filter(
      (conversation) => conversation.mode === mode,
    ) || [];
  const shared =
    overview && overview.project.id === projectId
      ? {
          overview,
          action,
          busy,
          openRun,
          runtime,
          refresh,
          executionEnabled:
            runtime?.execution_enabled === true &&
            runtime?.sandbox_ready === true,
        }
      : undefined;
  let content;
  if (view === "settings")
    content = <SettingsView action={action} busy={busy} />;
  else if (view === "projects")
    content = (
      <Projects
        projects={projects}
        action={action}
        busy={busy}
        create={() => setCreating(true)}
        select={(id) => {
          setProjectId(id);
          navigate("learning");
        }}
      />
    );
  else if (view === "explore")
    content = (
      <>
        <PageIntro eyebrow="EXPLORE / 探索" title="从已有材料出发">
          把本地项目变成可引用、可讨论的学习材料。
        </PageIntro>
        {shared ? (
          <Materials key={projectId} {...shared} />
        ) : (
          <Empty title="先创建一个项目">
            材料、标注和探索方案都归属到具体项目。
          </Empty>
        )}
      </>
    );
  else {
    const sectionLabel =
      sections[mode].find((item) => item.id === section)?.label || "项目概览";
    const heading =
      boundNode && section === "roadmap"
        ? boundNode.title
        : section !== "overview"
          ? section === "roadmap"
            ? "学习路线"
            : sectionLabel
          : mode === "learning"
            ? "让理解逐步发生"
            : "从方案到成果";
    content = (
      <>
        <PageIntro
          eyebrow={
            mode === "learning" ? "LEARNING / 理解与练习" : "WORK / 目标与交付"
          }
          title={heading}
          actions={
            section === "overview" &&
            overview &&
            (mode === "learning" && activeRoadmap && continueNode ? (
              <button
                className="primary"
                onClick={() =>
                  openNode({
                    kind: "learning_node",
                    roadmap_id: activeRoadmap.id,
                    node_id: continueNode.id,
                  })
                }
              >
                继续学习 <span aria-hidden="true">↗</span>
              </button>
            ) : (
              <button
                onClick={() =>
                  navigateSection(mode === "learning" ? "roadmap" : "proposals")
                }
              >
                {mode === "learning" ? "建立学习路线" : "查看工作方案"}{" "}
                <span aria-hidden="true">↗</span>
              </button>
            ))
          }
        >
          {boundNode && boundRoadmap && section === "roadmap"
            ? `${boundRoadmap.title} · 版本 ${boundRoadmap.version}，在这里理解、讨论并练习。`
            : mode === "learning"
              ? "沿着路线学习，在练习和真实项目中检验理解。"
              : "先明确方案与验收标准，再启动执行并检查成果。"}
        </PageIntro>
        {loading ? (
          <div className="loading" role="status">
            正在读取本地项目…
          </div>
        ) : !shared ? (
          <Empty
            title="你的第一个项目，从这里开始"
            action={
              <button className="primary" onClick={() => setCreating(true)}>
                新建项目
              </button>
            }
          >
            写下一个具体目标，逐步积累路线、代码、方案和理解。
          </Empty>
        ) : section === "conversation" ? (
          <ConversationView
            key={`${projectId}:${mode}`}
            {...shared}
            mode={mode}
            conversationId={conversationId}
            selectConversation={setConversationId}
          />
        ) : section === "memory" ? (
          <Memory key={projectId} {...shared} />
        ) : section === "materials" ? (
          <Materials key={projectId} {...shared} />
        ) : mode === "learning" ? (
          <Learning
            key={projectId}
            {...shared}
            section={section}
            navigate={navigateSection}
            selectedNode={selectedNode}
            openNode={openNode}
            exerciseId={exerciseId}
            exerciseOrigin={exerciseOrigin}
            selectExercise={(id) => {
              setExerciseId(id);
              if (
                shared.overview.exercises.find((item) => item.id === id)
                  ?.node_id !== exerciseOrigin?.node_id
              )
                setExerciseOrigin(undefined);
            }}
            openExercise={openExercise}
            conversationId={conversationId}
            selectConversation={setConversationId}
          />
        ) : (
          <Work
            key={projectId}
            {...shared}
            section={section}
            navigate={navigateSection}
          />
        )}
      </>
    );
  }
  const spaceLabel = {
    learning: "Learning",
    work: "Work",
    projects: "项目",
    explore: "Explore",
    settings: "设置与用量",
  }[view];
  const crumbs: { label: string; action?: () => void; ariaLabel?: string }[] = [
    {
      label: spaceLabel,
      action: () => navigate(view),
      ariaLabel: `返回 ${spaceLabel} 首页`,
    },
  ];
  let back: { label: string; action: () => void } | undefined;
  if ((view === "learning" || view === "work") && overview) {
    crumbs.push({
      label: overview.project.title,
      action: () => navigateSection("overview"),
      ariaLabel: "返回当前项目概览",
    });
    if (section === "exercises" && exerciseOrigin && originNode) {
      crumbs.push({
        label: "学习路线",
        action: () => navigateSection("roadmap"),
        ariaLabel: "返回学习路线",
      });
      crumbs.push({
        label: originNode.title,
        action: () => openNode(exerciseOrigin),
        ariaLabel: "返回来源学习节点",
      });
      crumbs.push({
        label:
          overview.exercises.find((item) => item.id === exerciseId)?.title ||
          "Python 练习",
      });
      back = { label: "返回学习节点", action: () => openNode(exerciseOrigin) };
    } else if (section !== "overview") {
      crumbs.push({
        label:
          section === "roadmap"
            ? "学习路线"
            : sections[mode].find((item) => item.id === section)?.label ||
              section,
        action: () => navigateSection(section),
        ariaLabel: "返回学习路线",
      });
      if (selectedNode && section === "roadmap")
        crumbs.push({ label: boundNode?.title || "学习节点" });
      back = {
        label: selectedNode
          ? "返回学习路线"
          : mode === "learning"
            ? "返回学习概览"
            : "返回工作概览",
        action: () => navigateSection(selectedNode ? "roadmap" : "overview"),
      };
    }
  }
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        跳到主要内容
      </a>
      <aside className={`sidebar ${mobileMenu ? "is-open" : ""}`}>
        <div className="brand">
          <span className="brand-symbol" aria-hidden="true">
            L<span>·</span>
          </span>
          <div>
            <h2>Learning OS</h2>
            <span>个人学习与工作空间</span>
          </div>
        </div>
        <nav aria-label="主导航" className="primary-nav">
          {(
            [
              { id: "learning", label: "Learning", icon: "learning" },
              { id: "work", label: "Work", icon: "work" },
              { id: "projects", label: "项目", icon: "projects" },
              { id: "explore", label: "Explore", icon: "explore" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              className={view === item.id ? "active" : ""}
              onClick={() => navigate(item.id)}
              aria-current={view === item.id ? "page" : undefined}
            >
              <Icon name={item.icon} />
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-project">
          <div className="sidebar-label">
            <span>当前项目</span>
            <button
              className="small-text"
              aria-label="新建项目"
              onClick={() => setCreating(true)}
            >
              ＋
            </button>
          </div>
          <label className="sr-only" htmlFor="project-select">
            选择项目
          </label>
          <select
            id="project-select"
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
          >
            {!projects.length && <option value="">还没有项目</option>}
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.title}
              </option>
            ))}
          </select>
          {(view === "learning" || view === "work") && (
            <nav aria-label="项目分区" className="section-nav">
              {sections[mode].map((item) => (
                <button
                  key={item.id}
                  className={section === item.id ? "active" : ""}
                  onClick={() => navigateSection(item.id)}
                >
                  {item.label}
                  <span>
                    {item.id === "roadmap"
                      ? overview?.roadmaps.length || ""
                      : item.id === "exercises"
                        ? overview?.exercises.length || ""
                        : item.id === "tasks"
                          ? overview?.tasks.length || ""
                          : item.id === "memory"
                            ? overview?.memory_candidates.filter(
                                (candidate) => candidate.status === "pending",
                              ).length || ""
                            : ""}
                  </span>
                </button>
              ))}
            </nav>
          )}
        </div>
        {(view === "learning" || view === "work") && (
          <div className="sidebar-conversations">
            <div className="sidebar-label">讨论记录</div>
            {conversations.length ? (
              conversations.map((conversation) => (
                <button
                  key={conversation.id}
                  className={
                    conversationId === conversation.id &&
                    (section === "conversation" || !!selectedNode)
                      ? "active"
                      : ""
                  }
                  onClick={() => {
                    if (conversation.context?.kind === "learning_node") {
                      openNode(conversation.context);
                      setConversationId(conversation.id);
                      return;
                    }
                    setConversationId(conversation.id);
                    navigateSection("conversation");
                  }}
                >
                  <span aria-hidden="true">◦</span>
                  {conversation.title}
                </button>
              ))
            ) : (
              <p>节点与项目讨论会保存在这里。</p>
            )}
          </div>
        )}
        <div className="sidebar-footer">
          <button
            className={view === "settings" ? "active" : ""}
            onClick={() => navigate("settings")}
          >
            <Icon name="settings" />
            设置与用量
          </button>
          <div className="local-status">
            <span aria-hidden="true" />
            本地个人工作空间
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button
            className="mobile-toggle"
            onClick={() => setMobileMenu(!mobileMenu)}
            aria-label="切换导航菜单"
          >
            ☰
          </button>
          <div className="project-heading">
            <span className="topbar-path">
              工作空间<span aria-hidden="true"> / </span>
            </span>
            {overview ? (
              <>
                <h2>{overview.project.title}</h2>
                <Badge status={overview.project.stage} />
              </>
            ) : (
              <span>未选择项目</span>
            )}
          </div>
          <button
            className="quiet"
            onClick={() => {
              setError("");
              setLoading(true);
              refresh()
                .catch((failure) => setError(humanError(failure)))
                .finally(() => setLoading(false));
            }}
            disabled={busy || loading}
          >
            刷新
          </button>
        </header>
        <main id="main-content" tabIndex={-1}>
          <Breadcrumbs items={crumbs} back={back} />
          {error && (
            <div className="alert error" role="alert">
              <span>{error}</span>
              <button onClick={() => setError("")} aria-label="关闭错误信息">
                ×
              </button>
            </div>
          )}
          {notice && (
            <div className="alert success" role="status">
              <span>{notice}</span>
              <button onClick={() => setNotice("")} aria-label="关闭通知">
                ×
              </button>
            </div>
          )}
          {content}
        </main>
        <footer className="workspace-footer">
          每一步都有记录。路线需确认，成果需验收。
        </footer>
      </div>
      {creating && (
        <CreateProject
          busy={busy}
          close={() => setCreating(false)}
          create={async (title, goal) => {
            const project = await action(
              () => api.createProject(title, goal),
              "项目已创建",
            );
            if (project) {
              setProjectId(project.id);
              setCreating(false);
              navigate("learning");
            }
          }}
        />
      )}
      {runId && (
        <RunPanel
          runId={runId}
          action={action}
          close={() => setRunId("")}
          refresh={refresh}
        />
      )}
    </div>
  );
}

function CreateProject({
  create,
  close,
  busy,
}: {
  create: (title: string, goal: string) => Promise<void>;
  close: () => void;
  busy: boolean;
}) {
  const [title, setTitle] = useState("");
  const [goal, setGoal] = useState("");
  return (
    <Modal title="新建项目" close={close}>
      <p className="muted">用一个明确的项目承载学习和工作。</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void create(title.trim(), goal.trim());
        }}
      >
        <Field label="项目名称">
          <input
            autoFocus
            required
            maxLength={200}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="例如：Python 数据处理"
          />
        </Field>
        <Field label="学习或工作目标">
          <textarea
            required
            rows={4}
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="希望理解什么，或最终交付什么？"
          />
        </Field>
        <div className="form-actions">
          <button type="button" onClick={close}>
            取消
          </button>
          <button
            className="primary"
            disabled={busy || !title.trim() || !goal.trim()}
          >
            {busy ? "创建中…" : "创建项目"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
function Projects({
  projects,
  action,
  busy,
  create,
  select,
}: {
  projects: Project[];
  action: Action;
  busy: boolean;
  create: () => void;
  select: (id: string) => void;
}) {
  const [editing, setEditing] = useState<Project>();
  return (
    <>
      <PageIntro
        eyebrow="PROJECTS / 长期积累"
        title="每个目标，一个项目"
        actions={
          <button className="primary" onClick={create}>
            新建项目
          </button>
        }
      >
        项目阶段记录进展；Learning 和 Work 随时切换。
      </PageIntro>
      {projects.length ? (
        <div className="project-grid">
          {projects.map((project) => (
            <Panel key={project.id}>
              <div className="card-meta">
                <Badge status={project.stage} />
                <span>本地项目</span>
              </div>
              <h2>{project.title}</h2>
              <p>{project.goal || "尚未填写目标"}</p>
              <div className="row-actions">
                <button className="primary" onClick={() => select(project.id)}>
                  进入项目
                </button>
                <button onClick={() => setEditing({ ...project })}>
                  编辑项目
                </button>
              </div>
            </Panel>
          ))}
        </div>
      ) : (
        <Empty
          title="还没有项目"
          action={
            <button className="primary" onClick={create}>
              新建项目
            </button>
          }
        >
          从正在学习的问题或计划交付的成果开始。
        </Empty>
      )}
      {editing && (
        <Modal title="编辑项目" close={() => setEditing(undefined)}>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const updated = await action(
                () =>
                  api.updateProject(editing.id, {
                    title: editing.title,
                    goal: editing.goal,
                    stage: editing.stage,
                  }),
                "项目已更新",
              );
              if (updated) setEditing(undefined);
            }}
          >
            <Field label="项目名称">
              <input
                required
                value={editing.title}
                onChange={(event) =>
                  setEditing({ ...editing, title: event.target.value })
                }
              />
            </Field>
            <Field label="学习或工作目标">
              <textarea
                rows={4}
                value={editing.goal}
                onChange={(event) =>
                  setEditing({ ...editing, goal: event.target.value })
                }
              />
            </Field>
            <Field label="项目阶段" hint="修改阶段不会启动任务或切换对话模式。">
              <select
                value={editing.stage}
                onChange={(event) =>
                  setEditing({ ...editing, stage: event.target.value })
                }
              >
                <option value="learning">学习</option>
                <option value="exploration">探索</option>
                <option value="prototype">原型</option>
                <option value="work">工作</option>
                <option value="completed">完成</option>
              </select>
            </Field>
            <div className="form-actions spread">
              <button
                type="button"
                className="danger"
                disabled={busy}
                onClick={async () => {
                  if (
                    !window.confirm(
                      `删除“${editing.title}”及其所有记录？此操作无法撤销。`,
                    )
                  )
                    return;
                  await action(
                    () => api.deleteProject(editing.id),
                    "项目已删除",
                  );
                  setEditing(undefined);
                }}
              >
                删除项目
              </button>
              <button className="primary" disabled={busy}>
                保存项目
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
