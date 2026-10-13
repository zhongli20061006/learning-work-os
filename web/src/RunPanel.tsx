import { useEffect, useRef, useState } from "react";
import { api, streamRun } from "./api";
import type { Artifact, Run, RunEvent } from "./types";
import { Badge, Field, formatResult, humanError, time, useDialog } from "./ui";
import type { Action } from "./ui";
import { Markdown } from "./Markdown";

const terminal = [
  "awaiting_review",
  "succeeded",
  "failed",
  "cancelled",
  "interrupted",
];
const names: Record<string, string> = {
  chat: "对话",
  graph_generate: "能力地图生成",
  roadmap: "路线生成",
  hint: "练习提示",
  explain: "代码解释",
  proposal: "方案生成",
  exercise: "Python 测试",
  coding: "Codex 执行",
};

function graphGenerationMessage(run: Run) {
  if (run.status === "queued") return "候选地图生成已排队，等待 Worker 处理。";
  if (run.status === "running")
    return "候选地图正在生成，完成后会保存为待确认版本。";
  if (run.status === "succeeded")
    return run.result.graph_version_id
      ? "候选地图已保存，等待你确认。"
      : "能力地图生成已完成，但没有保存候选版本。";
  if (run.status === "failed")
    return "候选地图生成失败，当前地图保持不变。";
  if (run.status === "cancelled" || run.status === "interrupted")
    return "候选地图生成未完成，当前地图保持不变。";
  return "候选地图正在等待执行器处理。";
}

