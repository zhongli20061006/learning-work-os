import { useAvailableHeight } from "./useAvailableHeight";
import { useCallback, useLayoutEffect, useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { masteryLabels } from "./domainTypes";
import type { GraphNode, GraphVersion } from "./domainTypes";
import { layoutLearningMap } from "./learningMapLayout";
import type { LearningMapLayout } from "./learningMapLayout";
import "./learningMap.css";

export interface LearningMapProps {
  version: GraphVersion;
  onOpenNode: (node: GraphNode, versionId: string) => void | Promise<void>;
  currentNodeId?: string | null;
  onSelectNode?: (nodeId: string) => void;
}
interface Viewport { x: number; y: number; scale: number }
interface Preferences extends Viewport { selectedId: string | null; mode: "map" | "list" }
const MIN_SCALE = 0.005;
const MAX_SCALE = 3;
const clampScale = (value: number) => Math.max(MIN_SCALE, Math.min(MAX_SCALE, value));

function preferenceKey(versionId: string) {
  return /^[a-zA-Z0-9_-]{1,128}$/.test(versionId) ? `learning-os:map-ui:v1:${versionId}` : null;
}
function readPreferences(version: GraphVersion): Preferences | null {
  const key = preferenceKey(version.id);
  if (!key) return null;
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    if (!value || ![value.x, value.y, value.scale].every(Number.isFinite) || Math.abs(value.x) > 100000 || Math.abs(value.y) > 100000 || value.scale < MIN_SCALE || value.scale > MAX_SCALE) return null;
    const selectedId = typeof value.selectedId === "string" && version.nodes.some(node => node.node_id === value.selectedId) ? value.selectedId : null;
    return { x: value.x, y: value.y, scale: value.scale, selectedId, mode: value.mode === "list" ? "list" : "map" };
  } catch { return null; }
}

/** UI preferences are version-local. Domain state stays in the supplied GraphVersion. */
export function LearningMap(props: LearningMapProps) {
  return <VersionMap key={props.version.id} {...props} />;
}

