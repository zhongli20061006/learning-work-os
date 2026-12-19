import {useEffect, useLayoutEffect, useRef, useState} from "react";
import {api, ApiError} from "./api";
import {domainApi} from "./domainApi";
import {ConversationTimeline} from "./ConversationTimeline";
import {Markdown} from "./Markdown";
import {humanError} from "./ui";
import type {Draft, SessionDetail, SessionMessage} from "./domainTypes";
import type {Run} from "./types";
import {DiscussionTextarea} from "./learning/DiscussionComposer";
import {learningPlanningApi as planningApi} from "./learningPlanningApi";
import {versionToDraft, type PlanDraft, type PlanningState, type PlanningVersion} from "./learningPlanningTypes";
import {PlanningCandidatePane} from "./PlanningCandidatePane";
import {useAvailableHeight} from "./useAvailableHeight";
import "./learningPlanner.css";

interface Props {
  onBack?: () => void;
  graphId: string;
  initialSessionId?: string;
  initialVersionId?: string;
  onChanged?: () => void | Promise<void>;
  onRun?: (run: Run) => void;
  onDirtyChange?: (dirty: boolean) => void;
}

const examples = ["零基础系统入门", "期末考试速通", "面向实战与项目应用", "结合已有基础查漏补缺"];
const terminal = new Set(["succeeded", "failed", "cancelled", "interrupted"]);
const planningRun = (run: Run) => run.kind === "graph_generate" || run.kind === "chat";
const failedRun = (run: Run) => ["failed", "interrupted", "cancelled"].includes(run.status);
const runTime = (run: Run) => run.updated_at ?? run.created_at ?? "";

function runError(run: Run) {
  if (run.status === "cancelled") return "当前任务已取消。草稿仍可编辑。";
  if (run.status === "interrupted") return "当前任务中断。可调整描述后重新生成。";
  if (/MODEL_OUTPUT_INVALID|The model did not return valid structured output|The model returned an invalid object/.test(run.error || ""))
    return "AI 返回的路线格式有误，本次未生成候选路线。可调整描述后重试。";
  const message = run.error?.replace(/^AppError: /, "");
  return message && /[\u3400-\u9fff]/.test(message) ? message : "当前任务失败。可查看运行记录后重新生成。";
}

function cachedInput(key: string) {
  try {return window.sessionStorage.getItem(key);} catch {return null;}
}

function cacheInput(key: string, value: string | null) {
  try {
    if (value === null) window.sessionStorage.removeItem(key);
    else window.sessionStorage.setItem(key, value);
  } catch { /* The server remains the draft store for existing discussions. */ }
}

export function LearningPlanner(props: Props) {
  return <Planner key={JSON.stringify([props.graphId, props.initialSessionId, props.initialVersionId])} {...props} />;
}

