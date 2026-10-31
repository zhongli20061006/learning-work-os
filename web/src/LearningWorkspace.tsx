import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import "./learningWorkspace.css";

type Pane = "resources" | "practice";
type Mode = "split" | "main" | "ai";
interface Preference {
  layout: "side" | "stack";
  ratio: number;
  pane: Pane;
  mode: Mode;
  selectedId: string;
  notesOpen: boolean;
  compare: boolean;
}
const defaults: Preference = {
  layout: "side", ratio: 65, pane: "resources", mode: "split",
  selectedId: "", notesOpen: false, compare: false,
};
const keyFor = (id: string) => `learning-os-workspace:v1:${id}`;
function read(id: string): Preference {
  try {
    const saved = localStorage.getItem(keyFor(id));
    const old = !saved && localStorage.getItem(`learning-os-node-resource-layout:${id}`);
    const value = JSON.parse(saved || old || "{}") as Partial<Preference>;
    return {...defaults,
      layout: value.layout === "stack" ? "stack" : "side",
      ratio: typeof value.ratio === "number" && Number.isFinite(value.ratio) ? Math.max(25, Math.min(75, value.ratio)) : 65,
      pane: value.pane === "practice" ? "practice" : "resources",
      mode: value.mode === "ai" || value.mode === "main" ? value.mode : "split",
      selectedId: typeof value.selectedId === "string" && value.selectedId.length < 128 ? value.selectedId : "",
      notesOpen: value.notesOpen === true,
      compare: value.compare === true,
    };
  } catch { return defaults; }
}