function VersionMap({ version, onOpenNode, currentNodeId, onSelectNode }: LearningMapProps) {
  const [saved] = useState(() => readPreferences(version));
  const [selectedId, setSelectedId] = useState<string | null>(() => saved?.selectedId || (version.nodes.some(node => node.node_id === currentNodeId) ? currentNodeId! : null));
  const [mode, setMode] = useState<"map" | "list">(saved?.mode || "map");
  const [view, setView] = useState<Viewport>(saved || { x: 0, y: 0, scale: 1 });
  const [size, setSize] = useState({ width: 800, height: 460 });
  const [ready, setReady] = useState(Boolean(saved));
  const [openError, setOpenError] = useState("");
  const [opening, setOpening] = useState(false);
  const manual = useRef(Boolean(saved));
  const measure = useAvailableHeight();
  const host = useRef<HTMLDivElement>(null);
  const attachCanvas = useCallback((element: HTMLDivElement | null) => {
    host.current = element;
    return measure(element);
  }, [measure]);
  const drag = useRef<{ pointerId: number; x: number; y: number; original: Viewport } | null>(null);
  const markerId = `map-arrow-${useId().replace(/:/g, "")}`;
  const helpId = `${markerId}-help`;
  const projection = useMemo<{ layout: LearningMapLayout | null; error: string }>(() => {
    try { return { layout: layoutLearningMap(version.nodes, version.edges), error: "" }; }
    catch (error) { return { layout: null, error: error instanceof Error ? error.message : "地图无法呈现，请使用列表浏览。" }; }
  }, [version.nodes, version.edges]);
  const layout = projection.layout;
  const selected = version.nodes.find(node => node.node_id === selectedId);
  const locatedId = version.nodes.some(node => node.node_id === currentNodeId) ? currentNodeId : selectedId;
  const fitView = (width: number, height: number): Viewport => {
    if (!layout) return { x: 0, y: 0, scale: 1 };
    const scale = clampScale(Math.min((width - 32) / layout.width, (height - 32) / layout.height, 1));
    return { x: (width - layout.width * scale) / 2, y: (height - layout.height * scale) / 2, scale };
  };
  useLayoutEffect(() => {
    const element = host.current;
    if (!element || !layout) return;
    const resize = () => {
      const width = Math.max(160, element.clientWidth);
      const height = Math.max(260, element.clientHeight);
      setSize({width, height});
      if (!manual.current) {
        const fit = fitView(width, height);
        const first = layout.nodes[0];
        if (first && width < 500 && fit.scale < .82) {
          // Keep one readable target on phones. Explicit fit still shows the entire map.
          const scale = Math.min(1, (width - 24) / first.width);
          setView({x: width / 2 - (first.x + first.width / 2) * scale,
            y: height / 2 - (first.y + first.height / 2) * scale, scale});
        } else setView(fit);
      }
      setReady(true);
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    return () => observer.disconnect();
  }, [layout, mode]);
  const resetView = () => {
    manual.current = true;
    setView(fitView(size.width, size.height));
  };
  useEffect(() => {
    if (!ready) return;
    const key = preferenceKey(version.id);
    if (!key) return;
    try { localStorage.setItem(key, JSON.stringify({ x: view.x, y: view.y, scale: view.scale, selectedId: selected?.node_id || null, mode })); } catch { /* Browser storage is optional. */ }
  }, [version.id, view, selected, mode, ready]);

  function select(node: GraphNode) { setSelectedId(node.node_id); onSelectNode?.(node.node_id); }
  function zoom(factor: number) {
    manual.current = true;
    setView(previous => {
      const scale = clampScale(previous.scale * factor);
      const ratio = scale / previous.scale;
      return { x: size.width / 2 - (size.width / 2 - previous.x) * ratio, y: size.height / 2 - (size.height / 2 - previous.y) * ratio, scale };
    });
  }
  function locate() {
    const node = layout?.nodes.find(item => item.node.node_id === locatedId);
    if (!node) return;
    manual.current = true;
    select(node.node);
    const scale = Math.max(0.8, Math.min(view.scale, 1.3));
    setView({ x: size.width / 2 - (node.x + node.width / 2) * scale, y: size.height / 2 - (node.y + node.height / 2) * scale, scale });
  }
  async function openNode(node: GraphNode) {
    if (opening) return;
    setOpenError(""); setOpening(true);
    try { await onOpenNode(node, version.id); }
    catch { setOpenError("无法进入节点，请重试；当前地图与选择已保留。"); }
    finally { setOpening(false); }
  }
  function keyboard(event: KeyboardEvent<SVGSVGElement>) {
    if (event.target !== event.currentTarget) return;
    const shifts: Record<string, [number, number]> = { ArrowLeft: [48, 0], ArrowRight: [-48, 0], ArrowUp: [0, 48], ArrowDown: [0, -48] };
    if (shifts[event.key]) {
      manual.current = true;
      event.preventDefault(); const [x, y] = shifts[event.key];
      setView(previous => ({ ...previous, x: previous.x + x, y: previous.y + y }));
    } else if (event.key === "+" || event.key === "=") { event.preventDefault(); zoom(1.25); }
    else if (event.key === "-") { event.preventDefault(); zoom(0.8); }
    else if (event.key === "0" || event.key === "Home") { event.preventDefault(); resetView(); }
  }
  function pointerStart(event: PointerEvent<SVGSVGElement>) {
    if (event.button !== 0 || (event.target as Element).closest("[data-map-node]")) return;
    drag.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, original: view };
    event.currentTarget.setPointerCapture(event.pointerId);
    event.currentTarget.focus();
  }
  function pointerMove(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current;
    if (!start || start.pointerId !== event.pointerId) return;
    manual.current = true;
    setView({ ...start.original, x: start.original.x + event.clientX - start.x, y: start.original.y + event.clientY - start.y });
  }

  return <section className="learning-map" data-testid="learning-map" aria-label={`学习地图，版本 ${version.version}`}>
    <div className="learning-map-toolbar">
      <div className="learning-map-summary"><span>版本 {version.version} · {version.nodes.length} 个节点 · {version.edges.length} 条关系</span></div>
      <div className="learning-map-mode" aria-label="地图展示方式">
        <button type="button" aria-pressed={mode === "map"} onClick={() => setMode("map")}>总览</button>
        <button type="button" aria-pressed={mode === "list"} onClick={() => setMode("list")}>列表</button>
      </div>
    </div>
    {!version.nodes.length ? <p className="learning-map-empty">此版本没有节点。</p> : <>
      {mode === "map" && <>
        <div className="learning-map-controls" role="group" aria-label="地图视图控制">
          <button type="button" onClick={resetView} disabled={!layout}>适应全图</button>
          <button type="button" aria-label="缩小地图" onClick={() => zoom(0.8)} disabled={!layout}>−</button>
          <output aria-label="地图缩放比例">{Math.round(view.scale * 100)}%</output>
          <button type="button" aria-label="放大地图" onClick={() => zoom(1.25)} disabled={!layout}>＋</button>
          <button type="button" onClick={locate} disabled={!layout || !locatedId}>定位当前节点</button>
        </div>
        {projection.error && <p role="alert">{projection.error}<button type="button" onClick={() => setMode("list")}>使用列表</button></p>}
        {layout && <div className="learning-map-canvas" ref={attachCanvas}>
          <svg width="100%" height="100%" viewBox={`0 0 ${size.width} ${size.height}`} tabIndex={0} role="application" aria-label="学习地图画布" aria-describedby={helpId} onKeyDown={keyboard} onPointerDown={pointerStart} onPointerMove={pointerMove} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }}>
            <defs><marker id={markerId} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor" /></marker></defs>
            <g data-map-viewport="" transform={`translate(${view.x} ${view.y}) scale(${view.scale})`}>
              {layout.groups.map(group => <g key={group.id} data-map-group={group.id} className="learning-map-group"><rect x={group.x} y={group.y} width={group.width} height={group.height} rx="12" /><text x={group.x + 16} y={group.y + 27}>{Array.from(group.title).slice(0, 40).join("")}{group.title.length > 40 ? "…" : ""} · 包含分组</text></g>)}
              {layout.edges.map((edge, index) => <path key={index} data-edge-kind={edge.kind} data-source-node={edge.source_node_id} data-target-node={edge.target_node_id} d={edge.path} className={`learning-map-edge ${edge.kind}`} markerEnd={edge.kind === "prerequisite" ? `url(#${markerId})` : undefined}><title>{edge.kind === "contains" ? "包含" : "前置"}：{version.nodes.find(node => node.node_id === edge.source_node_id)?.title} → {version.nodes.find(node => node.node_id === edge.target_node_id)?.title}</title></path>)}
              {layout.nodes.map(item => {
                const node = item.node;
                const title = Array.from(node.title);
                return <g key={node.node_id} data-map-node={node.node_id} transform={`translate(${item.x} ${item.y})`} className={`learning-map-node${selectedId === node.node_id ? " selected" : ""}${currentNodeId === node.node_id ? " current" : ""}`} role="button" tabIndex={0} aria-label={`${node.title}，${masteryLabels[node.mastery.level] || masteryLabels.unknown}`} aria-pressed={selectedId === node.node_id} onClick={() => select(node)} onDoubleClick={() => void openNode(node)} onKeyDown={event => { if (event.key === " " || event.key === "Enter") { event.preventDefault(); select(node); if (event.key === "Enter") void openNode(node); } }}>
                  <title>{node.title} · {masteryLabels[node.mastery.level] || masteryLabels.unknown}{item.isolated ? " · 未关联节点" : ""}</title>
                  <rect width={item.width} height={item.height} rx="8" />
                  <text className="learning-map-node-title" x="14" y="26">{title.slice(0, 13).join("")}{title.length > 13 ? "…" : ""}</text>
                  <text className="learning-map-node-status" x="14" y="53">{masteryLabels[node.mastery.level] || masteryLabels.unknown}</text>
                  <text className="learning-map-node-meta" x="14" y="73">{item.isolated ? "未关联节点" : currentNodeId === node.node_id ? "当前节点" : "选择查看目标 · 双击进入"}</text>
                </g>;
              })}
            </g>
          </svg>
        </div>}
        <p id={helpId} className="learning-map-help">拖动画布平移；聚焦画布后，方向键平移、＋/− 缩放、0 适应全图。Tab 选择节点，空格查看目标，Enter 进入。</p>
        <div className="learning-map-legend" aria-label="地图图例"><span><i className="contains" />包含关系 / 分组</span><span><i className="prerequisite" />前置 → 后续</span><span>未评估 = 尚无掌握度证据</span></div>
        {!version.edges.length && <p className="learning-map-help">此版本没有关系，节点独立呈现。</p>}
      </>}
      {mode === "list" && <ul className="learning-map-list" aria-label="地图节点列表">{version.nodes.map(node => <li key={node.node_id}><button type="button" aria-pressed={selectedId === node.node_id} onClick={() => select(node)}><strong>{node.title}</strong><span>{masteryLabels[node.mastery.level] || masteryLabels.unknown}</span></button><button type="button" onClick={() => void openNode(node)} disabled={opening} aria-label={`进入节点：${node.title}`}>进入</button></li>)}</ul>}
      <section className="learning-map-details" aria-label="选中节点详情">
        {selected ? <><div><h3>{selected.title}</h3><span className="learning-map-mastery">{masteryLabels[selected.mastery.level] || masteryLabels.unknown}</span><p>{selected.objective || "此节点尚未填写目标。"}</p>{selected.knowledge_points.length > 0 && <ul>{selected.knowledge_points.map((point, index) => <li key={index}>{point}</li>)}</ul>}</div><button type="button" className="primary" disabled={opening} onClick={() => void openNode(selected)}>进入节点</button></> : <p>选择一个节点查看目标和知识点，再进入学习。</p>}
      </section>
      {openError && <p role="alert">{openError}</p>}
    </>}
  </section>;
}