function proposalGenerationMessage(run: Run) {
  if (run.status === "queued") return "AI 方案生成已排队，等待 Worker 处理。";
  if (run.status === "running") return "AI 正在整理方案，完成后会保存为待审阅草稿。";
  if (run.status === "succeeded")
    return run.result.proposal_id
      ? "候选方案已保存，等待你审阅并明确确认。"
      : "AI 方案生成已完成，但没有保存 Proposal 草稿。";
  if (run.status === "failed") return "AI 方案生成失败，没有创建 Task。";
  if (run.status === "cancelled" || run.status === "interrupted")
    return "AI 方案生成未完成，没有创建 Task。";
  return "AI 方案正在等待执行器处理。";
}
export function RunPanel({
  runId,
  action,
  close,
  refresh,
}: {
  runId: string;
  action: Action;
  close: () => void;
  refresh: () => Promise<void>;
}) {
  const dialogRef = useDialog(close);
  const [run, setRun] = useState<Run>();
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState("");
  const [streamError, setStreamError] = useState("");
  const [live, setLive] = useState(false);
  const [working, setWorking] = useState(false);
  const [reconnect, setReconnect] = useState(0);
  const [reviewed, setReviewed] = useState(false);
  const completedStatus = useRef("");
  const cursor = useRef(0);
  useEffect(() => {
    setRun(undefined);
    setArtifacts([]);
    setEvents([]);
    setError("");
    setReviewed(false);
    cursor.current = 0;
    completedStatus.current = "";
  }, [runId]);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const [current, outputs] = await Promise.all([
          api.run(runId),
          api.artifacts(runId),
        ]);
        if (!active) return;
        setRun(current);
        setArtifacts(outputs);
        setError("");
        if (
          terminal.includes(current.status) &&
          completedStatus.current !== current.status
        ) {
          completedStatus.current = current.status;
          await refresh();
        }
        if (active)
          timer = setTimeout(
            load,
            terminal.includes(current.status) ? 5000 : 1200,
          );
      } catch (failure) {
        if (active) {
          setError(humanError(failure));
          timer = setTimeout(load, 3000);
        }
      }
    };
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [runId, refresh]);
  useEffect(() => {
    const controller = new AbortController();
    setLive(true);
    setStreamError("");
    streamRun(runId, cursor.current, controller.signal, (event) => {
      if (controller.signal.aborted || event.seq <= cursor.current) return;
      cursor.current = event.seq;
      setEvents((previous) => [...previous, event]);
    })
      .catch((failure) => {
        if (!controller.signal.aborted) setStreamError(humanError(failure));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLive(false);
      });
    return () => controller.abort();
  }, [runId, reconnect]);
  const mutate = async <T,>(operation: () => Promise<T>, success?: string) => {
    setWorking(true);
    try {
      const result = await action(operation, success);
      if (result !== undefined) setRun(await api.run(runId));
      return result;
    } finally {
      setWorking(false);
    }
  };
  const pending =
    run?.approvals?.filter((approval) => approval.status === "pending") || [];
  const chunks = events
    .flatMap((event) => {
      const value =
        event.payload.delta ??
        event.payload.text ??
        event.payload.output ??
        event.payload.content;
      return typeof value === "string" &&
        [
          "delta",
          "output",
          "text",
          "assistant",
          "message",
          "model_delta",
          "model_text",
          "response.output_text.delta",
          "codex.output",
        ].some((kind) => event.type.includes(kind))
        ? [value]
        : [];
    })
    .join("");
  const result = run?.result || {};
  const output =
    typeof result.text === "string"
      ? result.text
      : typeof result.content === "string"
        ? result.content
        : Object.keys(result).length
          ? formatResult(result)
          : "";
  return (
    <div
      className="run-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <aside
        ref={dialogRef}
        tabIndex={-1}
        className="run-panel"
        role="dialog"
        aria-modal="true"
        aria-label="运行详情"
      >
        <header className="run-heading">
          <div>
            <div className="eyebrow">RUN / 持久化执行记录</div>
            <h2>{run ? names[run.kind] || run.kind : "运行详情"}</h2>
          </div>
          <button
            className="icon-button"
            onClick={close}
            aria-label="关闭运行详情"
          >
            ×
          </button>
        </header>
        <div className="run-body">
          {error && (
            <p className="error-text" role="alert">
              {error}
            </p>
          )}
          {run ? (
            <>
              <div className="run-status">
                <Badge status={run.status} />
                <span>L{run.permission_level}</span>
                <span className="mono">{run.id.slice(0, 8)}</span>
              </div>
              {run.kind === "graph_generate" && (
                <p className="run-progress" role="status">
                  {graphGenerationMessage(run)}
                </p>
              )}
              {run.kind === "proposal" && (
                <p className="run-progress" role="status">
                  {proposalGenerationMessage(run)}
                </p>
              )}
              <p className="fine-print">
                创建于 {time(run.created_at)} · 最近更新 {time(run.updated_at)}
              </p>
              {run.error && (
                <div className="alert error" role="alert">
                  {run.error}
                </div>
              )}
              {run.cancel_requested && !terminal.includes(run.status) && (
                <p className="fine-print">
                  取消请求已提交，等待执行器停止并保存状态。
                </p>
              )}
              {!terminal.includes(run.status) && (
                <button
                  className="danger"
                  disabled={working || run.cancel_requested}
                  onClick={() =>
                    void mutate(() => api.cancel(runId), "取消请求已提交")
                  }
                >
                  取消运行
                </button>
              )}
              {pending.map((approval) => (
                <section className="approval-card" key={approval.id}>
                  <div className="eyebrow">需要你的决定</div>
                  <h3>{approval.kind}</h3>
                  <p>检查执行器申请的操作与权限范围后，再批准继续。</p>
                  <pre>{formatResult(approval.payload)}</pre>
                  {approval.can_accept === false && (
                    <p className="error-text">
                      此请求超出当前权限或工作区范围，无法批准。
                    </p>
                  )}
                  <div className="row-actions">
                    <button
                      className="primary"
                      disabled={working || approval.can_accept === false}
                      onClick={() =>
                        void mutate(
                          () => api.approval(approval.id, "accept"),
                          "本次操作已批准",
                        )
                      }
                    >
                      批准本次操作
                    </button>
                    <button
                      disabled={working}
                      onClick={() =>
                        void mutate(
                          () => api.approval(approval.id, "decline"),
                          "本次操作已拒绝",
                        )
                      }
                    >
                      拒绝本次操作
                    </button>
                  </div>
                </section>
              ))}
              {run.status === "awaiting_approval" && !pending.length && (
                <p role="status">正在读取待审批操作…</p>
              )}
              <section className="run-section">
                <div className="panel-heading">
                  <h3>输出与结果</h3>
                  <span className="tiny">
                    {live ? "事件连接中" : "事件读取完成"}
                  </span>
                </div>
                {["chat", "hint", "explain"].includes(run.kind) &&
                (output || chunks) ? (
                  <Markdown>{output || chunks}</Markdown>
                ) : output ? (
                  <pre className="run-output">{output}</pre>
                ) : chunks ? (
                  <pre className="run-output" aria-live="polite">
                    {chunks}
                  </pre>
                ) : (
                  <p className="muted">
                    尚无输出。这里显示执行器实际返回的内容。
                  </p>
                )}
              </section>
              {artifacts.length > 0 && (
                <section className="run-section">
                  <h3>成果与差异</h3>
                  {artifacts.map((artifact) => (
                    <details
                      key={artifact.id}
                      open={artifact.kind === "diff"}
                      className="artifact"
                    >
                      <summary>
                        {artifact.path || artifact.kind}
                        <span className="tiny">{artifact.kind}</span>
                      </summary>
                      <pre
                        className={
                          artifact.kind === "diff" ? "diff-output" : ""
                        }
                      >
                        {artifact.content || "此成果不含文本内容。"}
                      </pre>
                    </details>
                  ))}
                </section>
              )}
              {run.status === "awaiting_review" && (
                <section className="review-card">
                  <h3>验收运行成果</h3>
                  <p>
                    核对实际文件差异与任务验收标准。验收后将应用到关联的本地源项目；源文件已变化时会拒绝覆盖。
                  </p>
                  <Field label="我已检查差异与验收标准">
                    <input
                      type="checkbox"
                      checked={reviewed}
                      onChange={(event) => setReviewed(event.target.checked)}
                    />
                  </Field>
                  <button
                    className="primary"
                    disabled={working || !reviewed}
                    onClick={() =>
                      void mutate(() => api.accept(runId), "成果已验收并应用")
                    }
                  >
                    验收并应用成果
                  </button>
                  <button
                    className="danger"
                    disabled={working}
                    onClick={() => {
                      if (
                        window.confirm(
                          "拒绝这次成果并取消运行？任务副本不会应用到源项目，之后可以重新执行。",
                        )
                      )
                        void mutate(
                          () => api.cancel(runId),
                          "成果已拒绝，运行已取消",
                        );
                    }}
                  >
                    拒绝并取消成果
                  </button>
                </section>
              )}
              <section className="run-section">
                <details>
                  <summary>事件记录 · {events.length}</summary>
                  <ol className="event-log">
                    {events.map((event) => (
                      <li key={event.seq}>
                        <div>
                          <span className="mono">#{event.seq}</span>
                          <strong>{event.type}</strong>
                          <span>{time(event.created_at)}</span>
                        </div>
                        <pre>{formatResult(event.payload)}</pre>
                      </li>
                    ))}
                  </ol>
                </details>
                {streamError && (
                  <div className="stream-error">
                    <p className="fine-print">
                      {streamError} 运行状态仍会自动刷新。
                    </p>
                    <button onClick={() => setReconnect((value) => value + 1)}>
                      重连事件
                    </button>
                  </div>
                )}
              </section>
            </>
          ) : (
            <div className="loading" role="status">
              读取运行记录…
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
