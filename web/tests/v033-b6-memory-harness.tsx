import {useState} from "react";
import {createRoot} from "react-dom/client";
import {Memory} from "../src/Learning";
import {LearningActivityPanel} from "../src/learning/ActivityDiscussion";
import type {Overview} from "../src/types";
import type {Action} from "../src/ui";
import "../src/tokens.css";
import "../src/styles.css";

const candidate = {id: "candidate", layer: "project", content: "合成待确认记忆", source: "user", status: "pending", revision: 3};
const entry = {id: "entry", layer: "project", content: "原记忆内容", source: "user", status: "confirmed", revision: 4, context_space_id: null, source_refs: []};
function Harness() {
  const [error, setError] = useState("");
  const [overview, setOverview] = useState({project: {id: "project", title: "合成项目"}, memory_candidates: [candidate], memory_entries: [entry]} as unknown as Overview);
  const action: Action = async operation => {
    try {setError(""); const value = await operation();
      const response = await fetch("/fixture/overview"); if (response.ok) setOverview(await response.json()); return value;
    } catch (failure) {setError(failure instanceof Error ? failure.message : String(failure)); return undefined;}
  };
  if (new URLSearchParams(location.search).has("manage")) return <>{error && <p role="alert">{error}</p>}
    <Memory overview={overview} action={action} busy={false} openRun={() => {}} executionEnabled={false} /></>;
  return <LearningActivityPanel spaceId="space" target={{kind: "material", material_id: "material"}} title="记忆来源讨论" />;
}
createRoot(document.getElementById("root")!).render(<Harness />);
