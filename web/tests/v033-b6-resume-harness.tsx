import {useState} from "react";
import {createRoot} from "react-dom/client";
import {LearningResume} from "../src/learning/LearningResume";
import {useLearningResumeWriter} from "../src/learning/resumeApi";
import {LearningActivityPanel} from "../src/learning/ActivityDiscussion";
import {PracticeWorkspace} from "../src/PracticeWorkspace";
import {pageAddress, readPageRoute} from "../src/navigation";
import type {Practice} from "../src/domainTypes";
import "../src/tokens.css";
import "../src/styles.css";
const id = (n: number) => "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
function WriterHarness() {
  const [space, setSpace] = useState(2);
  const writer = useLearningResumeWriter(id(space));
  return <>
    <button type="button" onClick={() => setSpace(12)}>切换阅读空间</button>
    <output aria-label="当前阅读空间">{space}</output>
    {[1, 2, 3, 4].map(page => <button key={page} type="button" onClick={() => void writer.write(
      {kind: "material", material_id: id(space + 20)},
      {kind: "pdf_page", source_sha256: "a".repeat(64), parse_result_id: id(space + 30), page},
    )}>阅读第 {page} 页</button>)}
    {writer.error && <p role="status">{writer.error}</p>}
    {writer.pendingConfirmation && <button type="button" onClick={() => void writer.retry()}>确认原续学位置</button>}
  </>;
}
function Harness() {
  const [opened, setOpened] = useState("");
  const [routeError, setRouteError] = useState("");
  const missing = new URLSearchParams(location.search).has("missing");
  return <><LearningResume projectId={id(1)} spaceId={id(2)} onOpen={route => {
    setOpened(pageAddress(route)); setRouteError(readPageRoute(pageAddress(route).slice(2)).error);
  }} />
  <output aria-label="续学恢复地址">{opened}</output><output aria-label="地址错误">{routeError}</output>
  <section aria-label="节点导师恢复"><LearningActivityPanel spaceId={id(2)} title="节点导师"
    target={{kind: "node", graph_version_id: id(3), node_id: id(4), node_revision_id: id(5)}}
    selectedSessionId={id(6)} /></section>
  <section aria-label="练习讨论恢复"><PracticeWorkspace practice={{id: id(8), project_id: id(1), space_id: id(2),
    title: "准确练习", instructions: "合成输入", interaction_config: {schema_version: 1}} as Practice}
    initialSessionId={missing ? id(99) : id(7)}
    initialPosition={{kind: "practice", workspace_revision: 0, step_id: "edit", file_id: "main"}}
    watchRun={() => {}} openRun={() => {}} /></section></>;
}
createRoot(document.getElementById("root")!).render(
  new URLSearchParams(location.search).has("writer") ? <WriterHarness /> : <Harness />,
);
