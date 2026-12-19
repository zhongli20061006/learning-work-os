import {useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {LearningActivityPanel} from "../src/learning/ActivityDiscussion";
import {OfficeReader} from "../src/materials/OfficeReader";
import {PracticeWorkspace} from "../src/PracticeWorkspace";
import type {Practice} from "../src/domainTypes";
import "../src/tokens.css";
import "../src/styles.css";
import "../src/conversation.css";
const query = new URLSearchParams(location.search);
const target = JSON.parse(query.get("target") || '{"kind":"material","material_id":"material"}');
function Harness() {
  const [selection, setSelection] = useState("");
  const leaveGuard = useRef<() => boolean>(() => true);
  const [shown, setShown] = useState(true);
  const [selectedSessionId, setSelectedSessionId] = useState(query.get("selected") || undefined);
  const [sessionChanges, setSessionChanges] = useState<string[]>([]);
  if (query.get("office")) return <><OfficeReader kind={query.get("office") as "docx" | "pptx" | "xlsx"} materialId="material" sourceSha={"a".repeat(64)} parseResultId="original-result"
    body={{document: {blocks: [{block_id: 3, kind: "paragraph", text: "原Word正文"}], slides: [{slide: 2, shapes: [{shape_id: 4, text: "原幻灯片正文"}]}], sheets: [{name: "原工作表", cells: [{ref: "B2", value: "原单元格"}]}]}}}
    onSelect={item => setSelection(JSON.stringify(item.input))} onAskTutor={item => setSelection(JSON.stringify(item.input))} /><output>{selection}</output></>;
  if (query.get("practice")) return <PracticeWorkspace practice={{id: "practice", space_id: "space", title: "合成练习", instructions: "不调用真实模型", interaction_config: {schema_version: 1}} as Practice} watchRun={() => {}} openRun={() => {}} />;
  return <>
    {query.has("guard") && <button type="button" onClick={() => {if (leaveGuard.current()) setShown(value => !value);}}>切换活动页面</button>}
    {query.has("selected") && <output aria-label="父级会话切换">{sessionChanges.join(",")}</output>}
    {shown ? <LearningActivityPanel {...{leaveGuard}} spaceId="space" target={target} title="准确活动"
      selectedSessionId={selectedSessionId} onSessionChange={query.has("selected") ? id => {
        setSessionChanges(values => [...values, id]);
        window.setTimeout(() => setSelectedSessionId(id), 20);
      } : undefined} /> : <p>已离开活动页面</p>}
  </>;
}
createRoot(document.getElementById("root")!).render(<Harness />);
