import { useEffect, useRef, useState } from "react";
import { RunPanel } from "./RunPanel";
import { runKindNames, useRunMonitor } from "./useRunMonitor";
import { Badge } from "./ui";
import type { Action } from "./ui";

export function RunStatus({
  runId,
  opened,
  open,
  close,
  action,
  refresh,
  streamEnabled,
  onStatus,
  readOnly = false,
}: {
  runId: string;
  opened: boolean;
  open: () => void;
  close: () => void;
  action: Action;
  refresh: () => Promise<void>;
  streamEnabled: boolean;
  onStatus: (id: string, status: string) => void;
  readOnly?: boolean;
}) {
  const monitor = useRunMonitor(runId, refresh, true, streamEnabled, opened);
  const reload = monitor.reload;
  useEffect(() => {
    if (opened) void reload().catch(() => undefined);
  }, [opened, reload]);
  const current = monitor.run;
  const [dismissed, setDismissed] = useState(false);
  const [paused, setPaused] = useState(false);
  const succeeded = current?.status === "succeeded";
  const remaining = useRef(4000);
  useEffect(() => {
    if (!succeeded || dismissed || paused) return;
    const started = Date.now();
    const timer = window.setTimeout(() => setDismissed(true), remaining.current);
    return () => {window.clearTimeout(timer); remaining.current = Math.max(0, remaining.current - (Date.now() - started));};
  }, [succeeded, dismissed, paused]);
  useEffect(() => {
    if (current) onStatus(runId, current.status);
  }, [runId, current?.status, onStatus]);
  return (
    <section
      className="run-status-summary"
      aria-label={`运行状态 ${runId.slice(0, 8)}`}
    >
      {succeeded && !dismissed && <div className="alert success run-success-toast" role="status"
        onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
        onFocusCapture={() => setPaused(true)} onBlurCapture={event => {if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setPaused(false);}}>
        <span>
          {current
            ? runKindNames[current.kind] || current.kind
            : "读取运行状态…"}{" "}
          · {runId.slice(0, 8)}
        </span>
        {current && <Badge status={current.status} />}
        <button onClick={open}>查看详情</button>
        <button onClick={() => setDismissed(true)} aria-label={`关闭成功通知 ${runId.slice(0, 8)}`}>×</button>
      </div>}
      {current?.status === "failed" && current.error && <p role="alert" className="error-text">{current.error.slice(0, 240)}<button onClick={open}>查看运行</button></p>}
      {monitor.error && <p role="alert" className="error-text">{monitor.error}<button onClick={open}>查看运行</button></p>}
      {opened && (
        <RunPanel
          key={runId}
          runId={runId}
          action={action}
          close={close}
          refresh={refresh}
          monitor={monitor}
          readOnly={readOnly}
        />
      )}
    </section>
  );
}
