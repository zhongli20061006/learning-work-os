import { useCallback, useEffect, useRef, useState } from "react";

import type { Space } from "./domainTypes";

export type View = "learning" | "work" | "projects" | "explore" | "settings";
export interface PageRoute {
  view: View;
  project?: string;
  space?: string;
  item?: string;
  version?: string;
  node?: string;
  session?: string;
  practiceSession?: string;
  nodeRevision?: string;
  position?: string;
  practice?: string;
  material?: string;
  path?: string;
  tab?: string;
  mode?: "planning";
  fromProject?: string;
  fromSpace?: string;
}
export type Entry = Extract<View, "learning" | "work" | "explore">;
const requirement = { learning: "learning", work: "work", explore: "reading" } as const;

export function isEntry(view: View): view is Entry {
  return view === "learning" || view === "work" || view === "explore";
}

export function supportsEntry(space: Space, view: Entry): boolean {
  return space.capabilities.includes(requirement[view]);
}

export function canEnter(space: Space, view: Entry): boolean {
  return supportsEntry(space, view) && space.status === "active" &&
    (space.lifecycle_state == null || space.lifecycle_state === "active");
}

export function mapHome(project: string, space: string): PageRoute {
  return {view: "learning", project, space, tab: "map"};
}

const views = new Set(["learning", "work", "projects", "explore", "settings"]);
const ids = ["project", "space", "item", "version", "node", "nodeRevision", "session", "practiceSession", "practice", "material", "fromProject", "fromSpace"] as const;
const tabs = new Set(["overview", "map", "practice", "planning", "resources", "reading", "session", "work", "memory", "records"]);
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function readPageRoute(search = window.location.search): { route: PageRoute; error: string } {
  const params = new URLSearchParams(search);
  const route: PageRoute = { view: "learning" };
  let error = "";
  for (const key of params.keys()) {
    if (!["view", "tab", "mode", "path", "position", ...ids].includes(key) || params.getAll(key).length !== 1) {
      error = "页面地址包含无效或重复的导航参数。";
    }
  }
  const view = params.get("view") || "learning";
  if (!views.has(view)) error = "页面类型无效。";
  else route.view = view as View;
  for (const key of ids) {
    const value = params.get(key);
    if (value !== null) {
      if (!uuid.test(value)) error = "页面对象地址无效。";
      else route[key] = value;
    }
  }
  const rawTab = params.get("tab");
  const tab = rawTab === "planning" ? "map" : rawTab === "reading" ? "resources" : rawTab;
  if (tab) {
    if (tabs.has(tab)) route.tab = tab;
    else error = "页面页签无效。";
  }
  const rawMode = params.get("mode");
  if (rawMode !== null) {
    if (rawMode === "planning") route.mode = "planning";
    else error = "页面工作模式无效。";
  }
  if (rawTab === "planning") route.mode = "planning";
  const path = params.get("path");
  if (path !== null) {
    if (!path || path.length > 1024 || path.includes("\u0000")) error = "页面文件地址无效。";
    else route.path = path;
  }
  const nodePractice = Boolean(route.node && route.version && route.tab === "map" && route.practice);
  const nodeMaterial = Boolean(route.node && route.version && route.tab === "map" && route.material);
  const position = params.get("position");
  if (position !== null) {
    try {
      const value = JSON.parse(position);
      const keys = ["kind", "source_sha256", "parse_result_id", "page", "block_id", "slide", "sheet", "path", "start_line",
        "workspace_revision", "step_id", "file_id"];
      if (position.length > 4096 || !value || typeof value !== "object" || Array.isArray(value) ||
          Object.keys(value).some(key => !keys.includes(key)) ||
          !["source", "pdf_page", "docx_block", "pptx_slide", "xlsx_sheet", "text", "practice"].includes(value.kind) ||
          (value.kind === "practice" ? !route.practice : !route.material) ||
          (value.kind !== "practice" && !/^[a-f0-9]{64}$/.test(value.source_sha256 || "")) ||
          ["page", "slide", "start_line"].some(key => value[key] !== undefined && (!Number.isInteger(value[key]) || value[key] < 1)) ||
          ["block_id", "workspace_revision"].some(key => value[key] !== undefined && (!Number.isInteger(value[key]) || value[key] < 0)))
        throw new Error("position");
      route.position = JSON.stringify(value);
    } catch {error = "原文位置参数无效。";}
  }
  const planning = route.mode === "planning";
  const hasContentTarget = Boolean(route.node || route.session || route.practice || route.material || route.path);
  const simpleLearningTab = ["overview", "records", "memory"].includes(route.tab || "");
  if (
    (route.practice && (route.view !== "learning" || !route.space || !route.project || route.item ||
      (!nodePractice && (route.node || route.version || route.tab !== "practice")))) ||
    (planning && (route.view !== "learning" || route.tab !== "map" || !route.project || !route.space ||
      route.node || route.practice || route.item)) ||
    (route.space && !route.project) ||
    (route.session && (!route.space || route.item)) ||
    (route.node && (!route.space || !route.version || route.view !== "learning")) ||
    (route.version && !route.node && !planning) ||
    (route.tab === "planning") ||
    (route.item && !["learning", "work"].includes(route.view)) ||
    (route.item && (route.project || route.space || route.node || route.session || route.material || route.path)) ||
    (route.fromSpace && !route.fromProject) ||
    ((route.fromProject || route.fromSpace) && !route.item) ||
    (route.material && ((!nodeMaterial && (route.tab !== "resources" || route.node)) || !route.project || !route.space || route.practice || route.item)) ||
    (route.practiceSession && !route.practice) ||
    (route.nodeRevision && !route.node) ||
    (route.path && !route.material) ||
    (route.view === "settings" && (route.project || route.item || route.tab || route.mode || route.material || route.path)) ||
    (route.view === "projects" && (route.node || route.session || route.practice || route.tab || route.mode || route.material || route.path)) ||
    (simpleLearningTab && route.view === "learning" && (!route.project || !route.space || hasContentTarget)) ||
    (route.tab === "resources" && (!["learning", "explore", "work"].includes(route.view) || !route.project || !route.space ||
      route.node || route.practice || route.version || route.item)) ||
    (route.tab === "practice" && (route.view !== "learning" || !route.project || !route.space || route.node || route.version || route.item)) ||
    (route.tab === "session" && (!isEntry(route.view) || !route.project || !route.space)) ||
    (route.view === "work" && (route.mode || route.material || route.path || route.node || route.practice ||
      (!route.item && route.tab !== undefined && (!route.project || !route.space ||
        !["session", "work", "resources", "memory"].includes(route.tab))))) ||
    (route.view === "learning" && route.tab === "work") ||
    (route.view === "explore" && route.tab && (!route.project || !route.space ||
      !["resources", "session", "memory"].includes(route.tab) || (route.tab === "memory" && hasContentTarget))) ||
    (route.view === "learning" && route.tab === "map" && !planning && route.session && !route.node)
  ) error = "页面上下文不完整或不匹配。";
  return { route, error };
}

