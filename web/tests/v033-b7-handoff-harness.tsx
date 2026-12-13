import {createRoot} from "react-dom/client";
import {LearningActivityPanel} from "../src/learning/ActivityDiscussion";
import "../src/tokens.css";
import "../src/styles.css";
import "../src/conversation.css";

const historical = new URLSearchParams(location.search).has("historical");
createRoot(document.getElementById("root")!).render(<LearningActivityPanel
  spaceId="space" title="当前节点导师" enableHandoff={!historical}
  selectedSessionId={historical ? "original-discussion" : undefined}
  target={{kind: "node", graph_version_id: historical ? "old-version" : "new-version", node_id: "node",
    node_revision_id: historical ? "old-revision" : "new-revision"}}
/>);