/** One layout owner; hidden panes stay mounted so drafts and frames survive resizing. */
export function LearningWorkspace({nodeId, title, onLeave, notes, resources, practice, tutor, activePracticeId, activateTutorRequest}: {
  nodeId: string; activePracticeId?: string; title: string; onLeave: () => void; notes: ReactNode;
  resources: (selectedId: string, select: (id: string) => void) => ReactNode;
  practice: ReactNode; tutor: ReactNode;
  activateTutorRequest?: object;
}) {
  const [preference, setPreference] = useState(() => read(nodeId));
  const [narrow, setNarrow] = useState(() => window.matchMedia("(max-width: 760px)").matches);
  const [mobileAI, setMobileAI] = useState(false);
  const layout = useRef<HTMLDivElement>(null);
  const notesButton = useRef<HTMLButtonElement>(null);
  const notesPanel = useRef<HTMLElement>(null);
  useEffect(() => {if (activePracticeId) setPreference(value => ({...value, pane: "practice"}));}, [activePracticeId]);
  const patch = (change: Partial<Preference>) => setPreference(value => ({...value, ...change}));
  useEffect(() => {
    if (!activateTutorRequest) return;
    setPreference(value => value.mode === "main" ? {...value, mode: "split"} : value);
    setMobileAI(true);
  }, [activateTutorRequest]);
  useEffect(() => {
    try {localStorage.setItem(keyFor(nodeId), JSON.stringify(preference));} catch { /* Layout works without browser storage. */ }
  }, [nodeId, preference]);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 760px)");
    const update = () => setNarrow(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  useEffect(() => {
    if (!preference.notesOpen) return;
    const panel = notesPanel.current;
    const target = panel?.querySelector<HTMLElement>("button, input, textarea, select, [tabindex]:not([tabindex='-1'])");
    (target || panel)?.focus();
  }, [preference.notesOpen]);
  useEffect(() => {
    if (!preference.notesOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      patch({notesOpen: false});
      window.requestAnimationFrame(() => notesButton.current?.focus());
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [preference.notesOpen]);
  const toggleNotes = () => {
    const next = !preference.notesOpen;
    patch({notesOpen: next});
    if (!next) window.requestAnimationFrame(() => notesButton.current?.focus());
  };
  const restoreDefaults = () => patch({
    ...defaults,
    selectedId: preference.selectedId,
  });
  const mode = narrow ? mobileAI ? "ai" : "main" : preference.mode;
  const vertical = preference.layout === "stack";
  const clamp = (value: number) => Math.max(25, Math.min(75, value));
  return <section className="learning-workspace" aria-label="节点学习工作台">
    <header className="learning-workspace-heading">
      <button className="quiet" aria-label="返回学习地图" onClick={onLeave}>← 返回学习地图</button>
      <h1>{title}</h1>
      <button ref={notesButton} className="quiet" aria-expanded={preference.notesOpen} aria-controls="learning-workspace-notes" onClick={toggleNotes}>
        {preference.notesOpen ? "收起目标与笔记" : "目标与笔记"}
      </button>
    </header>
    <aside ref={notesPanel} id="learning-workspace-notes" className="learning-workspace-notes" hidden={!preference.notesOpen}
      aria-label="节点目标与笔记" tabIndex={-1}>{notes}</aside>
    <div className="learning-workspace-tools">
      <div role="group" aria-label="主学习区内容">
        <button aria-pressed={preference.pane === "resources"} onClick={() => {patch({pane: "resources"}); setMobileAI(false);}}>资料 / 视频</button>
        <button aria-pressed={preference.pane === "practice"} onClick={() => {patch({pane: "practice"}); setMobileAI(false);}}>动手练习</button>
        <button aria-pressed={preference.compare} onClick={() => {
          const next = !preference.compare;
          patch({compare: next, mode: next ? "split" : "main"});
          setMobileAI(false);
        }}>资料与练习内部对照</button>
      </div>
      {narrow ? <div role="group" aria-label="窄屏工作台">
        <button aria-pressed={!mobileAI} onClick={() => setMobileAI(false)}>学习区域</button>
        <button aria-pressed={mobileAI} onClick={() => setMobileAI(true)}>Tutor 面板</button>
      </div> : <div role="group" aria-label="工作台布局">
        <button aria-pressed={!vertical && preference.mode === "split"} onClick={() => patch({layout: "side", mode: "split"})}>左右分屏</button>
        <button aria-pressed={vertical && preference.mode === "split"} onClick={() => patch({layout: "stack", mode: "split"})}>上下分屏</button>
        <button aria-pressed={preference.mode === "main"} onClick={() => patch({mode: "main"})}>仅看学习区域</button>
        <button aria-pressed={preference.mode === "ai"} onClick={() => patch({mode: "ai"})}>仅看 Tutor</button>
        <button onClick={restoreDefaults}>恢复默认</button>
      </div>}
    </div>
    <div ref={layout} className={`learning-workspace-panes direction-${preference.layout} mode-${mode}${preference.compare ? " compare" : ""}`}
      style={{"--learning-ratio": `${preference.ratio}%`} as CSSProperties}>
      <div className="learning-workspace-main" hidden={mode === "ai"}>
        <div className={`learning-workspace-main-content${preference.compare ? " compare" : ""}`}>
          <div className="learning-workspace-resource" hidden={!preference.compare && preference.pane !== "resources"}>{resources(preference.selectedId, selectedId => patch({selectedId}))}</div>
          <div className="learning-workspace-practice" hidden={!preference.compare && preference.pane !== "practice"}>{practice}</div>
        </div>
      </div>
      <button type="button" className="learning-workspace-separator" role="separator" hidden={mode !== "split"}
        aria-label="调整学习区域与导师的比例" aria-orientation={vertical ? "horizontal" : "vertical"}
        aria-valuemin={25} aria-valuemax={75} aria-valuenow={Math.round(preference.ratio)}
        aria-valuetext={`学习区域 ${Math.round(preference.ratio)}%`}
        onPointerDown={event => {event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId);}}
        onPointerMove={event => {
          if (!event.currentTarget.hasPointerCapture(event.pointerId) || !layout.current) return;
          const bounds = layout.current.getBoundingClientRect();
          const point = vertical ? event.clientY - bounds.top : event.clientX - bounds.left;
          const total = vertical ? bounds.height : bounds.width;
          if (total > 0) patch({ratio: clamp(point / total * 100)});
        }}
        onPointerUp={event => {if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);}}
        onPointerCancel={event => {if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);}}
        onKeyDown={event => {
          const decrease = event.key === (vertical ? "ArrowUp" : "ArrowLeft");
          const increase = event.key === (vertical ? "ArrowDown" : "ArrowRight");
          if (!decrease && !increase && !["Home", "End"].includes(event.key)) return;
          event.preventDefault(); patch({ratio: event.key === "Home" ? 25 : event.key === "End" ? 75 : clamp(preference.ratio + (increase ? 5 : -5))});
        }}><span /></button>
      <div className="learning-workspace-ai" hidden={mode === "main"}>{tutor}</div>
    </div>
  </section>;
}
