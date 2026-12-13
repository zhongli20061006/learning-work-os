import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { LearningActivityPanel } from "../src/learning/ActivityDiscussion";
import { PageImageQuestion, type PageImageCapture } from "../src/materials/PageImageQuestion";
import { SettingsView } from "../src/Settings";
import type { SessionMessage } from "../src/domainTypes";
import type { Run } from "../src/types";
import "../src/tokens.css";
import "../src/styles.css";
import "../src/materials/readers.css";

function makePngBlob(width: number, height: number, fill: string): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = fill;
  ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = "#111111";
  ctx.fillRect(2, 2, Math.max(4, width - 4), Math.max(4, height - 4));
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("toBlob failed"))), "image/png"),
  );
}

function Harness() {
  const params = new URLSearchParams(location.search);
  const view = params.get("view") || "reader";
  const source = params.get("source") || "image";
  const [capture, setCapture] = useState<PageImageCapture>();
  const [open, setOpen] = useState(true);
  const [pageImageUpdate, setPageImageUpdate] = useState<{ sessionId: string; message: SessionMessage; run: Run | null }>();
  const [statusMessage, setStatusMessage] = useState("");

  useEffect(() => {
    if (view !== "reader") return;
    void (async () => {
      if (source === "pdf") {
        const blob = await makePngBlob(120, 160, "#dce8ff");
        setCapture({
          sourceKind: "pdf_page",
          label: "第 2 页",
          blob,
          width: 120,
          height: 160,
          scaled: false,
          locator: { kind: "pdf_page", page: 2 },
        });
      } else {
        const regionBlob = await makePngBlob(48, 32, "#ffe2c6");
        const fullBlob = await makePngBlob(128, 96, "#d7f5dc");
        setCapture({
          sourceKind: "image_region",
          label: "框选区域 48×32",
          blob: regionBlob,
          width: 48,
          height: 32,
          scaled: false,
          locator: {
            kind: "image_region",
            x: 10,
            y: 12,
            width: 48,
            height: 32,
            display_width: 128,
            display_height: 96,
            orientation: 1,
          },
          canSwitchFull: true,
          switchMode: async (mode) =>
            mode === "full"
              ? {
                  sourceKind: "image_full",
                  label: "整张图片",
                  blob: fullBlob,
                  width: 128,
                  height: 96,
                  scaled: false,
                  locator: { kind: "image_full" },
                }
              : {
                  sourceKind: "image_region",
                  label: "框选区域 48×32",
                  blob: regionBlob,
                  width: 48,
                  height: 32,
                  scaled: false,
                  locator: {
                    kind: "image_region",
                    x: 10,
                    y: 12,
                    width: 48,
                    height: 32,
                    display_width: 128,
                    display_height: 96,
                    orientation: 1,
                  },
                },
        });
      }
    })();
  }, [view, source]);

  if (view === "settings") {
    return (
      <main>
        {statusMessage && <p role="status">{statusMessage}</p>}
        <SettingsView
          busy={false}
          onNavigate={() => undefined}
          onOpenRun={() => undefined}
          action={async (run, success) => {
            const value = await run();
            if (success) setStatusMessage(success);
            return value;
          }}
        />
      </main>
    );
  }

  return (
    <main>
      <p data-testid="local-reading-anchor">本地阅读仍在当前页</p>
      {open && capture && (
        <PageImageQuestion
          spaceId="space-1"
          materialId="mat-1"
          materialTitle={source === "pdf" ? "线性代数讲义.pdf" : "几何示意图.png"}
          sourceSha={"a".repeat(64)}
          parseResultId={source === "pdf" ? "parse-1" : null}
          capture={capture}
          targetSessionId="sess-1"
          onClose={() => setOpen(false)}
          onSubmitted={(sessionId, result) => {
            setPageImageUpdate({ sessionId, message: result.message, run: result.run });
            setOpen(false);
          }}
        />
      )}
      <LearningActivityPanel
        spaceId="space-1"
        title="当前节点导师"
        target={{ kind: "node", graph_version_id: "gv-1", node_id: "node-1", node_revision_id: "nr-1" }}
        pageImageUpdate={pageImageUpdate}
      />
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<Harness />);
