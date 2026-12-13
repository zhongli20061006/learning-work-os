import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError } from "./api";
import { domainApi } from "./domainApi";
import type {
  Space,
  WorkAssociation,
  WorkItem,
  ManualTaskStatus,
} from "./domainTypes";
import type { Proposal, Project } from "./types";
import {
  Badge,
  Empty,
  Field,
  Modal,
  PageIntro,
  Panel,
  humanError,
  time,
} from "./ui";
import type { WorkspaceProps } from "./ui";

const manualTaskLabels: Record<ManualTaskStatus, string> = {
  planned: "Todo",
  in_progress: "In Progress",
  completed: "Completed",
};

export function IndependentWork({
  refreshKey,
  leaveGuard,
  initialItemId,
  onInitialItemHandled,
  onItemOpened,
  onItemSaved,
  onItemEdited,
  onItemClosed,
  routeControlled = false,
  startCreate = false,
  projectPanel,
}: {
  refreshKey: number;
  leaveGuard: { current: () => boolean };
  initialItemId?: string;
  onInitialItemHandled: () => void;
  onItemOpened?: (id: string) => void;
  onItemSaved?: (id: string) => void;
  onItemEdited?: () => void;
  onItemClosed?: () => void;
  routeControlled?: boolean;
  startCreate?: boolean;
  projectPanel?: ReactNode;
}) {
  const [items, setItems] = useState<WorkItem[]>([]);
  const [associationItem, setAssociationItem] = useState<WorkItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [item, setItem] = useState<WorkItem | null>(null);
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [criteria, setCriteria] = useState("");
  const [status, setStatus] = useState<ManualTaskStatus>("planned");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflict, setConflict] = useState(false);
  const alive = useRef(true);
  const listGeneration = useRef(0);
  const handledOpenItem = useRef("");
  const previousRouteId = useRef(initialItemId || "");
  const openingGeneration = useRef(0);
  const routeItemId = useRef(initialItemId);
  routeItemId.current = initialItemId;
  const callbacks = useRef({ onInitialItemHandled, onItemOpened, onItemSaved, onItemEdited, onItemClosed });
  callbacks.current = { onInitialItemHandled, onItemOpened, onItemSaved, onItemEdited, onItemClosed };
  const dirty =
    editing &&
    (title !== (item?.title || "") ||
      instructions !== (item?.instructions || "") ||
      criteria !== (item?.acceptance_criteria || "") ||
      status !== (item?.status || "planned"));
  const canLeave = () =>
    !busy &&
    (!dirty || window.confirm("有尚未保存的任务内容，确定放弃这些修改吗？"));

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    leaveGuard.current = canLeave;
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (dirty || busy) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    return () => {
      leaveGuard.current = () => true;
      window.removeEventListener("beforeunload", beforeUnload);
    };
  });

  useEffect(() => {
    let current = true;
    const generation = ++listGeneration.current;
    setLoading(true);
    if (!editing) setError("");
    domainApi
      .workItems()
      .then((list) => {
        if (current && generation === listGeneration.current) setItems(list);
      })
      .catch((failure) => {
        if (current && generation === listGeneration.current)
          setError(humanError(failure));
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [refreshKey]);

  const open = async (selected: WorkItem) => {
    if (!canLeave()) return;
    const generation = ++openingGeneration.current;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await domainApi.workItem(selected.id);
      if (!alive.current || generation !== openingGeneration.current) return;
      setItem(saved);
      setTitle(saved.title);
      setInstructions(saved.instructions);
      setCriteria(saved.acceptance_criteria);
      setStatus(saved.status);
      setConflict(false);
      setEditing(true);
      handledOpenItem.current = saved.id;
      callbacks.current.onItemOpened?.(saved.id);
    } catch (failure) {
      if (alive.current) setError(humanError(failure));
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  useEffect(() => {
    const previousId = previousRouteId.current;
    previousRouteId.current = initialItemId || "";
    if (!initialItemId) {
      handledOpenItem.current = "";
      if (routeControlled && previousId) {
        openingGeneration.current += 1;
        setEditing(false);
        setItem(null);
        setAssociationItem(null);
        setBusy(false);
        setError("");
        setNotice("");
      }
      return;
    }
    if (loading || handledOpenItem.current === initialItemId)
      return;
    handledOpenItem.current = initialItemId;
    const generation = ++openingGeneration.current;
    setBusy(true);
    setError("");
    setNotice("");
    domainApi
      .workItem(initialItemId)
      .then((saved) => {
        if (!alive.current || generation !== openingGeneration.current || routeItemId.current !== initialItemId) return;
        setItem(saved);
        setTitle(saved.title);
        setInstructions(saved.instructions);
        setCriteria(saved.acceptance_criteria);
        setStatus(saved.status);
        setConflict(false);
        setEditing(true);
      })
      .catch((failure) => {
        if (alive.current && generation === openingGeneration.current && routeItemId.current === initialItemId)
          setError(humanError(failure));
      })
      .finally(() => {
        if (alive.current && generation === openingGeneration.current && routeItemId.current === initialItemId) {
          setBusy(false);
          callbacks.current.onInitialItemHandled();
        }
      });
  }, [initialItemId, loading, routeControlled]);

  const create = () => {
    if (!canLeave()) return;
    openingGeneration.current += 1;
    setItem(null);
    setTitle("");
    setInstructions("");
    setCriteria("");
    setStatus("planned");
    setError("");
    setNotice("");
    setConflict(false);
    setEditing(true);
  };

  useEffect(() => {
    if (startCreate && !loading) create();
  }, [startCreate, loading]);

  const save = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const data = {
        title: title.trim(),
        instructions,
        acceptance_criteria: criteria,
        status,
      };
      const saved = item
        ? await domainApi.updateWorkItem(item, data)
        : await domainApi.createWorkItem(data);
      if (!alive.current) return;
      listGeneration.current += 1;
      setItem(saved);
      setTitle(saved.title);
      setInstructions(saved.instructions);
      setCriteria(saved.acceptance_criteria);
      setStatus(saved.status);
      setItems((list) => [
        saved,
        ...list.filter((existing) => existing.id !== saved.id),
      ]);
      setConflict(false);
      if (routeControlled) callbacks.current.onItemSaved?.(saved.id);
      else setNotice("任务已保存");
      if (!item) {
        handledOpenItem.current = saved.id;
        callbacks.current.onItemOpened?.(saved.id);
      }
    } catch (failure) {
      if (!alive.current) return;
      const stale = failure instanceof ApiError && failure.status === 409;
      setConflict(stale);
      setError(
        stale
          ? "保存版本已过期，你的草稿仍保留。请重新读取已保存内容后再编辑。"
          : humanError(failure),
      );
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const history = !editing && (
    <>
      {loading && (
        <div className="loading" role="status">
          正在读取任务列表…
        </div>
      )}
      {!loading && !error && items.length === 0 && (
        <Empty title="还没有任务内容">
          点击“新建任务”，保存你的第一个任务说明。
        </Empty>
      )}
      <div className="record-list">
        {items.map((saved) => (
          <button
            key={saved.id}
            className="record-button"
            disabled={busy}
            aria-label={`重开任务 ${saved.title}`}
            onClick={() => void open(saved)}
          >
            <span>
              {saved.title}
              <small>{saved.instructions || "尚未填写说明"}</small>
            </span>
            <span className="tiny">
              {manualTaskLabels[saved.status]} · 重开任务
            </span>
          </button>
        ))}
      </div>
    </>
  );

  return (
    <>
      <PageIntro
        eyebrow="WORK / 我的任务"
        title={editing ? (item ? "重开任务" : "新建任务") : "我的任务"}
        actions={
          !editing && (
            <button
              className="primary"
              onClick={create}
              disabled={loading || busy}
            >
              新建任务
            </button>
          )
        }
      >
        {editing
          ? "保存任务内容与进度，随时回来继续编辑。"
          : projectPanel ? "可以单独记录任务，也可以选择项目，继续处理其中的文件、任务和成果。"
          : "记录要做的事，保存后随时回来查看和调整进度。"}
      </PageIntro>
      {error && (
        <div className="alert error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}
      {editing && (
        <Panel title={item ? item.title : "任务内容"}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
          >
            <Field label="任务名称">
              <input
                autoFocus
                required
                maxLength={200}
                value={title}
                disabled={busy}
                onChange={(event) => {
                  callbacks.current.onItemEdited?.();
                  setTitle(event.target.value);
                  setNotice("");
                }}
                placeholder="例如：Prepare protein dataset"
              />
            </Field>
            <Field label="任务说明" hint="可以留空，也可以写下要完成的工作。">
              <textarea
                rows={6}
                maxLength={100000}
                value={instructions}
                disabled={busy}
                onChange={(event) => {
                  callbacks.current.onItemEdited?.();
                  setInstructions(event.target.value);
                  setNotice("");
                }}
              />
            </Field>
            <Field
              label="完成标准"
              hint="可以留空，也可以描述任务完成时应该看到什么。"
            >
              <textarea
                rows={4}
                maxLength={100000}
                value={criteria}
                disabled={busy}
                onChange={(event) => {
                  callbacks.current.onItemEdited?.();
                  setCriteria(event.target.value);
                  setNotice("");
                }}
              />
            </Field>
            <Field label="任务状态">
              <select
                value={status}
                disabled={busy}
                onChange={(event) => {
                  callbacks.current.onItemEdited?.();
                  setStatus(event.target.value as ManualTaskStatus);
                  setNotice("");
                }}
              >
                <option value="planned">Todo · 待办</option>
                <option value="in_progress">In Progress · 进行中</option>
                <option value="completed">Completed · 已完成</option>
              </select>
            </Field>
            <p className="tiny">进度由你选择；保存任务不会启动执行。</p>
            <div className="form-actions">
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (canLeave()) {
                    setEditing(false);
                    setError("");
                    setNotice("");
                    callbacks.current.onItemClosed?.();
                  }
                }}
              >
                返回任务列表
              </button>
              <button
                className="primary"
                disabled={
                  busy || conflict || !title.trim() || (Boolean(item) && !dirty)
                }
              >
                {busy ? "保存中…" : "保存任务"}
              </button>
            </div>
            {item && <p className="tiny">最后保存：{time(item.updated_at)}</p>}
            {item && (
              <button
                type="button"
                className="quiet"
                disabled={busy}
                onClick={() => setAssociationItem(item)}
              >
                管理项目关联
              </button>
            )}
          </form>
          {conflict && item && (
            <button disabled={busy} onClick={() => void open(item)}>
              重新读取已保存内容
            </button>
          )}
        </Panel>
      )}
      {projectPanel}
      {!editing && (projectPanel ? (
        <details className="secondary-section" open>
          <summary>独立任务历史</summary>
          {history}
        </details>
      ) : history)}
      {associationItem && (
        <WorkAssociationManager
          item={associationItem}
          close={() => setAssociationItem(null)}
        />
      )}
    </>
  );
}

/** The task editor owns its own draft, regardless of project selection. */
export function WorkHome({
  projects,
  loading,
  selectedProjectId,
  onSelectProject,
  onCreateProject,
  onEnterProject,
  ...taskProps
}: {
  projects: Project[];
  loading: boolean;
  selectedProjectId: string;
  onSelectProject: (id: string) => void;
  onCreateProject: () => void;
  onEnterProject: () => void;
} & Omit<Parameters<typeof IndependentWork>[0], "projectPanel">) {
  const list = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const container = list.current;
    const active = container?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!container || !active) return;
    const top = active.offsetTop;
    if (top < container.scrollTop || top + active.offsetHeight > container.scrollTop + container.clientHeight)
      container.scrollTop = top;
  }, [projects, selectedProjectId]);

  const projectPanel = (
    <Panel title={projects.length ? "已有项目" : "还没有工作项目"}>
      {loading && !projects.length ? (
        <div className="loading" role="status">正在读取项目…</div>
      ) : projects.length ? (
        <div ref={list} className="record-list work-project-list" role="region" aria-label="工作项目列表">
          {projects.map((project) => (
            <button
              key={project.id}
              aria-pressed={selectedProjectId === project.id}
              className={`record-button ${selectedProjectId === project.id ? "active" : ""}`}
              onClick={() => onSelectProject(project.id)}
            >
              <span>
                {project.title}
                <small>{project.goal || "尚未填写项目目标"}</small>
              </span>
              <span className="tiny">{selectedProjectId === project.id ? "已选择" : "选择项目"}</span>
            </button>
          ))}
        </div>
      ) : (
        <Empty title="从一个项目开始">
          创建项目后就能进入工作空间。独立任务无需创建项目。
        </Empty>
      )}
      <div className="form-actions">
        <button className="primary" onClick={onEnterProject} disabled={!selectedProjectId}>
          进入 Work Space
        </button>
        <button onClick={onCreateProject}>新建项目</button>
      </div>
    </Panel>
  );
  return (
    <div className="work-home">
      <IndependentWork {...taskProps} projectPanel={projectPanel} />
    </div>
  );
}

