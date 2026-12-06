import { RunStatus } from "./RunStatus";
import { Badge } from "./ui";
import type { Action } from "./ui";

export function RunTray({runs, openedId, open, close, action, refresh, streamOwnerId, onStatus, readOnly}: {
  runs: {id: string; status?: string}[]; openedId: string; open: (id: string) => void; close: () => void;
  action: Action; refresh: () => Promise<void>; streamOwnerId: string;
  onStatus: (id: string, status: string) => void; readOnly: (id: string) => boolean;
}) {
  if (!runs.length) return null;
  const approvals = runs.filter(run => run.status === "awaiting_approval").length;
  const reviews = runs.filter(run => run.status === "awaiting_review").length;
  const failures = runs.filter(run => ["failed", "interrupted"].includes(run.status || "")).length;
  const active = runs.filter(run => !run.status || ["queued", "running", "cancelling"].includes(run.status)).length;
  return <div className="run-tray" aria-label="运行入口">
    <details>
      <summary>运行记录 · 进行中 {active} · 失败/中断 {failures} · 审批 {approvals} · 审阅 {reviews}</summary>
      <div className="run-tray-list">
        {[...runs].reverse().map(run => <button key={run.id} onClick={() => open(run.id)}>
          <span>运行 {run.id.slice(0, 8)}</span><Badge status={run.status || "queued"} />
        </button>)}
        <p className="fine-print">更早记录可在设置与用量 → 历史与运行记录中查看。</p>
      </div>
    </details>
    {runs.map(run => <RunStatus key={run.id} runId={run.id} opened={openedId === run.id}
      open={() => open(run.id)} close={close} action={action} refresh={refresh}
      streamEnabled={streamOwnerId === run.id} onStatus={onStatus} readOnly={readOnly(run.id)} />)}
  </div>;
}
