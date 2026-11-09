import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";
import {domainApi} from "./domainApi";
import {ActivityDiscussion} from "./learning/ActivityDiscussion";
import {useLearningActivity} from "./learning/useLearningActivity";
import type {PracticeLocator} from "./learning/resumeApi";
import {ReferenceContext, prepareReferenceSelection, type ReferenceSelection} from "./materials/referenceContext";
import type { Practice, PracticeAttempt } from "./domainTypes";
import type { Run } from "./types";
import { humanError, time } from "./ui";
import { terminalRunStatuses, useRunMonitor } from "./useRunMonitor";
import { PracticeCodeEditor } from "./PracticeCodeEditor";
import { PracticeStep } from "./PracticeStep";
import { practiceInteractionApi } from "./practiceInteractionApi";
import type { PracticeEditProposal, PracticeInteraction, PracticeWorkspaceSnapshot, PracticeWorkspaceState } from "./practiceInteractionTypes";
import "./practiceWorkspace.css";

export interface PracticeWorkspaceProps {
  practice: Practice;
  watchRun: (run: Run | string) => void;
  openRun: (run: Run | string) => void;
  onDirtyChange?: (dirty: boolean) => void;
  readOnly?: boolean;
  initialSessionId?: string;
  initialPosition?: PracticeLocator;
  onSessionChange?: (id: string) => void;
}
const serialize = (state: PracticeWorkspaceState) => JSON.stringify(state);
const stepLabel = { choice_prediction: "预测选择", step_lab: "分步操作", code_task: "代码修改" };

function InteractionRun({ id, openRun, onFinished }: { id: string; openRun: PracticeWorkspaceProps["openRun"]; onFinished: () => void }) {
  const monitor = useRunMonitor(id, async () => {}, true, true, false);
  const delivered = useRef("");
  useEffect(() => {
    if (monitor.run && terminalRunStatuses.includes(monitor.run.status) && delivered.current !== monitor.run.status) { delivered.current = monitor.run.status; onFinished(); }
  }, [monitor.run, onFinished]);
  return <article className="practice-ai-result"><button type="button" className="quiet" onClick={() => openRun(id)}>查看 AI 运行记录</button>
    {monitor.run && !terminalRunStatuses.includes(monitor.run.status) && <p>AI 正在处理，可在运行记录中取消。</p>}
    {typeof monitor.run?.result.message === "string" && <p className="pre-wrap">{monitor.run.result.message}</p>}
    {(monitor.error || monitor.run?.error) && <p role="alert">{monitor.error || monitor.run?.error}</p>}
    <p className="fine-print">AI 内容供审阅；未编译或执行程序。</p>
  </article>;
}

export function PracticeWorkspace(props: PracticeWorkspaceProps) { return <Workspace key={props.practice.id} {...props} />; }