export function pageAddress(route: PageRoute): string {
  const params = new URLSearchParams();
  params.set("view", route.view);
  for (const key of [...ids, "tab", "mode", "path", "position"] as const) if (route[key]) params.set(key, route[key]!);
  return `/?${params}`;
}

export function routeError(target: PageRoute): string {
  return readPageRoute(new URL(pageAddress(target), window.location.origin).search).error;
}

/** URL is the page owner; component state is only the accepted history entry. */
export function usePageNavigation(guard: { current: () => boolean }) {
  const [location, setLocation] = useState(() => readPageRoute());
  const current = useRef(location);
  current.current = location;
  const index = useRef(Number(history.state?.learningNavigationIndex || 0));
  const restoring = useRef(false);
  useEffect(() => {
    const initialAddress = current.current.error ? window.location.href : pageAddress(current.current.route) + window.location.hash;
    history.replaceState({ ...history.state, learningNavigationIndex: index.current }, "", initialAddress);
    const pop = (event: PopStateEvent) => {
      const targetIndex = Number(event.state?.learningNavigationIndex ?? index.current);
      if (restoring.current) { restoring.current = false; return; }
      const next = readPageRoute();
      if (pageAddress(next.route) === pageAddress(current.current.route) && next.error === current.current.error) {
        index.current = targetIndex;
        return;
      }
      if (!guard.current()) {
        const delta = index.current - targetIndex;
        if (delta) { restoring.current = true; history.go(delta); }
        else history.replaceState({ ...history.state, learningNavigationIndex: index.current }, "", pageAddress(current.current.route));
        return;
      }
      index.current = targetIndex;
      current.current = next;
      setLocation(next);
    };
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, [guard]);
  const go = useCallback((route: PageRoute, replace = false, alreadyGuarded = false) => {
    if (restoring.current || (!alreadyGuarded && !guard.current())) return false;
    const requestedAddress = pageAddress(route);
    const next = readPageRoute(requestedAddress.slice(requestedAddress.indexOf("?")));
    if (next.error) return false;
    const address = pageAddress(next.route);
    if (!replace && pageAddress(current.current.route) === address && !current.current.error) return true;
    if (!replace) index.current++;
    history[replace ? "replaceState" : "pushState"]({ ...history.state, learningNavigationIndex: index.current }, "", address);
    current.current = next;
    setLocation(next);
    return true;
  }, [guard]);
  return { route: location.route, addressError: location.error, go };
}
