import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { domainApi } from "../domainApi";
import type { SessionMessage } from "../domainTypes";
import type { PageImageAttachment, PageImagePreflight, Run } from "../types";
import { humanError } from "../ui";

export type PageImageCapture = {
  sourceKind: "pdf_page" | "image_full" | "image_region";
  label: string;
  blob: Blob;
  width: number;
  height: number;
  scaled: boolean;
  locator: Record<string, unknown>;
  canSwitchFull?: boolean;
  switchMode?: (mode: "full" | "region") => Promise<{
    sourceKind: "image_full" | "image_region";
    label: string;
    blob: Blob;
    width: number;
    height: number;
    scaled: boolean;
    locator: Record<string, unknown>;
  }>;
};

type PendingSubmit = {
  requestId: string;
  sessionId: string;
  sessionRevision: number;
  activityRevision?: number | null;
  question: string;
  detail: "high" | "low";
  model: string;
  capture: PageImageCapture;
};

export function PageImageQuestion({
  spaceId,
  materialId,
  materialTitle,
  sourceSha,
  parseResultId,
  capture,
  targetSessionId,
  onClose,
  onSubmitted,
}: {
  spaceId: string;
  materialId: string;
  materialTitle: string;
  sourceSha: string;
  parseResultId: string | null;
  capture: PageImageCapture;
  targetSessionId?: string;
  onClose: () => void;
  onSubmitted?: (
    sessionId: string,
    result: { message: SessionMessage; run: Run | null; page_image: PageImageAttachment | null },
  ) => void;
}) {
  const titleId = useId();
  const [current, setCurrent] = useState<PageImageCapture>(capture);
  const [previewUrl, setPreviewUrl] = useState("");
  const [preflight, setPreflight] = useState<PageImagePreflight>();
  const [loading, setLoading] = useState(true);
  const [switching, setSwitching] = useState(false);
  const [detail, setDetail] = useState<"high" | "low">("high");
  const [question, setQuestion] = useState("请解释这一页图片中的关键内容。");
  const [sending, setSending] = useState(false);
  const [checkingSession, setCheckingSession] = useState(false);
  const [pending, setPending] = useState<PendingSubmit>();
  const [error, setError] = useState("");
  const busy = useRef(false);
  const sessionLookup = useRef<AbortController | undefined>(undefined);

  useLayoutEffect(() => () => {
    sessionLookup.current?.abort();
  }, [spaceId, materialId, sourceSha, parseResultId, capture, targetSessionId]);

  const close = () => {
    sessionLookup.current?.abort();
    onClose();
  };

  useEffect(() => {
    setCurrent(capture);
    setPending(undefined);
    setError("");
  }, [capture]);

  useEffect(() => {
    const url = URL.createObjectURL(current.blob);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [current.blob]);

  useEffect(() => {
    const controller = new AbortController();
    setPreflight(undefined);
    setLoading(true);
    setError("");
    const page = current.sourceKind === "pdf_page" ? Number(current.locator.page) : undefined;
    void api
      .pageImagePreflight(
        spaceId,
        materialId,
        { page, parse_result_id: parseResultId || undefined },
        controller.signal,
      )
      .then((value) => {
        if (!controller.signal.aborted) setPreflight(value);
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setError(humanError(failure));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [spaceId, materialId, parseResultId, current.sourceKind, current.locator.page]);

  const toggleImageMode = async (mode: "full" | "region") => {
    if (!current.switchMode || switching || sending || pending) return;
    setSwitching(true);
    setError("");
    try {
      const next = await current.switchMode(mode);
      setCurrent((previous) => ({ ...previous, ...next }));
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setSwitching(false);
    }
  };

  const execute = async (submission: PendingSubmit) => {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    setPending(submission);
    setError("");
    try {
      const data = new FormData();
      data.set("session_id", submission.sessionId);
      data.set("expected_session_revision", String(submission.sessionRevision));
      if (submission.activityRevision !== undefined && submission.activityRevision !== null) {
        data.set("expected_activity_revision", String(submission.activityRevision));
      }
      data.set("request_id", submission.requestId);
      data.set("question", submission.question);
      data.set("source_sha256", sourceSha);
      if (parseResultId && submission.capture.sourceKind === "pdf_page") {
        data.set("parse_result_id", parseResultId);
      }
      data.set("source_kind", submission.capture.sourceKind);
      data.set("locator", JSON.stringify(submission.capture.locator));
      data.set("detail", submission.detail);
      data.set("expected_model", submission.model);
      const ext =
        submission.capture.blob.type === "image/jpeg"
          ? "jpg"
          : submission.capture.blob.type === "image/webp"
            ? "webp"
            : "png";
      data.append("image", submission.capture.blob, `page.${ext}`);
      const result = await api.askPageImageQuestion(spaceId, materialId, data);
      setPending(undefined);
      onSubmitted?.(submission.sessionId, result);
      onClose();
    } catch (failure) {
      if (
        failure instanceof ApiError &&
        failure.status >= 400 &&
        failure.status < 500 &&
        failure.code !== "INVALID_RESPONSE"
      ) {
        setPending(undefined);
        setError(humanError(failure));
      } else {
        setError(`发图提问结果尚未确认，请使用原请求确认结果。${humanError(failure)}`);
      }
    } finally {
      busy.current = false;
      setSending(false);
    }
  };

  const submit = async () => {
    if (busy.current || sessionLookup.current || !canSend || !targetSessionId || !preflight) return;
    const controller = new AbortController();
    sessionLookup.current = controller;
    setCheckingSession(true);
    setError("");
    try {
      const detailSession = await domainApi.session(targetSessionId, controller.signal);
      if (controller.signal.aborted) return;
      sessionLookup.current = undefined;
      setCheckingSession(false);
      await execute({
        requestId: crypto.randomUUID(),
        sessionId: targetSessionId,
        sessionRevision: detailSession.session.revision,
        activityRevision: detailSession.session.activity_revision,
        question: question.trim(),
        detail,
        model: preflight.model,
        capture: current,
      });
    } catch (failure) {
      if (!controller.signal.aborted) setError(humanError(failure));
    } finally {
      if (sessionLookup.current === controller) {
        sessionLookup.current = undefined;
        setCheckingSession(false);
      }
    }
  };

  const sizeKiB = Math.max(1, Math.ceil(current.blob.size / 1024));
  const oversized = Boolean(preflight && current.blob.size > preflight.limits.max_image_bytes);
  const canSend = Boolean(
    targetSessionId &&
      preflight?.vision_supported &&
      !loading &&
      !switching &&
      !checkingSession &&
      !sending &&
      !oversized &&
      question.trim() &&
      preflight.budget.remaining_calls >= 1 &&
      preflight.budget.remaining_tokens > 0,
  );

  return (
    <section className="page-image-question" aria-labelledby={titleId}>
      <div className="page-image-question-head">
        <strong id={titleId}>确认发送页面图片提问 · {materialTitle}</strong>
        <button type="button" disabled={sending} onClick={close}>
          收起
        </button>
      </div>
      <div className="page-image-question-body">
        <figure className="page-image-thumb">
          {previewUrl && <img src={previewUrl} alt={current.label} />}
          <figcaption>
            {current.label} · {current.width} × {current.height} px · {sizeKiB} KiB
          </figcaption>
        </figure>
        <div className="page-image-controls">
          {current.canSwitchFull && current.switchMode && (
            <div className="row-actions">
              <button
                type="button"
                disabled={switching || checkingSession || sending || Boolean(pending) || current.sourceKind === "image_region"}
                onClick={() => void toggleImageMode("region")}
              >
                发送框选区域
              </button>
              <button
                type="button"
                disabled={switching || checkingSession || sending || Boolean(pending) || current.sourceKind === "image_full"}
                onClick={() => void toggleImageMode("full")}
              >
                发送整张图片
              </button>
            </div>
          )}
          {current.scaled && (
            <p className="fine-print">
              此图已按安全像素/字节上限缩放；若密文不清晰，建议局部框选或改用文字引用。
            </p>
          )}
          {oversized && (
            <p className="error-text" role="alert">
              当前图片超过 1,024 KiB 上限，无法发送；请缩小框选范围或改用文字引用。
            </p>
          )}
          {loading ? (
            <p role="status">正在核对当前模型视觉能力与今日图片额度…</p>
          ) : preflight ? (
            <div className="page-image-meta">
              <p>
                目标模型：<strong>{preflight.model}</strong> ·{" "}
                {preflight.vision_supported ? (
                  <span>已核实支持图片输入</span>
                ) : (
                  <span className="error-text">当前模型未核实支持图片输入，请先在设置中切换</span>
                )}
              </p>
              <p className="fine-print">
                确认后，上方页面像素将发送给外部模型服务（一次限 1 页）；后续追问只续传文字与页码定位，不重复发送图片。
              </p>
              <p className="fine-print">
                今日图片独立额度：剩余 {preflight.budget.remaining_calls} / {preflight.budget.call_limit} 次 ·{" "}
                {preflight.budget.remaining_tokens.toLocaleString()} /{" "}
                {preflight.budget.token_limit.toLocaleString()} tokens
              </p>
            </div>
          ) : null}
          <label>
            图像清晰度
            <select
              aria-label="图像清晰度"
              value={detail}
              disabled={checkingSession || sending || Boolean(pending)}
              onChange={(event) => setDetail(event.target.value as "high" | "low")}
            >
              <option value="high">高清原尺寸（high，默认）</option>
              <option value="low">低清识别（模型端缩放至 512×512）</option>
            </select>
          </label>
          <label>
            向导师提问
            <textarea
              rows={3}
              value={question}
              disabled={checkingSession || sending || Boolean(pending)}
              onChange={(event) => setQuestion(event.target.value)}
            />
          </label>
          {!targetSessionId && (
            <p className="fine-print" role="status">
              请先在右侧开启或选择一个可写的讨论，再确认发送页面图片。
            </p>
          )}
          {error && (
            <p className="error-text" role="alert">
              {error}
            </p>
          )}
          <div className="row-actions">
            {pending ? (
              <button type="button" className="primary" disabled={sending} onClick={() => void execute(pending)}>
                {sending ? "确认中…" : "确认原发图提问请求"}
              </button>
            ) : (
              <button type="button" className="primary" disabled={!canSend} onClick={() => void submit()}>
                {checkingSession ? "核对讨论中…" : sending ? "发送中…" : "确认发送本页并提问"}
              </button>
            )}
            <button type="button" disabled={sending} onClick={close}>
              取消
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