function Workspace({ practice, watchRun, openRun, onDirtyChange, readOnly = false, initialSessionId, initialPosition, onSessionChange }: PracticeWorkspaceProps) {
  const activity = useLearningActivity(practice.space_id, {kind: "practice", practice_id: practice.id}, initialSessionId);
  useEffect(() => {
    if (!activity.loading && activity.selected && activity.selected.id !== initialSessionId)
      onSessionChange?.(activity.selected.id);
  }, [activity.loading, activity.selected?.id, initialSessionId]);
  const [referenceSelection, setReferenceSelection] = useState<ReferenceSelection>();
  const [referenceCounter, setReferenceCounter] = useState(0);
  const [interaction, setInteraction] = useState<PracticeInteraction | null>(null);
  const [state, setState] = useState<PracticeWorkspaceState | null>(null);
  const [revision, setRevision] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [loadCounter, setLoadCounter] = useState(0);
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState("");
  const [questionLoading, setQuestionLoading] = useState(false);
  const questionRef = useRef(""); questionRef.current = question;
  const questionDraft = useRef<{id: string; revision: number; saved: string; referencesRevision: number} | undefined>(undefined);
  const selectedQuestionSession = useRef(activity.selected?.id); selectedQuestionSession.current = activity.selected?.id;
  const questionFlight = useRef<Promise<void> | null>(null);
  const questionEpoch = useRef(0);
  const localQuestions = useRef(new Map<string, string>());
  const [activeFileId, setActiveFileId] = useState("");
  const activeFile = useRef(""); activeFile.current = activeFileId;
  const [editorVisited, setEditorVisited] = useState(false);
  const [selection, setSelection] = useState({ fileId: "", text: "" });
  const [runId, setRunId] = useState("");
  const [attempts, setAttempts] = useState<PracticeAttempt[]>([]);
  const [serverCopy, setServerCopy] = useState<PracticeWorkspaceSnapshot | null>(null);
  const alive = useRef(true);
  const stateRef = useRef<PracticeWorkspaceState | null>(null);
  const revisionRef = useRef(0);
  const savedText = useRef("");
  const blocked = useRef(false);
  const inFlight = useRef<Promise<boolean> | null>(null);

  async function saveQuestion() {
    if (questionFlight.current) await questionFlight.current;
    const draft = questionDraft.current;
    if (!draft || draft.id !== activity.selected?.id) throw new Error("请等待练习问题草稿载入。");
    const submitted = questionRef.current;
    localQuestions.current.set(draft.id, submitted);
    if (submitted !== draft.saved) {
      const operation = (async () => {
        const reply = await domainApi.saveDraft(draft.id, "message_composer", "default", submitted, draft.revision);
        draft.revision = reply.revision; draft.saved = reply.content;
      })();
      questionFlight.current = operation;
      try {await operation;} finally {if (questionFlight.current === operation) questionFlight.current = null;}
    }
    return draft;
  }
  useEffect(() => {
    const id = activity.selected?.id; const ticket = ++questionEpoch.current;
    questionDraft.current = undefined; setQuestionLoading(Boolean(id));
    setQuestion(id ? localQuestions.current.get(id) || "" : "");
    if (!id) return;
    void domainApi.draft(id, "message_composer", "default").then(draft => {
      if (ticket !== questionEpoch.current) return;
      questionDraft.current = {id, revision: draft.revision, saved: draft.content, referencesRevision: draft.references_revision || 0};
      setQuestion(localQuestions.current.get(id) ?? draft.content); setQuestionLoading(false);
    }).catch(failure => {if (ticket === questionEpoch.current) {setError(humanError(failure)); setQuestionLoading(false);}});
    return () => {questionEpoch.current++;};
  }, [activity.selected?.id]);
  useEffect(() => {
    const id = activity.selected?.id;
    if (questionDraft.current?.id !== id) return;
    if (id && !questionLoading) localQuestions.current.set(id, question);
    if (!id || questionLoading || !activity.canSend || readOnly || questionDraft.current?.saved === question) return;
    const timer = window.setTimeout(() => {void saveQuestion().then(() => setReferenceCounter(value => value + 1))
      .catch(failure => setError(`问题草稿未保存，本地输入保留。${humanError(failure)}`));}, 650);
    return () => window.clearTimeout(timer);
  }, [question, questionLoading, activity.selected?.id, activity.canSend, readOnly]);
  const actionInFlight = useRef(false);
  const unresolvedAction = useRef<{ key: string; requestId: string; binding?: Parameters<typeof practiceInteractionApi.assist>[8] } | null>(null);
  const decisionRequests = useRef(new Map<string, { revision: number; verdict: "accept" | "reject"; requestId: string }>());
  const [uncertain, setUncertain] = useState(false);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    void Promise.all([practiceInteractionApi.interaction(practice.id, controller.signal), practiceInteractionApi.workspace(practice.id, controller.signal), practiceInteractionApi.attempts(practice.id, controller.signal)]).then(([definition, snapshot, previous]) => {
      if (controller.signal.aborted) return;
      if (initialPosition && ((initialPosition.step_id && !definition.definition.steps.some(step => step.id === initialPosition.step_id)) ||
          (initialPosition.file_id && !definition.definition.files.some(file => file.id === initialPosition.file_id)) ||
          initialPosition.workspace_revision > snapshot.revision)) throw new Error("原练习位置已不可恢复。");
      const restored = initialPosition?.step_id ? {...snapshot.state, active_step_id: initialPosition.step_id} : snapshot.state;
      setInteraction(definition); setState(restored); stateRef.current = restored;
      revisionRef.current = snapshot.revision; setRevision(snapshot.revision); savedText.current = serialize(restored); setDirty(false);
      setActiveFileId(initialPosition?.file_id || definition.definition.steps.find(step => step.id === restored.active_step_id)?.file_ids[0] || definition.definition.files[0]?.id || "");
      setEditorVisited(Boolean(definition.definition.steps.find(step => step.id === snapshot.state.active_step_id)?.file_ids.length));
      setAttempts(previous);
      const pending = previous.find(attempt => ["queued", "running"].includes(attempt.status));
      if (pending) setRunId(pending.run_id);
    }).catch(failure => { if (!controller.signal.aborted) setError(humanError(failure)); });
    return () => controller.abort();
  }, [practice.id, loadCounter]);
  const refreshRecords = useCallback(() => {
    void Promise.all([practiceInteractionApi.interaction(practice.id), practiceInteractionApi.attempts(practice.id)]).then(([definition, previous]) => {
      if (alive.current) { setInteraction(definition); setAttempts(previous); }
    }).catch(failure => { if (alive.current) setError(humanError(failure)); });
  }, [practice.id]);
  useEffect(() => {
    const hasDraft = dirty || Boolean(question.trim()) || uncertain;
    onDirtyChange?.(hasDraft);
    const handler = (event: BeforeUnloadEvent) => { if (hasDraft) event.preventDefault(); };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty, question, uncertain, onDirtyChange]);
  useEffect(() => () => { onDirtyChange?.(false); }, [onDirtyChange]);

  function edit(next: PracticeWorkspaceState) {
    if (readOnly) return;
    stateRef.current = next; setState(next); setDirty(serialize(next) !== savedText.current);
  }
  const save = useCallback(async (): Promise<boolean> => {
    if (readOnly || blocked.current || !stateRef.current) return false;
    if (inFlight.current) return inFlight.current;
    const submitted = stateRef.current;
    const text = serialize(submitted);
    if (text === savedText.current) return true;
    setSaving(true); setError("");
    const operation = (async () => {
      try {
        const reply = await practiceInteractionApi.save(practice.id, revisionRef.current, submitted, activeFile.current || undefined);
        if (!alive.current) return false;
        revisionRef.current = reply.revision; setRevision(reply.revision);
        savedText.current = serialize(reply.state);
        // A save acknowledgement advances CAS only; it must not replace newer typing.
        setDirty(stateRef.current ? serialize(stateRef.current) !== savedText.current : false);
        return true;
      } catch (failure) {
        blocked.current = true;
        if (alive.current) setError(failure instanceof ApiError && failure.status === 409 ? "工作区保存冲突。本地输入已保留，请读取最新副本对照。" : `保存失败，本地输入已保留。${humanError(failure)}`);
        return false;
      } finally { inFlight.current = null; if (alive.current) setSaving(false); }
    })();
    inFlight.current = operation;
    return operation;
  }, [practice.id, readOnly]);
  useEffect(() => {
    if (!dirty || readOnly || blocked.current || saving) return;
    const timer = window.setTimeout(() => { void save(); }, 650);
    return () => window.clearTimeout(timer);
  }, [state, dirty, readOnly, saving, save]);

  async function ensureSaved() {
    if (inFlight.current) await inFlight.current;
    if (stateRef.current && serialize(stateRef.current) !== savedText.current && !await save()) return false;
    return Boolean(stateRef.current && serialize(stateRef.current) === savedText.current);
  }
  async function action(kind: "check" | "explain" | "hint" | "suggest_change" | "review") {
    if (readOnly || actionInFlight.current || !interaction || !stateRef.current) return;
    actionInFlight.current = true; setBusy(true); setError("");
    try {
      if (!await ensureSaved()) return;
      const snapshot = stateRef.current!;
      const step = interaction.definition.steps.find(item => item.id === snapshot.active_step_id);
      if (!step) return;
      const submittedQuestion = question;
      const fileId = step.file_ids.includes(activeFileId) ? activeFileId : null;
      const key = JSON.stringify({ kind, revision: revisionRef.current, session: activity.selected?.id, step: step.id, fileId, question: submittedQuestion, selection });
      if (unresolvedAction.current && unresolvedAction.current.key !== key) { setError("上次请求的结果尚未确认。请先从运行记录核对，或使用原输入确认请求。"); return; }
      const requestId = unresolvedAction.current?.requestId || crypto.randomUUID();
      unresolvedAction.current ??= { key, requestId };
      if (kind === "check") {
        const response = step.kind === "code_task" ? step.file_ids.map(id => snapshot.files[id] || "").join("\n") : snapshot.responses[step.id] ?? (step.kind === "step_lab" ? [] : "");
        await practiceInteractionApi.check(practice.id, revisionRef.current, step.id, response, requestId);
        if (alive.current) refreshRecords();
      } else if (kind === "review") {
        const reply = await practiceInteractionApi.review(practice.id, revisionRef.current, requestId);
        if (alive.current) { setRunId(reply.run.id); watchRun(reply.run); refreshRecords(); }
      } else {
        if (!activity.canSend || !activity.selected || !referenceSelection) {setError("请先显式开始或继续当前练习讨论，并确认引用预算。"); unresolvedAction.current = null; return;}
        const savedQuestion = unresolvedAction.current?.binding ? undefined : await saveQuestion();
        const freshSelection = unresolvedAction.current?.binding ? referenceSelection :
          await prepareReferenceSelection(activity.selected.id, referenceSelection);
        const binding = unresolvedAction.current?.binding || {
          session_id: activity.selected.id, expected_session_revision: activity.selected.revision,
          expected_activity_revision: activity.state!.revision, ...freshSelection,
          expected_draft_revision: savedQuestion?.revision,
          expected_references_revision: savedQuestion?.referencesRevision,
        };
        unresolvedAction.current = {key, requestId, binding};
        const reply = await practiceInteractionApi.assist(practice.id, revisionRef.current, step.id, kind, fileId, selection.fileId === fileId ? selection.text : "", submittedQuestion, requestId, binding);
        if (alive.current && selectedQuestionSession.current === binding.session_id) {
          setRunId(reply.id); watchRun(reply);
          if (reply.draft_state && questionDraft.current?.id === binding.session_id) {
            questionDraft.current.revision = reply.draft_state.revision;
            questionDraft.current.saved = reply.draft_state.content;
            questionDraft.current.referencesRevision = reply.draft_state.references_revision || 0;
          }
          setQuestion(current => current === submittedQuestion ? reply.draft_state?.content || "" : current);
          setReferenceCounter(value => value + 1); await activity.refresh();
        }
      }
      unresolvedAction.current = null; setUncertain(decisionRequests.current.size > 0);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status < 500) unresolvedAction.current = null;
      if (failure instanceof ApiError && ["REFERENCE_CONFIRMATION_REQUIRED", "REFERENCE_SET_CHANGED"].includes(failure.code)) setReferenceCounter(value => value + 1);
      if (alive.current) { setUncertain(Boolean(unresolvedAction.current) || decisionRequests.current.size > 0); setError(humanError(failure)); }
    } finally { actionInFlight.current = false; if (alive.current) setBusy(false); }
  }
  async function decision(proposal: PracticeEditProposal, verdict: "accept" | "reject") {
    if (readOnly || actionInFlight.current) return;
    actionInFlight.current = true; setBusy(true); setError("");
    try {
      if (!await ensureSaved()) return;
      const before = serialize(stateRef.current!);
      const previous = decisionRequests.current.get(proposal.id);
      if (previous && previous.verdict !== verdict) { setError("上次建议处理结果尚未确认，请先确认原决定，避免相反操作。"); return; }
      const request = previous || { revision: revisionRef.current, verdict, requestId: crypto.randomUUID() };
      decisionRequests.current.set(proposal.id, request);
      const reply = await practiceInteractionApi.decide(practice.id, proposal.id, request.revision, verdict, request.requestId);
      if (!alive.current) return;
      decisionRequests.current.delete(proposal.id); setUncertain(Boolean(unresolvedAction.current) || decisionRequests.current.size > 0);
      // Editing stays available during the request; an acknowledgement never erases it.
      revisionRef.current = reply.revision; setRevision(reply.revision); savedText.current = serialize(reply.state);
      if (serialize(stateRef.current!) === before) { stateRef.current = reply.state; setState(reply.state); setDirty(false); }
      else { setDirty(true); setError("建议已处理；请求期间的新编辑仍保留，请检查并保存。"); }
      refreshRecords();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status < 500) decisionRequests.current.delete(proposal.id);
      if (alive.current) { setUncertain(Boolean(unresolvedAction.current) || decisionRequests.current.size > 0); setError(`建议处理结果未确认，本地输入已保留。${humanError(failure)}`); }
    }
    finally { actionInFlight.current = false; if (alive.current) setBusy(false); }
  }
  async function readServer() {
    try { const snapshot = await practiceInteractionApi.workspace(practice.id); if (alive.current) setServerCopy(snapshot); }
    catch (failure) { if (alive.current) setError(humanError(failure)); }
  }
  function useServer() {
    if (!serverCopy || !window.confirm("用服务器副本替换当前未保存输入？请先核对对照内容。")) return;
    stateRef.current = serverCopy.state; setState(serverCopy.state); revisionRef.current = serverCopy.revision; setRevision(serverCopy.revision);
    savedText.current = serialize(serverCopy.state); setDirty(false); blocked.current = false; setServerCopy(null); setError("");
  }

  if (!interaction || !state) return <section data-testid="practice-workspace">{error ? <><p role="alert">{error}</p><button type="button" onClick={() => setLoadCounter(value => value + 1)}>重新读取练习</button></> : <p>正在读取练习工作区…</p>}</section>;
  const step = interaction.definition.steps.find(item => item.id === state.active_step_id) || interaction.definition.steps[0];
  const stepFiles = interaction.definition.files.filter(file => step?.file_ids.includes(file.id));
  const fileId = stepFiles.some(file => file.id === activeFileId) ? activeFileId : stepFiles[0]?.id || activeFileId || interaction.definition.files[0]?.id || "";
  const activeStep = step?.id || "";
  return <section className="practice-workspace" data-testid="practice-workspace" aria-label="动手练习工作区">
    <header className="practice-workspace-header"><div><h2>{practice.title}</h2><p>{practice.instructions}</p></div><span role="status">{readOnly ? "只读历史" : saving ? "正在保存…" : dirty ? "有未保存编辑" : "已保存"} · 修订 {revision}</span></header>
    {readOnly && <p>此练习来源当前只读，可查看文件、步骤检查与 AI 点评记录。</p>}
    <nav className="practice-step-nav" aria-label="练习步骤">{interaction.definition.steps.map((item, index) => <button type="button" key={item.id} aria-pressed={activeStep === item.id} onClick={() => {
      if (item.file_ids.length) setEditorVisited(true);
      if (readOnly) { setState(current => current ? { ...current, active_step_id: item.id } : current); return; }
      edit({ ...stateRef.current!, active_step_id: item.id }); setSelection({ fileId: "", text: "" }); setActiveFileId(item.file_ids[0] || "");
    }}>步骤 {index + 1}：{stepLabel[item.kind]}</button>)}</nav>
    {error && <div className="practice-workspace-error"><p role="alert">{error}</p>{dirty && <><button type="button" disabled={saving} onClick={() => { blocked.current = false; void save(); }}>重试保存</button><button type="button" onClick={() => void readServer()}>读取最新副本对照</button></>}</div>}
    {serverCopy && <section className="practice-server-copy" aria-label="服务器副本对照"><h3>服务器副本 · 修订 {serverCopy.revision}</h3><p>下方内容仅供对照，尚未替换你的输入。</p>{interaction.definition.files.map(file => <details key={file.id} open><summary>{file.path}</summary><pre>{serverCopy.state.files[file.id]}</pre></details>)}<button type="button" onClick={useServer}>用服务器副本替换输入</button><button type="button" onClick={() => {
      revisionRef.current = serverCopy.revision; setRevision(serverCopy.revision); savedText.current = serialize(serverCopy.state); blocked.current = false; setServerCopy(null); void save();
    }}>确认用本地输入保存</button></section>}
    <div className="practice-workspace-body"><main>
      {step && <PracticeStep step={step} response={state.responses[activeStep]} readOnly={readOnly} onChange={response => edit({ ...stateRef.current!, responses: { ...stateRef.current!.responses, [activeStep]: response } })} />}
      {editorVisited && interaction.definition.files.length > 0 && <div hidden={!stepFiles.length}><PracticeCodeEditor files={interaction.definition.files} visibleFileIds={step?.file_ids || []} values={state.files} activeFileId={fileId} onActiveFileChange={setActiveFileId} readOnly={readOnly} onChange={(id, text) => { if (stateRef.current?.files[id] !== text) edit({ ...stateRef.current!, files: { ...stateRef.current!.files, [id]: text } }); }} onSelection={(id, text) => setSelection({ fileId: id, text })} /></div>}
      <div className="practice-action-row"><button type="button" disabled={readOnly || busy} onClick={() => void action("check")}>检查当前步骤</button><button type="button" disabled={readOnly || busy} onClick={() => void action("review")}>提交 AI 点评</button><button type="button" disabled={readOnly || saving || !dirty} onClick={() => void save()}>保存工作区</button></div>
      <p className="fine-print">检查仅对照题目规则；AI 点评是独立运行记录。均不执行程序，不自动改变掌握度。</p>
      <section className="practice-check-history" aria-label="步骤检查记录"><h3>步骤检查记录</h3>{interaction.checks.length ? interaction.checks.map(check => <article key={check.id}><strong>{check.passed ? "已满足步骤规则" : "尚未满足步骤规则"}</strong><span> · {check.step_id} · 修订 {check.workspace_revision}</span><p>{check.message}</p></article>) : <p className="fine-print">尚无检查记录。</p>}</section>
    </main><aside className="practice-ai-panel" aria-label="AI 练习协作"><h3>围绕当前步骤提问</h3>
      <ActivityDiscussion activity={activity} spaceId={practice.space_id} title="练习持续讨论" watchRun={watchRun} practice />
      {activity.selected && <ReferenceContext key={activity.selected.id} sessionId={activity.selected.id} spaceId={practice.space_id} refreshKey={referenceCounter}
        disabled={readOnly || busy || !activity.canSend} onSelection={setReferenceSelection} />}
      {selection.text && <details open><summary>选中片段 · {selection.text.length} 字符</summary><pre>{selection.text}</pre></details>}
      <label>练习问题<textarea value={question} readOnly={readOnly || !activity.canSend || questionLoading} onChange={event => setQuestion(event.target.value)} placeholder="写下哪里不理解；也可先选中一段代码" maxLength={4000} /></label>
      <div className="practice-action-row"><button type="button" disabled={readOnly || busy || !activity.canSend || !referenceSelection} onClick={() => void action("explain")}>解释这一步</button><button type="button" disabled={readOnly || busy || !activity.canSend || !referenceSelection} onClick={() => void action("hint")}>给我提示</button><button type="button" disabled={readOnly || busy || !activity.canSend || !referenceSelection || !stepFiles.length} onClick={() => void action("suggest_change")}>建议修改</button></div>
      {uncertain && <div className="fine-print"><p>请求结果尚未确认；保持原输入重试会复用请求 ID。请先核对运行记录，避免重复费用。</p>{unresolvedAction.current && <button type="button" onClick={() => { unresolvedAction.current = null; setUncertain(decisionRequests.current.size > 0); setError(""); }}>已核对上次运行，允许新请求</button>}</div>}
      {runId && <InteractionRun key={runId} id={runId} openRun={openRun} onFinished={refreshRecords} />}
      <section aria-label="代码修改建议"><h3>修改建议 · 审阅后接受</h3>{interaction.proposals.length ? interaction.proposals.map(proposal => {
        const stale = proposal.base_workspace_revision !== revision || dirty;
        return <article className="practice-proposal" key={proposal.id}><p>{proposal.status === "accepted" ? "已接受" : proposal.status === "rejected" ? "已拒绝" : "待审阅"} · 基于修订 {proposal.base_workspace_revision}</p>{proposal.changes.map(change => <div key={change.file_id}><strong>{interaction.definition.files.find(file => file.id === change.file_id)?.path || change.file_id}</strong><div className="practice-diff"><section><h4>修改前</h4><pre>{change.before_text}</pre></section><section><h4>建议修改后</h4><pre>{change.text}</pre></section></div></div>)}{proposal.status === "proposed" && <>{stale && <p>此建议基线已过期或你有新编辑，不能直接接受。可拒绝后重新请求建议。</p>}<button type="button" disabled={readOnly || busy || stale} onClick={() => void decision(proposal, "accept")}>接受修改</button><button type="button" disabled={readOnly || busy} onClick={() => void decision(proposal, "reject")}>拒绝建议</button></>}</article>;
      }) : <p className="fine-print">暂无修改建议。AI 建议不会自动写入文件。</p>}</section>
    </aside></div>
    <section className="practice-review-history" aria-label="AI 点评历史"><h3>AI 点评历史</h3>{attempts.length ? attempts.slice().reverse().map(attempt => <article key={attempt.id}><span>{time(attempt.created_at)} · {attempt.status}</span><button type="button" className="quiet" onClick={() => openRun(attempt.run_id)}>查看点评运行</button>{attempt.assessment && <p>{String(attempt.assessment.findings.summary || "")}</p>}<p className="fine-print">仅评阅保存的工作区，未执行代码。</p></article>) : <p className="fine-print">暂无点评记录。</p>}</section>
  </section>;
}
