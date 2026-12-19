import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { domainApi } from "./domainApi";
import type { Practice, PracticeAttempt } from "./domainTypes";
import type { Run } from "./types";
import { Badge, humanError, time } from "./ui";
import { useRunMonitor, terminalRunStatuses } from "./useRunMonitor";

function PracticeRun({ id, onDone, openRun }: { id: string; onDone: (run: Run) => void; openRun: (run: Run | string) => void }) {
  const monitor = useRunMonitor(id, async () => {}, true, true, false);
  const delivered = useRef("");
  useEffect(() => {
    if (monitor.run && terminalRunStatuses.includes(monitor.run.status) && delivered.current !== `${id}:${monitor.run.status}`) {
      delivered.current = `${id}:${monitor.run.status}`;
      onDone(monitor.run);
    }
  }, [id, monitor.run, onDone]);
  const pending = !monitor.run || !terminalRunStatuses.includes(monitor.run.status);
  return <div aria-live="polite">
    <Badge status={monitor.run?.status || "queued"} />
    <button className="quiet" onClick={() => openRun(id)}>查看运行详情</button>
    {pending && <button onClick={() => void api.cancel(id).then(() => monitor.reload()).catch(() => monitor.reload())}>停止生成</button>}
    {(monitor.run?.error || monitor.error) && <p role="alert" className="error-text">{monitor.run?.error || monitor.error}</p>}
  </div>;
}

export function NodePracticeGeneration({ spaceId, versionId, nodeId, revisionId, runs, watchRun, openRun, onCreated }: {
  spaceId: string; versionId: string; nodeId: string; revisionId: string; runs: Run[];
  watchRun: (run: Run | string) => void; openRun: (run: Run | string) => void; onCreated: (id: string) => void;
}) {
  const recover = runs.find(run => run.kind === "node_practice_generate" && !terminalRunStatuses.includes(run.status) &&
    (run.input_data.request as { space_id?: string; graph_version_id?: string; node_id?: string; node_revision_id?: string } | undefined)?.space_id === spaceId &&
    (run.input_data.request as { graph_version_id?: string }).graph_version_id === versionId &&
    (run.input_data.request as { node_revision_id?: string }).node_revision_id === revisionId);
  const [run, setRun] = useState<Run | undefined>(recover);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const requestId = useRef("");
  const inFlight = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => { if (recover && !run) setRun(recover); }, [recover?.id, run?.id]);
  const generate = async () => {
    if (inFlight.current) return;
    inFlight.current = true; setSending(true); setError("");
    requestId.current ||= crypto.randomUUID();
    try {
      const created = await domainApi.generateNodePractice(nodeId, { space_id: spaceId, graph_version_id: versionId, node_revision_id: revisionId, request_id: requestId.current, interaction: true });
      if (!mounted.current) return;
      setRun(created); watchRun(created); requestId.current = "";
    } catch (failure) {
      if (failure instanceof ApiError && failure.status < 500) requestId.current = "";
      if (mounted.current) setError(humanError(failure));
    } finally { inFlight.current = false; if (mounted.current) setSending(false); }
  };
  const pending = run && !terminalRunStatuses.includes(run.status);
  return <>
    <button disabled={sending || Boolean(pending)} onClick={() => void generate()}>{sending ? "正在提交…" : requestId.current ? "确认上次出题请求" : run && run.status !== "succeeded" && !pending ? "重新生成节点练习" : "生成节点练习"}</button>
    <p className="fine-print">按节点目标生成选择、操作或代码练习；AI围绕当前步骤协作。代码执行仍受原门禁保护，不会自动修改掌握度。</p>
    {run?.status === "succeeded" && typeof run.result.practice_id === "string" && <button className="quiet" onClick={() => onCreated(run.result.practice_id as string)}>打开生成的练习</button>}
    {error && <p className="error-text" role="alert">{error}</p>}
    {run && <PracticeRun key={run.id} id={run.id} openRun={openRun} onDone={completed => {
      setRun(current => current?.status === completed.status ? current : completed);
      if (completed.status === "succeeded" && typeof completed.result.practice_id === "string") onCreated(completed.result.practice_id);
    }} />}
  </>;
}

