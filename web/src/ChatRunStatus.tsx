import { useEffect, useState } from "react";
import { api } from "./api";
import type { Run } from "./types";
import { humanError } from "./ui";

export interface ChatMessageReference {
  id: string;
  role: string;
  content: string;
  run_id?: string;
}

export function latestChatTurn(
  messages: ChatMessageReference[],
  runs: Run[],
) {
  const message = [...messages].reverse().find((item) => item.role === "user");
  const run = message?.run_id
    ? runs.find((item) => item.id === message.run_id && item.kind === "chat")
    : undefined;
  const hasAssistantReply = Boolean(
    run && messages.some((item) => item.role === "assistant" && item.run_id === run.id),
  );
  return { message, run, hasAssistantReply };
}

export function ChatRunStatus({
  run,
  hasAssistantReply = false,
  canRetry = false,
  retryQuestion = "",
  onRetry,
  submission,
}: {
  run?: Run;
  hasAssistantReply?: boolean;
  canRetry?: boolean;
  retryQuestion?: string;
  onRetry?: (question: string) => void | Promise<void>;
  submission?: {
    state: "sending" | "uncertain";
    onRetry?: () => void | Promise<void>;
  };
}) {
  const [cancelledRun, setCancelledRun] = useState<Run>();
  const [working, setWorking] = useState(false);
  const [actionError, setActionError] = useState("");
  const current = cancelledRun?.id === run?.id ? cancelledRun : run;

  useEffect(() => {
    setCancelledRun(undefined);
    setActionError("");
  }, [run?.id, run?.status, run?.cancel_requested]);

  if (!current && !submission) return null;

  const canStop = Boolean(
    current &&
      ["queued", "running", "awaiting_approval"].includes(current.status) &&
      !current.cancel_requested,
  );
  let label = "";
  if (submission?.state === "sending") {
    label = "正在提交问题";
  } else if (submission?.state === "uncertain" && !current) {
    label = "提交结果尚未确认；安全重试会沿用原请求编号";
  } else if (!current) {
    label = "";
  } else if (current.cancel_requested && !["cancelled", "failed", "interrupted", "succeeded"].includes(current.status)) {
    label = "已请求停止，等待当前处理结束";
  } else if (current.status === "queued") {
    label = "已排队，等待 AI 回复";
  } else if (current.status === "running") {
    label = current.progress?.generation_started
      ? "正在生成（已收到回复内容）"
      : "正在等待回复";
  } else if (current.status === "awaiting_approval") {
    label = "等待审批";
  } else if (current.status === "awaiting_review") {
    label = "等待检查";
  } else if (current.status === "succeeded") {
    label = hasAssistantReply ? "已完成" : "已完成，正在读取回复";
  } else if (current.status === "failed") {
    label = "回复失败";
  } else if (current.status === "cancelled") {
    label = "已停止";
  } else if (current.status === "interrupted") {
    label = "回复中断";
  } else {
    label = "状态未知";
  }

  const retryable = Boolean(
    canRetry &&
      current &&
      ["failed", "cancelled", "interrupted"].includes(current.status) &&
      onRetry,
  );
  const stop = async () => {
    if (!current || working) return;
    setWorking(true);
    setActionError("");
    try {
      setCancelledRun(await api.cancel(current.id));
    } catch (failure) {
      setActionError(humanError(failure));
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="chat-run-status" role="status" aria-label="AI 回复状态" aria-live="polite">
      <span>{label}</span>
      {current?.status === "failed" && current.error && (
        <span className="chat-run-diagnostic">{current.error.slice(0, 240)}</span>
      )}
      {submission?.state === "uncertain" && current && (
        <span>若需确认上次提交，可沿用原请求编号重试。</span>
      )}
      {submission?.state === "uncertain" && submission.onRetry && (
        <button type="button" disabled={working} onClick={() => void submission.onRetry?.()}>
          安全重试提交
        </button>
      )}
      {canStop && (
        <button type="button" disabled={working} onClick={() => void stop()}>
          {working ? "正在提交停止请求…" : "停止生成"}
        </button>
      )}
      {retryable && (
        <button type="button" disabled={working} onClick={() => void onRetry?.(retryQuestion)}>
          重新发送此问题（新请求）
        </button>
      )}
      {actionError && <span className="error-text">{actionError}</span>}
    </div>
  );
}
