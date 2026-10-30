import { useEffect, useRef, useState, type ComponentType } from "react";
import { createRoot } from "react-dom/client";
import { IndependentLearning, LearningHome } from "../src/Learning";
import { IndependentWork } from "../src/Work";
import type { PageRoute } from "../src/navigation";

const query = new URLSearchParams(location.search);
function RecentHarness() {
  const [Component, setComponent] = useState<ComponentType<{ onOpen: (route: PageRoute) => void }>>();
  const [target, setTarget] = useState("");
  useEffect(() => {
    const path = "/src/RecentLearning.tsx";
    import(/* @vite-ignore */ path).then((module) => setComponent(() => module.RecentLearning)).catch(() => undefined);
  }, []);
  return <><output aria-label="recent-target">{target}</output>
    {Component ? <Component onOpen={(route) => setTarget(JSON.stringify(route))} /> : <p>最近入口尚未提供</p>}</>;
}
function Harness() {
  const [itemId, setItemId] = useState(query.get("item") || "");
  const [opened, setOpened] = useState(0);
  const [closed, setClosed] = useState(0);
  const [tick, setTick] = useState(0);
  const guard = useRef(() => true);
  const props = {
    refreshKey: 0,
    leaveGuard: guard,
    initialItemId: itemId || undefined,
    onInitialItemHandled: () => undefined,
    routeControlled: true,
    onItemOpened: (id: string) => { setOpened((value) => value + 1); setItemId(id); },
    onItemClosed: () => { setClosed((value) => value + 1); setItemId(""); },
  };
  const mode = query.get("mode");
  return <>
    <output aria-label="opened">{opened}</output>
    <output aria-label="closed">{closed}</output>
    <output aria-label="render">{tick}</output>
    <button onClick={() => { if (guard.current()) setItemId(""); }}>模拟父级返回</button>
    <button onClick={() => setItemId(query.get("item") || "")}>模拟父级前进</button>
    <button onClick={() => setTick((value) => value + 1)}>无关重绘</button>
    {mode === "recent" ? <RecentHarness /> : mode === "home" ? <LearningHome {...props} projects={[]} loading={false}
      selectedProjectId="" onSelectProject={() => undefined}
      onCreateProject={() => undefined} onEnterProject={() => undefined} />
      : mode === "work" ? <IndependentWork {...props} /> : <IndependentLearning {...props} />}
  </>;
}
createRoot(document.getElementById("root")!).render(<Harness />);