export function PracticeReview({ practice, answer, attempts, onSaved, onChanged, watchRun, openRun }: {
  practice: Practice; answer: string; attempts: PracticeAttempt[]; onSaved: (submittedAnswer: string) => void;
  onChanged: () => Promise<void>; watchRun: (run: Run | string) => void; openRun: (run: Run | string) => void;
}) {
  const reviews = attempts.filter(attempt => typeof attempt.submission.text === "string");
  const pendingAttempt = reviews.find(attempt => ["queued", "running"].includes(attempt.status));
  const [runId, setRunId] = useState(pendingAttempt?.run_id || "");
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState(Boolean(pendingAttempt));
  const [error, setError] = useState("");
  const request = useRef<{ id: string; answer: string } | undefined>(undefined);
  const inFlight = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => { if (pendingAttempt && !runId) { setRunId(pendingAttempt.run_id); setPending(true); } }, [pendingAttempt?.run_id, runId]);
  const submit = async () => {
    if (inFlight.current || pending || !answer.trim()) return;
    if (request.current && request.current.answer !== answer && !window.confirm("上次点评请求结果尚未确认。修改后提交会新建一次点评，原请求可能仍在运行。确定继续吗？")) return;
    if (!request.current || request.current.answer !== answer) request.current = { id: crypto.randomUUID(), answer };
    inFlight.current = true; setSending(true); setError("");
    const submittedAnswer = request.current.answer;
    try {
      const result = await domainApi.reviewPractice(practice.id, request.current.answer, request.current.id);
      if (!mounted.current) return;
      setRunId(result.run.id); setPending(!terminalRunStatuses.includes(result.run.status)); watchRun(result.run);
      request.current = undefined; onSaved(submittedAnswer); await onChanged();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status < 500) request.current = undefined;
      if (mounted.current) setError(humanError(failure));
    } finally { inFlight.current = false; if (mounted.current) setSending(false); }
  };
  return <>
    <button className="primary" disabled={sending || pending || !answer.trim()} onClick={() => void submit()}>{sending ? "正在提交…" : request.current ? "确认上次点评请求" : reviews.length && ["failed", "cancelled", "interrupted"].includes(reviews[reviews.length - 1].status) ? "重新点评" : "提交 AI 点评"}</button>
    <p className="fine-print">仅评价提交内容；不会执行代码，也不会自动改变学习掌握度。失败后可明确重新提交点评。</p>
    {error && <p role="alert" className="error-text">{error}</p>}
    {runId && <PracticeRun key={runId} id={runId} openRun={openRun} onDone={() => { setPending(false); void onChanged().catch(failure => setError(humanError(failure))); }} />}
    {reviews.slice().reverse().map(attempt => <article className="test-details" key={attempt.id}>
      <div className="card-meta"><span>{time(attempt.created_at)}</span><Badge status={attempt.status} /><button className="quiet" onClick={() => openRun(attempt.run_id)}>查看点评运行</button></div>
      <details><summary>查看这次提交的回答</summary><pre className="pre-wrap">{attempt.submission.text ?? attempt.submission.code ?? ""}</pre></details>
      {attempt.assessment && <><h4>AI 点评已完成</h4><p>{String(attempt.assessment.findings.summary || "")}</p>
        {([ ["strengths", "做得好的地方"], ["improvements", "需要改进"], ["next_steps", "下一步"] ] as const).map(([key, title]) => Array.isArray(attempt.assessment?.findings[key]) && <div key={key}><strong>{title}</strong><ul>{(attempt.assessment!.findings[key] as unknown[]).map((value, index) => <li key={index}>{String(value)}</li>)}</ul></div>)}
        <p className="fine-print">{String(attempt.assessment.findings.limitations || "")}</p></>}
    </article>)}
  </>;
}
