import { useCallback, useEffect, useRef, useState } from "react";
import { useMobileDrawer } from "./useMobileDrawer";
import { api } from "./api";
import { domainApi } from "./domainApi";
import type {
  DomainOverview,
  LearningItem,
  LifecycleImpact,
  Space,
} from "./domainTypes";
import type { Project, Run, RuntimeStatus } from "./types";
import { DomainWorkspace } from "./DomainWorkspace";
import { SharedContentPanel } from "./SharedContentPanel";
import type { OpenOriginSession } from "./SharedContentPanel";
import { SpaceCreationPanel } from "./SpaceCreationPanel";
import { LearningHome } from "./Learning";
import { WorkHome } from "./Work";
import { RecentLearning, validateRecentRoute, normalizeRecentRecord } from "./RecentLearning";
import { SettingsView } from "./Settings";
import { LifecycleManagement } from "./LifecycleManagement";
import { RunTray } from "./RunTray";
import { immutableRunStatuses } from "./useRunMonitor";
import { canEnter, isEntry, mapHome, routeError, supportsEntry, usePageNavigation, type PageRoute, type View } from "./navigation";
import { ThemePicker } from "./ThemePicker";
import { readUiPreferences, setUiPreference } from "./uiPreferences";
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

export default function App() {
  const navigationGuard = useRef<() => boolean>(() => true);
  const { route, addressError, go } = usePageNavigation(navigationGuard);
  const routeRef = useRef(route);
  routeRef.current = route;
  const [projectList, setProjects] = useState<Project[]>();
  const projects = projectList ?? [];
  const [projectChoice, setProjectChoice] = useState(
    () => localStorage.getItem("learning-os-project") || "",
  );
  const projectId = route.project || projectChoice;
  useEffect(() => {
    if (route.project) setProjectChoice(route.project);
  }, [route.project]);
  const setProjectId = (id: string) => {
    if (route.project && !go({ view: route.view })) return;
    setProjectChoice(id);
  };
  const projectRef = useRef(projectId);
  projectRef.current = projectId;
  const [overview, setOverview] = useState<DomainOverview>();
  const [runtime, setRuntime] = useState<RuntimeStatus>();
  const view = route.view;
  const viewRef = useRef(view);
  viewRef.current = view;
  const learningContext = Boolean(route.project);
  const [learningRefresh, setLearningRefresh] = useState(0);
  const learningOpenItemId = view === "learning" ? route.item || "" : "";
  const workOpenItemId = view === "work" ? route.item || "" : "";
  const learningLeaveGuard = useRef<() => boolean>(() => true);
  const independentLearning = view === "learning" && !learningContext;
  const workContext = Boolean(route.project);
  const [workRefresh, setWorkRefresh] = useState(0);
  const workLeaveGuard = useRef<() => boolean>(() => true);
  const independentWork = view === "work" && !workContext;
  const independentEntry = independentLearning || independentWork;
  const selectedSpaceId = route.space || "";
  const entryPage = independentEntry || view === "projects" || view === "settings" ||
    (view === "explore" && !selectedSpaceId);
  const [workHistoryHost, setWorkHistoryHost] = useState<HTMLDivElement | null>(null);
  const originSession = route.session && route.project && route.space
    ? { projectId: route.project, spaceId: route.space, sessionId: route.session } : undefined;
  const [validated, setValidated] = useState<{ address: string; title?: string; error?: string }>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [routeNotice, setRouteNotice] = useState<{
    view: "learning" | "work";
    itemId: string;
    message: string;
  } | null>(null);
  const [creating, setCreating] = useState<PageRoute>();
  const [createdProject, setCreatedProject] = useState<string>();
  const creationEpoch = useRef(0);
  const beginCreation = () => {
    if (busy || !navigationGuard.current()) return;
    creationEpoch.current++;
    setCreatedProject(undefined);
    setCreating(route);
  };
  useEffect(() => {
    setCreatedProject(undefined);
    setCreating(undefined);
    creationEpoch.current++;
  }, [route]);
  const [projectsRefresh, setProjectsRefresh] = useState(0);
  const [runId, setRunId] = useState("");
  const [readOnlyRunId, setReadOnlyRunId] = useState("");
  const detailRunRef = useRef(runId);
  detailRunRef.current = runId;
  const [watchedRuns, setWatchedRuns] = useState<
    { id: string; status?: string; source: "history" | "workspace" }[]
  >([]);
  const watchedRunRegistry = useRef(watchedRuns);
  watchedRunRegistry.current = watchedRuns;
  const watchRun = useCallback((run: Run | string) => {
    const id = typeof run === "string" ? run : run.id;
    if (watchedRunRegistry.current.some((item) => item.id === id)) return;
    watchedRunRegistry.current = [
      ...watchedRunRegistry.current,
      {
        id,
        source: "workspace",
        status: typeof run === "string" ? undefined : run.status,
      },
    ];
    setWatchedRuns((current) =>
      current.some((item) => item.id === id)
        ? current
        : [
            ...current,
            { id, source: "workspace", status: typeof run === "string" ? undefined : run.status },
          ],
    );
    detailRunRef.current = "";
    setRunId("");
  }, []);
  const openRun = useCallback((run: Run | string, options?: { readOnly?: boolean }) => {
    const id = typeof run === "string" ? run : run.id;
    setWatchedRuns((current) => {
      const existing = current.find(item => item.id === id);
      if (!existing) return [...current, {
        id, source: options?.readOnly ? "history" : "workspace",
        status: typeof run === "string" ? undefined : run.status,
      }];
      // A historical peek must not downgrade an existing workspace monitor.
      if (options?.readOnly || existing.source === "workspace") return current;
      return current.map(item => item.id === id ? {...item, source: "workspace"} : item);
    });
    detailRunRef.current = id;
    setRunId(id);
    setReadOnlyRunId(options?.readOnly ? id : "");
  }, []);
  const openHistoryRun = useCallback((id: string): void => {
    openRun(id, {readOnly: true});
  }, [openRun]);
  const historyView = view === "settings" || (view === "learning" && route.tab === "records");
  const openTrackedRun = (id: string) => {
    if (historyView || watchedRuns.find(item => item.id === id)?.source === "history") openHistoryRun(id);
    else openRun(id);
  };
  const updateRunStatus = useCallback((id: string, status: string) => {
    setWatchedRuns((current) => {
      if (!current.some((item) => item.id === id)) return current;
      const next = current.map((item) =>
        item.id === id ? { ...item, status } : item,
      );
      const completed = next.filter(
        (item) =>
          ["succeeded", "cancelled"].includes(item.status || "") &&
          item.id !== detailRunRef.current,
      );
      const retained = new Set(completed.slice(-8).map((item) => item.id));
      return next.filter(
        (item) =>
          !["succeeded", "cancelled"].includes(item.status || "") ||
          item.id === detailRunRef.current ||
          retained.has(item.id),
      );
    });
  }, []);
  const streamOwnerId =
    runId ||
    [...watchedRuns]
      .reverse()
      .find((item) => !immutableRunStatuses.includes(item.status || ""))?.id ||
    "";
  const [navigationCollapsed, setNavigationCollapsed] = useState(
    () => readUiPreferences().navigationCollapsed,
  );
  const [exitChecking, setExitChecking] = useState(false);
  const [exitState, setExitState] = useState<"open" | "stopping" | "stopped">(
    "open",
  );
  const drawer = useMobileDrawer(route, Boolean(creating), exitState !== "open");
  const [exitError, setExitError] = useState("");
  const [exitProbeKey, setExitProbeKey] = useState(0);
  const domainExitGuard = useRef<() => boolean>(() => true);
  const domainLeaveGuard = useRef<() => boolean>(() => true);
  const editedForm = useRef(false);
  const pendingProjectForms = useRef(new Set<HTMLFormElement>());
  const hasPendingProjectForms = () => {
    for (const form of pendingProjectForms.current) {
      if (!form.isConnected) pendingProjectForms.current.delete(form);
    }
    return pendingProjectForms.current.size > 0;
  };
  const exitInFlight = useRef(false);
  const refreshPending = useRef<Promise<void> | null>(null);
  navigationGuard.current = () => {
    if (!domainLeaveGuard.current()) return false;
    if (independentLearning && !learningLeaveGuard.current()) return false;
    if (independentWork && !workLeaveGuard.current()) return false;
    if ((editedForm.current || hasPendingProjectForms()) && !window.confirm("有尚未保存的表单，离开会放弃修改。确定继续吗？")) return false;
    editedForm.current = false;
    pendingProjectForms.current.clear();
    return true;
  };

  useEffect(() => {
    if (exitState !== "stopping") return;
    let alive = true;
    let timer: number | undefined;
    const deadline = Date.now() + 60000;
    const check = async () => {
      const controller = new AbortController();
      // Windows/Chromium can take several seconds to report a refused cached
      // connection. Aborting and restarting every 2s can prevent that result
      // from ever reaching the page, even though the service has stopped.
      const timeout = window.setTimeout(() => controller.abort(), 8000);
      try {
        await fetch("/api/v1/health", {
          cache: "no-store",
          signal: controller.signal,
        });
      } catch (failure) {
        if (!alive) return;
        // A timeout can also mean the service is busy. Only a connection failure
        // after the accepted shutdown is evidence that the API has gone away.
        if (
          !(failure instanceof DOMException && failure.name === "AbortError")
        ) {
          setExitState("stopped");
          return;
        }
      } finally {
        window.clearTimeout(timeout);
      }
      if (!alive) return;
      if (Date.now() >= deadline) {
        setExitError("尚未确认本机服务已停止。请稍后再次检查退出状态。");
        return;
      }
      timer = window.setTimeout(() => void check(), 500);
    };
    void check();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [exitState, exitProbeKey]);

  const exitApplication = async () => {
    if (exitInFlight.current) return;
    setExitError("");
    if (busy) {
      setExitError("操作仍在进行，请等待完成后再退出。");
      return;
    }
    if (independentLearning && !learningLeaveGuard.current()) {
      setExitError("退出已取消。请先保存内容或等待操作完成。");
      return;
    }
    if (independentWork && !workLeaveGuard.current()) {
      setExitError("退出已取消。请先保存内容或等待操作完成。");
      return;
    }
    if (!independentEntry && !domainExitGuard.current()) return;
    if (
      (editedForm.current || hasPendingProjectForms()) &&
      !window.confirm("本页有编辑过的表单，未保存的内容将丢失，确定退出吗？")
    )
      return;
    exitInFlight.current = true;
    setExitChecking(true);
    try {
      const status = await api.lifecycle();
      if (!status.managed)
        throw new Error("请从桌面启动脚本启动 Learning OS 后再退出。");
      if (
        status.pending_runs > 0 &&
        !window.confirm(
          `当前有 ${status.pending_runs} 个排队或执行中的任务。退出将停止这些任务，保留历史与费用记录。确定退出吗？`,
        )
      )
        return;
      const result = await api.shutdown();
      if (result.status !== "stopping")
        throw new Error("服务未确认退出请求，请重试。");
      setExitState("stopping");
    } catch (failure) {
      setExitError(`退出失败：${humanError(failure)} 可再次点击退出重试。`);
    } finally {
      exitInFlight.current = false;
      setExitChecking(false);
    }
  };

  const inProjectsView = () => viewRef.current === "projects";
  const refresh = useCallback(async (fresh = false): Promise<void> => {
    if (refreshPending.current) {
      await refreshPending.current;
      if (fresh) return refresh();
      return;
    }
    const controller = new AbortController();
    const deadline = window.setTimeout(
      () =>
        controller.abort(new DOMException("读取最新状态超时", "TimeoutError")),
      10000,
    );
    const pending = (async () => {
      const requestedProjectId = projectRef.current;
      const projectsRequest = api.projects(controller.signal);
      if (inProjectsView()) {
        setProjects(await projectsRequest);
        return;
      }
      const runtimeRequest = api.runtime(controller.signal);
      // Observe the concurrent read even when projects fails first.
      void runtimeRequest.catch(() => undefined);
      const list = await projectsRequest;
      setProjects(list);
      if (inProjectsView()) {
        await runtimeRequest.catch(() => undefined);
        return;
      }
      const runtimeStatus = await runtimeRequest;
      setRuntime(runtimeStatus);
      if (projectRef.current !== requestedProjectId) return;
      const selected =
        list.find((item) => item.id === projectRef.current) ||
        (!routeRef.current.project && viewRef.current !== "explore" ? list[0] : undefined);
      if (!selected) {
        if (routeRef.current.project) throw new Error("项目不存在或不可用。");
        projectRef.current = "";
        setProjectChoice("");
        setOverview(undefined);
        return;
      }
      if (projectRef.current !== selected.id) {
        projectRef.current = selected.id;
        setProjectChoice(selected.id);
      }
      const data = await domainApi.overview(selected.id, controller.signal);
      if (projectRef.current === selected.id && data.project.id === selected.id)
        setOverview(data);
    })();
    refreshPending.current = pending;
    try {
      await pending;
    } finally {
      window.clearTimeout(deadline);
      if (refreshPending.current === pending) refreshPending.current = null;
    }
  }, []);

  const action: Action = useCallback(
    async (operation, success) => {
      setBusy(true);
      setError("");
      setNotice("");
      let value: Awaited<ReturnType<typeof operation>> | undefined;
      let completed = false;
      try {
        value = await operation();
        try {
          await refresh(true);
        } catch (failure) {
          setError(
            `操作已提交，读取最新状态失败：${humanError(failure)}。可点击刷新重试读取。`,
          );
        }
        completed = true;
      } catch (failure) {
        setError(humanError(failure));
      } finally {
        setBusy(false);
      }
      // Show completion only after the leave guard has been released.
      if (completed && success) {
        setNotice(success);
      }
      return completed ? value : undefined;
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
    setRunId("");
    setError("");
    if (!projectId) {
      setOverview(undefined);
      return;
    }
    setOverview((current) => (current?.project.id === projectId ? current : undefined));
    if (routeRef.current.project === projectId) return;
    let alive = true;
    const controller = new AbortController();
    setLoading(true);
    domainApi
      .overview(projectId, controller.signal)
      .then((data) => {
        if (
          alive &&
          projectRef.current === projectId &&
          data.project.id === projectId
        )
          setOverview(data);
      })
      .catch((failure) => {
        if (
          alive &&
          !(failure instanceof DOMException && failure.name === "AbortError")
        )
          setError(humanError(failure));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
      setLoading(false);
    };
  }, [projectId]);

  const mode = view === "work" ? "work" : "learning";
  const currentOverview =
    overview?.project.id === projectId ? overview : undefined;
  const spaces = currentOverview?.spaces || [];
  const eligibleSpaces = spaces.filter(space => space.project_id === projectId && isEntry(view) && canEnter(space, view));
  const selectedSpace = spaces.find(space => space.project_id === projectId && space.id === selectedSpaceId &&
    isEntry(view) && supportsEntry(space, view));

  const enterWorkspace = async (next: View) => {
    if (!projectId || !isEntry(next)) return;
    try {
      const data = currentOverview || await domainApi.overview(projectId);
      if (projectRef.current !== data.project.id || routeRef.current !== route) return;
      const target = data.spaces.find(item => item.project_id === projectId && canEnter(item, next));
      if (!target) throw new Error("此项目还没有适用于当前入口的 Space，请从项目结构选择或创建。");
      go({ view: next, project: data.project.id, space: target.id });
    } catch (failure) { setError(humanError(failure)); }
  };

  const navigate = (
    next: View,
    projectLearning = false,
    domainGuardChecked = false,
  ) => {
    if (projectLearning) { void enterWorkspace(next); return; }
    if (!go({ view: next }, false, domainGuardChecked)) return;
    drawer.close("main");
  };

  const openOrigin: OpenOriginSession = async (
    originProjectId,
    originSpaceId,
    sessionId,
    intent,
  ) => {
    if (!navigationGuard.current()) return;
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
    const next = (["learning", "work", "explore"] as const).find(entry => canEnter(originalSpace, entry));
    if (!next || originalSpace.project_id !== originProjectId)
      throw new Error("来源空间不可交互，历史内容仍可只读查看。");
    const target: PageRoute = {view: next, project: originProjectId, space: originSpaceId, session: sessionId, tab: "session"};
    const invalid = routeError(target);
    if (invalid) throw new Error(invalid);
    const detail = await domainApi.session(sessionId);
    if (detail.session.project_id !== originProjectId || detail.session.space_id !== originSpaceId)
      throw new Error("会话不属于指定来源。");
    if (routeRef.current !== route) return;
    if (intent === "continue" && detail.session.status === "paused" && detail.session.lifecycle_state !== "archived")
      await domainApi.resumeSession(detail.session);
    if (routeRef.current === route) go(target, false, true);
  };
  const routeAddress = JSON.stringify([route.view, route.project, route.space, route.item, route.fromProject, route.fromSpace]);
  const recentAddress = JSON.stringify(route);
  useEffect(() => {
    if (route.view !== "learning" || (!route.item && !route.node && !route.session) || addressError) return;
    let active = true;
    const controller = new AbortController();
    const deadline = window.setTimeout(() => controller.abort(), 10_000);
    void validateRecentRoute(route, undefined, controller.signal).then(({route: target}) => {
      if (!active) return;
      try {
        const key = "learning-os-recent-learning-v1";
        const raw = localStorage.getItem(key);
        const previous = raw && raw.length <= 32768 ? JSON.parse(raw) : [];
        const rows = Array.isArray(previous) ? previous.flatMap((entry) => {
          const clean = normalizeRecentRecord(entry);
          return clean ? [clean] : [];
        }) : [];
        const identity = JSON.stringify(target);
        localStorage.setItem(key, JSON.stringify([{route: target, openedAt: new Date().toISOString()},
          ...rows.filter((entry) => entry && JSON.stringify(entry.route) !== identity)].slice(0, 8)));
      } catch { /* Browser storage is optional; business content stays on the server. */ }
    }).catch(() => undefined).finally(() => window.clearTimeout(deadline));
    return () => {active = false; window.clearTimeout(deadline); controller.abort();};
  }, [recentAddress, addressError]);
  useEffect(() => {
    let active = true;
    const validate = async () => {
      try {
        if (addressError) throw new Error(addressError);
        let title: string | undefined;
        if (route.item) {
          const item = route.view === "learning" ? await domainApi.learningItem(route.item) : await domainApi.workItem(route.item);
          title = item.title;
          if (route.fromProject) {
            const parent = route.fromSpace ? await domainApi.spaceOverview(route.fromSpace) : await domainApi.overview(route.fromProject);
            const parentProject = "space" in parent ? parent.space.project_id : parent.project.id;
            const rows = route.view === "learning" ? parent.learning_items : parent.task_items;
            if (parentProject !== route.fromProject || !rows.some((entry) => entry.id === route.item))
              throw new Error("学习或任务内容不属于所指定的浏览来源，请从独立入口打开。");
          }
        }
        if (route.project) {
          const data = await domainApi.overview(route.project);
          if (route.space) {
            const target = data.spaces.find(entry => entry.id === route.space && entry.project_id === route.project && data.project.id === route.project);
            if (!target) throw new Error("Space 不属于所指定的项目或已不可用。");
            if (isEntry(route.view) && (!supportsEntry(target, route.view) ||
                (route.tab === "resources" && !target.capabilities.includes("reading"))))
              throw new Error("此 Space 不支持所指定的页面。");
          } else if (["learning", "work", "explore"].includes(route.view)) throw new Error("页面地址缺少 Space，请从项目结构选择。");
          if (active) setOverview(data);
        }
        if (active) setValidated({address: routeAddress, title});
      } catch (failure) { if (active) setValidated({address: routeAddress, error: humanError(failure)}); }
    };
    void validate();
    return () => {active = false;};
  }, [routeAddress, addressError]);

  useEffect(() => {
    if (
      routeNotice &&
      (route.view !== routeNotice.view || route.item !== routeNotice.itemId)
    ) setRouteNotice(null);
  }, [route.view, route.item, routeNotice]);

  const itemParent: PageRoute = route.fromProject
    ? {view: "projects", project: route.fromProject, space: route.fromSpace}
    : {view};

  const reloadProjects = () => {
    setError("");
    setLoading(true);
    refresh()
      .catch((failure) => setError(humanError(failure)))
      .finally(() => setLoading(false));
  };

  let content;
  if (view === "settings") {
    content = <SettingsView action={action} busy={busy} onNavigate={(target) => { go(target); }}
      onOpenRun={openHistoryRun}
      onFormSettled={() => { editedForm.current = false; }} />;
  } else if (view === "projects") {
    content = (
      <Projects
        projects={projects}
        routeProjectId={route.project || ""}
        routeSpaceId={route.space || ""}
        onNavigate={(project, space) => go({view: "projects", project: project || undefined, space: space || undefined})}
        refreshKey={projectsRefresh}
        onManagedChanged={() => refresh(true)}
        action={action}
        busy={busy}
        onFormSettled={(form) => {
          if (form) pendingProjectForms.current.delete(form);
          else editedForm.current = false;
        }}
        openOrigin={openOrigin}
        open={(id) => go({view: "projects", project: id})}
        create={beginCreation}
        openLearningItem={(id, parent) => go({view: "learning", item: id, fromProject: parent.project, fromSpace: parent.space})}
        openWorkItem={(id, parent) => go({view: "work", item: id, fromProject: parent.project, fromSpace: parent.space})}
      />
    );
  } else if (independentLearning) {
    content = (
      <LearningHome
        projects={projects}
        loading={loading}
        selectedProjectId={projectId}
        onSelectProject={(id) => setProjectId(id)}
        onCreateProject={beginCreation}
        onEnterProject={() => void enterWorkspace("learning")}
        refreshKey={learningRefresh}
        leaveGuard={learningLeaveGuard}
        initialItemId={learningOpenItemId || undefined}
        routeControlled
        recentLearning={<RecentLearning onOpen={(target) => go(target)} />}
        onInitialItemHandled={() => undefined}
        onItemSaved={(id) => setRouteNotice({view: "learning", itemId: id, message: "学习已保存"})}
        onItemEdited={() => setRouteNotice(null)}
        onItemOpened={(id) => go({...route, item: id}, false, true)}
        onItemClosed={() => go(itemParent, false, true)}
      />
    );
  } else if (independentWork) {
    content = (
      <WorkHome
        projects={projects}
        loading={loading}
        selectedProjectId={projectId}
        onSelectProject={(id) => setProjectId(id)}
        onCreateProject={beginCreation}
        onEnterProject={() => void enterWorkspace("work")}
        refreshKey={workRefresh}
        leaveGuard={workLeaveGuard}
        initialItemId={workOpenItemId || undefined}
        routeControlled
        onInitialItemHandled={() => undefined}
        onItemSaved={(id) => setRouteNotice({view: "work", itemId: id, message: "任务已保存"})}
        onItemEdited={() => setRouteNotice(null)}
        onItemOpened={(id) => go({...route, item: id}, false, true)}
        onItemClosed={() => go(itemParent, false, true)}
      />
    );
  } else if (currentOverview && selectedSpace && isEntry(view)) {
    content = (
      <DomainWorkspace
        key={`${projectId}:${selectedSpace.id}`}
        project={currentOverview.project}
        overview={currentOverview}
        space={selectedSpace}
        mode={mode}
        entryView={view}
        navigatePage={(target, replace = false) => go(target, replace, true)}
        startTab={
          originSession?.spaceId === selectedSpace.id
            ? "session"
            : view === "explore"
              ? "resources"
              : undefined
        }
        initialSessionId={
          originSession?.spaceId === selectedSpace.id
            ? originSession.sessionId
            : route.session
        }
        initialPlanningVersionId={route.mode === "planning" || route.tab === "planning" ? route.version : undefined}
        initialPracticeId={route.practice}
        initialPracticeSessionId={route.practiceSession}
        initialResumeLocator={route.position ? JSON.parse(route.position) : undefined}
        initialNode={route.node && route.version ? {nodeId: route.node, versionId: route.version, revisionId: route.nodeRevision} : undefined}
        initialMaterialId={route.material}
        initialMaterialPath={route.path}
        routeTab={route.tab}
        routeMode={route.mode}
        routeSessionId={route.session}
        onLocationChange={(change, replace = false): boolean => go({...route, ...change}, replace, true)}
        action={action}
        busy={busy}
        runtime={runtime}
        openRun={openRun}
        openHistoryRun={openHistoryRun}
        watchRun={watchRun}
        refresh={refresh}
        exitGuard={domainExitGuard}
        leaveGuard={domainLeaveGuard}
        historyHost={workHistoryHost}
        onHistoryNavigate={() => drawer.close("main")}
      />
    );
  } else if (view === "explore") {
    content = (
      <ExploreHome projects={projectList} projectId={projectId} ready={Boolean(currentOverview)}
        spaces={eligibleSpaces} loading={loading} retry={reloadProjects}
        create={beginCreation} select={setProjectId} manage={() => go({view:"projects", project:projectId})}
        open={space => go({view:"explore", project:projectId, space})} />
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
        ? [{ label: "项目", ariaLabel: "返回项目列表", action: () => go({view: "projects"}) },
          ...(route.project && currentOverview ? [{label: currentOverview.project.title, ariaLabel: "返回项目结构", action: () => go({view: "projects", project: route.project})}] : []),
          ...(route.space ? [{label: spaces.find((entry) => entry.id === route.space)?.name || "Space"}] : [])]
        : [
            {
              label:
                view === "work"
                  ? "Work"
                  : view === "explore"
                    ? "Explore"
                    : "Learning",
              action: () => go({view}),
              ariaLabel: `返回 ${view === "work" ? "Work" : view === "explore" ? "Explore" : "Learning"} 首页`,
            },
            ...(!independentEntry && currentOverview
              ? [{ label: currentOverview.project.title, ariaLabel: "返回项目结构", action: () => go({view: "projects", project: projectId}) }]
              : []),
            ...(!independentEntry && selectedSpace
              ? [{ label: selectedSpace.name, ariaLabel: "返回 Space 结构", action: () => go({view: "projects", project: projectId, space: selectedSpace.id}) }]
              : []),
            ...(route.item ? [{label: validated?.address === routeAddress ? validated.title || "学习内容" : "正在读取内容"}] : []),
            ...(route.node ? [{label: "节点学习"}] : route.session ? [{label: "会话"}] : []),
          ];
  const back =
    route.item && route.fromProject
      ? {label: "返回项目 Space", action: () => go(itemParent)}
      : route.node
      ? {label: "返回能力地图", action: () => go(mapHome(projectId, selectedSpaceId))}
      : view === "settings" || view === "projects" || independentEntry
      ? undefined
      : selectedSpace
        ? { label: "返回项目 Space", action: () => go({view: "projects", project: projectId, space: selectedSpace.id}) }
        : undefined;

  if (addressError || (validated?.address === routeAddress && validated.error)) {
    content = <><PageIntro eyebrow="导航" title="无法打开此页面" /><p role="alert" className="error-text">{addressError || validated?.error}</p><button onClick={() => go({view: "learning"})}>返回学习首页</button><button onClick={() => go({view: "projects"})}>返回项目列表</button></>;
  } else if ((route.item || route.project) && validated?.address !== routeAddress) {
    content = <p role="status">正在校验并恢复页面…</p>;
  }

  if (exitState !== "open") {
    return (
      <main id="main-content" className="workspace" tabIndex={-1}>
        <PageIntro
          eyebrow="LEARNING OS"
          title={
            exitState === "stopped"
              ? "Learning OS 已退出"
              : "正在退出 Learning OS…"
          }
        />
        <Panel>
          <p role="status">
            {exitState === "stopped"
              ? "Learning OS 已退出，可关闭此页面。"
              : "正在停止任务并关闭本机服务，请稍候。"}
          </p>
          {exitState === "stopped" && <p>再次使用请双击桌面启动脚本。</p>}
          {exitError && (
            <div role="alert" className="alert error">
              {exitError}
            </div>
          )}
          {exitState === "stopping" && exitError && (
            <button
              onClick={() => {
                setExitError("");
                setExitProbeKey((value) => value + 1);
              }}
            >
              再次检查退出状态
            </button>
          )}
        </Panel>
      </main>
    );
  }

  return (
    <div
      className={`app-shell ${navigationCollapsed ? "sidebar-collapsed" : ""} ${view === "work" && !independentWork && currentOverview && selectedSpace ? "work-project-shell" : ""}`}
      inert={exitChecking}
      onInputCapture={(event) => {
        // Domain drafts and independent editors have their own authoritative guards.
        // Conservatively protect the remaining forms, including modal creation forms.
        const target = event.target as HTMLElement;
        if (target.closest(".domain-workspace") || target.closest(".sidebar")) return;
        if (target.closest(".history-controls") || target.matches("select[data-explore-project]")) return;
        if (target.closest(".lifecycle-management")) return;
        if (independentEntry && !creating) return;
        if (target.matches("input, textarea, select")) {
          const form = target.closest(".project-structure-form-area form");
          if (form instanceof HTMLFormElement) {
            pendingProjectForms.current.add(form);
            return;
          }
          editedForm.current = true;
        }
      }}
    >
      <a className="skip-link" href="#main-content" inert={drawer.open}>
        跳到主要内容
      </a>
      {drawer.open && <div className="mobile-drawer-backdrop" aria-hidden="true" onClick={() => drawer.close()} />}
      <aside id="navigation-drawer" ref={drawer.panel} role={drawer.open ? "dialog" : undefined}
        aria-label={drawer.open ? "导航菜单" : undefined} aria-modal={drawer.open || undefined}
        inert={drawer.open && Boolean(creating)} className={`sidebar ${drawer.open ? "is-open" : ""}`}>
        <div className="brand">
          <span className="brand-symbol" aria-hidden="true">
            L<span>·</span>
          </span>
          <div>
            <h2>Learning OS</h2>
            <span>个人学习与工作空间</span>
          </div>
          <button
            className="sidebar-collapse-toggle"
            type="button"
            aria-label={navigationCollapsed ? "展开主导航" : "收起主导航"}
            aria-expanded={!navigationCollapsed}
            aria-controls="primary-navigation"
            title={navigationCollapsed ? "展开主导航" : "收起主导航"}
            onClick={() => {
              const next = !navigationCollapsed;
              setNavigationCollapsed(next);
              setUiPreference("navigationCollapsed", next);
            }}
          >
            <span aria-hidden="true">{navigationCollapsed ? "›" : "‹"}</span>
          </button>
          <button
            className="mobile-drawer-close"
            type="button"
            aria-label="关闭导航菜单"
            onClick={() => drawer.close()}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <nav id="primary-navigation" aria-label="主导航" className="primary-nav">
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
              aria-label={item.label}
              title={item.label}
            >
              <Icon name={item.icon} />
              <span className="sidebar-nav-label">{item.label}</span>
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
                onClick={beginCreation}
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
              onChange={(event) => {
                setProjectId(event.target.value);
              }}
            >
              {!projectId && projects.length > 0 && <option value="" disabled>请选择项目</option>}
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
                      if (go({view, project: projectId, space: space.id})) drawer.close("main");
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
                    <p className="muted">
                      此项目还没有适用于当前视图的 Space。
                    </p>
                  )}
              </nav>
            )}
          </div>
        )}
        {view === "work" && !independentWork && currentOverview && selectedSpace && (
          <div className="work-history-host" ref={setWorkHistoryHost} />
        )}
        <div className="sidebar-footer">
          <ThemePicker compact />
          <button
            className={view === "settings" ? "active" : ""}
            onClick={() => navigate("settings")}
            aria-label="设置与用量"
            title="设置与用量"
          >
            <Icon name="settings" />
            <span className="sidebar-action-label">设置与用量</span>
          </button>
          <button
            onClick={() => void exitApplication()}
            disabled={exitChecking}
            aria-label={exitChecking ? "正在准备退出" : "退出 Learning OS"}
            title={exitChecking ? "正在准备退出" : "退出 Learning OS"}
          >
            <span aria-hidden="true">⏻</span>
            <span className="sidebar-action-label">{exitChecking ? "正在准备退出…" : "退出 Learning OS"}</span>
          </button>
          {exitError && (
            <div role="alert" className="alert error">
              {exitError}
            </div>
          )}
          <div className="local-status">
            <span aria-hidden="true" />
            本地个人工作空间
          </div>
        </div>
      </aside>
      <div className="workspace" inert={drawer.open}>
        <header className="topbar">
          <button
            className="mobile-toggle"
            ref={drawer.toggle}
            aria-controls="navigation-drawer"
            aria-expanded={drawer.open}
            aria-haspopup="dialog"
            onClick={drawer.show}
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
            ) : currentOverview ? (
              <>
                <h2>{currentOverview.project.title}</h2>
                <Badge status={currentOverview.project.stage} />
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
              reloadProjects();
            }}
            disabled={!independentEntry && (busy || loading)}
          >
            刷新
          </button>
        </header>
        <main id="main-content" className={entryPage ? "entry-page" : undefined} tabIndex={-1}>
          {!(view === "learning" && route.node) && <Breadcrumbs items={crumbs} back={back} />}
          {createdProject && <div className="alert" role="status">
            <span>项目已创建，选择工作空间</span>
            <button onClick={() => go({view: "projects", project: createdProject})}>查看项目结构</button>
          </div>}
          {routeNotice && route.view === routeNotice.view && route.item === routeNotice.itemId && (
            <div className="alert success" role="status">{routeNotice.message}</div>
          )}
          {error && (!independentEntry || Boolean(projectId)) && (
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
          <RunTray runs={watchedRuns} openedId={runId} open={openTrackedRun}
            close={() => {setRunId(""); setReadOnlyRunId("");}} action={action} refresh={refresh}
            streamOwnerId={streamOwnerId} onStatus={updateRunStatus}
            readOnly={id => historyView || readOnlyRunId === id} />
          {loading &&
          !currentOverview &&
          !independentEntry &&
          view !== "projects" ? (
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
          close={() => {
            editedForm.current = false;
            creationEpoch.current++;
            setCreating(undefined);
          }}
          create={async (title, goal) => {
            const epoch = creationEpoch.current;
            const current = () => routeRef.current === creating && creationEpoch.current === epoch;
            const created = await action(() => api.createProject(title, goal), "项目已创建");
            if (!created || !current()) return;
            editedForm.current = false;
            setCreating(undefined);
            if (creating.view === "projects") {
              go({view: "projects", project: created.id}, false, true);
              return;
            }
            const entry = creating.view === "work" ? "work" : "learning";
            try {
              const spaces = await domainApi.spaces(created.id);
              if (!current()) return;
              const target = spaces.find(space => space.project_id === created.id && canEnter(space, entry));
              if (target && go({view: entry, project: created.id, space: target.id}, false, true)) return;
            } catch {
              // Creation succeeded. Offer the project itself without repeating the POST.
            }
            if (current()) {
              setCreatedProject(created.id);
              drawer.close("main");
            }
          }}
        />
      )}
    </div>
  );
}