function Planner({onBack, graphId, initialSessionId = "", initialVersionId, onChanged, onRun, onDirtyChange}: Props) {
  const measure = useAvailableHeight();
  const back = onBack && <button className="quiet" onClick={onBack}>← 返回已启用地图</button>;
  const [state, setState] = useState<PlanningState>();
  const [versions, setVersions] = useState<PlanningVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<PlanDraft>(() => versionToDraft(null));
  const [savedPlan, setSavedPlan] = useState("");
  const [manual, setManual] = useState(false);
  const [sessionId, setSessionId] = useState(initialSessionId);
  const [detail, setDetail] = useState<SessionDetail>();
  const [messages, setMessages] = useState<SessionMessage[]>([]);
  const inputKey = (id: string) => `learning-os:planner:${graphId}:${id || "new"}`;
  const [composer, setComposer] = useState(() => cachedInput(inputKey(initialSessionId)) ?? "");
  const [remoteDraft, setRemoteDraft] = useState<Draft>();
  const [error, setError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [draftError, setDraftError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [controlling, setControlling] = useState(false);
  const [runOverride, setRunOverride] = useState<Run>();
  const [loadCounter, setLoadCounter] = useState(0);
  const [discussionCounter, setDiscussionCounter] = useState(0);
  const mounted = useRef(false);
  const sessionRef = useRef(initialSessionId);
  const composerRef = useRef(composer);
  const composerEdits = useRef(0);
  const inFlight = useRef(false);
  const editCounter = useRef(0);
  const drafts = useRef(new Map<string, Draft>());
  const editedInputs = useRef(new Set<string>());
  const draftFlights = useRef(new Map<string, Promise<Draft>>());
  const requestIds = useRef(new Map<string, string>());
  const pendingSend = useRef<{sessionId: string; revision: number; candidateId: string | null;
    content: string; requestId: string; draftRevision?: number; inputRevision: number}>(undefined);
  const scrollRef = useRef<HTMLDivElement>(null);
  const following = useRef(true);

  const dirty = Boolean(savedPlan) && JSON.stringify(draft) !== savedPlan;
  const composerDirty = composer !== (remoteDraft?.content ?? "");
  const currentId = state?.workspace?.session_id;
  const bound = state?.sessions.find(item => item.session.id === sessionId)?.session;
  const belongs = Boolean(bound);
  const foreign = Boolean(state && sessionId && !belongs);
  const historical = Boolean(belongs && currentId !== sessionId);
  const displayedSession = detail?.session.id === sessionId ? detail.session : bound;
  const closed = Boolean(displayedSession && displayedSession.lifecycle_state && displayedSession.lifecycle_state !== "active");
  const readOnly = foreign || historical || closed || Boolean(displayedSession && displayedSession.status !== "active");
  const canEdit = Boolean(state) && !readOnly;
  const completePlan = Boolean(draft.goal.trim() && draft.nodes.length &&
    draft.nodes.every(node => node.title.trim() && node.objective.trim()));
  const currentRuns = (detail?.session.id === sessionId ? detail.runs : []).filter(planningRun);
  const runMap = new Map(currentRuns.map(run => [run.id, run]));
  if (runOverride && (runOverride.session_id === sessionId || !runOverride.session_id)) {
    const known = runMap.get(runOverride.id);
    if (!known || (!terminal.has(known.status) && (terminal.has(runOverride.status) ||
        runOverride.cancel_requested || runTime(runOverride) >= runTime(known)))) runMap.set(runOverride.id, runOverride);
  }
  const activeRuns = [...runMap.values()].sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
  const pending = activeRuns.find(run => !terminal.has(run.status));
  const latestCandidateRun = activeRuns.find(run => run.kind === "graph_generate" && run.status === "succeeded" &&
    typeof run.result?.planning_revision === "number");
  const last = activeRuns[0];
  const lastFailure = last && failedRun(last) ? last : undefined;
  const comparedRun = activeRuns.find(run => run.kind === "graph_generate" && run.result?.graph_version_id === selectedId);
  const sourceVersionId = comparedRun?.input_data?.candidate_version_id;
  const baseline = versions.find(version => version.id === sourceVersionId) ?? state?.active_version ?? null;
  const visibleVersions = state?.candidate && !versions.some(version => version.id === state.candidate!.id)
    ? [state.candidate, ...versions] : versions;
  const current = (id: string) => mounted.current && sessionRef.current === id;

  function requestId(operation: string, body: unknown) {
    const key = JSON.stringify([operation, body]);
    let id = requestIds.current.get(key);
    if (!id) {id = crypto.randomUUID(); requestIds.current.set(key, id);}
    return id;
  }

  function displayInput(text: string) {
    composerRef.current = text;
    setComposer(text);
  }

  function editInput(text: string) {
    composerEdits.current++;
    editedInputs.current.add(sessionRef.current);
    cacheInput(inputKey(sessionRef.current), text);
    displayInput(text);
  }

  function showSession(id: string, carry?: string) {
    if (sessionRef.current === id) return;
    sessionRef.current = id;
    following.current = true;
    setSessionId(id); setDetail(undefined); setMessages([]); setRemoteDraft(undefined); setRunOverride(undefined);
    setDetailError(""); setDraftError("");
    if (carry !== undefined) cacheInput(inputKey(id), carry);
    displayInput(carry ?? cachedInput(inputKey(id)) ?? "");
  }

  function adoptPlan(version: PlanningVersion | null) {
    editCounter.current++;
    const next = versionToDraft(version);
    setSelectedId(version?.id ?? null);
    setDraft(next);
    setSavedPlan(JSON.stringify(next));
    setManual(false);
  }

  async function reload(replaceDraft = false, signal?: AbortSignal) {
    const counter = editCounter.current;
    const [next, allVersions] = await Promise.all([planningApi.get(graphId, signal), domainApi.graphVersions(graphId, signal)]);
    if (!mounted.current || signal?.aborted) return;
    setState(next); setVersions(allVersions as PlanningVersion[]);
    if (replaceDraft && editCounter.current === counter) adoptPlan(next.candidate);
    if (!sessionRef.current && next.session?.id) showSession(next.session.id, cachedInput(inputKey("")) ?? undefined);
    return next;
  }

  async function readDiscussion(id: string, signal?: AbortSignal) {
    const [next, rows] = await Promise.all([domainApi.session(id, signal), domainApi.messages(id, signal)]);
    if (!current(id) || signal?.aborted) return;
    setDetail(next); setMessages(rows); setDetailError("");
    return next;
  }

  function acceptDraft(id: string, next: Draft) {
    const previous = drafts.current.get(id);
    if (previous && next.revision < previous.revision) return previous;
    drafts.current.set(id, next);
    if (current(id)) setRemoteDraft(next);
    return next;
  }

  async function readDraft(id: string, signal?: AbortSignal) {
    const draft = await domainApi.draft(id, "message_composer", "default", signal);
    if (!current(id) || signal?.aborted) return;
    return acceptDraft(id, draft);
  }

  useEffect(() => {
    mounted.current = true;
    return () => {mounted.current = false;};
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([planningApi.get(graphId, controller.signal), domainApi.graphVersions(graphId, controller.signal)])
      .then(([value, allVersions]) => {
        if (!mounted.current || controller.signal.aborted) return;
        setState(value); setVersions(allVersions as PlanningVersion[]); setError("");
        const version = initialVersionId
          ? (allVersions as PlanningVersion[]).find(item => item.id === initialVersionId) ?? null : value.candidate;
        adoptPlan(version);
        if (initialVersionId && !version) setNotice("原候选版本已不可读。可通过版本下拉框明确选择其他路线。");
        if (value.session?.id && !sessionRef.current) showSession(value.session.id, cachedInput(inputKey("")) ?? undefined);
      }).catch(reason => {if (mounted.current && !controller.signal.aborted) setError(humanError(reason));});
    return () => controller.abort();
  }, [graphId, initialVersionId, loadCounter]);

  useEffect(() => {
    if (!sessionId || !belongs) return;
    const controller = new AbortController();
    const inputRevision = composerEdits.current;
    void readDiscussion(sessionId, controller.signal).catch(reason => {
      if (current(sessionId) && !controller.signal.aborted) setDetailError(humanError(reason));
    });
    void readDraft(sessionId, controller.signal).then(next => {
      if (!next || composerEdits.current !== inputRevision) return;
      const key = inputKey(sessionId);
      const cached = cachedInput(key);
      if (cached === next.content) cacheInput(key, null);
      displayInput(cached ?? next.content);
    }).catch(reason => {
      if (current(sessionId) && !controller.signal.aborted) setDetailError(humanError(reason));
    });
    return () => controller.abort();
  }, [sessionId, belongs, discussionCounter]);

  async function saveInput(id: string, content: string) {
    const preceding = draftFlights.current.get(id);
    if (preceding) await preceding;
    const existing = drafts.current.get(id) ?? await readDraft(id);
    if (!existing || !current(id)) return existing;
    if (existing.content === content) return existing;
    const operation = domainApi.saveDraft(id, "message_composer", "default", content, existing.revision);
    draftFlights.current.set(id, operation);
    try {
      const next = acceptDraft(id, await operation);
      if (cachedInput(inputKey(id)) === next.content) cacheInput(inputKey(id), null);
      if (current(id)) setDraftError("");
      return next;
    } finally {
      if (draftFlights.current.get(id) === operation) draftFlights.current.delete(id);
    }
  }

  useEffect(() => {
    if (!canEdit || busy || !sessionId || !remoteDraft || !composerDirty || !editedInputs.current.has(sessionId)) return;
    const timer = window.setTimeout(() => {
      void saveInput(sessionId, composerRef.current).catch(reason => {
        if (current(sessionId)) setDraftError(`草稿暂未同步，当前输入已保留。${humanError(reason)}`);
      });
    }, 650);
    return () => window.clearTimeout(timer);
  }, [canEdit, busy, sessionId, remoteDraft, composerDirty, composer]);

  useEffect(() => {
    onDirtyChange?.(dirty || composerDirty || busy);
    const protect = (event: BeforeUnloadEvent) => {
      if (dirty || composerDirty || busy) event.preventDefault();
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [dirty, composerDirty, busy, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);

  const lastMessage = messages.at(-1)?.id;
  useLayoutEffect(() => {
    const stream = scrollRef.current;
    if (stream && following.current && lastMessage)
      stream.scrollTo({top: stream.scrollHeight, behavior: "smooth"});
  }, [lastMessage]);

  async function displayRun(run: Run, id: string) {
    if (!current(id)) return;
    setRunOverride(run);
    await readDiscussion(id);
  }

  useEffect(() => {
    const revision = state?.workspace?.revision;
    const appliedRevision = latestCandidateRun?.result.planning_revision;
    if (sessionId !== currentId || revision === undefined || typeof appliedRevision !== "number" || appliedRevision <= revision) return;
    const controller = new AbortController();
    void reload(!dirty, controller.signal).then(next => {
      if (next && current(sessionId) && !controller.signal.aborted)
        setNotice(dirty ? "新候选已保存。可从版本下拉框查看，本地修改仍保留。" : "候选已更新，请预览后确认启用。");
    }).catch(reason => {
      if (current(sessionId) && !controller.signal.aborted) setDetailError(`候选已保存，可刷新状态后查看。${humanError(reason)}`);
    });
    return () => controller.abort();
  }, [sessionId, currentId, latestCandidateRun?.id, state?.workspace?.revision, dirty]);

  useEffect(() => {
    if (!belongs || !pending || !sessionId) return;
    let cancelled = false;
    let fetching = false;
    const timer = window.setInterval(async () => {
      if (fetching) return;
      fetching = true;
      try {
        const run = await api.run(pending.id);
        if (!cancelled && current(sessionId)) await displayRun(run, sessionId);
      } catch (reason) {
        if (!cancelled && current(sessionId)) setDetailError(`任务状态暂时无法读取。${humanError(reason)}`);
      } finally {fetching = false;}
    }, 1100);
    return () => {cancelled = true; window.clearInterval(timer);};
  }, [belongs, pending?.id, sessionId, dirty]);

  async function perform(action: () => Promise<void>) {
    if (inFlight.current || !mounted.current) return;
    inFlight.current = true;
    setBusy(true); setError(""); setNotice("");
    try {await action();} catch (reason) {if (mounted.current) setError(humanError(reason));}
    finally {
      inFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  async function begin(newSession: boolean, carry?: string) {
    const revision = state?.workspace?.revision ?? 0;
    const next = await planningApi.start(graphId, revision, requestId("start", [revision, newSession]), newSession);
    if (!mounted.current || !next.session || !next.workspace) return;
    setState(next); adoptPlan(next.candidate);
    showSession(next.session.id, carry === undefined ? undefined : composerRef.current);
    if (carry !== undefined) {
      if (editedInputs.current.delete("")) editedInputs.current.add(next.session.id);
      cacheInput(inputKey(""), null);
    }
    return next;
  }

  async function saveRoute(currentState: PlanningState) {
    if (!currentState.workspace) return;
    const revision = currentState.workspace.revision;
    const counter = editCounter.current;
    const cleaned = {...draft, nodes: draft.nodes.map(node => ({...node, knowledge_points:
      node.knowledge_points.map(point => point.trim()).filter(Boolean)}))};
    const next = await planningApi.save(graphId, revision, selectedId, requestId("save", [revision, selectedId, cleaned]), cleaned);
    if (!mounted.current) return;
    setState(next);
    if (editCounter.current === counter) adoptPlan(next.candidate);
    return next;
  }

  async function send(text = composerRef.current) {
    const feedback = text.trim();
    if (!state || readOnly || pending || !feedback) return;
    const inputRevision = composerEdits.current;
    const previous = pendingSend.current;
    let request = previous;
    if (previous && (previous.sessionId !== sessionRef.current || previous.content !== feedback))
      throw new Error("上次提交结果尚待确认，请先使用原描述确认提交。");
    if (!request) {
      let value = state;
      let id = sessionRef.current;
      let candidateId = selectedId;
      if (!value.workspace) {
        const started = await begin(false, composerRef.current);
        if (!started) return;
        value = started; id = started.session!.id; candidateId = started.candidate?.id ?? null;
      } else if (!detail && !await readDiscussion(id)) return;
      if (!current(id) || id !== value.workspace?.session_id) return;
      if (dirty) {
        if (!completePlan) throw new Error("请先补全手工候选的目标和节点，或放弃未保存的修改后再发送。");
        const saved = await saveRoute(value);
        if (!saved || !current(id)) return;
        value = saved; candidateId = saved.candidate?.id ?? null;
      }
      const preceding = draftFlights.current.get(id);
      if (preceding) await preceding;
      const serverDraft = drafts.current.get(id) ?? await readDraft(id);
      if (!current(id)) return;
      const safeToClear = composerEdits.current === inputRevision && (composerRef.current === text || !composerRef.current.trim());
      request = {sessionId: id, revision: value.workspace!.revision, candidateId, content: feedback,
        requestId: crypto.randomUUID(), draftRevision: safeToClear ? serverDraft?.revision : undefined, inputRevision};
      pendingSend.current = request;
    }
    const id = request.sessionId;
    if (!current(id)) return;
    let run: Run;
    try {
      run = await planningApi.generate(graphId, request.revision, request.candidateId, request.content, request.requestId,
        {record_in_discussion: true, expected_draft_revision: request.draftRevision});
    } catch (reason) {
      if (reason instanceof ApiError && reason.status < 500 && reason.code !== "INVALID_RESPONSE") pendingSend.current = undefined;
      throw reason;
    }
    pendingSend.current = undefined;
    if (!current(id)) return;
    setRunOverride(run); onRun?.(run);
    try {
      await readDiscussion(id);
      const saved = await readDraft(id);
      if (saved && current(id) && composerEdits.current === request.inputRevision) {
        cacheInput(inputKey(id), null);
        displayInput(saved.content);
      }
    } catch (reason) {
      if (current(id)) setDetailError(`路线任务已提交。可重试读取讨论。${humanError(reason)}`);
    }
  }

  async function controlRun(cancel: boolean) {
    if (controlling || !sessionId || !belongs || readOnly) return;
    setControlling(true); setDetailError(""); setError("");
    const id = sessionId;
    try {
      if (pending) {
        const run = cancel ? await api.cancel(pending.id) : await api.run(pending.id).catch(async () =>
          (await readDiscussion(id))?.runs.find(item => item.id === pending.id));
        if (!run) {
          if (current(id)) setRunOverride(undefined);
          return;
        }
        await displayRun(run, id);
        if (!cancel && current(id) && !terminal.has(run.status))
          setNotice("已同步服务端状态。任务仍在进行，可继续编辑输入或取消任务。");
      } else {
        const next = await readDiscussion(id);
        if (current(id)) {
          setRunOverride(undefined);
          if (!next?.runs.some(run => planningRun(run) && !terminal.has(run.status))) setNotice("已同步当前讨论状态。");
        }
      }
    } catch (reason) {if (current(id)) setDetailError(humanError(reason));}
    finally {if (mounted.current) setControlling(false);}
  }

  function preview(id: string) {
    if (dirty && !window.confirm("本地候选尚未保存。放弃修改并预览所选版本？")) return;
    adoptPlan(visibleVersions.find(version => version.id === id) ?? null);
  }

  function switchDiscussion(id: string) {
    if (composerDirty && !window.confirm("当前输入尚未同步。仍要切换讨论？")) return;
    showSession(id);
  }

  async function decide(decision: "confirm" | "reject") {
    if (!state?.workspace || !selectedId) return;
    if (decision === "confirm" && !window.confirm("确认启用这份候选路线？旧版本和学习记录会保留。")) return;
    const counter = editCounter.current;
    const value = await planningApi.decide(graphId, state.workspace.revision, selectedId, state.workspace.base_active_version_id, decision);
    if (!mounted.current) return;
    setState(value);
    if (editCounter.current === counter) adoptPlan(value.candidate);
    await reload();
    if (!mounted.current) return;
    if (decision === "confirm") await onChanged?.();
    if (mounted.current) setNotice(decision === "confirm" ? "候选路线已确认启用。" : "候选已拒绝，历史仍可查看。");
  }

  if (!state) return <section className="learning-planner" aria-label="路线共创">
    {back}<h2>路线共创</h2>
    {error ? <><p role="alert">{error}</p><button onClick={() => {setError(""); setLoadCounter(value => value + 1);}}>重试读取</button></> : <p role="status">正在读取规划状态…</p>}
  </section>;

  const maySend = canEdit && !busy && !pending;
  const unresolved = pendingSend.current;
  const retryText = typeof lastFailure?.input_data?.feedback === "string" ? lastFailure.input_data.feedback :
    [...messages].reverse().find(message => message.role === "user" && message.run_id === lastFailure?.id)?.content || "";

  return <section className="learning-planner" aria-label="路线共创">
    <header className="planner-heading">
      {back}<h2>路线共创</h2>
      <div className="button-row">
        <button className="planner-preview-jump" onClick={event => {
          const candidate = event.currentTarget.closest(".learning-planner")?.querySelector<HTMLElement>(".planner-candidate");
          if (candidate) { candidate.tabIndex = -1; candidate.focus(); candidate.scrollIntoView({block: "start"}); }
        }}>查看预览</button>
        <button className="quiet" disabled={busy} onClick={() => void perform(async () => {
          await reload(!dirty && selectedId === (state.workspace?.candidate_version_id ?? null));
          if (sessionId && belongs) setDiscussionCounter(value => value + 1);
        })}>刷新状态（保留编辑）</button>
        {state.workspace && displayedSession?.status !== "completed" && <button className="quiet" disabled={busy || Boolean(pending)} onClick={() => void perform(async () => {
          if ((dirty || composerDirty) && !window.confirm("当前有未同步的修改。仍要开始新一轮讨论？")) return;
          await begin(true); await reload();
        })}>开始新一轮讨论</button>}
      </div>
    </header>
    {error && <p className="planner-error" role="alert">{error}</p>}
    {notice && <p className="planner-notice" role="status">{notice}</p>}
    <div className="planner-columns" ref={measure}>
      <section className="planner-discussion" aria-label="路线讨论">
        <header className="planner-discussion-heading">
          {state.sessions.length > 0 ? <label>讨论记录
            <select aria-label="规划讨论记录" value={belongs ? sessionId : ""} disabled={busy}
              onChange={event => switchDiscussion(event.target.value)}>
              {!belongs && <option value="" disabled>选择本图讨论</option>}
              {state.sessions.map(({session}) => <option key={session.id} value={session.id}>
                {session.title} · {session.id === currentId ? "当前" : "历史"}
              </option>)}
            </select>
          </label> : <h3>路线讨论</h3>}
        </header>
        {foreign && <div className="planner-discussion-access">
          <p role="alert">请求的讨论不属于当前路线。请选择本图讨论。</p>
          {currentId && <button onClick={() => switchDiscussion(currentId)}>切回当前路线讨论</button>}
        </div>}
        {historical && <div className="planner-discussion-access">
          <p>正在只读查看历史讨论。</p>
          {currentId && <button disabled={busy} onClick={() => switchDiscussion(currentId)}>切回当前可编辑讨论</button>}
        </div>}
        {closed && !historical && <p className="planner-discussion-access">此讨论已关闭，仅供回看。</p>}
        {displayedSession?.status === "paused" && !historical && !closed && <div className="planner-discussion-access">
          <p>当前讨论已暂停。</p>
          <button disabled={busy} onClick={() => void perform(async () => {
            const resumed = await domainApi.resumeSession(displayedSession);
            if (current(sessionId)) {setDetail(resumed); await reload();}
          })}>继续当前讨论</button>
        </div>}
        {displayedSession?.status === "completed" && !historical && !closed && <div className="planner-discussion-access">
          <p>当前讨论已完成。</p>
          <button disabled={busy} onClick={() => void perform(async () => {await begin(true); await reload();})}>开始新一轮讨论</button>
        </div>}
        {detailError && <div className="planner-discussion-access">
          <p role="alert">{detailError}</p>
          <button onClick={() => {setDetailError(""); setDiscussionCounter(value => value + 1);}}>重试读取</button>
        </div>}
        <div className="conversation-shell planner-conversation">
          <ConversationTimeline messages={messages} scrollRef={scrollRef} />
          <div className="planner-messages" ref={scrollRef} aria-live="polite" onScroll={event => {
            const stream = event.currentTarget;
            following.current = stream.scrollHeight - stream.clientHeight - stream.scrollTop < 60;
          }}>
            {messages.map(message => <article key={message.id} data-message-id={message.id} className={`message ${message.role}`}>
              <strong>{message.role === "user" ? "你" : "AI"}</strong><Markdown>{message.content}</Markdown>
            </article>)}
            {!readOnly && !draft.nodes.length && !draft.goal.trim() && <div className="planner-welcome">
              <h3>你想学什么？</h3>
              <p>说说你的目标、已有基础和时间，或选一种学习方向。</p>
              <div className="planner-examples">{examples.map(example => <button className="quiet" key={example} disabled={!maySend}
                onClick={() => {editInput(example); void perform(() => send(example));}}>{example}</button>)}</div>
            </div>}
          </div>
        </div>
        <div className="planner-composer">
          {pending && <div className="planner-run-state">
            <p role="status">{pending.cancel_requested ? "正在取消当前任务…" : pending.status === "queued" ? "AI 任务已排队" : "AI 正在处理"}</p>
            <progress aria-label="当前路线任务进度" />
            {!readOnly && <div className="button-row">
              <button disabled={controlling || pending.cancel_requested} onClick={() => void controlRun(true)}>取消当前任务</button>
              <button disabled={controlling} onClick={() => void controlRun(false)}>重置状态</button>
            </div>}
          </div>}
          {lastFailure && <div className="planner-run-state">
            <p role="alert">{runError(lastFailure)}</p>
            {!readOnly && <button disabled={!maySend || !(composer.trim() || retryText)}
              onClick={() => {
                const text = composerRef.current.trim() ? composerRef.current : retryText;
                editInput(text); void perform(() => send(text));
              }}>重新生成</button>}
          </div>}
          {unresolved && !busy && <button disabled={readOnly} onClick={() => void perform(() => send(unresolved.content))}>确认原提交</button>}
          {draftError && <p role="alert">{draftError}</p>}
          <form className="discussion-capsule" onSubmit={event => {event.preventDefault(); if (maySend) void perform(() => send());}}>
            <DiscussionTextarea aria-label="路线讨论输入" placeholder="告诉 AI 你的学习目标或修改意见" maxLength={20000}
              value={composer} disabled={readOnly} onChange={event => editInput(event.target.value)}
              onEnter={() => {if (maySend) void perform(() => send());}} />
            <button type="submit" className="discussion-send" aria-label="发送" title="发送" disabled={!maySend || !composer.trim()}>
              <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 19V5m-6 6 6-6 6 6" />
              </svg>
            </button>
          </form>
        </div>
      </section>
      <PlanningCandidatePane versions={visibleVersions} selectedId={selectedId} currentId={state.workspace?.candidate_version_id}
        baseline={baseline} active={state.active_version} draft={draft} dirty={dirty} expanded={manual} editable={canEdit}
        busy={busy || Boolean(pending)} canSave={completePlan && Boolean(state.workspace)}
        onSelect={preview} onEdit={next => {editCounter.current++; setDraft(next);}}
        onOpenEditor={() => void perform(async () => {
          if (!state.workspace && !await begin(false, composerRef.current)) return;
          adoptPlan(null);
          setManual(true);
        })}
        onSave={() => void perform(async () => {
          if (await saveRoute(state)) {await reload(); setNotice("已保存新候选，请预览后确认启用。");}
        })}
        onDiscard={() => {setDraft(JSON.parse(savedPlan) as PlanDraft); editCounter.current++;}}
        onDecide={decision => void perform(() => decide(decision))} />
    </div>
  </section>;
}
