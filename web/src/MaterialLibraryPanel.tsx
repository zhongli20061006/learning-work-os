import { Suspense, lazy, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type {ReactNode} from "react";
import { ApiError, api } from "./api";
import type { MaterialUploadResponse } from "./api";
import { domainApi } from "./domainApi";
import {LearningActivityPanel} from "./learning/ActivityDiscussion";
import type {ActivityTarget} from "./learning/activityApi";
import {useLearningResumeWriter, type ReadingLocator} from "./learning/resumeApi";
import type { Draft, Session, SessionMessage } from "./domainTypes";
import type { ImageRegion } from "./materials/ImageReader";
import type { OfficeSelection } from "./materials/OfficeReader";
import { PageImageQuestion, type PageImageCapture } from "./materials/PageImageQuestion";
import type { PdfSelection } from "./materials/PdfReader";
import { referenceInput } from "./materials/references";
import type { Material, MaterialDocument, MaterialParseResult, Run, SourceReferenceInput, UploadedMaterialFile } from "./types";
import { humanError, time } from "./ui";
import "./materialLibrary.css";

// Readers are code-split so the library list renders before PDF.js or an image decoder.
const PdfReader = lazy(() => import("./materials/PdfReader").then(module => ({default: module.PdfReader})));
const ImageReader = lazy(() => import("./materials/ImageReader").then(module => ({default: module.ImageReader})));
const OfficeReader = lazy(() => import("./materials/OfficeReader").then(module => ({default: module.OfficeReader})));

const terminal = new Set(["succeeded", "failed", "cancelled", "interrupted"]);
const uuid = () => crypto.randomUUID();

type UploadState = "waiting" | "uploading" | "saved" | "failed";
type UploadJob = {key: string; name: string; requestId: string; state: UploadState; detail?: string; materialId?: string};
type UploadOutcome = {saved: true; response: MaterialUploadResponse} | {saved: false; detail: string};
type PendingReference = {input: SourceReferenceInput; label: string; inputs?: SourceReferenceInput[]};

function referenceLabel(input: SourceReferenceInput) {
  if (input.locator.kind === "pdf_page") return `第 ${String(input.locator.page)} 页 · ${input.quote.length} 字`;
  return `图片区域 ${String(input.locator.width)}×${String(input.locator.height)} · 仅位置引用`;
}

function uploadStateName(job: UploadJob, liveStatus?: string) {
  if (job.state === "saved" && liveStatus && liveStatus !== "not_requested")
    return `原件已保存 · ${parseStatusName(liveStatus)}`;
  return ({
    waiting: "等待上传", uploading: "上传中…",
    saved: "原件已保存 · 未解析", failed: "上传失败",
  } as Record<UploadState, string>)[job.state] || job.state;
}

export function parseStatusName(value: string) {
  return ({
    not_requested: "未解析", queued: "排队中", running: "解析中", ready: "可读取",
    partial: "部分可读", failed: "解析失败", unsupported: "B3/B4 读取器待提供",
    cancelled: "已取消",
  } as Record<string, string>)[value] || value;
}

export function MaterialLibraryPanel({spaceId, compact = false, onReferencesSaved, onPageImageSent, tutorSessionId, tutorBusy = false,
  presentation = "default", managementOpen, onManagementOpenChange, managementContent, onSelectMaterial, focusReading = false,
  initialMaterialId, initialLocator, initialDiscussionSessionId, onInitialRead, autoSelectFirst = true, nodeTarget, onMaterialsUploaded, onLibraryChanged, refreshSignal = 0}: {
  spaceId: string; compact?: boolean; tutorSessionId?: string; tutorBusy?: boolean;
  onReferencesSaved?: (sessionId: string, draft: Draft, focusTutor?: boolean) => void;
  onPageImageSent?: (sessionId: string, result: {message: SessionMessage; run: Run | null}) => void;
  presentation?: "default" | "workspace"; managementOpen?: boolean;
  onManagementOpenChange?: (open: boolean) => void; managementContent?: ReactNode;
  onSelectMaterial?: (item: Material) => void; focusReading?: boolean;
  onInitialRead?: (id: string, success: boolean) => void;
  autoSelectFirst?: boolean;
  initialMaterialId?: string; initialLocator?: ReadingLocator;
  initialDiscussionSessionId?: string;
  nodeTarget?: Extract<ActivityTarget, {kind: "node"}>;
  onMaterialsUploaded?: (materialIds: string[]) => Promise<{linked: number; failed: string[]}> | void;
  onLibraryChanged?: () => void;
  refreshSignal?: number;
}) {
  const resume = useLearningResumeWriter(spaceId);
  const [restore, setRestore] = useState<{id: string; locator?: ReadingLocator} | undefined>(
    initialMaterialId ? {id: initialMaterialId, locator: initialLocator} : undefined);
  const [localManagementOpen, setLocalManagementOpen] = useState(false);
  const workspace = presentation === "workspace";
  const managerOpen = managementOpen ?? localManagementOpen;
  const toggleManager = (open: boolean) => {setLocalManagementOpen(open); onManagementOpenChange?.(open);};
  const [items, setItems] = useState<Material[]>([]);
  const [selectedId, setSelectedId] = useState(initialMaterialId || "");
  const [document, setDocument] = useState<MaterialDocument>();
  const [files, setFiles] = useState<UploadedMaterialFile[]>([]);
  const [text, setText] = useState("");
  const [parseResult, setParseResult] = useState<MaterialParseResult>();
  const [resultBody, setResultBody] = useState<Record<string, unknown>>();
  const [officeBody, setOfficeBody] = useState<Record<string, unknown>>();
  const [message, setMessage] = useState("");
  const [reference, setReference] = useState<PendingReference>();
  const [pageImagePreview, setPageImagePreview] = useState<{ source: object; capture: PageImageCapture }>();
  const [materialTutorId, setMaterialTutorId] = useState<string>();
  const [referenceDraftUpdate, setReferenceDraftUpdate] = useState<{sessionId: string; draft: Draft; focusTutor?: boolean}>();
  const [pageImageUpdate, setPageImageUpdate] = useState<{sessionId: string; message: SessionMessage; run: Run | null}>();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [targetSession, setTargetSession] = useState("");
  const [writing, setWriting] = useState(false);
  const [writeMessage, setWriteMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [parseRuns, setParseRuns] = useState<Record<string, string>>({});
  const [uploads, setUploads] = useState<UploadJob[]>([]);
  const [showDeleted, setShowDeleted] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
  // Every response is applied only while it still belongs to the current request.
  const listTicket = useRef(0);
  const detailTicket = useRef(0);
  const parseTicket = useRef(0);
  const selectedRef = useRef("");
  const referencePanel = useRef<HTMLElement>(null);
  const targetSelect = useRef<HTMLSelectElement>(null);
  const savingReference = useRef(false);
  const textPreview = useRef<HTMLPreElement>(null);
  const selected = items.find(item => item.id === selectedId);
  const runStatus = selected ? parseRuns[selected.id] : undefined;
  const parsing = Boolean(runStatus);
  const pageImageSource = useMemo(() => ({spaceId, materialId: selected?.id, sha: document?.source_sha256,
    parseResultId: document?.current_parse_result_id, lifecycle: selected?.lifecycle_state}),
    [spaceId, selected?.id, selected?.lifecycle_state, document?.source_sha256, document?.current_parse_result_id]);
  const currentImageSource = useRef<object | undefined>(undefined);
  useLayoutEffect(() => {
    currentImageSource.current = pageImageSource;
    return () => {currentImageSource.current = undefined;};
  }, [pageImageSource]);
  const openPageImage = (capture: PageImageCapture) => {
    if (currentImageSource.current === pageImageSource) setPageImagePreview({source: pageImageSource, capture});
  };
  const pageImageCapture = pageImagePreview?.source === pageImageSource ? pageImagePreview.capture : undefined;
  const restoredLocator = restore?.id === selectedId ? restore.locator : undefined;
  const initialLocatorKey = JSON.stringify(initialLocator || null);
  useEffect(() => {
    const preview = textPreview.current;
    const line = restoredLocator?.kind === "text" ? restoredLocator.start_line : undefined;
    if (!preview?.firstChild || !text || line === undefined) return;
    const lines = text.split("\n");
    if (!Number.isInteger(line) || line < 1 || line > lines.length) {
      setError("原文本行已不可读取，请重新选择阅读位置。"); setText(""); return;
    }
    const offset = lines.slice(0, line - 1).reduce((length, value) => length + value.length + 1, 0);
    const range = window.document.createRange();
    range.setStart(preview.firstChild, offset);
    range.setEnd(preview.firstChild, Math.min(text.length, offset + 1));
    preview.scrollTop += range.getBoundingClientRect().top - preview.getBoundingClientRect().top;
  }, [text, initialLocatorKey]);
  useEffect(() => {
    setRestore(initialMaterialId ? {id: initialMaterialId, locator: initialLocator} : undefined);
    if (initialMaterialId) {
      setSelectedId(initialMaterialId);
      if (items.length && !items.some(item => item.id === initialMaterialId))
        setError("原阅读资料已不可用，请从当前资料库明确选择其他资料。");
      else setError("");
    }
  }, [initialMaterialId, initialLocatorKey]);

  useEffect(() => {
    folderInput.current?.setAttribute("webkitdirectory", "");
    folderInput.current?.setAttribute("directory", "");
  }, []);

  const updateUpload = (key: string, state: UploadState, detail?: string, materialId?: string) =>
    setUploads(list => list.map(job => job.key === key ? {...job, state, detail, materialId} : job));

  const refresh = async (preferred?: string, includeDeleted = showDeleted) => {
    const ticket = ++listTicket.current;
    setLoading(true);
    setError("");
    try {
      const response = await api.materialLibrary(spaceId, includeDeleted);
      if (ticket !== listTicket.current) return;
      setItems(response.items);
      if (restore && !response.items.some(item => item.id === restore.id && item.lifecycle_state !== "deleted")) {
        onInitialRead?.(restore.id, false);
        setError("原阅读资料已不可用，请从当前资料库明确选择其他资料。");
      }
      setSelectedId(previous => {
        const wanted = preferred || previous || selectedRef.current;
        return wanted || (autoSelectFirst && response.items[0]?.id) || "";
      });
    } catch (failure) {
      if (ticket === listTicket.current) {
        if (initialMaterialId) onInitialRead?.(initialMaterialId, false);
        setError(humanError(failure));
      }
    } finally {
      if (ticket === listTicket.current) setLoading(false);
    }
  };

  useEffect(() => { void refresh(undefined, showDeleted); }, [spaceId, showDeleted, refreshSignal]);

  useEffect(() => {
    const materialId = selected?.id || "";
    selectedRef.current = materialId;
    const ticket = ++detailTicket.current;
    setParseResult(undefined); setResultBody(undefined);
    setReference(undefined); setPageImagePreview(undefined); setWriteMessage("");
    setMaterialTutorId(undefined); setReferenceDraftUpdate(undefined); setPageImageUpdate(undefined);
    if (!selected) {
      setDocument(undefined); setFiles([]); setText("");
      return;
    }
    setDocument(undefined); setFiles([]); setText(""); setOfficeBody(undefined);
    if (selected.lifecycle_state === "deleted") return;
    const controller = new AbortController();
    const current = () => detailTicket.current === ticket && selectedRef.current === materialId;
    void (async () => {
      try {
        const response = await api.materialDocument(materialId, spaceId, controller.signal);
        if (!current()) return;
        if (!response.document || response.document.material_id !== materialId)
          throw new Error("资料缺少匹配的文档，无法读取原件。");
        if (restoredLocator && response.document.source_sha256 !== restoredLocator.source_sha256)
          throw new Error("原阅读资料的文件摘要不匹配，无法恢复原文。请重新选择资料。");
        if (restoredLocator && ["docx_block", "pptx_slide", "xlsx_sheet"].includes(restoredLocator.kind) &&
            !restoredLocator.parse_result_id)
          throw new Error("原阅读位置缺少准确解析版本，请重新选择阅读位置。");
        const frozenResultId = restoredLocator ? restoredLocator.parse_result_id : response.document.current_parse_result_id;
        let detail: {result: MaterialParseResult; body: Record<string, unknown>} | undefined;
        if (frozenResultId) {
          detail = await api.materialParseResult(materialId, frozenResultId, spaceId);
          if (!current()) return;
          if (detail.result.id !== frozenResultId || detail.result.material_id !== materialId ||
              detail.result.source_sha256 !== response.document.source_sha256)
            throw new Error("原阅读解析版本与资料不匹配，无法恢复原文。");
          const bodyDocument = detail.body.document as Record<string, unknown> | undefined;
          if (restoredLocator?.kind === "docx_block" && !(bodyDocument?.blocks as Array<{block_id: number}> | undefined)
              ?.some(block => block.block_id === restoredLocator.block_id))
            throw new Error("原 Word 文段已不可读取，请重新选择阅读位置。");
          if (restoredLocator?.kind === "pptx_slide" && !(bodyDocument?.slides as Array<{slide: number}> | undefined)
              ?.some(slide => slide.slide === restoredLocator.slide))
            throw new Error("原演示文稿页已不可读取，请重新选择阅读位置。");
          if (restoredLocator?.kind === "xlsx_sheet" && !(bodyDocument?.sheets as Array<{name: string}> | undefined)
              ?.some(sheet => sheet.name === restoredLocator.sheet))
            throw new Error("原工作表已不可读取，请重新选择阅读位置。");
        }
        setDocument({...response.document, current_parse_result_id: frozenResultId});
        setFiles(response.files);
        if (detail) {setParseResult(detail.result); setResultBody(detail.body);}
        if (response.document.media_kind === "text" || response.document.media_kind === "code") {
          const blob = await api.materialOriginal(materialId, spaceId);
          const body = await blob.blob.text();
          if (!current()) return;
          setText(body);
        } else if (response.document.media_kind === "directory") {
          const firstText = restoredLocator?.path
            ? response.files.find(file => file.path === restoredLocator.path && ["text", "code"].includes(file.media_kind))
            : response.files.find(file => ["text", "code"].includes(file.media_kind));
          if (restoredLocator?.path && !firstText) throw new Error("原资料文件路径已不可读取，请重新选择。");
          if (firstText) {
            const blob = await api.materialOriginalFile(materialId, firstText.path, spaceId);
            const body = await blob.blob.text();
            if (!current()) return;
            setText(body);
          }
        } else if (["docx", "pptx", "xlsx"].includes(response.document.media_kind) && detail) {
          setOfficeBody(detail.body);
        }
        if (response.document.media_kind !== "pdf") onInitialRead?.(materialId, true);
      } catch (failure) {
        if (!current()) return;
        if (failure instanceof Error && failure.name === "AbortError") return;
        onInitialRead?.(materialId, false);
        setError(humanError(failure));
      }
    })();
    return () => {detailTicket.current++; controller.abort();};
  }, [selected?.id, selected?.lifecycle_state, selected?.document?.current_parse_result_id,
      selected?.document?.parse_status, spaceId, JSON.stringify(restoredLocator || null)]);

  const selectMaterial = (item: Material) => {
    setRestore(undefined); setSelectedId(item.id); onSelectMaterial?.(item);
    if (workspace) toggleManager(false);
    if (item.lifecycle_state !== "deleted")
      void resume.write({kind: "material", material_id: item.id}, undefined, undefined, nodeTarget).catch(() => undefined);
  };
  const rememberPosition = (locator: Pick<ReadingLocator, "kind" | "page" | "block_id" | "slide" | "sheet" | "path" | "start_line">) => {
    if (!selected || !document) return;
    void resume.write({kind: "material", material_id: selected.id}, {
      ...locator, source_sha256: document.source_sha256,
      ...(document.current_parse_result_id ? {parse_result_id: document.current_parse_result_id} : {}),
    }, undefined, nodeTarget).catch(() => undefined);
  };

  useEffect(() => () => {parseTicket.current += 1; listTicket.current += 1; detailTicket.current += 1;}, []);

  const buildReference = (selection: PdfSelection | ImageRegion | null) => {
    setWriteMessage("");
    if (!selection || !document || !selected) { setReference(undefined); return; }
    let input: SourceReferenceInput;
    if ("page" in selection) {
      if (!document.current_parse_result_id) {
        setReference(undefined);
        setError("请先解析这份 PDF：页面引用需要已冻结的解析结果。");
        return;
      }
      input = {
        material_id: selected.id, source_sha256: document.source_sha256,
        parse_result_id: document.current_parse_result_id, quote: selection.quote,
        locator: {kind: "pdf_page", page: selection.page},
      };
    } else {
      input = {
        material_id: selected.id, source_sha256: document.source_sha256, parse_result_id: null,
        quote: "", locator: {kind: "image_region", ...selection},
      };
    }
    setError("");
    const pending = {input, label: referenceLabel(input)};
    setReference(pending);
    if (!sessions.length) void loadSessions();
    return pending;
  };

  const buildOfficeReference = (selection: OfficeSelection | null) => {
    setWriteMessage("");
    if (!selection) { setReference(undefined); return; }
    setError("");
    setReference({input: selection.input, inputs: selection.inputs, label: selection.label});
    if (!sessions.length) void loadSessions();
  };

  const loadSessions = async () => {
    try {
      const rows = await domainApi.spaceSessions(spaceId);
      const candidates = rows.filter(item => item.status === "active" && item.lifecycle_state !== "archived" && item.lifecycle_state !== "redacted" &&
        (!item.learning_activity_id || item.is_current_activity_session));
      setSessions(candidates);
      setTargetSession(previous => candidates.some(item => item.id === previous) ? previous : "");
    } catch (failure) {
      setError(humanError(failure));
    }
  };

  const saveReference = async (pending: PendingReference, sessionId: string, focusTutor = false) => {
    if (savingReference.current) return;
    savingReference.current = true;
    setWriting(true); setError(""); setWriteMessage("");
    const ticket = detailTicket.current;
    try {
      const draft = await domainApi.draft(sessionId, "message_composer", "default");
      if (ticket !== detailTicket.current || selectedRef.current !== pending.input.material_id) return;
      const previous = (draft.references || []).map(referenceInput);
      const signature = (input: SourceReferenceInput) => JSON.stringify([input.material_id, input.source_sha256, input.parse_result_id, input.locator, input.quote]);
      const incoming = pending.inputs || [pending.input];
      const merged = [...previous];
      for (const input of incoming) if (!merged.some(existing => signature(existing) === signature(input))) merged.push(input);
      if (merged.length > 8 || merged.some(input => input.quote.length > 4096) || merged.reduce((sum, input) => sum + input.quote.length, 0) > 16384) {
        throw new Error("草稿与选文合计超出引用预算（最多 8 条、每条 4096 字、共 16384 字）；未截断引文，请减少选择或移除旧引用。");
      }
      const saved = await domainApi.saveReferences(sessionId, merged, draft.references_revision ?? 0);
      if (ticket !== detailTicket.current) return;
      onReferencesSaved?.(sessionId, saved, focusTutor);
      setReferenceDraftUpdate({sessionId, draft: saved, focusTutor});
      const title = sessions.find(item => item.id === sessionId)?.title || "讨论";
      setWriteMessage(`已写入「${title}」的草稿；请回该讨论输入框确认后发送。`);
      setReference(undefined);
    } catch (failure) {
      if (ticket === detailTicket.current) setError(humanError(failure));
    } finally {
      savingReference.current = false;
      setWriting(false);
    }
  };

  const writeReference = () => {
    if (reference && targetSession) void saveReference(reference, targetSession);
  };

  const askTutor = (selection: PdfSelection) => {
    if (savingReference.current || tutorBusy || busy) return;
    const pending = buildReference(selection);
    if (!pending) return;
    const targetId = tutorSessionId || materialTutorId;
    if (targetId) {
      void saveReference(pending, targetId, true);
      return;
    }
    window.requestAnimationFrame(() => {
      referencePanel.current?.scrollIntoView({block: "nearest"});
      targetSelect.current?.focus();
    });
  };
  const askOfficeTutor = (selection: OfficeSelection) => {
    if (savingReference.current || tutorBusy || busy) return;
    buildOfficeReference(selection);
    const targetId = tutorSessionId || materialTutorId;
    if (targetId) {void saveReference(selection, targetId, true); return;}
    window.requestAnimationFrame(() => {referencePanel.current?.scrollIntoView({block: "nearest"}); targetSelect.current?.focus();});
  };

  const postUpload = async (kind: "file" | "directory", job: UploadJob, entries: File[],
                            paths: string[], name: string): Promise<UploadOutcome> => {
    const form = () => {
      const data = new FormData();
      data.set("kind", kind);
      data.set("request_id", job.requestId);
      data.set("name", name);
      data.set("paths", JSON.stringify(paths));
      for (const entry of entries) data.append("files", entry, entry.name);
      return data;
    };
    updateUpload(job.key, "uploading");
    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        const response = await api.uploadMaterial(spaceId, form());
        updateUpload(job.key, "saved", undefined, response.material.id);
        return {saved: true, response};
      } catch (failure) {
        // A network failure has an unknown result: replay the same request identity once.
        const unknown = !(failure instanceof ApiError) || failure.status >= 500;
        if (attempt === 0 && unknown) continue;
        updateUpload(job.key, "failed", humanError(failure));
        return {saved: false, detail: humanError(failure)};
      }
    }
    return {saved: false, detail: "上传结果未知"};
  };

  const refreshAfterUpload = async (saved: string[], description: string, failures: string[] = []) => {
    let suffix = "；原件已保存，未自动解析。";
    try {
      const association = await onMaterialsUploaded?.(saved);
      if (association) {
        if (association.failed.length)
          failures.push(`节点关联失败：${association.failed.join("；")}`);
        if (association.linked === saved.length) suffix = "并关联到当前节点；原件已保存，未自动解析。";
        else if (association.linked) suffix = `，其中 ${association.linked} 项已关联到当前节点${suffix}`;
      }
    } catch (failure) {
      failures.push(`节点关联失败：${humanError(failure)}`);
    }
    await refresh(saved[0]);
    onLibraryChanged?.();
    setMessage(description + suffix);
  };

  const upload = async (kind: "file" | "directory", list: FileList | null) => {
    if (!list?.length || busy) return;
    const entries = Array.from(list);
    setBusy(true); setError(""); setMessage("");
    try {
      if (kind === "file") {
        // One file is one Material: send each file separately and keep partial success.
        const jobs = entries.map(entry => ({
          job: {key: uuid(), name: entry.name, requestId: uuid(), state: "waiting"} as UploadJob,
          entry,
        }));
        setUploads(jobs.map(item => item.job));
        const saved: string[] = [];
        const failures: string[] = [];
        for (const {job, entry} of jobs) {
          const outcome = await postUpload("file", job, [entry], [entry.name], entry.name);
          if (outcome.saved) saved.push(outcome.response.material.id);
          else failures.push(`${entry.name}（${outcome.detail}）`);
        }
        const errors = failures.length ? [`${failures.length} 个文件上传失败：${failures.join("；")}`] : [];
        if (saved.length) {
          await refreshAfterUpload(saved, `已上传 ${saved.length} 个文件`, errors);
        }
        if (errors.length) setError(errors.join("；"));
      } else {
        const paths = entries.map(entry => (entry as File & {webkitRelativePath?: string}).webkitRelativePath || entry.name);
        const job: UploadJob = {
          key: uuid(), name: paths[0].split("/")[0] || "上传文件夹", requestId: uuid(), state: "waiting",
        };
        setUploads([job]);
        const outcome = await postUpload("directory", job, entries, paths, job.name);
        if (outcome.saved) {
          const {material} = outcome.response;
          const description = `已上传文件夹「${material.title}」`;
          if (onMaterialsUploaded) {
            const errors: string[] = [];
            await refreshAfterUpload([material.id], description, errors);
            if (errors.length) setError(errors.join("；"));
          } else {
            setMessage(`${description}，${material.files?.length || 0} 个文件已保存原件，未自动解析。`);
            await refresh(material.id);
            onLibraryChanged?.();
          }
        } else {
          setError(`上传文件夹「${job.name}」失败：${outcome.detail}`);
        }
      }
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
      if (folderInput.current) folderInput.current.value = "";
    }
  };

  const startParse = async () => {
    if (!selected || parsing || busy) return;
    const materialId = selected.id;
    const ticket = parseTicket.current;
    const mounted = () => parseTicket.current === ticket;
    const updateStatus = (status: string) => setParseRuns(runs => ({...runs, [materialId]: status}));
    let reachedTerminal = false;
    setError(""); setMessage(""); updateStatus("queued");
    try {
      const response = await api.parseMaterial(materialId, {space_id: spaceId, request_id: uuid()});
      let run = response.run;
      if (!mounted()) return;
      updateStatus(run.status);
      while (!terminal.has(run.status) && mounted()) {
        await new Promise(resolve => setTimeout(resolve, 650));
        if (!mounted()) return;
        run = await api.run(run.id);
        if (!mounted()) return;
        updateStatus(run.status);
      }
      if (!mounted()) return;
      reachedTerminal = true;
      await refresh();
      if (!mounted() || selectedRef.current !== materialId) return;
      if (run.status === "succeeded") {
        const detail = await api.materialParseResult(materialId, response.result.id, spaceId);
        if (!mounted() || selectedRef.current !== materialId) return;
        setParseResult(detail.result);
        setResultBody(detail.body);
        const summary = detail.body.summary as {ready?: number; partial?: number} | undefined;
        const partial = summary?.partial || 0;
        const readable = (summary?.ready || 0) + partial;
        setMessage(`解析完成：${readable} 个文件可读取${partial ? `（其中 ${partial} 个部分可读）` : ""}。`);
      } else setError(run.error || `解析 ${run.status}`);
    } catch (failure) {
      if (mounted() && selectedRef.current === materialId) setError(humanError(failure));
    } finally {
      if (mounted()) {
        if (reachedTerminal) onLibraryChanged?.();
        setParseRuns(runs => {
          const next = {...runs};
          delete next[materialId];
          return next;
        });
      }
    }
  };

  const openResult = async (resultId: string) => {
    if (!selected) return;
    const materialId = selected.id;
    const ticket = detailTicket.current;
    setError("");
    try {
      const detail = await api.materialParseResult(materialId, resultId, spaceId);
      if (detailTicket.current !== ticket || selectedRef.current !== materialId) return;
      setParseResult(detail.result);
      setResultBody(detail.body);
    } catch (failure) {
      if (detailTicket.current === ticket) setError(humanError(failure));
    }
  };

  const openFile = async (file: UploadedMaterialFile) => {
    if (!selected) return;
    const materialId = selected.id;
    const ticket = detailTicket.current;
    if (["text", "code"].includes(file.media_kind)) {
      setError("");
      try {
        const value = await api.materialOriginalFile(materialId, file.path, spaceId);
        const body = await value.blob.text();
        if (detailTicket.current !== ticket || selectedRef.current !== materialId) return;
        setText(body);
        rememberPosition({kind: "text", path: file.path, start_line: 1});
      } catch (failure) {
        if (detailTicket.current === ticket) setError(humanError(failure));
      }
    } else if (selected.document?.current_parse_result_id) {
      await openResult(selected.document.current_parse_result_id);
    }
  };

  const changeLifecycle = async (state: "active" | "deleted") => {
    if (!selected || busy) return;
    const materialId = selected.id;
    const ticket = detailTicket.current;
    setBusy(true); setError(""); setMessage("");
    try {
      const impact = await api.materialImpact(materialId, state === "deleted" ? "delete" : "restore");
      if (detailTicket.current !== ticket) return;
      if (impact.blockers.length) {
        setError(impact.blockers.map(item => item.message).join("；"));
        return;
      }
      if (state === "deleted" && !window.confirm("从资料库标记删除此资料？原件与解析结果会保留，可在显示已删除中恢复。")) return;
      await api.changeMaterialLifecycle(materialId, {
        state,
        expected_revision: impact.lifecycle.revision,
        dependency_digest: impact.dependency_digest,
      });
      if (detailTicket.current === ticket) {
        setMessage(state === "deleted" ? "资料已标记删除；原件、结果和链接审计保留。" : "资料已恢复可用。");
      }
      setShowDeleted(true);
      await refresh(detailTicket.current === ticket ? materialId : undefined, true);
      onLibraryChanged?.();
    } catch (failure) {
      if (detailTicket.current === ticket) setError(humanError(failure));
    } finally {setBusy(false);}
  };

  const download = async () => {
    if (!selected || !document || selected.lifecycle_state === "deleted") return;
    setError("");
    try {
      const file = document.media_kind === "directory" ? files.find(item => ["text", "code"].includes(item.media_kind)) : undefined;
      const blob = file
        ? await api.materialOriginalFile(selected.id, file.path, spaceId)
        : await api.materialOriginal(selected.id, spaceId);
      const url = URL.createObjectURL(blob.blob);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = file?.path.split("/").pop() || selected.title;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {setError(humanError(failure));}
  };

  return <section className={`material-library ${compact ? "compact" : ""} ${workspace ? "material-library-workspace" : ""}`} aria-label="上传资料库">
    {workspace && <div className="material-library-reading-heading">
      <button type="button" hidden={focusReading} aria-expanded={managerOpen} onClick={() => toggleManager(!managerOpen)}>切换资料 / 管理</button>
      <strong title={selected?.title}>{selected?.title || "节点资料"}</strong>
      {selected && <small title="上传文件属于当前 Space；节点关联以资料管理中的关系为准">Space 资料 · {parseStatusName(document?.parse_status || "not_requested")}</small>}
    </div>}
    <div className="material-library-management" hidden={workspace && (!managerOpen || focusReading)}
      onKeyDown={event => {if (workspace && event.key === "Escape") {event.stopPropagation(); toggleManager(false);}}}>
      <div className="material-library-heading">
        <div><strong>资料库</strong><span>上传或选择文件、文件夹</span></div>
        {workspace && <button type="button" onClick={() => toggleManager(false)}>关闭资料管理</button>}
        <div className="row-actions">
          <label className="fine-print material-library-deleted-toggle"><input type="checkbox" checked={showDeleted} onChange={event => setShowDeleted(event.target.checked)} />显示已删除</label>
          <button type="button" disabled={busy} onClick={() => fileInput.current?.click()}>{busy ? "处理中…" : "上传文件"}</button>
          <button type="button" disabled={busy} onClick={() => folderInput.current?.click()}>{busy ? "处理中…" : "上传文件夹"}</button>
          <input ref={fileInput} className="sr-only" type="file" multiple aria-label="选择资料文件" onChange={event => void upload("file", event.target.files)} />
          <input ref={folderInput} className="sr-only" type="file" multiple aria-label="选择资料文件夹" onChange={event => void upload("directory", event.target.files)} />
        </div>
      </div>
      {managementContent}
      {!!uploads.length && <ul className="material-library-uploads" aria-label="上传进度">{uploads.map(job => <li key={job.key} data-state={job.state}><code>{job.name}</code><small>{uploadStateName(job, items.find(item => item.id === job.materialId)?.document?.parse_status)}{job.detail ? ` · ${job.detail}` : ""}</small></li>)}</ul>}
      <ul className="material-library-list" aria-label="资料库条目">{items.map(item => <li key={item.id} className={selected?.id === item.id ? "selected" : ""}>
        <button type="button" onClick={() => selectMaterial(item)}>
          <span>{item.title}</span><small>{item.lifecycle_state === "deleted" ? "已删除 · " : ""}{parseStatusName(item.document?.parse_status || "not_requested")} · {item.files?.length || 0} 个文件 · {item.node_link_count ? `${item.node_link_count} 个节点` : "未关联节点"}</small>
        </button>
      </li>)}</ul>
      {selected && <>
        <div className="material-library-detail-heading">
          <div><strong>{selected.title}</strong><small>{document?.media_kind || "资料"} · {document ? `${Math.ceil(document.size_bytes / 1024)} KB` : time(selected.created_at)}</small></div>
          <div className="row-actions">
            {selected.lifecycle_state === "deleted" ? <button type="button" disabled={busy} onClick={() => void changeLifecycle("active")}>恢复资料</button> : <button type="button" disabled={busy} onClick={() => void changeLifecycle("deleted")}>标记删除</button>}
            <button type="button" disabled={selected.lifecycle_state === "deleted" || parsing} onClick={() => void startParse()}>{parsing && runStatus ? `解析：${parseStatusName(runStatus)}` : document?.parse_status === "not_requested" ? "解析资料" : "重新解析"}</button>
            <button type="button" disabled={selected.lifecycle_state === "deleted"} onClick={() => void download()}>下载原件</button>
          </div>
        </div>
        {!!selected.skipped?.length && <details><summary>{selected.skipped.length} 个文件未纳入</summary><ul>{selected.skipped.map(item => <li key={item.path}><code>{item.path}</code> · {item.reason}</li>)}</ul></details>}
        {parseResult && <details><summary>解析详情 · {parseStatusName(parseResult.status)}</summary><pre>{JSON.stringify(resultBody || parseResult, null, 2)}</pre></details>}
        <div className="material-library-files"><strong>{files.length} 个纳入文件</strong>{files.map(file => <button type="button" key={file.path} onClick={() => void openFile(file)}><code>{file.path}</code><small>{file.media_kind}</small></button>)}</div>
      </>}
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    {resume.error && <p className="error-text" role="alert">阅读位置未保存，当前阅读保留。{resume.error}</p>}
    {resume.pendingConfirmation && <button type="button" onClick={() => void resume.retry()}>确认原续学位置</button>}
    {message && <p className="notice" role="status">{message}</p>}
    {loading && !items.length ? <p role="status">正在读取资料库…</p> : !items.length ? <p className="muted">还没有上传资料。文件与文件夹会保留原始字节，不会自动发送给模型。{workspace && "请打开资料管理上传或关联资料。"}</p> : selected && <div className="material-library-detail">
      <div className="material-library-reader-body">
        {selected.lifecycle_state === "deleted" && <p className="notice">此资料已标记删除。原件、解析结果和节点链接审计保留；恢复前不读取正文。</p>}
        {selected.lifecycle_state !== "deleted" && document?.media_kind === "pdf" && <Suspense fallback={<p className="fine-print">正在加载 PDF 阅读器…</p>}>
          <PdfReader onRead={onInitialRead} materialId={selected.id} spaceId={spaceId} title={selected.title} sourceSha={document.source_sha256} parseResultId={document.current_parse_result_id || ""} onSelect={buildReference} onAskTutor={askTutor} askTutorDisabled={writing || busy || tutorBusy}
            onAskPageImage={openPageImage} askPageImageDisabled={writing || busy || tutorBusy}
            initialPage={restoredLocator?.kind === "pdf_page" ? restoredLocator.page : undefined}
            onNavigatePage={page => rememberPosition({kind: "pdf_page", page})} />
        </Suspense>}
        {selected.lifecycle_state !== "deleted" && document?.media_kind === "image" && <Suspense fallback={<p className="fine-print">正在加载图片阅读器…</p>}>
          <ImageReader key={`${spaceId}:${selected.id}:${document.source_sha256}`} materialId={selected.id} spaceId={spaceId} title={selected.title} onSelect={buildReference} onAskPageImage={openPageImage} askPageImageDisabled={writing || busy || tutorBusy} />
        </Suspense>}
        {text && <pre ref={textPreview} className="material-library-text" aria-label="资料文本预览">{text}</pre>}
        {document?.media_kind === "directory" && !text && <p className="muted">目录已保存；其中没有可内嵌的文本文件。</p>}
        {selected.lifecycle_state !== "deleted" && document && ["docx", "pptx", "xlsx"].includes(document.media_kind) && (officeBody
          ? <Suspense fallback={<p className="fine-print">正在加载正文…</p>}><OfficeReader focusReading={focusReading} kind={document.media_kind as "docx" | "pptx" | "xlsx"} materialId={selected.id} spaceId={spaceId} sourceSha={document.source_sha256} parseResultId={document.current_parse_result_id || ""} body={officeBody} onSelect={buildOfficeReference} onAskTutor={askOfficeTutor} askTutorDisabled={writing || busy || tutorBusy}
              initialLocator={restoredLocator} onNavigate={rememberPosition} /></Suspense>
          : <p className="muted">{restoredLocator && !restoredLocator.parse_result_id
            ? "原阅读位置尚未绑定解析结果，请明确选择此资料的当前版本或重新解析。"
            : "Office 原件已保存；解析完成后可在此阅读和引用正文。"}</p>)}
      </div>
      {document?.media_kind === "image" && <p className="fine-print">「引用到讨论」只发送位置与尺寸；如需发送图像像素提问，请点击「发本页图提问」预览并确认。</p>}
      {pageImageCapture && selected && document && selected.lifecycle_state !== "deleted" && (
        <PageImageQuestion
          spaceId={spaceId}
          materialId={selected.id}
          materialTitle={selected.title}
          sourceSha={document.source_sha256}
          parseResultId={document.current_parse_result_id || null}
          capture={pageImageCapture}
          targetSessionId={tutorSessionId || materialTutorId}
          onClose={() => setPageImagePreview(previous => previous?.capture === pageImageCapture ? undefined : previous)}
          onSubmitted={(sessionId, result) => {
            onPageImageSent?.(sessionId, {message: result.message, run: result.run});
            setPageImageUpdate({sessionId, message: result.message, run: result.run});
          }}
        />
      )}
      {reference && <section ref={referencePanel} className="source-picker" aria-label="引用到讨论">
        <div className="source-picker-heading"><strong>已选资料引用</strong><button type="button" onClick={() => setReference(undefined)}>移除</button></div>
        <div className="source-picker-chip"><code>{selected.title} · {reference.label}</code>{reference.input.quote && <small>选文将在服务端与冻结结果核对</small>}</div>
        <div className="source-picker-actions">
          <select ref={targetSelect} aria-label="选择目标讨论" value={targetSession} onChange={event => setTargetSession(event.target.value)}><option value="">{sessions.length ? "请选择目标讨论" : "当前 Space 还没有可写的讨论"}</option>{sessions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select>
          <button type="button" disabled={!targetSession || writing} onClick={() => void writeReference()}>{writing ? "写入中…" : "写入该讨论草稿"}</button>
          <button type="button" disabled={writing} onClick={() => void loadSessions()}>刷新讨论列表</button>
        </div>
        {!sessions.length && <p className="fine-print">没有可用讨论时，请从原讨论入口手动开始或选择一个已有讨论，再回来引用；引用本身不会创建或恢复会话。</p>}
      </section>}
      {writeMessage && <p className="notice" role="status">{writeMessage}</p>}
      {!compact && selected.lifecycle_state !== "deleted" && <LearningActivityPanel key={selected.id} spaceId={spaceId} target={{kind: "material", material_id: selected.id}} title={`${selected.title} · 阅读讨论`} selectedSessionId={restore?.id === selected.id ? initialDiscussionSessionId : undefined} onWritableSession={setMaterialTutorId} referenceDraftUpdate={referenceDraftUpdate} pageImageUpdate={pageImageUpdate} />}
    </div>}
  </section>;
}
