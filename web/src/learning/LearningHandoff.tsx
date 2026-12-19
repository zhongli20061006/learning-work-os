import {useEffect, useId, useRef, useState, type ReactNode} from "react";
import {ApiError} from "../api";
import {humanError, time} from "../ui";
import type {ActivityState} from "./activityApi";
import {
  handoffApi, type AdoptHandoff, type GenerateHandoff, type HandoffPreview, type HandoffResult,
  type HandoffSections, type HandoffSelection, type HandoffSourceKind, type HandoffSourceRef,
  type HandoffSources, type HandoffTarget, type TransferCandidates, type TransferInput,
} from "./handoffApi";
import "./learningHandoff.css";

const groups: Record<HandoffSourceKind, string> = {
  message: "讨论消息", note: "笔记", attempt: "练习记录", step_check: "分步练习结果", assessment: "已确认评阅", file: "已保存的练习文件",
};
const sourceGroups = Object.keys(groups) as HandoffSourceKind[];
const sections: Record<keyof HandoffSections, string> = {
  observed_actions: "已做内容", supported_findings: "有依据的结果", unresolved_questions: "困难与未解问题",
  relevant_foundations: "可沿用的基础", suggested_first_check: "建议先核对",
};
const sectionKeys = Object.keys(sections) as (keyof HandoffSections)[];
const sourceKey = (source: HandoffSourceRef) => `${source.kind}:${source.id}${source.file_id ? `:${source.file_id}` : ""}`;
const terminal = new Set(["succeeded", "failed", "interrupted", "cancelled"]);
const statusLabels: Record<string, string> = {
  queued: "等待整理", running: "整理中", succeeded: "待查看", failed: "整理失败", interrupted: "已中断", cancelled: "已取消",
};

type Write = {kind: "generate"; body: GenerateHandoff} | {kind: "adopt"; body: AdoptHandoff} | {kind: "transfer"; body: TransferInput};
const retryText: Record<Write["kind"], string> = {
  generate: "确认原生成请求", adopt: "确认原开启讨论请求", transfer: "确认原跨版继续请求",
};

