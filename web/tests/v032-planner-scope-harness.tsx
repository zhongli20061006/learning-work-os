import { useState } from "react";
import { createRoot } from "react-dom/client";
import { LearningPlanner } from "../src/LearningPlanner";
import "../src/tokens.css";
import "../src/styles.css";

const parameters = new URLSearchParams(window.location.search);
function Harness() {
  const [version, setVersion] = useState(parameters.get("version") ?? undefined);
  return <><button onClick={() => setVersion(parameters.get("historic") ?? undefined)}>查看历史候选</button>
    <LearningPlanner graphId={parameters.get("graph")!} initialSessionId={parameters.get("session") ?? undefined}
      initialVersionId={version} /></>;
}
createRoot(document.getElementById("root")!).render(<Harness />);