function ExploreHome({projects, projectId, ready, spaces, loading, retry, create, select, manage, open}: {
  projects?: Project[];
  projectId: string;
  ready: boolean;
  spaces: Space[];
  loading: boolean;
  retry: () => void;
  create: () => void;
  select: (id: string) => void;
  manage: () => void;
  open: (id: string) => void;
}) {
  if (loading) return <p role="status">正在读取项目和阅读空间…</p>;
  if (!projects || (projectId && !ready)) return (
    <PageIntro eyebrow="EXPLORE / 探索" title="暂时无法读取项目"
      actions={<button onClick={retry}>重试读取</button>}>
      请重试，或从项目列表检查项目和空间是否可用。
    </PageIntro>
  );
  if (!projects.length) return (
    <PageIntro eyebrow="EXPLORE / 探索" title="从已有材料出发"
      actions={<button className="primary" onClick={create}>新建项目</button>}>
      创建第一个项目后，就可以在阅读空间里整理资料、标注和讨论。
    </PageIntro>
  );
  return <section className="explore-home">
    <PageIntro eyebrow="EXPLORE / 探索" title="从已有材料出发">
      选择资料所在的项目和阅读空间，继续阅读或讨论。
    </PageIntro>
    <Panel title={!projectId ? "选择项目" : spaces.length ? "选择阅读空间" : "此项目暂无可用的阅读空间"}>
      <Field label="探索项目">
        <select data-explore-project value={projectId} onChange={event => select(event.target.value)}>
          <option value="" disabled>请选择项目</option>
          {projects.map(project => <option key={project.id} value={project.id}>{project.title}</option>)}
        </select>
      </Field>
      {projectId && (spaces.length ? <div className="record-list">
        {spaces.map(space => <button key={space.id} className="record-button"
          aria-label={`进入阅读：${space.name}`} onClick={() => open(space.id)}>
          <span>{space.name}<small>{space.capabilities.map(capabilityLabel).join(" · ")}</small></span>
          <span className="tiny">进入阅读</span>
        </button>)}
      </div> : <>
        <p className="muted">可以切换项目，或在项目结构中管理启用阅读的空间。</p>
        <div className="row-actions"><button onClick={manage}>管理项目空间</button></div>
      </>)}
    </Panel>
  </section>;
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
  routeProjectId,
  routeSpaceId,
  onNavigate,
  refreshKey,
  open,
  create,
  openLearningItem,
  openWorkItem,
  action,
  busy,
  onFormSettled,
  openOrigin,
  onManagedChanged,
}: {
  projects: Project[];
  routeProjectId: string;
  routeSpaceId: string;
  onNavigate: (projectId: string, spaceId?: string) => void;
  refreshKey: number;
  open: (id: string) => void;
  create: () => void;
  openLearningItem: (id: string, parent: {project: string; space?: string}) => void;
  openWorkItem: (id: string, parent: {project: string; space?: string}) => void;
  action: Action;
  busy: boolean;
  onFormSettled: (form?: HTMLFormElement) => void;
  openOrigin: OpenOriginSession;
  onManagedChanged: () => Promise<void>;
}) {
  const selectedProjectId = routeProjectId;
  const selectedSpaceId = routeSpaceId;
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [spacesProjectId, setSpacesProjectId] = useState("");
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
  const [managing, setManaging] = useState<{kind: "project"; item: Project} | {kind: "space"; item: Space}>();
  const spacesRequestEpoch = useRef(0);
  const requestedProjectId = useRef(selectedProjectId);
  requestedProjectId.current = selectedProjectId;
  const selectedProject = projects.find(
    (project) => project.id === selectedProjectId,
  );
  const currentSpaces = spacesProjectId === selectedProjectId ? spaces : [];
  const selectedSpace = currentSpaces.find(
    (space) => space.id === selectedSpaceId && space.project_id === selectedProjectId,
  );
  const spaceContextPending = Boolean(
    selectedProject && selectedSpaceId &&
      (spacesProjectId !== selectedProjectId || loadingSpaces),
  );
  const spaceContextMissing = Boolean(
    selectedProject && selectedSpaceId && !selectedSpace && !spaceContextPending,
  );
  const contentScopeReady = Boolean(
    selectedProject && (!selectedSpaceId || selectedSpace),
  );

  useEffect(() => {
    let active = true;
    setAssociatedItems([]);
    setAssociatedTasks([]);
    setAssociationsError("");
    if (!selectedProject || (selectedSpaceId && !selectedSpace)) return;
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
  }, [refreshKey, contentRefresh, selectedProject?.id, selectedSpaceId, selectedSpace?.id]);

  const loadSpaces = useCallback(async (projectId: string) => {
    const requestEpoch = ++spacesRequestEpoch.current;
    setSpacesProjectId(projectId);
    setSpaces([]);
    setLoadingSpaces(true);
    setSpacesError("");
    try {
      const result = await domainApi.spaces(projectId);
      if (requestEpoch === spacesRequestEpoch.current && requestedProjectId.current === projectId) {
        setSpaces(result.filter((space) => space.project_id === projectId));
      }
    } catch (failure) {
      if (requestEpoch === spacesRequestEpoch.current && requestedProjectId.current === projectId)
        setSpacesError(humanError(failure));
    } finally {
      if (requestEpoch === spacesRequestEpoch.current && requestedProjectId.current === projectId)
        setLoadingSpaces(false);
    }
  }, []);

  useEffect(() => {
    if (!selectedProject) {
      spacesRequestEpoch.current++;
      setSpaces([]);
      setSpacesProjectId("");
      setLoadingSpaces(false);
      return;
    }
    localStorage.setItem("learning-os-project-structure", selectedProject.id);
    void loadSpaces(selectedProject.id);
    return () => { spacesRequestEpoch.current++; };
  }, [loadSpaces, refreshKey, selectedProject?.id]);

  const selectProject = (projectId: string) => {
    onNavigate(projectId);
  };

  const selectSpace = (spaceId: string) => {
    onNavigate(selectedProjectId, spaceId);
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
      onFormSettled();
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
            <><button onClick={() => selectSpace("")}>返回项目结构</button>
              <button onClick={() => setManaging({kind: "space", item: selectedSpace})}>管理 Space</button></>
          ) : selectedProject ? (
            <>
              <button onClick={() => selectProject("")}>返回项目列表</button>
              <button onClick={() => setManaging({kind: "project", item: selectedProject})}>管理项目</button>
              <button
                onClick={() => void loadLifecycleImpact()}
                disabled={lifecycleLoading}
              >
                {lifecycleLoading ? "读取影响中…" : "查看生命周期影响"}
              </button>
              <button
                className="primary"
                onClick={() => setCreatingSpace(true)}
                disabled={selectedProject.lifecycle_state !== undefined && selectedProject.lifecycle_state !== "active"}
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
            ? selectedProject.goal || "查看并管理此项目下的空间。"
            : "项目用于组织长期目标。学习和工作也可以独立进行。"}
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
      {lifecycleError && (
        <div className="alert error" role="alert">
          {lifecycleError}
        </div>
      )}
      {lifecycleImpact && selectedProject && (
        <Panel title="Lifecycle Dependency Graph / 删除影响预览">
          <p className="muted">
            摘要只读，用于后续确认时检测预览是否过期；本次不会归档、删除或修改文件。
          </p>
          <div className="card-meta">
            <span>节点 {lifecycleImpact.nodes.length}</span>
            <span>关系 {lifecycleImpact.edges.length}</span>
            <span>文件 {lifecycleImpact.files.length}</span>
            <span>Run {lifecycleImpact.runs.length}</span>
            <span>Usage {lifecycleImpact.usage.length}</span>
          </div>
          <p className="tiny">
            dependency_digest：<code>{lifecycleImpact.dependency_digest}</code>
          </p>
          {lifecycleImpact.blockers.length ? (
            <div className="alert error" role="alert">
              {lifecycleImpact.blockers.map((blocker) => (
                <div key={`${blocker.code}:${blocker.id}`}>
                  {blocker.code} · {blocker.reason}
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">
              当前没有检测到活动 Run、待审批或未审成果阻断。
            </p>
          )}
        </Panel>
      )}
      {selectedProject && !selectedSpaceId && (
        <Panel
          title="项目空间"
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
              正在读取空间…
            </div>
          ) : currentSpaces.length ? (
            <div className="project-grid">
              {currentSpaces.map((space) => (
                <Panel className="space-card" key={space.id}>
                  <div className="card-meta">
                    <Badge status={
                      space.lifecycle_state === "deleted_pending" || space.lifecycle_state === "deleted"
                        ? "已标记删除"
                        : space.lifecycle_state === "archived" || space.status === "archived" ? "已归档" : "可用"
                    } />
                    <span>
                      {space.preset === "custom"
                        ? "自定义空间"
                        : "项目空间"}
                    </span>
                  </div>
                  <h2>{space.name}</h2>
                  <p>
                    {space.capabilities.length
                      ? space.capabilities.map(capabilityLabel).join(" · ")
                      : "未启用能力"}
                  </p>
                  <div className="row-actions">
                    <button className="primary" onClick={() => selectSpace(space.id)}>
                      进入 Space {space.name}
                    </button>
                    <button onClick={() => setManaging({kind: "space", item: space})}>管理 Space</button>
                  </div>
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
      {spaceContextPending && (
        <p role="status">正在核对项目和空间…</p>
      )}
      {spaceContextMissing && (
        <div role="alert" className="alert error">
          当前空间不属于此项目或已不可用，请从项目结构重新选择。
        </div>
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
          onFormSettled={onFormSettled}
          onChanged={() => setContentRefresh((value) => value + 1)}
          openOrigin={openOrigin}
        />
      )}
      {contentScopeReady && selectedProject && (
        <SharedContentPanel
          key={`${selectedProject.id}:${selectedSpace?.id || "project"}`}
          project={selectedProject}
          space={selectedSpace}
          action={action}
          busy={busy}
          refreshKey={contentRefresh + refreshKey}
          onFormSettled={onFormSettled}
          onChanged={() => setContentRefresh((value) => value + 1)}
          openOrigin={openOrigin}
        />
      )}
      {contentScopeReady && selectedProject && (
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
                    onClick={() => openLearningItem(item.id, {project: selectedProjectId, space: selectedSpaceId || undefined})}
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
      {contentScopeReady && selectedProject && (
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
                    onClick={() => openWorkItem(task.id, {project: selectedProjectId, space: selectedSpaceId || undefined})}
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
      {!selectedSpaceId && projects.length ? (
        <div className="project-grid">
          {projects.map((project) => (
            <Panel key={project.id}>
              <div className="card-meta">
                <Badge status={project.stage} />
                {project.lifecycle_state && project.lifecycle_state !== "active" && <span>{project.lifecycle_state === "archived" ? "已归档" : "已标记删除"}</span>}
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
              <button onClick={() => setManaging({kind: "project", item: project})}>管理项目</button>
              <button onClick={() => selectProject(project.id)}>管理 Space</button>
            </Panel>
          ))}
        </div>
      ) : !selectedSpaceId && (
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
          close={() => {
            onFormSettled();
            setCreatingSpace(false);
          }}
          create={createSpace}
        />
      )}
      {managing && <LifecycleManagement target={managing} close={() => {onFormSettled(); setManaging(undefined);}}
        onChanged={async () => {
          await onManagedChanged();
          if (selectedProjectId) await loadSpaces(selectedProjectId);
          setContentRefresh(value => value + 1);
        }} />}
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