export function LearningHandoff({spaceId, target, preferredSessionId, activity, blocked, beforeSwitch, onApply, onBlockingChange, onRefreshActivity,
  renderActions, onPanelOpen}: {
  spaceId: string; target: HandoffTarget; preferredSessionId?: string; activity?: ActivityState;
  blocked: boolean; beforeSwitch: () => boolean; onApply: (result: ActivityState) => void;
  onBlockingChange: (blocking: boolean) => void;
  onRefreshActivity: () => void;
  renderActions?: (actions: ReactNode) => ReactNode;
  onPanelOpen?: () => void;
}) {
  const titleId = useId();
  const [mode, setMode] = useState<"handoff" | "transfer">();
  const [lookup, setLookup] = useState<HandoffSources>();
  const [transfer, setTransfer] = useState<TransferCandidates>();
  const [sourceId, setSourceId] = useState("");
  const [selected, setSelected] = useState(new Set<string>());
  const [selectedTransfer, setSelectedTransfer] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [reading, setReading] = useState(false);
  const [preview, setPreview] = useState<{selection: HandoffSelection; value: HandoffPreview}>();
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<HandoffResult>();
  const [summary, setSummary] = useState<HandoffSections>();
  const [reloadRun, setReloadRun] = useState(0);
  const [readRunError, setReadRunError] = useState("");
  const [pending, setPending] = useState<Write>();
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const busy = useRef(false);
  const previewRead = useRef<AbortController>(null);
  const versionId = target.graph_version_id, nodeId = target.node_id, revisionId = target.node_revision_id;

  useEffect(() => () => previewRead.current?.abort(), []);
  useEffect(() => {
    if (!mode) return;
    const controller = new AbortController();
    const exactTarget = {kind: "node" as const, graph_version_id: versionId, node_id: nodeId, node_revision_id: revisionId};
    setReading(true);
    const read = async () => {
      if (mode === "transfer") {
        const value = await handoffApi.transferCandidates(spaceId, exactTarget, controller.signal);
        if (!controller.signal.aborted) setTransfer(value);
      } else {
        const value = await handoffApi.sources(spaceId, exactTarget, sourceId, controller.signal);
        if (controller.signal.aborted) return;
        setLookup(value);
        if (!sourceId && preferredSessionId && value.sessions.some(session => session.id === preferredSessionId)) {
          setSourceId(preferredSessionId);
        } else {
          setSelected(new Set(value.sources.filter(item => item.ref.kind === "message").map(item => sourceKey(item.ref))));
        }
      }
    };
    void read().catch(failure => {if (!controller.signal.aborted) setError(humanError(failure));})
      .finally(() => {if (!controller.signal.aborted) setReading(false);});
    return () => controller.abort();
  }, [mode, spaceId, versionId, nodeId, revisionId, sourceId, refresh, preferredSessionId]);

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const read = async () => {
      try {
        const value = await handoffApi.result(spaceId, runId, controller.signal);
        if (controller.signal.aborted) return;
        setRun(value); setReadRunError("");
        if (value.sections) setSummary(previous => previous || value.sections);
        else if (value.status === "succeeded") setReadRunError("服务暂未返回小结内容。");
        if (!terminal.has(value.status)) timer = window.setTimeout(() => void read(), 1400);
      } catch (failure) {
        if (!controller.signal.aborted) setReadRunError(humanError(failure));
      }
    };
    void read();
    return () => {controller.abort(); window.clearTimeout(timer);};
  }, [spaceId, runId, reloadRun]);

  useEffect(() => {
    onBlockingChange(Boolean(pending));
    if (!pending) return;
    const protect = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", protect);
    return () => {window.removeEventListener("beforeunload", protect); onBlockingChange(false);};
  }, [pending, onBlockingChange]);

  const clearRun = () => {setPreview(undefined); setRunId(""); setRun(undefined); setSummary(undefined); setReadRunError("");};
  const returnToSources = () => {clearRun(); setRefresh(value => value + 1);};
  const open = (next: typeof mode) => {
    if (pending || busy.current) return;
    setMode(next); setNotice(""); setError("");
    if (next) onPanelOpen?.();
  };
  const reviewSources = async () => {
    const original = lookup?.sessions.find(item => item.id === sourceId);
    const sources = lookup?.sources.filter(item => selected.has(sourceKey(item.ref))).map(item => item.ref);
    if (!original || !sources?.length || busy.current || previewRead.current || pending || runId) return;
    const controller = new AbortController();
    previewRead.current = controller;
    const selection = {target, source_session_id: original.id, expected_source_revision: original.revision, sources};
    setReading(true); setError(""); setPreview(undefined);
    try {
      const value = await handoffApi.preview(spaceId, selection, controller.signal);
      if (!controller.signal.aborted) setPreview({selection, value});
    } catch (failure) {
      if (!controller.signal.aborted) setError(humanError(failure));
    } finally {
      previewRead.current = null;
      if (!controller.signal.aborted) setReading(false);
    }
  };
  const submit = async (write: Write) => {
    if (busy.current || blocked) return;
    busy.current = true; setWriting(true); setPending(write); setError("");
    try {
      if (write.kind === "generate") {
        const result = await handoffApi.generate(spaceId, write.body);
        setRunId(result.id); setRun(result);
      } else {
        const result = write.kind === "adopt" ? await handoffApi.adopt(spaceId, write.body) : await handoffApi.transfer(spaceId, write.body);
        if (!result.session) throw new Error("未收到已确认的讨论。");
        onApply(result);
        setNotice(result.current_session_id !== result.session.id ? "原操作已确认。这条讨论现可在历史中查看。" :
          write.kind === "adopt" ? "已采用交接小结并开启新讨论。" : "已在新版继续原讨论。旧版记录仍可查看。");
        clearRun(); setMode(undefined);
      }
      setPending(undefined);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500 && failure.code !== "INVALID_RESPONSE") {
        setPending(undefined);
        if (write.kind === "generate") setPreview(undefined);
        if (write.kind === "adopt" && failure.code === "ACTIVITY_CONFLICT") onRefreshActivity();
        setError(humanError(failure));
      } else {
        setError(`操作结果尚未确认。请用原请求确认结果。${humanError(failure)}`);
      }
    } finally {busy.current = false; setWriting(false);}
  };

  const running = Boolean(runId && !terminal.has(run?.status || ""));
  const frozen = Boolean(pending || runId);
  const choicesLocked = reading || frozen;
  const candidate = transfer?.discussions.find(item => item.session_id === selectedTransfer);
  const editFinding = (section: keyof HandoffSections, index: number, text?: string) => {
    setSummary(previous => previous && {...previous, [section]: text === undefined
      ? previous[section].filter((_, i) => i !== index)
      : previous[section].map((finding, i) => i === index ? {...finding, text} : finding)});
  };
  const adopt = () => {
    if (!summary || !runId || run?.adopted_session_id || !activity?.legal_actions.includes("new_round") || pending || blocked || !beforeSwitch()) return;
    const cleaned = {...summary};
    for (const section of sectionKeys) cleaned[section] = summary[section].filter(item => item.text.trim())
      .map(item => ({...item, text: item.text.trim()}));
    if (!sectionKeys.some(section => cleaned[section].length > 0)) return;
    void submit({kind: "adopt", body: {target, mode: "new_round", expected_activity_revision: activity.revision,
      request_id: crypto.randomUUID(), handoff: {run_id: runId, sections: cleaned}}});
  };

  const actions = <div className="row-actions">
      <button type="button" disabled={Boolean(pending) || reading} onClick={() => open("handoff")}>带着已有进度继续</button>
      <button type="button" disabled={Boolean(pending) || reading} onClick={() => open("transfer")}>继续旧路线讨论</button>
    </div>;
  return <div className="learning-handoff">
    {renderActions ? renderActions(actions) : actions}
    {notice && <p role="status">{notice}</p>}
    {mode && <section aria-labelledby={titleId} className="learning-handoff-panel">
      <div className="row-actions">
        <h4 id={titleId}>{mode === "handoff" ? "学习交接" : "在新版继续同一能力讨论"}</h4>
        <button type="button" disabled={Boolean(pending) || reading} onClick={() => open(undefined)}>收起</button>
      </div>
      {reading && <p role="status">正在核对来源…</p>}
      {error && <p role="alert">{error}</p>}
      {pending && <button type="button" disabled={writing || blocked} onClick={() => void submit(pending)}>
        {writing ? "正在提交…" : retryText[pending.kind]}
      </button>}
      {mode === "handoff" && <>
        {!runId && Boolean(lookup?.handoffs?.length) && <label>已有交接小结<select value="" disabled={choicesLocked}
          onChange={event => {
            const prior = lookup?.handoffs?.find(item => item.id === event.target.value);
            if (!prior) return;
            clearRun(); setRunId(prior.id); setRun(prior); setError("");
          }}>
          <option value="">查看已有小结</option>
          {lookup?.handoffs?.map(item => <option key={item.id} value={item.id}>
            {time(item.created_at)} · {statusLabels[item.status] || item.status}
          </option>)}
        </select></label>}
        <label>原讨论<select value={sourceId} disabled={choicesLocked || !lookup} onChange={event => {
          setSourceId(event.target.value); setSelected(new Set()); setPreview(undefined); setError("");
          setLookup(previous => previous && {...previous, sources: []});
        }}>
          <option value="">选择要整理的原讨论</option>
          {lookup?.sessions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select></label>
        {!reading && lookup?.sessions.length === 0 && <p>当前空间没有可交接的讨论。</p>}
        {sourceId && lookup && !runId && <div className="learning-handoff-sources">
          {sourceGroups.map(kind => {
            const sources = lookup.sources.filter(item => item.ref.kind === kind);
            return sources.length ? <fieldset key={kind} disabled={choicesLocked}>
              <legend>{groups[kind]}</legend>
              {sources.map(item => {
                const key = sourceKey(item.ref);
                return <label key={key}><input type="checkbox" checked={selected.has(key)} onChange={event => {
                  const checked = event.target.checked;
                  setSelected(previous => {
                    const next = new Set(previous);
                    if (checked) next.add(key); else next.delete(key);
                    return next;
                  });
                  setPreview(undefined);
                }} />{item.label}</label>;
              })}
            </fieldset> : null;
          })}
          <div className="row-actions">
            <button type="button" onClick={() => void reviewSources()} disabled={choicesLocked || !selected.size}>预览交接来源</button>
            {error && !pending && <button type="button" disabled={reading} onClick={() => {
              setError(""); setPreview(undefined); setRefresh(value => value + 1);
            }}>重新读取来源</button>}
          </div>
        </div>}
        {preview && !runId && <div>
          <p>从「{preview.value.old_goal}」交接到「{preview.value.new_goal}」。确认后，以下所选内容将发给当前配置的模型，可能产生用量。</p>
          <ul className="learning-handoff-preview">{preview.value.sources.map(item => <li key={item.source_id}>
            <strong>{item.label}</strong><p className="pre-wrap">{item.text}</p>
          </li>)}</ul>
          <button type="button" disabled={Boolean(pending) || blocked || reading} onClick={() => void submit({kind: "generate", body: {
            ...preview.selection, preview_token: preview.value.preview_token, request_id: crypto.randomUUID(),
          }})}>发送所选内容并生成小结</button>
        </div>}
        {running && !readRunError && <p role="status">正在整理交接小结…</p>}
        {readRunError && <><p role="alert">读取交接小结失败。{readRunError}</p>
          <button type="button" onClick={() => setReloadRun(value => value + 1)}>重新查看小结</button>
          <button type="button" onClick={returnToSources}>返回选择来源</button></>}
        {run && terminal.has(run.status) && run.status !== "succeeded" && <><p role="alert">交接小结未生成。{run.error}</p>
          <button type="button" onClick={returnToSources}>返回选择来源</button></>}
        {run?.status === "succeeded" && summary && !readRunError && <div>
          <h4>检查交接小结</h4>
          {run.old_goal && run.new_goal && <p>从「{run.old_goal}」交接到「{run.new_goal}」。</p>}
          {run.adopted_session_id && <p role="status">这份小结已在另一个页面采用，可在讨论历史中查看。</p>}
          {sectionKeys.map(section => summary[section].map((finding, index) => <fieldset key={`${section}:${index}`} disabled={Boolean(pending) || Boolean(run.adopted_session_id)}>
            <label>{sections[section]} {index + 1}<textarea rows={2} maxLength={1000} value={finding.text}
              onChange={event => editFinding(section, index, event.target.value)} /></label>
            <details><summary>查看依据</summary><ul className="learning-handoff-preview">{finding.source_refs.map(ref => {
              const source = run.sources?.find(item => item.source_id === ref);
              return <li key={ref}>{source ? <><strong>{source.label}</strong><p className="pre-wrap">{source.text}</p></> : "原来源当前不可读取。"}</li>;
            })}</ul></details>
            <button type="button" onClick={() => editFinding(section, index)}>移除此项</button>
          </fieldset>))}
          <button type="button" disabled={!activity?.legal_actions.includes("new_round") || Boolean(run.adopted_session_id) || Boolean(pending) || blocked ||
            !sectionKeys.some(section => summary[section].some(item => item.text.trim()))} onClick={adopt}>采用小结并开启新讨论</button>
          <button type="button" disabled={Boolean(pending)} onClick={returnToSources}>返回选择来源</button>
        </div>}
        {error && !lookup && !reading && <button type="button" onClick={() => {setError(""); setRefresh(value => value + 1);}}>重新读取来源</button>}
      </>}
      {mode === "transfer" && <>
        <label>同一能力的旧讨论<select value={selectedTransfer} disabled={reading || Boolean(pending) || !transfer}
          onChange={event => {setSelectedTransfer(event.target.value); setError("");}}>
          <option value="">选择旧讨论</option>
          {transfer?.discussions.map(item => <option key={item.session_id} value={item.session_id}>
            {item.title}{item.source_version !== undefined ? ` · 路线 ${item.source_version}` : ""}
          </option>)}
        </select></label>
        {!reading && transfer?.discussions.length === 0 && <p>没有可在这里继续的同能力旧讨论。</p>}
        {candidate?.status === "paused" && <p>继续时将恢复这条已暂停的讨论。</p>}
        <div className="row-actions">
          <button type="button" disabled={!candidate || reading || blocked || Boolean(pending) || Boolean(error)} onClick={() => {
            if (!candidate || !transfer || !beforeSwitch()) return;
            void submit({kind: "transfer", body: {target, source_session_id: candidate.session_id,
              expected_session_revision: candidate.revision, expected_source_activity_revision: candidate.source_activity_revision,
              expected_activity_revision: transfer.target_revision, request_id: crypto.randomUUID()}});
          }}>在新版继续此讨论</button>
          {error && !pending && <button type="button" onClick={() => {
            setTransfer(undefined); setSelectedTransfer(""); setError(""); setRefresh(value => value + 1);
          }}>重新读取旧讨论</button>}
        </div>
      </>}
    </section>}
  </div>;
}
