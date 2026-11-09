import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { HistoryFilter, HistoryRecord, HistorySort, HistoryTarget } from "./historyTypes";
import type { PageRoute } from "./navigation";
import { LifecycleManagement, readableSessionTitle } from "./LifecycleManagement";
import { Badge, Empty, Panel, humanError, time } from "./ui";

const filterOptions: Array<[HistoryFilter, string]> = [
  ["all", "全部"],
  ["learning", "Learning"],
  ["work", "Work"],
  ["session", "会话"],
  ["task", "Task"],
  ["run", "Run"],
  ["artifact", "成果"],
];

const kindNames: Record<HistoryRecord["type"], string> = {
  learning_item: "学习内容",
  learning_session: "Learning 会话",
  session: "未分类会话",
  work_session: "Work 会话",
  task: "Task",
  run: "Run",
  artifact: "成果",
};

function toRoute(target: HistoryTarget | undefined): PageRoute | undefined {
  if (!target) return undefined;
  if (target.kind === "run") return toRoute(target.source);
  if (target.view) {
    return {
      view: target.view,
      project: target.project_id || undefined,
      space: target.space_id || undefined,
      session: target.session_id || undefined,
      practiceSession: target.practice_session_id || undefined,
      nodeRevision: target.node_revision_id || undefined,
      node: target.node_id || undefined,
      version: target.graph_version_id || undefined,
      practice: target.practice_id || undefined,
      item: target.item_id || undefined,
      tab: target.tab || undefined,
    };
  }
  return undefined;
}

function sourceRoute(record: HistoryRecord): PageRoute | undefined {
  const direct = toRoute(record.detail_target);
  if (direct) return direct;
  if (record.origin.project_id) {
    return {
      view: "projects",
      project: record.origin.project_id,
      space: record.origin.space_id || undefined,
    };
  }
  return undefined;
}

function restoreLabel(record: HistoryRecord): string {
  const target = record.detail_target.kind === "run" ? record.detail_target.source : record.detail_target;
  if (target?.tab === "planning") return "路线共创 · 原讨论与候选版本";
  if (target?.node_id && target.practice_id) return "节点工作台 · 原地图版本与练习";
  if (target?.node_id) return "节点工作台 · 原地图版本";
  if (target?.practice_id) return "原练习详情";
  return "原工作区";
}

