import {MemoryAudit, MemoryWriteNotice, useMemoryWrites} from "./memory/MemoryConfirmation";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError } from "./api";
import { domainApi } from "./domainApi";
import type { LearningAssociation, LearningItem, Space } from "./domainTypes";
import type { MemoryEntry, MemoryLayer, Project } from "./types";
import {
  Empty,
  Field,
  Modal,
  PageIntro,
  Panel,
  humanError,
  time,
} from "./ui";
import type { WorkspaceProps } from "./ui";

export function IndependentLearning({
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
}) {
  const [items, setItems] = useState<LearningItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [item, setItem] = useState<LearningItem | null>(null);
  const [title, setTitle] = useState("");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflict, setConflict] = useState(false);
  const [associationItem, setAssociationItem] = useState<LearningItem | null>(
    null,
  );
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
    editing && (title !== (item?.title || "") || goal !== (item?.goal || ""));
  const canLeave = () =>
    !busy &&
    (!dirty || window.confirm("有尚未保存的学习内容，确定放弃这些修改吗？"));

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
      .learningItems()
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
      .learningItem(initialItemId)
      .then((saved) => {
        if (!alive.current || generation !== openingGeneration.current || routeItemId.current !== initialItemId) return;
        setItem(saved);
        setTitle(saved.title);
        setGoal(saved.goal);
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

  const open = async (selected: LearningItem) => {
    if (!canLeave()) return;
    const generation = ++openingGeneration.current;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await domainApi.learningItem(selected.id);
      if (!alive.current || generation !== openingGeneration.current) return;
      setItem(saved);
      setTitle(saved.title);
      setGoal(saved.goal);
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

  const create = () => {
    if (!canLeave()) return;
    openingGeneration.current += 1;
    setItem(null);
    setTitle("");
    setGoal("");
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
      const data = { title: title.trim(), goal };
      const saved = item
        ? await domainApi.updateLearningItem(item, data)
        : await domainApi.createLearningItem(data);
      if (!alive.current) return;
      listGeneration.current += 1;
      setItem(saved);
      setTitle(saved.title);
      setGoal(saved.goal);
      setItems((list) => [
        saved,
        ...list.filter((existing) => existing.id !== saved.id),
      ]);
      setConflict(false);
      if (routeControlled) callbacks.current.onItemSaved?.(saved.id);
      else setNotice("学习已保存");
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

  return (
    <>
      <PageIntro
        eyebrow="LEARNING / 我的学习"
        title={editing ? (item ? "继续学习" : "新建学习") : "我的学习"}
        actions={
          !editing && (
            <button className="primary" onClick={create} disabled={busy}>
              新建学习
            </button>
          )
        }
      >
        {editing
          ? "保存学习名称与目标，随时回来继续编辑。"
          : "从一个想学习的问题开始，保存后随时继续。"}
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
      {editing ? (
        <Panel title={item ? item.title : "学习内容"}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
          >
            <Field label="学习名称">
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
                placeholder="例如：理解概率与不确定性"
              />
            </Field>
            <Field label="学习目标" hint="可以留空，也可以写下希望理解的问题。">
              <textarea
                rows={6}
                maxLength={20000}
                value={goal}
                disabled={busy}
                onChange={(event) => {
                  callbacks.current.onItemEdited?.();
                  setGoal(event.target.value);
                  setNotice("");
                }}
              />
            </Field>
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
                返回学习列表
              </button>
              <button
                className="primary"
                disabled={
                  busy || conflict || !title.trim() || (Boolean(item) && !dirty)
                }
              >
                {busy ? "保存中…" : "保存学习"}
              </button>
            </div>
            {item && <p className="tiny">最后保存：{time(item.updated_at)}</p>}
          </form>
          {conflict && item && (
            <button disabled={busy} onClick={() => void open(item)}>
              重新读取已保存内容
            </button>
          )}
          {item && (
            <div className="form-actions">
              <button
                type="button"
                disabled={busy}
                onClick={() => setAssociationItem(item)}
              >
                管理项目关联
              </button>
            </div>
          )}
        </Panel>
      ) : (
        <>
          {loading && (
            <div className="loading" role="status">
              正在读取学习列表…
            </div>
          )}
          {!loading && !error && items.length === 0 && (
            <Empty title="还没有学习内容">
              点击“新建学习”，保存你的第一个学习目标。
            </Empty>
          )}
          <div className="record-list">
            {items.map((saved) => (
              <button
                key={saved.id}
                className="record-button"
                disabled={busy}
                aria-label={`继续学习 ${saved.title}`}
                onClick={() => void open(saved)}
              >
                <span>
                  {saved.title}
                  <small>{saved.goal || "尚未填写目标"}</small>
                </span>
                <span className="tiny">继续学习</span>
              </button>
            ))}
          </div>
        </>
      )}
      {associationItem && (
        <LearningAssociationManager
          item={associationItem}
          close={() => setAssociationItem(null)}
        />
      )}
    </>
  );
}

export function LearningHome({
  projects,
  loading,
  selectedProjectId,
  onSelectProject,
  onCreateProject,
  onEnterProject,
  recentLearning,
  ...learningProps
}: {
  projects: Project[];
  loading: boolean;
  selectedProjectId: string;
  onSelectProject: (id: string) => void;
  onCreateProject: () => void;
  onEnterProject: () => void;
  recentLearning?: ReactNode;
} & Parameters<typeof IndependentLearning>[0]) {
  return (
    <div className="learning-home">
      <PageIntro eyebrow="LEARNING / 学习" title="从一个问题开始学习">
        可以直接开始学习，或继续最近打开的内容。长期目标可按项目和空间整理。
      </PageIntro>
      {recentLearning}
      <IndependentLearning {...learningProps} />
      <details className="secondary-section" open>
        <summary>项目学习入口（可选）</summary>
      <Panel title={projects.length ? "学习项目" : "还没有学习项目"}>
        {loading ? (
          <div className="loading" role="status">正在读取项目…</div>
        ) : projects.length ? (
          <div className="record-list">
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
          <Empty title="新建你的第一个学习项目">
            项目会承载能力地图、学习路线、会话和成果的历史。
          </Empty>
        )}
        <div className="form-actions">
          <button className="primary" onClick={onEnterProject} disabled={!selectedProjectId}>
            进入学习项目
          </button>
          <button onClick={onCreateProject}>新建学习项目</button>
        </div>
      </Panel>
      </details>
    </div>
  );
}

function LearningAssociationManager({
  item,
  close,
}: {
  item: LearningItem;
  close: () => void;
}) {
  const [associations, setAssociations] = useState<LearningAssociation[]>([]);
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
    Promise.all([domainApi.learningAssociations(item.id), api.projects()])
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
      await domainApi.createLearningAssociation(item.id, target);
      setAssociations(await domainApi.learningAssociations(item.id));
      setSpaceId("");
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (association: LearningAssociation) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await domainApi.deleteLearningAssociation(item.id, association.id);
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
          <div className="loading" role="status">
            正在读取关联…
          </div>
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
        <form
          className="domain-inline-form"
          onSubmit={(event) => void add(event)}
        >
          <Field label="关联到 Project">
            <select
              value={projectId}
              disabled={loading || busy}
              onChange={(event) => setProjectId(event.target.value)}
            >
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.title}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label="关联到 Space"
            hint="留在“整个 Project”表示直接关联 Project。"
          >
            <select
              value={spaceId}
              disabled={loading || spacesLoading || busy}
              onChange={(event) => setSpaceId(event.target.value)}
            >
              <option value="">整个 Project</option>
              {spaces.map((space) => (
                <option key={space.id} value={space.id}>
                  {space.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="form-actions">
            <button
              className="primary"
              disabled={
                loading || spacesLoading || busy || !projectId || targetAlreadyLinked
              }
            >
              {targetAlreadyLinked ? "已关联" : "添加关联"}
            </button>
            <button type="button" disabled={busy} onClick={close}>
              完成
            </button>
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

export function Memory({ overview, action, busy }: WorkspaceProps) {
  const writes = useMemoryWrites(`project-memory:${overview.project.id}`);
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
    session: "对话",
    learning: "学习状态",
  };
  return (
    <>
      <Panel title="提出一条候选记忆">
        <MemoryWriteNotice pending={writes.pending} onRetry={async () => {
          const key = writes.pending?.key;
          const saved = await action(writes.retry, "原提交已确认");
          if (saved && key === "create") setContent("");
          if (saved && key?.startsWith("edit:")) setEditing(undefined);
        }} />
        <p className="muted">
          只有经过确认的内容才进入长期记忆。记录来源，保留修改历史。
        </p>
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            const candidate = await action(
              () => writes.submit("create", {layer, content: content.trim(), source: source.trim()},
                (data, request_id) => api.memoryCandidate(overview.project.id, {...data, request_id})),
              "候选记忆已提交，等待确认",
            );
            if (candidate) setContent("");
          }}
        >
          <div className="form-grid">
            <Field label="记忆层级">
              <select
                value={layer}
                disabled={writes.locked}
                onChange={(event) =>
                  setLayer(event.target.value as MemoryLayer)
                }
              >
                {Object.entries(layers).filter(([key]) => key === "project" || key === "personal").map(([key, label]) => (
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
                disabled={writes.locked}
                onChange={(event) => setSource(event.target.value)}
              />
            </Field>
          </div>
          <Field label="候选记忆内容">
            <textarea
              required
              rows={3}
              value={content}
              disabled={writes.locked}
              onChange={(event) => setContent(event.target.value)}
              placeholder="记录明确的偏好、决定或理解…"
            />
          </Field>
          <button className="primary" disabled={busy || writes.blocked("create") || !content.trim()}>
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
                      disabled={busy || writes.blocked(`confirm:${candidate.id}`)}
                      className="primary"
                      onClick={() =>
                        void action(
                          () => writes.submit(`confirm:${candidate.id}`, {expected_revision: candidate.revision},
                            (data, request_id) => api.memoryDecision(candidate.id, {...data, request_id, decision: "confirm"})),
                          "记忆已确认",
                        )
                      }
                    >
                      确认记忆
                    </button>
                    <button
                      disabled={busy || writes.blocked(`reject:${candidate.id}`)}
                      onClick={() =>
                        void action(
                          () => writes.submit(`reject:${candidate.id}`, {expected_revision: candidate.revision},
                            (data, request_id) => api.memoryDecision(candidate.id, {...data, request_id, decision: "reject"})),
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
                    <span className="badge">{entry.context_space_id ? "本主题" : layers[entry.layer]}</span>
                    <span>{time(entry.updated_at)}</span>
                  </div>
                  <p className="pre-wrap">{entry.content}</p>
                  <p className="fine-print">来源：{entry.source}</p>
                  <div className="row-actions">
                    <button disabled={writes.blocked(`edit:${entry.id}`) || entry.source_available === false} onClick={() => {
                      const pending = writes.pending?.input as {content: string; expected_revision: number} | undefined;
                      setEditing(pending ? {...entry, content: pending.content, revision: pending.expected_revision} : {...entry});
                    }}>
                      编辑记忆
                    </button>
                    <button
                      className="quiet danger"
                      disabled={busy || writes.blocked(`delete:${entry.id}`)}
                      onClick={() => {
                        if (writes.pending?.key === `delete:${entry.id}` ||
                          window.confirm(
                            "删除这条长期记忆？它将不再用于后续上下文。",
                          )
                        )
                          void action(
                            () => writes.submit(`delete:${entry.id}`, {expected_revision: entry.revision},
                              (data, request_id) => api.deleteMemory(entry.id, {...data, request_id})),
                            "记忆已删除",
                          );
                      }}
                    >
                      删除记忆
                    </button>
                  </div>
                  <MemoryAudit memoryId={entry.id} />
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
        <Modal title="编辑长期记忆" close={() => {if (!writes.locked) setEditing(undefined);}}>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const updated = await action(
                () => writes.submit(`edit:${editing.id}`, {content: editing.content, expected_revision: editing.revision},
                  (data, request_id) => api.updateMemory(editing.id, {...data, request_id})),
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
                disabled={writes.locked}
                onChange={(event) =>
                  setEditing({ ...editing, content: event.target.value })
                }
              />
            </Field>
            <div className="form-actions">
              <button
                className="primary"
                disabled={busy || writes.blocked(`edit:${editing.id}`) || !editing.content.trim()}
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

