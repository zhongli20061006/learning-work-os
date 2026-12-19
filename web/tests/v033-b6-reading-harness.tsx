import {createRoot} from "react-dom/client";
import {MaterialLibraryPanel} from "../src/MaterialLibraryPanel";
import type {ReadingLocator} from "../src/learning/resumeApi";
const params = new URLSearchParams(window.location.search);
const source = params.get("badHash") ? "b".repeat(64) : "a".repeat(64);
const locator: ReadingLocator = params.get("unparsed") ? {kind: "source", source_sha256: source}
  : {kind: "docx_block", source_sha256: source, parse_result_id: "old-result", block_id: 2};
createRoot(document.getElementById("root")!).render(<MaterialLibraryPanel spaceId="reading-space" compact
  initialMaterialId="reading-material"
  initialLocator={locator} />);