function WorkAssociationManager({
  item,
  close,
}: {
  item: WorkItem;
  close: () => void;
}) {
  const [associations, setAssociations] = useState<WorkAssociation[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [projectId, setProjectId] = useState("");
  const [spaceId, setSpaceId] = useState("");
  const [loading, setLoading] = useState(true);
  const [spacesLoading, setSpacesLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([domainApi.workAssociations(item.id), api.projects()])
      .then(([current, availableProjects]) => {
        if (!active) return;
        setAssociations(current);
        setProjects(availableProjects);
        if (availableProjects[0]) setProjectId(availableProjects[0].id);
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
  }, [item.id]);

  useEffect(() => {
    let active = true;
    setSpaceId("");
    if (!projectId) {
      setSpaces([]);
      return () => {
        active = false;
      };
    }
    setSpacesLoading(true);
    domainApi
      .spaces(projectId)
      .then((availableSpaces) => {
        if (active) setSpaces(availableSpaces);
      })
      .catch((failure) => {
        if (active) setError(humanError(failure));
      })
      .finally(() => {
        if (active) setSpacesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const targetAlreadyLinked = associations.some((association) =>
    spaceId
      ? association.space_id === spaceId
      : association.space_id === null && association.project_id === projectId,
  );

  const add = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!projectId || busy) return;
    setBusy(true);
    setError("");
    try {
      const target = spaceId ? { space_id: spaceId } : { project_id: projectId };
      await domainApi.createWorkAssociation(item.id, target);
      setAssociations(await domainApi.workAssociations(item.id));
      setSpaceId("");
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (association: WorkAssociation) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await domainApi.deleteWorkAssociation(item.id, association.id);
      setAssociations((current) =>
        current.filter((candidate) => candidate.id !== association.id),
      );
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`管理项目关联：${item.title}`} close={close}>
      {error && (
        <div className="alert error" role="alert">
          {error}
        </div>
      )}
      <Panel title="当前关联">
        {loading ? (
          <div className="loading" role="status">正在读取关联…</div>
        ) : associations.length ? (
          <div className="association-list">
            {associations.map((association) => {
              const label = association.space_name
                ? `${association.project_title} / ${association.space_name}`
                : association.project_title;
              return (
                <div className="association-row" key={association.id}>
                  <span>{label}</span>
                  <button
                    className="quiet"
                    disabled={busy}
                    aria-label={`移除关联 ${label}`}
                    onClick={() => void remove(association)}
                  >
                    移除
                  </button>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="muted">还没有项目关联</p>
        )}
      </Panel>
      {projects.length ? (
        <form className="domain-inline-form" onSubmit={(event) => void add(event)}>
          <Field label="关联到 Project">
            <select
              value={projectId}
              disabled={loading || busy}
              onChange={(event) => setProjectId(event.target.value)}
            >
              {projects.map((project) => (
                <option key={project.id} value={project.id}>{project.title}</option>
              ))}
            </select>
          </Field>
          <Field label="关联到 Space" hint="留在“整个 Project”表示直接关联 Project。">
            <select
              value={spaceId}
              disabled={loading || spacesLoading || busy}
              onChange={(event) => setSpaceId(event.target.value)}
            >
              <option value="">整个 Project</option>
              {spaces.map((space) => (
                <option key={space.id} value={space.id}>{space.name}</option>
              ))}
            </select>
          </Field>
          <div className="form-actions">
            <button
              className="primary"
              disabled={loading || spacesLoading || busy || !projectId || targetAlreadyLinked}
            >
              {targetAlreadyLinked ? "已关联" : "添加关联"}
            </button>
            <button type="button" disabled={busy} onClick={close}>完成</button>
          </div>
        </form>
      ) : (
        <Empty title="还没有项目">
          先在 Projects 创建 Project，再回来添加组织关联。
        </Empty>
      )}
    </Modal>
  );
}

export function Work(
  props: WorkspaceProps & {
    section: string;
    navigate: (section: string) => void;
    watchRun?: WorkspaceProps["openRun"];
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
function Proposals({ overview, action, busy, watchRun }: WorkspaceProps & { watchRun?: WorkspaceProps["openRun"] }) {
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
            if (run) watchRun?.(run);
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
  watchRun,
  executionEnabled,
  networkExecutionEnabled,
}: WorkspaceProps & { watchRun?: WorkspaceProps["openRun"] }) {
  const [permissions, setPermissions] = useState<Record<string, 0 | 1>>({});
  const [networkGrants, setNetworkGrants] = useState<Record<string, boolean>>(
    {},
  );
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
            const networkEnabled = networkGrants[task.id] ?? true;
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
                    <label className="network-permission">
                      <input
                        type="checkbox"
                        checked={networkEnabled}
                        onChange={(event) =>
                          setNetworkGrants({
                            ...networkGrants,
                            [task.id]: event.target.checked,
                          })
                        }
                        disabled={busy || active}
                      />
                      <span>允许此任务联网（文档、依赖、API）</span>
                    </label>
                    <button
                      className="primary"
                      disabled={
                        busy ||
                        active ||
                        !executionEnabled ||
                        (networkEnabled && !networkExecutionEnabled)
                      }
                      onClick={async () => {
                        const run = await action(() =>
                          api.startTask(
                            task.id,
                            permissions[task.id] || 0,
                            networkEnabled,
                          ),
                        );
                        if (run) watchRun?.(run);
                      }}
                    >
                      {active ? "已有活动运行" : "启动 Codex 执行"}
                    </button>
                  </div>
                )}
                {task.status !== "done" &&
                  networkEnabled &&
                  !networkExecutionEnabled && (
                    <p className="fine-print">
                      联网环境尚未通过检测。可关闭联网运行，或到设置重新检测。
                    </p>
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
                            {time(run.created_at)} · L{run.permission_level} ·{" "}
                            {run.input_data.network_enabled === true
                              ? "联网"
                              : "离线"}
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
