import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { domainApi } from "./domainApi";
import type { DomainOverview, LearningItem, LifecycleImpact, Space } from "./domainTypes";
import type { Project, Run, RuntimeStatus } from "./types";
import { DomainWorkspace } from "./DomainWorkspace";
import { SharedContentPanel } from "./SharedContentPanel";
import type { OpenOriginSession } from "./SharedContentPanel";
import { SpaceCreationPanel } from "./SpaceCreationPanel";
import { LearningHome } from "./Learning";
import { WorkHome } from "./Work";
import { SettingsView } from "./Settings";
import { RunPanel } from "./RunPanel";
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

type View = "learning" | "work" | "projects" | "explore" | "settings";

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState(
    () => localStorage.getItem("learning-os-project") || "",
  );
  const projectRef = useRef(projectId);
  projectRef.current = projectId;
  const [overview, setOverview] = useState<DomainOverview>();
  const [runtime, setRuntime] = useState<RuntimeStatus>();
  const [view, setView] = useState<View>("learning");
  const viewRef = useRef(view);
  viewRef.current = view;
  const [learningContext, setLearningContext] = useState(
    () => localStorage.getItem("learning-os-learning-context") === "project",
  );
  const [learningRefresh, setLearningRefresh] = useState(0);
  const [learningOpenItemId, setLearningOpenItemId] = useState("");
  const clearLearningOpenItem = useCallback(
    () => setLearningOpenItemId(""),
    [],
  );
  const [workOpenItemId, setWorkOpenItemId] = useState("");
  const clearWorkOpenItem = useCallback(() => setWorkOpenItemId(""), []);
  const learningLeaveGuard = useRef<() => boolean>(() => true);
  const independentLearning = view === "learning" && !learningContext;
  const [workContext, setWorkContext] = useState(false);
  const [workRefresh, setWorkRefresh] = useState(0);
  const workLeaveGuard = useRef<() => boolean>(() => true);
  const independentWork = view === "work" && !workContext;
  const independentEntry = independentLearning || independentWork;
  const [selectedSpaceId, setSelectedSpaceId] = useState("");
  const [originSession, setOriginSession] = useState<{
    projectId: string;
    spaceId: string;
    sessionId: string;
  }>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [createdProjectId, setCreatedProjectId] = useState("");
  const [projectsRefresh, setProjectsRefresh] = useState(0);
  const [runId, setRunId] = useState("");
  const [mobileMenu, setMobileMenu] = useState(false);

  const inProjectsView = () => viewRef.current === "projects";
  const refresh = useCallback(async () => {
    const projectsRequest = api.projects();
    if (inProjectsView()) {
      setProjects(await projectsRequest);
      return;
    }
    const runtimeRequest = api.runtime();
    const list = await projectsRequest;
    setProjects(list);
    if (inProjectsView()) {
      await runtimeRequest.catch(() => undefined);
      return;
    }
    const runtimeStatus = await runtimeRequest;
    setRuntime(runtimeStatus);
    const selected =
      list.find((item) => item.id === projectRef.current) || list[0];
    if (!selected) {
      projectRef.current = "";
      setProjectId("");
      setOverview(undefined);
      return;
    }
    if (projectRef.current !== selected.id) {
      projectRef.current = selected.id;
      setProjectId(selected.id);
    }
    const data = await domainApi.overview(selected.id);
    if (projectRef.current === selected.id) setOverview(data);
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
    let alive = true;
    setLoading(true);
    refresh()
      .catch((failure) => {
        if (alive) setError(humanError(failure));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [refresh]);

  useEffect(() => {
    localStorage.setItem("learning-os-project", projectId);
    setSelectedSpaceId("");
    setRunId("");
    if (!projectId) {
      setOverview(undefined);
      return;
    }
    let alive = true;
    setLoading(true);
    domainApi
      .overview(projectId)
      .then((data) => {
        if (alive) setOverview(data);
      })
      .catch((failure) => {
        if (alive) setError(humanError(failure));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [projectId]);

  const mode = view === "work" ? "work" : "learning";
  const spaces = overview?.spaces || [];
  const eligibleSpaces = spaces.filter((space) => {
    if (
      originSession?.projectId === projectId &&
      originSession.spaceId === space.id
    )
      return true;
    if (view === "work") return space.capabilities.includes("work");
    if (view === "explore") return space.capabilities.includes("reading");
    return (
      space.capabilities.includes("learning") ||
      space.capabilities.includes("reading")
    );
  });
  const selectedSpace =
    eligibleSpaces.find((space) => space.id === selectedSpaceId) ||
    eligibleSpaces[0];

  useEffect(() => {
    if (selectedSpace && selectedSpaceId !== selectedSpace.id)
      setSelectedSpaceId(selectedSpace.id);
  }, [selectedSpace, selectedSpaceId]);

  const navigate = (next: View, projectLearning = false) => {
    if (
      independentLearning &&
      (next !== view || projectLearning) &&
      !learningLeaveGuard.current()
    )
      return;
    if (
      independentWork &&
      (next !== view || projectLearning) &&
      !workLeaveGuard.current()
    )
      return;
    setView(next);
    if (next === "work") setWorkContext(projectLearning);
    if (next === "learning") {
      setLearningContext(projectLearning);
      localStorage.setItem(
        "learning-os-learning-context",
        projectLearning ? "project" : "independent",
      );
    }
    setMobileMenu(false);
  };

  const openOrigin: OpenOriginSession = async (
    originProjectId,
    originSpaceId,
    sessionId,
  ) => {
    const origin = await domainApi.overview(originProjectId);
    if (origin.project.status !== "active")
      throw new Error(
        "来源项目已暂停或完成，请先恢复项目；此处仍可只读查看历史。",
      );
    const originalSpace = origin.spaces.find(
      (item) => item.id === originSpaceId && item.status === "active",
    );
    if (!originalSpace)
      throw new Error("来源 Space 已不可用，历史内容仍可只读查看。");
    if (!originalSpace.capabilities.length)
      throw new Error(
        "来源 Space 尚未启用交互能力；此处仍可只读查看 Session。",
      );
    setOriginSession({
      projectId: originProjectId,
      spaceId: originSpaceId,
      sessionId,
    });
    projectRef.current = originProjectId;
    setProjectId(originProjectId);
    setOverview(origin);
    navigate(
      originalSpace.capabilities.includes("work") &&
        !originalSpace.capabilities.includes("learning")
        ? "work"
        : "learning",
      true,
    );
  };
  useEffect(() => {
    if (originSession && overview?.project.id === originSession.projectId)
      setSelectedSpaceId(originSession.spaceId);
  }, [originSession, overview?.project.id]);

  let content;
  if (view === "settings") {
    content = <SettingsView action={action} busy={busy} />;
  } else if (view === "projects") {
    content = (
      <Projects
        projects={projects}
        createdProjectId={createdProjectId}
        refreshKey={projectsRefresh}
        action={action}
        busy={busy}
        openOrigin={openOrigin}
        open={(id) => setCreatedProjectId(id)}
        create={() => setCreating(true)}
        openLearningItem={(id) => {
          setLearningOpenItemId(id);
          navigate("learning", false);
        }}
        openWorkItem={(id) => {
          setWorkOpenItemId(id);
          navigate("work", false);
        }}
      />
    );
  } else if (independentLearning) {
    content = (
      <LearningHome
        projects={projects}
        loading={loading}
        selectedProjectId={projectId}
        onSelectProject={(id) => setProjectId(id)}
        onCreateProject={() => setCreating(true)}
        onEnterProject={() => {
          if (projectId) {
            setLearningContext(true);
            localStorage.setItem("learning-os-learning-context", "project");
            setSelectedSpaceId("");
          }
        }}
        refreshKey={learningRefresh}
        leaveGuard={learningLeaveGuard}
        initialItemId={learningOpenItemId || undefined}
        onInitialItemHandled={clearLearningOpenItem}
      />
    );
  } else if (independentWork) {
    content = (
      <WorkHome
        projects={projects}
        loading={loading}
        selectedProjectId={projectId}
        onSelectProject={(id) => setProjectId(id)}
        onCreateProject={() => setCreating(true)}
        onEnterProject={() => {
          if (projectId) {
            setWorkContext(true);
            setSelectedSpaceId("");
          }
        }}
        refreshKey={workRefresh}
        leaveGuard={workLeaveGuard}
        initialItemId={workOpenItemId || undefined}
        onInitialItemHandled={clearWorkOpenItem}
      />
    );
  } else if (overview && selectedSpace) {
    content = (
      <DomainWorkspace
        key={`${projectId}:${selectedSpace.id}`}
        project={overview.project}
        overview={overview}
        space={selectedSpace}
        mode={mode}
        startTab={
          originSession?.spaceId === selectedSpace.id
            ? "session"
            : view === "explore"
              ? "reading"
              : undefined
        }
        initialSessionId={
          originSession?.spaceId === selectedSpace.id
            ? originSession.sessionId
            : undefined
        }
        action={action}
        busy={busy}
        runtime={runtime}
        openRun={(run: Run | string) =>
          setRunId(typeof run === "string" ? run : run.id)
        }
        refresh={refresh}
      />
    );
  } else if (view === "explore") {
    content = (
      <PageIntro eyebrow="EXPLORE / 探索" title="从已有材料出发">
        先创建项目，再选择一个启用了阅读能力的 Space。
      </PageIntro>
    );
  } else {
    content = (
      <PageIntro eyebrow="LEARNING / 项目空间" title="让能力逐步形成">
        每个项目可包含不同职责的 Space。选择左侧 Space，继续当前 Session
        或查看能力地图。
      </PageIntro>
    );
  }

  const crumbs =
    view === "settings"
      ? [{ label: "设置与用量" }]
      : view === "projects"
        ? [{ label: "项目" }]
        : [
            {
              label:
                view === "work"
                  ? "Work"
                  : view === "explore"
                    ? "Explore"
                    : "Learning",
            },
            ...(!independentEntry && overview
              ? [{ label: overview.project.title }]
              : []),
            ...(!independentEntry && selectedSpace
              ? [{ label: selectedSpace.name }]
              : []),
          ];
  const back =
    view === "settings" || view === "projects" || independentEntry
      ? undefined
      : selectedSpace
        ? { label: "返回项目 Space", action: () => navigate("projects") }
        : undefined;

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
        {view !== "projects" && (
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
              {!projects.length && !loading && (
                <option value="">还没有项目</option>
              )}
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.title}
                </option>
              ))}
            </select>
            {(view === "learning" || view === "work" || view === "explore") && (
              <nav aria-label="项目 Space" className="section-nav">
                <div className="sidebar-label">Space</div>
                {eligibleSpaces.map((space) => (
                  <button
                    key={space.id}
                    className={selectedSpace?.id === space.id ? "active" : ""}
                    onClick={() => {
                      if (independentLearning && !learningLeaveGuard.current())
                        return;
                      if (independentWork && !workLeaveGuard.current()) return;
                      setSelectedSpaceId(space.id);
                      if (view === "work") setWorkContext(true);
                      if (view === "learning") {
                        setLearningContext(true);
                        localStorage.setItem(
                          "learning-os-learning-context",
                          "project",
                        );
                      }
                    }}
                  >
                    <span>{space.name}</span>
                    <small>
                      {space.capabilities
                        .map((item) =>
                          item === "learning"
                            ? "学习"
                            : item === "reading"
                              ? "阅读"
                              : "Work",
                        )
                        .join(" · ")}
                    </small>
                  </button>
                ))}
                {!eligibleSpaces.length &&
                  overview?.project.id === projectId && (
                    <p className="muted">此项目还没有适用于当前视图的 Space。</p>
                  )}
              </nav>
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
              个人工作区<span aria-hidden="true"> / </span>
            </span>
            {view === "projects" ? (
              <h2>Projects</h2>
            ) : independentLearning ? (
              <h2>我的学习</h2>
            ) : independentWork ? (
              <h2>我的任务</h2>
            ) : overview ? (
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
              if (independentLearning) {
                setLearningRefresh((value) => value + 1);
                return;
              }
              if (independentWork) {
                setWorkRefresh((value) => value + 1);
                return;
              }
              if (view === "projects") setProjectsRefresh((value) => value + 1);
              setError("");
              setLoading(true);
              refresh()
                .catch((failure) => setError(humanError(failure)))
                .finally(() => setLoading(false));
            }}
            disabled={!independentEntry && (busy || loading)}
          >
            刷新
          </button>
        </header>
        <main id="main-content" tabIndex={-1}>
          <Breadcrumbs items={crumbs} back={back} />
          {error && !independentEntry && (
            <div className="alert error" role="alert">
              <span>{error}</span>
              <button onClick={() => setError("")} aria-label="关闭错误信息">
                ×
              </button>
            </div>
          )}
          {notice && !independentEntry && (
            <div className="alert success" role="status">
              <span>{notice}</span>
              <button onClick={() => setNotice("")} aria-label="关闭通知">
                ×
              </button>
            </div>
          )}
          {loading && !overview && !independentEntry && view !== "projects" ? (
            <div className="loading" role="status">
              正在读取项目对象…
            </div>
          ) : (
            content
          )}
        </main>
        <footer className="workspace-footer">
          Session 保存上下文。路线由你确认，成果由你验收。
        </footer>
      </div>
      {creating && (
        <CreateProject
          busy={busy}
          close={() => setCreating(false)}
          create={async (title, goal) => {
            const created = await action(
              () => api.createProject(title, goal),
              "项目已创建",
            );
            if (created) {
              setCreating(false);
              if (viewRef.current === "projects") {
                setCreatedProjectId(created.id);
              } else {
                setProjectId(created.id);
                navigate("learning", true);
              }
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
      <p className="muted">用一个明确的目标建立长期工作空间。</p>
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
            placeholder="例如：Python Agent 学习"
          />
        </Field>
        <Field label="学习或工作目标">
          <textarea
            required
            rows={4}
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="希望形成什么能力，或最终交付什么？"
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
  createdProjectId,
  refreshKey,
  open,
  create,
  openLearningItem,
  openWorkItem,
  action,
  busy,
  openOrigin,
}: {
  projects: Project[];
  createdProjectId: string;
  refreshKey: number;
  open: (id: string) => void;
  create: () => void;
  openLearningItem: (id: string) => void;
  openWorkItem: (id: string) => void;
  action: Action;
  busy: boolean;
  openOrigin: OpenOriginSession;
}) {
  const [selectedProjectId, setSelectedProjectId] = useState(
    () => localStorage.getItem("learning-os-project-structure") || "",
  );
  const [selectedSpaceId, setSelectedSpaceId] = useState(
    () => localStorage.getItem("learning-os-space-structure") || "",
  );
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [loadingSpaces, setLoadingSpaces] = useState(false);
  const [spacesError, setSpacesError] = useState("");
  const [creatingSpace, setCreatingSpace] = useState(false);
  const [savingSpace, setSavingSpace] = useState(false);
  const [spaceError, setSpaceError] = useState("");
  const [associatedItems, setAssociatedItems] = useState<LearningItem[]>([]);
  const [associatedTasks, setAssociatedTasks] = useState<
    DomainOverview["task_items"]
  >([]);
  const [associationsLoading, setAssociationsLoading] = useState(false);
  const [associationsError, setAssociationsError] = useState("");
  const [contentRefresh, setContentRefresh] = useState(0);
  const [lifecycleImpact, setLifecycleImpact] = useState<LifecycleImpact>();
  const [lifecycleLoading, setLifecycleLoading] = useState(false);
  const [lifecycleError, setLifecycleError] = useState("");
  const selectedProject = projects.find(
    (project) => project.id === selectedProjectId,
  );
  const selectedSpace = spaces.find((space) => space.id === selectedSpaceId);

  useEffect(() => {
    let active = true;
    setAssociatedItems([]);
    setAssociatedTasks([]);
    setAssociationsError("");
    if (!selectedProject) return;
    setAssociationsLoading(true);
    const request = selectedSpace
      ? domainApi.spaceOverview(selectedSpace.id)
      : domainApi.overview(selectedProject.id);
    request
      .then((data) => {
        if (!active) return;
        setAssociatedItems(data.learning_items);
        setAssociatedTasks(data.task_items);
      })
      .catch((failure) => {
        if (active) setAssociationsError(humanError(failure));
      })
      .finally(() => {
        if (active) setAssociationsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey, contentRefresh, selectedProject?.id, selectedSpace?.id]);

  const loadSpaces = useCallback(async (projectId: string) => {
    setLoadingSpaces(true);
    setSpacesError("");
    try {
      const result = await domainApi.spaces(projectId);
      setSpaces(result);
    } catch (failure) {
      setSpacesError(humanError(failure));
    } finally {
      setLoadingSpaces(false);
    }
  }, []);

  useEffect(() => {
    if (createdProjectId) {
      setSelectedProjectId(createdProjectId);
      setSelectedSpaceId("");
      localStorage.setItem("learning-os-project-structure", createdProjectId);
      localStorage.removeItem("learning-os-space-structure");
    }
  }, [createdProjectId]);

  useEffect(() => {
    if (!selectedProject) {
      setSpaces([]);
      return;
    }
    localStorage.setItem("learning-os-project-structure", selectedProject.id);
    void loadSpaces(selectedProject.id);
  }, [loadSpaces, refreshKey, selectedProject]);

  useEffect(() => {
    if (
      selectedSpaceId &&
      !spaces.some((space) => space.id === selectedSpaceId)
    ) {
      setSelectedSpaceId("");
      localStorage.removeItem("learning-os-space-structure");
    }
  }, [selectedSpaceId, spaces]);

  const selectProject = (projectId: string) => {
    setSelectedProjectId(projectId);
    setSelectedSpaceId("");
    localStorage.setItem("learning-os-project-structure", projectId);
    localStorage.removeItem("learning-os-space-structure");
  };

  const selectSpace = (spaceId: string) => {
    setSelectedSpaceId(spaceId);
    localStorage.setItem("learning-os-space-structure", spaceId);
  };

  const createSpace = async (name: string, capabilities: string[]) => {
    if (!selectedProject) return;
    setSavingSpace(true);
    setSpaceError("");
    try {
      const created = await domainApi.createSpace(selectedProject.id, {
        name,
        preset: "custom",
        capabilities,
      });
      setSpaces((current) => [...current, created]);
      setCreatingSpace(false);
    } catch (failure) {
      setSpaceError(humanError(failure));
    } finally {
      setSavingSpace(false);
    }
  };

  const loadLifecycleImpact = async () => {
    if (!selectedProject) return;
    setLifecycleLoading(true);
    setLifecycleError("");
    try {
      setLifecycleImpact(await domainApi.lifecycleImpact(selectedProject.id));
    } catch (failure) {
      setLifecycleError(humanError(failure));
    } finally {
      setLifecycleLoading(false);
    }
  };

  return (
    <>
      <PageIntro
        eyebrow="PROJECTS / 长期积累"
        title={
          selectedSpace
            ? "空间结构"
            : selectedProject
              ? "项目结构"
              : "每个目标，一个项目"
        }
        actions={
          selectedSpace ? (
            <button onClick={() => selectSpace("")}>返回项目结构</button>
          ) : selectedProject ? (
            <>
              <button onClick={() => selectProject("")}>返回项目列表</button>
              <button onClick={() => void loadLifecycleImpact()} disabled={lifecycleLoading}>
                {lifecycleLoading ? "读取影响中…" : "查看生命周期影响"}
              </button>
              <button
                className="primary"
                onClick={() => setCreatingSpace(true)}
              >
                新建 Space
              </button>
            </>
          ) : (
            <button className="primary" onClick={create}>
              新建项目
            </button>
          )
        }
      >
        {selectedSpace
          ? `${selectedProject?.title} / ${selectedSpace.name}`
          : selectedProject
            ? selectedProject.goal || "查看并管理此项目下的 Space。"
            : "项目用于组织复杂目标；Learning 与 Work 也可以独立使用。"}
      </PageIntro>
      {spacesError && (
        <div className="alert error" role="alert">
          {spacesError}
        </div>
      )}
      {spaceError && (
        <div className="alert error" role="alert">
          {spaceError}
        </div>
      )}
      {lifecycleError && <div className="alert error" role="alert">{lifecycleError}</div>}
      {lifecycleImpact && selectedProject && (
        <Panel title="Lifecycle Dependency Graph / 删除影响预览">
          <p className="muted">摘要只读，用于后续确认时检测预览是否过期；本次不会归档、删除或修改文件。</p>
          <div className="card-meta">
            <span>节点 {lifecycleImpact.nodes.length}</span>
            <span>关系 {lifecycleImpact.edges.length}</span>
            <span>文件 {lifecycleImpact.files.length}</span>
            <span>Run {lifecycleImpact.runs.length}</span>
            <span>Usage {lifecycleImpact.usage.length}</span>
          </div>
          <p className="tiny">dependency_digest：<code>{lifecycleImpact.dependency_digest}</code></p>
          {lifecycleImpact.blockers.length ? (
            <div className="alert error" role="alert">
              {lifecycleImpact.blockers.map((blocker) => (
                <div key={`${blocker.code}:${blocker.id}`}>{blocker.code} · {blocker.reason}</div>
              ))}
            </div>
          ) : <p className="muted">当前没有检测到活动 Run、待审批或未审成果阻断。</p>}
        </Panel>
      )}
      {selectedProject && !selectedSpace && (
        <Panel
          title="Project Space"
          actions={
            <button
              className="quiet"
              onClick={() => void loadSpaces(selectedProject.id)}
              disabled={loadingSpaces || savingSpace}
            >
              刷新结构
            </button>
          }
        >
          {loadingSpaces ? (
            <div className="loading" role="status">
              正在读取 Space…
            </div>
          ) : spaces.length ? (
            <div className="project-grid">
              {spaces.map((space) => (
                <Panel className="space-card" key={space.id}>
                  <div className="card-meta">
                    <Badge status={space.status} />
                    <span>
                      {space.preset === "custom"
                        ? "自定义 Space"
                        : "Project Space"}
                    </span>
                  </div>
                  <h2>{space.name}</h2>
                  <p>
                    {space.capabilities.length
                      ? space.capabilities.map(capabilityLabel).join(" · ")
                      : "未启用能力"}
                  </p>
                  <button
                    className="primary"
                    onClick={() => selectSpace(space.id)}
                  >
                    进入 Space {space.name}
                  </button>
                </Panel>
              ))}
            </div>
          ) : (
            <Empty title="此项目还没有 Space">
              可以建立一个空 Space，稍后再决定启用哪些能力。
            </Empty>
          )}
        </Panel>
      )}
      {selectedSpace && (
        <Panel title={selectedSpace.name}>
          <dl className="structure-details">
            <div>
              <dt>所属项目</dt>
              <dd>{selectedProject?.title}</dd>
            </div>
            <div>
              <dt>能力</dt>
              <dd>
                {selectedSpace.capabilities.length
                  ? selectedSpace.capabilities.map(capabilityLabel).join(" · ")
                  : "未启用能力"}
              </dd>
            </div>
            <div>
              <dt>Space ID</dt>
              <dd>
                <code>{selectedSpace.id}</code>
              </dd>
            </div>
            <div>
              <dt>状态</dt>
              <dd>{selectedSpace.status === "active" ? "可用" : "已归档"}</dd>
            </div>
          </dl>
        </Panel>
      )}
      {selectedProject && selectedSpace && (
        <SpaceCreationPanel
          key={selectedSpace.id}
          space={selectedSpace}
          action={action}
          busy={busy}
          refreshKey={contentRefresh}
          onChanged={() => setContentRefresh((value) => value + 1)}
          openOrigin={openOrigin}
        />
      )}
      {selectedProject && (
        <SharedContentPanel
          key={`${selectedProject.id}:${selectedSpace?.id || "project"}`}
          project={selectedProject}
          space={selectedSpace}
          action={action}
          busy={busy}
          refreshKey={contentRefresh + refreshKey}
          onChanged={() => setContentRefresh((value) => value + 1)}
          openOrigin={openOrigin}
        />
      )}
      {selectedProject && (
        <Panel title="关联学习内容">
          {associationsError ? (
            <div className="alert error" role="alert">
              {associationsError}
            </div>
          ) : associationsLoading ? (
            <div className="loading" role="status">
              正在读取关联学习内容…
            </div>
          ) : associatedItems.length ? (
            <div className="association-list">
              {associatedItems.map((item) => (
                <div className="association-row" key={item.id}>
                  <span>
                    {item.title}
                    <small>{item.goal || "尚未填写目标"}</small>
                  </span>
                  <button
                    className="quiet"
                    aria-label={`在 Learning 中打开 ${item.title}`}
                    onClick={() => openLearningItem(item.id)}
                  >
                    在 Learning 中打开
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">还没有关联学习内容</p>
          )}
        </Panel>
      )}
      {selectedProject && (
        <Panel title="关联任务">
          {associationsError ? (
            <div className="alert error" role="alert">
              {associationsError}
            </div>
          ) : associationsLoading ? (
            <div className="loading" role="status">
              正在读取关联任务…
            </div>
          ) : associatedTasks.length ? (
            <div className="association-list">
              {associatedTasks.map((task) => (
                <div className="association-row" key={task.id}>
                  <span>
                    {task.title}
                    <small>{task.instructions || "尚未填写说明"}</small>
                  </span>
                  <button
                    className="quiet"
                    aria-label={`在 Work 中打开 ${task.title}`}
                    onClick={() => openWorkItem(task.id)}
                  >
                    在 Work 中打开
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">还没有关联任务</p>
          )}
        </Panel>
      )}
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
              <button
                className="primary"
                onClick={() => {
                  open(project.id);
                  selectProject(project.id);
                }}
              >
                查看结构
              </button>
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
      {creatingSpace && (
        <CreateSpace
          busy={savingSpace}
          close={() => setCreatingSpace(false)}
          create={createSpace}
        />
      )}
    </>
  );
}

function capabilityLabel(capability: Space["capabilities"][number]) {
  return capability === "learning"
    ? "Learning"
    : capability === "reading"
      ? "Reading"
      : "Work";
}

function CreateSpace({
  create,
  close,
  busy,
}: {
  create: (name: string, capabilities: string[]) => Promise<void>;
  close: () => void;
  busy: boolean;
}) {
  const [name, setName] = useState("");
  const [capabilities, setCapabilities] = useState<string[]>([]);
  const options = ["learning", "reading", "work"] as const;
  return (
    <Modal title="新建 Space" close={close}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void create(name.trim(), capabilities);
        }}
      >
        <Field label="Space 名称">
          <input
            autoFocus
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="例如：Model Experiment Space"
          />
        </Field>
        <fieldset className="space-capabilities">
          <legend>启用能力（可选）</legend>
          {options.map((capability) => (
            <label className="field" key={capability}>
              <input
                type="checkbox"
                checked={capabilities.includes(capability)}
                onChange={(event) => {
                  setCapabilities((current) =>
                    event.target.checked
                      ? [...current, capability]
                      : current.filter((value) => value !== capability),
                  );
                }}
              />
              <span>{capabilityLabel(capability)}</span>
            </label>
          ))}
        </fieldset>
        <div className="form-actions">
          <button type="button" onClick={close}>
            取消
          </button>
          <button className="primary" disabled={busy || !name.trim()}>
            {busy ? "创建中…" : "创建 Space"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
