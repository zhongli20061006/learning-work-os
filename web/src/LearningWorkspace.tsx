import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import "./learningWorkspace.css";

type Pane = "resources" | "practice";
type Mode = "split" | "main" | "ai";
type AssistanceTab = "step" | "tutor";
export type PracticeContent = ReactNode | ((assistanceHost: HTMLElement | null, showPracticeEntry: () => void) => ReactNode);
export type PracticeEntryContent = ReactNode | ((close: () => void) => ReactNode);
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
export function LearningWorkspace({nodeId, title, onLeave, notes, resources, practice, practiceEntry, tutor, activePracticeId, activateTutorRequest}: {
  nodeId: string; activePracticeId?: string; title: string; onLeave: () => void; notes: ReactNode;
  resources: (selectedId: string, select: (id: string) => void, controls: {
    managementOpen: boolean; onManagementOpenChange: (open: boolean) => void; focusReading: boolean;
  }) => ReactNode;
  practice: PracticeContent; practiceEntry?: PracticeEntryContent; tutor: ReactNode;
  activateTutorRequest?: object;
}) {
  const [preference, setPreference] = useState(() => read(nodeId));
  const [containerWidth, setContainerWidth] = useState(0);
  const [mainWidth, setMainWidth] = useState(0);
  const [managementOpen, setManagementOpen] = useState(false);
  const [focused, setFocused] = useState(false);
  const [practiceEntryOpen, setPracticeEntryOpen] = useState(false);
  const [layoutOpen, setLayoutOpen] = useState(false);
  const focusSnapshot = useRef<{preference: Preference; mobileAI: boolean; managementOpen: boolean;
    practiceEntryOpen: boolean; layoutOpen: boolean} | undefined>(undefined);
  const root = useRef<HTMLElement>(null);
  const main = useRef<HTMLDivElement>(null);
  const focusButton = useRef<HTMLButtonElement>(null);
  const [mobileAI, setMobileAI] = useState(false);
  const layout = useRef<HTMLDivElement>(null);
  const notesButton = useRef<HTMLButtonElement>(null);
  const notesPanel = useRef<HTMLElement>(null);
  const practiceEntryButton = useRef<HTMLButtonElement>(null);
  const practiceEntryWrap = useRef<HTMLDivElement>(null);
  const tutorPanel = useRef<HTMLDivElement>(null);
  const focusedTutorRequest = useRef<object>(undefined);
  const [assistanceHost, setAssistanceHost] = useState<HTMLDivElement | null>(null);
  const [assistanceTab, setAssistanceTab] = useState<AssistanceTab>("tutor");
  const assistanceId = useId();
  const hasPracticeAssistance = Boolean(activePracticeId) && typeof practice === "function";
  useEffect(() => {
    if (activePracticeId) {
      setPreference(value => ({...value, pane: "practice"}));
      setPracticeEntryOpen(false);
      setAssistanceTab("step");
    }
  }, [activePracticeId]);
  const patch = (change: Partial<Preference>) => setPreference(value => ({...value, ...change}));
  const restoreFocus = () => {
    const snapshot = focusSnapshot.current;
    if (snapshot) {
      setPreference(snapshot.preference); setMobileAI(snapshot.mobileAI);
      setManagementOpen(snapshot.managementOpen); setPracticeEntryOpen(snapshot.practiceEntryOpen);
      setLayoutOpen(snapshot.layoutOpen);
    }
    focusSnapshot.current = undefined;
    setFocused(false);
  };
  const toggleFocus = () => {
    if (focused) {restoreFocus(); return;}
    focusSnapshot.current = {preference: {...preference}, mobileAI, managementOpen, practiceEntryOpen, layoutOpen};
    setFocused(true); setManagementOpen(false); setPracticeEntryOpen(false); setLayoutOpen(false);
  };
  const vertical = preference.layout === "stack";
  const narrow = containerWidth < 972 && !vertical;
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;
    const update = () => {
      setContainerWidth(element.clientWidth);
      const viewportHeight = window.visualViewport?.height || window.innerHeight;
      const offsetTop = window.visualViewport?.offsetTop || 0;
      element.style.setProperty("--workspace-available-height", `${Math.max(0, viewportHeight + offsetTop - element.getBoundingClientRect().top - 8)}px`);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    if (element.parentElement) observer.observe(element.parentElement);
    window.addEventListener("resize", update);
    window.visualViewport?.addEventListener("resize", update);
    return () => {observer.disconnect(); window.removeEventListener("resize", update); window.visualViewport?.removeEventListener("resize", update);};
  }, [focused]);
  useLayoutEffect(() => {
    if (!main.current) return;
    const element = main.current;
    const update = () => setMainWidth(element.clientWidth);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!activateTutorRequest) return;
    const snapshot = focusSnapshot.current;
    if (snapshot) {
      setManagementOpen(snapshot.managementOpen); setPracticeEntryOpen(snapshot.practiceEntryOpen);
      setLayoutOpen(snapshot.layoutOpen);
      focusSnapshot.current = undefined;
      setFocused(false);
    }
    setPreference(value => {const restored = snapshot?.preference || value; return restored.mode === "main" ? {...restored, mode: "split"} : restored;});
    setAssistanceTab("tutor");
    setMobileAI(true);
  }, [activateTutorRequest]);
  useEffect(() => {
    if (!activateTutorRequest || focusedTutorRequest.current === activateTutorRequest || assistanceTab !== "tutor" ||
      (narrow ? !mobileAI : preference.mode === "main")) return;
    const frame = window.requestAnimationFrame(() => {
      const input = tutorPanel.current?.querySelector<HTMLTextAreaElement>("textarea:not(:disabled):not([readonly])");
      if (input) {input.focus(); focusedTutorRequest.current = activateTutorRequest;}
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activateTutorRequest, narrow, mobileAI, preference.mode, assistanceTab]);
  useEffect(() => {
    try {localStorage.setItem(keyFor(nodeId), JSON.stringify(preference));} catch { /* Layout works without browser storage. */ }
  }, [nodeId, preference]);
  useEffect(() => {
    if (!preference.notesOpen || focused) return;
    const panel = notesPanel.current;
    const target = panel?.querySelector<HTMLElement>("button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex='-1'])");
    (target || panel)?.focus();
  }, [preference.notesOpen, focused]);
  useEffect(() => {
    if (!preference.notesOpen || focused) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || !(event.target instanceof Node) ||
          (!notesPanel.current?.contains(event.target) && event.target !== notesButton.current)) return;
      event.preventDefault();
      patch({notesOpen: false});
      window.requestAnimationFrame(() => notesButton.current?.focus());
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [preference.notesOpen, focused]);
  const toggleNotes = () => {
    const next = !preference.notesOpen;
    if (next) {
      setPracticeEntryOpen(false);
      setLayoutOpen(false);
    }
    patch({notesOpen: next});
    if (!next) window.requestAnimationFrame(() => notesButton.current?.focus());
  };
  const closePracticeEntry = () => {
    setPracticeEntryOpen(false);
    setLayoutOpen(false);
  };
  useEffect(() => {
    if (!practiceEntryOpen || focused) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || document.querySelector('[role="dialog"], dialog[open]')) return;
      if (!(event.target instanceof Node) || !practiceEntryWrap.current?.contains(event.target)) return;
      event.preventDefault();
      setPracticeEntryOpen(false);
      window.requestAnimationFrame(() => practiceEntryButton.current?.focus());
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [practiceEntryOpen, focused]);
  useEffect(() => {
    if (!focused) return;
    const close = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || document.querySelector('[role="dialog"], dialog[open]')) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest('input, textarea, select, [contenteditable="true"], .source-picker, .reader-selection-tools')) return;
      if (window.getSelection()?.toString()) return;
      event.preventDefault(); restoreFocus();
      window.requestAnimationFrame(() => focusButton.current?.focus());
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [focused]);
  const restoreDefaults = () => {
    patch({layout: defaults.layout, ratio: defaults.ratio, mode: defaults.mode, compare: false});
    setMobileAI(false);
  };
  const mode = focused ? "main" : narrow && preference.mode === "split" ? mobileAI ? "ai" : "main" : preference.mode;
  const pane = focused || !activePracticeId ? "resources" : preference.pane;
  const canCompare = Boolean(activePracticeId) && mainWidth >= 1130;
  const compare = !focused && preference.compare && canCompare;
  const clamp = (value: number) => Math.max(25, Math.min(75, value));
  return <section ref={root} className={`learning-workspace${focused ? " is-reading-focused" : ""}`} aria-label="节点学习工作台">
    <header className="learning-workspace-heading">
      <button className="quiet" aria-label="返回学习地图" onClick={onLeave}>← 返回学习地图</button>
      <h1>{title}</h1>
      <button ref={focusButton} className="quiet" aria-pressed={focused} onClick={toggleFocus}>{focused ? "退出专注阅读" : "专注阅读"}</button>
      <button ref={notesButton} hidden={focused} className="quiet" aria-expanded={preference.notesOpen} aria-controls="learning-workspace-notes" onClick={toggleNotes}>
        {preference.notesOpen ? "收起目标与笔记" : "目标与笔记"}
      </button>
    </header>
    <aside ref={notesPanel} id="learning-workspace-notes" className="learning-workspace-notes" hidden={focused || !preference.notesOpen}
      aria-label="节点目标与笔记" tabIndex={-1}>{notes}</aside>
    <div className="learning-workspace-tools" hidden={focused}>
      <div role="group" aria-label="主学习区内容">
        <button aria-pressed={pane === "resources"} onClick={() => {patch({pane: "resources"}); setMobileAI(false); setAssistanceTab("tutor");}}>资料 / 视频</button>
        {activePracticeId && <button aria-pressed={pane === "practice"} onClick={() => {
          patch({pane: "practice"}); setAssistanceTab("step"); setMobileAI(false); setPracticeEntryOpen(false);
        }}>动手练习</button>}
      </div>
      <div ref={practiceEntryWrap} className="learning-workspace-practice-entry">
        <button ref={practiceEntryButton} aria-expanded={practiceEntryOpen} aria-controls="learning-workspace-practice-entry"
          onClick={() => {setLayoutOpen(false); setPracticeEntryOpen(value => !value); setMobileAI(false);}}>
          {activePracticeId ? "更换练习" : "生成 / 选择练习"}
        </button>
        <div id="learning-workspace-practice-entry" className="learning-workspace-entry-popover" hidden={!practiceEntryOpen}>
          {typeof practiceEntry === "function" ? practiceEntry(closePracticeEntry) : practiceEntry}
        </div>
      </div>
      <div role="group" aria-label="窄屏工作台" hidden={!narrow}>
        <button aria-pressed={mode === "main"} onClick={() => {patch({mode: "split"}); setMobileAI(false);}}>学习区域</button>
        <button aria-pressed={mode === "ai"} onClick={() => {patch({mode: "split"}); setMobileAI(true);}}>Tutor 面板</button>
      </div>
      <div className="learning-workspace-layout-menu">
        <button aria-expanded={layoutOpen} onClick={() => {setPracticeEntryOpen(false); setLayoutOpen(value => !value);}}>布局</button>
        <div role="group" aria-label="工作台布局" hidden={!layoutOpen}
          onClick={event => {if ((event.target as HTMLElement).closest("button:not(:disabled)")) setLayoutOpen(false);}}>
          <button aria-pressed={!vertical && preference.mode === "split"} onClick={() => patch({layout: "side", mode: "split"})}>左右分屏</button>
          <button aria-pressed={vertical && preference.mode === "split"} onClick={() => patch({layout: "stack", mode: "split"})}>上下分屏</button>
          <button aria-pressed={preference.mode === "main"} onClick={() => patch({mode: "main"})}>仅看学习区域</button>
          <button aria-pressed={preference.mode === "ai"} onClick={() => patch({mode: "ai"})}>仅看 Tutor</button>
          <button onClick={restoreDefaults}>恢复默认</button>
          <button aria-pressed={compare} disabled={!canCompare && !preference.compare}
            onClick={() => patch({compare: !preference.compare})}>资料与练习内部对照</button>
          {!canCompare && <span className="fine-print">{activePracticeId ? "主区空间不足，请切换资料或练习。" : "打开练习后可在宽主区对照。"}</span>}
        </div>
      </div>
    </div>
    <div ref={layout} className={`learning-workspace-panes direction-${preference.layout} mode-${mode}${compare ? " compare" : ""}`}
      style={{"--learning-ratio": `${preference.ratio}%`} as CSSProperties}>
      <div ref={main} className="learning-workspace-main" hidden={mode === "ai"}>
        <div className={`learning-workspace-main-content${compare ? " compare" : ""}`}>
          <div className="learning-workspace-resource" hidden={!compare && pane !== "resources"}>{resources(preference.selectedId, selectedId => patch({selectedId}), {managementOpen, onManagementOpenChange: setManagementOpen, focusReading: focused})}</div>
          <div className="learning-workspace-practice" hidden={!compare && pane !== "practice"}>{typeof practice === "function"
            ? practice(assistanceHost, () => {setLayoutOpen(false); setPracticeEntryOpen(true); practiceEntryButton.current?.focus();}) : practice}</div>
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
      <aside className="learning-workspace-ai" aria-label="学习 AI 侧栏" hidden={mode === "main"}>
        {hasPracticeAssistance && <div className="learning-assistance-tabs" role="tablist" aria-label="练习与节点辅导"
          onKeyDown={event => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const next = event.key === "Home" ? "step" : event.key === "End" || assistanceTab === "step" ? "tutor" : "step";
            setAssistanceTab(next);
            event.currentTarget.querySelectorAll<HTMLButtonElement>("button")[next === "step" ? 0 : 1]?.focus();
          }}>
          <button id={`${assistanceId}-step`} type="button" role="tab" aria-selected={assistanceTab === "step"} tabIndex={assistanceTab === "step" ? 0 : -1}
            aria-controls={`${assistanceId}-step-panel`} onClick={() => setAssistanceTab("step")}>步骤辅导</button>
          <button id={`${assistanceId}-tutor`} type="button" role="tab" aria-selected={assistanceTab === "tutor"} tabIndex={assistanceTab === "tutor" ? 0 : -1}
            aria-controls={`${assistanceId}-tutor-panel`} onClick={() => setAssistanceTab("tutor")}>节点导师</button>
        </div>}
        <div ref={setAssistanceHost} id={`${assistanceId}-step-panel`} className="learning-assistance-panel" role="tabpanel"
          aria-labelledby={hasPracticeAssistance ? `${assistanceId}-step` : undefined} hidden={!hasPracticeAssistance || assistanceTab !== "step"} />
        <div ref={tutorPanel} id={`${assistanceId}-tutor-panel`} className="learning-assistance-panel"
          role={hasPracticeAssistance ? "tabpanel" : undefined} aria-labelledby={hasPracticeAssistance ? `${assistanceId}-tutor` : undefined}
          hidden={hasPracticeAssistance && assistanceTab !== "tutor"}>{tutor}</div>
      </aside>
    </div>
  </section>;
}