export function HistoryCenter({
  onNavigate,
  onOpenRun,
  projectId,
  spaceId,
}: {
  onNavigate: (route: PageRoute) => void;
  onOpenRun: (runId: string) => void;
  projectId?: string;
  spaceId?: string;
}) {
  const [type, setType] = useState<HistoryFilter>("all");
  const [sort, setSort] = useState<HistorySort>("created_at_desc");
  const [searchInput, setSearchInput] = useState("");
  const [query, setQuery] = useState("");
  const [cursorHistory, setCursorHistory] = useState<Array<string | undefined>>([undefined]);
  const [pageIndex, setPageIndex] = useState(0);
  const [items, setItems] = useState<HistoryRecord[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [managing, setManaging] = useState<{id: string; title: string}>();
  const selected = useMemo(
    () => items.find((item) => item.id === selectedId),
    [items, selectedId],
  );

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setError("");
    void api.history({
      type,
      q: query,
      sort,
      cursor: cursorHistory[pageIndex],
      limit: 30,
      project_id: projectId,
      space_id: spaceId,
    }, controller.signal).then((page) => {
      if (!active) return;
      setItems(page.items);
      setNextCursor(page.next_cursor);
      setSelectedId((current) => page.items.some((item) => item.id === current) ? current : null);
    }).catch((failure) => {
      if (!active || controller.signal.aborted) return;
      setItems([]);
      setNextCursor(null);
      setError(humanError(failure));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, [type, query, sort, cursorHistory, pageIndex, refreshKey, projectId, spaceId]);

  const resetPage = () => {
    setCursorHistory([undefined]);
    setPageIndex(0);
    setSelectedId(null);
  };

  const applySearch = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setQuery(searchInput.trim());
    resetPage();
  };

  const openSource = (record: HistoryRecord) => {
    const route = sourceRoute(record);
    if (route) onNavigate(route);
  };

  return (
    <Panel title="历史与运行记录">
      <div className="history-controls">
        <nav className="history-filters" aria-label="历史记录类型">
          {filterOptions.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={type === value ? "active" : ""}
              aria-pressed={type === value}
              onClick={() => { setType(value); resetPage(); }}
            >
              {label}
            </button>
          ))}
        </nav>
        <form className="history-search" onSubmit={applySearch}>
          <label htmlFor="history-search">搜索标题、目标或来源</label>
          <div>
            <input
              id="history-search"
              value={searchInput}
              maxLength={200}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="输入关键词"
            />
            <button type="submit">搜索</button>
          </div>
        </form>
        <label className="history-sort">
          时间排序
          <select value={sort} onChange={(event) => {
            setSort(event.target.value as HistorySort);
            resetPage();
          }}>
            <option value="created_at_desc">创建时间：新到旧</option>
            <option value="created_at_asc">创建时间：旧到新</option>
            <option value="updated_at_desc">更新时间：新到旧</option>
            <option value="updated_at_asc">更新时间：旧到新</option>
          </select>
        </label>
      </div>

      {error && <p className="error-text" role="alert">{error}</p>}
      {loading ? (
        <div className="loading" role="status">正在读取历史记录…</div>
      ) : error ? (
        <button type="button" onClick={() => resetPage()}>重新读取</button>
      ) : !items.length ? (
        <Empty title="没有匹配的历史记录">更换筛选条件或关键词后再试。</Empty>
      ) : (
        <div className="history-layout">
          <div className="history-results" aria-label="历史记录结果">
            <p className="fine-print" role="status">
              第 {pageIndex + 1} 页 · 显示 {items.length} 条
            </p>
            {items.map((item) => (
              <button
                key={`${item.type}:${item.id}`}
                type="button"
                className={`history-result ${selectedId === item.id ? "selected" : ""}`}
                aria-pressed={selectedId === item.id}
                onClick={() => setSelectedId(item.id)}
              >
                <span className="history-result-heading">
                  <span>{kindNames[item.type]}</span>
                  <Badge status={item.status} />
                </span>
                <strong>{item.type.endsWith("session") || item.type === "session" ? readableSessionTitle(item.title, item.created_at) : item.title}</strong>
                <span className="muted">{item.origin.label}</span>
                <time dateTime={item.created_at}>{time(item.created_at)}</time>
              </button>
            ))}
            <div className="history-pagination">
              <button
                type="button"
                disabled={pageIndex === 0 || loading}
                onClick={() => { setSelectedId(null); setPageIndex((current) => current - 1); }}
              >
                上一页
              </button>
              <button
                type="button"
                disabled={!nextCursor || loading}
                onClick={() => {
                  if (!nextCursor) return;
                  const next = nextCursor;
                  setCursorHistory((current) => [...current.slice(0, pageIndex + 1), next]);
                  setSelectedId(null);
                  setPageIndex((current) => current + 1);
                }}
              >
                下一页
              </button>
            </div>
          </div>

          <section className="history-detail" aria-label="历史记录详情" aria-live="polite">
            {selected ? (
              <>
                <div className="eyebrow">{kindNames[selected.type]}</div>
                <h3>{selected.type.endsWith("session") || selected.type === "session" ? readableSessionTitle(selected.title, selected.created_at) : selected.title}</h3>
                {selected.source_unavailable_reason && <p role="status">原学习来源已失效或归属有冲突，可查看保留的项目级记录。</p>}
                <dl className="history-detail-list">
                  <div><dt>状态</dt><dd><Badge status={selected.status} /></dd></div>
                  <div><dt>来源</dt><dd>{selected.origin.label}</dd></div>
                  {selected.lifecycle_state !== "redacted" && sourceRoute(selected) && (
                    <div><dt>恢复位置</dt><dd>{restoreLabel(selected)}</dd></div>
                  )}
                  <div><dt>创建时间</dt><dd>{time(selected.created_at)}</dd></div>
                  <div><dt>最近更新</dt><dd>{time(selected.updated_at)}</dd></div>
                  {selected.relations.length > 0 && (
                    <div><dt>关联内容</dt><dd>{selected.relations.map((relation) => relation.title).join("、")}</dd></div>
                  )}
                </dl>
                {selected.type === "session" && (
                  <p className="fine-print">此会话所在 Space 同时启用了多种能力，系统保留通用分类；可在 Projects 查看所属 Space。</p>
                )}
                {selected.type === "run" && selected.detail_target.run_id && (
                  <button type="button" onClick={() => onOpenRun(selected.detail_target.run_id!)}>
                    查看只读运行详情
                  </button>
                )}
                {sourceRoute(selected) && selected.lifecycle_state !== "redacted" && (
                  <button type="button" className="primary" onClick={() => openSource(selected)}>
                    {selected.type.endsWith("session") || selected.type === "session"
                      ? selected.type === "session" ? "查看所属 Space" : selected.can_continue ? "返回原会话" : "查看原会话"
                      : selected.can_continue ? "打开来源" : "查看来源"}
                  </button>
                )}
                {(selected.type.endsWith("session") || selected.type === "session") && <button type="button" onClick={() => setManaging({id: selected.id, title: selected.title})}>管理会话</button>}
                {selected.lifecycle_state === "redacted" && <p className="fine-print">此会话正文已隐藏，仅保留历史索引与审计。</p>}
                {(selected.type.endsWith("session") || selected.type === "session") && selected.lifecycle_state !== "redacted" &&
                  <p className="fine-print">打开历史保留原会话状态；暂停须显式继续，已完成会话仅供阅读。</p>}
                <p className="history-record-id">记录 ID：{selected.id}</p>
              </>
            ) : (
              <Empty title="选择一条记录">查看它的来源、状态和时间，再选择是否返回原工作区。</Empty>
            )}
          </section>
        </div>
      )}
      {managing && <LifecycleManagement target={{kind: "session", item: managing}} close={() => setManaging(undefined)}
        onChanged={() => {setRefreshKey(value => value + 1);}} />}
    </Panel>
  );
}
