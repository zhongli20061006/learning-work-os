import { useEffect, useState } from "react";
import { domainApi } from "./domainApi";
import type { DomainOverview } from "./domainTypes";
import { pageAddress, readPageRoute, type PageRoute } from "./navigation";
import { Panel, time } from "./ui";

const recentKey = "learning-os-recent-learning-v1";
interface RecentTarget {
  route: PageRoute;
  title: string;
}
interface RecentEntry extends RecentTarget {
  openedAt: string;
}

/** Keep only bounded navigation metadata when reading or rewriting browser history. */
export function normalizeRecentRecord(value: unknown): { route: PageRoute; openedAt: string } | null {
  if (!value || typeof value !== "object") return null;
  const record = value as { route?: PageRoute; openedAt?: string };
  if (!record.route || typeof record.route !== "object" || typeof record.openedAt !== "string" ||
      !Number.isFinite(Date.parse(record.openedAt))) return null;
  const parsed = readPageRoute(pageAddress(record.route).slice(2));
  if (parsed.error || parsed.route.view !== "learning" ||
      (!parsed.route.item && !parsed.route.node && !parsed.route.session)) return null;
  return { route: parsed.route, openedAt: record.openedAt };
}

/** Resolve the current readable object; local browser history never supplies a title or authority. */
export async function validateRecentRoute(
  candidate: PageRoute,
  loadProject: (id: string, signal?: AbortSignal) => Promise<DomainOverview> = domainApi.overview,
  signal?: AbortSignal,
): Promise<RecentTarget> {
  const parsed = readPageRoute(pageAddress(candidate).slice(2));
  const route = parsed.route;
  if (parsed.error || route.view !== "learning") throw new Error("Invalid recent learning target.");
  if (route.item) {
    const item = await domainApi.learningItem(route.item, signal);
    if (item.id !== route.item || item.space_id !== null) throw new Error("Learning item is unavailable.");
    if (route.fromProject) {
      const parent = await loadProject(route.fromProject, signal);
      if (parent.project.id !== route.fromProject ||
          (route.fromSpace && !parent.spaces.some((space) => space.id === route.fromSpace && space.project_id === route.fromProject)))
        throw new Error("Learning parent is unavailable.");
      const associations = await domainApi.learningAssociations(item.id, signal);
      if (!associations.some((association) => association.project_id === route.fromProject &&
          (route.fromSpace ? association.space_id === route.fromSpace : true)))
        throw new Error("Learning association is unavailable.");
    }
    return { route, title: item.title };
  }
  if (!route.project || !route.space || (!route.node && !route.session))
    throw new Error("Recent learning target has no content.");
  const project = await loadProject(route.project, signal);
  const space = project.spaces.find((entry) => entry.id === route.space && entry.project_id === route.project);
  if (project.project.id !== route.project || !space ||
      !space.capabilities.some((capability) => capability === "learning" || capability === "reading"))
    throw new Error("Learning context is unavailable.");
  if (route.node) {
    if (!space.capabilities.includes("learning")) throw new Error("Learning is unavailable in this Space.");
    // Graph listing is read-only; the Space graph GET can initialize a missing graph.
    const graph = project.graphs.find((entry) => entry.space_id === space.id);
    if (!graph) throw new Error("Learning graph is unavailable.");
    const versions = await domainApi.graphVersions(graph.id, signal);
    const version = versions.find((entry) => entry.id === route.version && entry.graph_id === graph.id && entry.status === "confirmed");
    const node = version?.nodes.find((entry) => entry.node_id === route.node);
    if (!node) throw new Error("Learning node is unavailable.");
    if (route.session) {
      const detail = await domainApi.session(route.session, signal);
      if (detail.session.project_id !== route.project || detail.session.space_id !== route.space ||
          detail.focus.kind !== "node" || detail.focus.node_id !== node.node_id ||
          detail.focus.node_revision_id !== node.node_revision_id || detail.focus.graph_version_id !== route.version)
        throw new Error("Learning Session is unavailable.");
    }
    return { route, title: node.title };
  }
  const detail = await domainApi.session(route.session!, signal);
  if (detail.session.id !== route.session || detail.session.project_id !== route.project || detail.session.space_id !== route.space)
    throw new Error("Learning Session is unavailable.");
  return { route, title: detail.session.title };
}

function readStoredRecent(): string {
  try { return localStorage.getItem(recentKey) || "[]"; }
  catch { return "unavailable"; }
}

export function RecentLearning({ onOpen }: { onOpen: (route: PageRoute) => void }) {
  const source = readStoredRecent();
  const [resolved, setResolved] = useState<{ source: string; entries: RecentEntry[]; unavailable: boolean; hadRecords: boolean }>();
  useEffect(() => {
    let current = true;
    const controller = new AbortController();
    const deadline = window.setTimeout(() => controller.abort(), 10_000);
    const load = async () => {
      let records: unknown[] = [];
      let unavailable = false;
      try {
        const parsed: unknown = source.length <= 32_768 ? JSON.parse(source) : null;
        if (!Array.isArray(parsed)) throw new Error("Invalid recent learning history.");
        records = parsed.slice(0, 8);
      } catch { unavailable = true; }
      const projects = new Map<string, Promise<DomainOverview>>();
      const loadProject = (id: string) => {
        if (!projects.has(id)) projects.set(id, domainApi.overview(id, controller.signal));
        return projects.get(id)!;
      };
      const seen = new Set<string>();
      const entries = await Promise.all(records.map(async (record): Promise<RecentEntry | null> => {
        try {
          const value = normalizeRecentRecord(record);
          if (!value) throw new Error("Invalid history entry.");
          const target = await validateRecentRoute(value.route, loadProject, controller.signal);
          const address = pageAddress(target.route);
          if (seen.has(address)) return null;
          seen.add(address);
          return { ...target, openedAt: value.openedAt };
        } catch { unavailable = true; return null; }
      }));
      if (current) setResolved({ source, entries: entries.filter((entry): entry is RecentEntry => entry !== null),
        unavailable, hadRecords: records.length > 0 || unavailable });
    };
    void load().finally(() => window.clearTimeout(deadline));
    return () => { current = false; window.clearTimeout(deadline); controller.abort(); };
  }, [source]);
  const ready = resolved?.source === source;
  return <Panel className="recent-learning" title="继续最近学习">
    {!ready ? <p role="status">正在读取最近学习…</p> : <>
      {!resolved.hadRecords && <p className="muted">尚无最近打开记录；下方学习列表按最近更新排列</p>}
      {!!resolved.entries.length && <div className="record-list">
        {resolved.entries.map((entry) => <button className="record-button" key={pageAddress(entry.route)}
          aria-label={`继续最近 ${entry.title}`} onClick={() => onOpen(entry.route)}>
          <span>{entry.title}<small>{time(entry.openedAt)} 打开</small></span>
          <span className="tiny">继续学习</span>
        </button>)}
      </div>}
      {resolved.unavailable && <p className="fine-print" role="status">部分最近入口已不可用，可从学习列表重新选择</p>}
    </>}
  </Panel>;
}
