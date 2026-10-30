import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Material, MaterialDocument, MaterialParseResult, UploadedMaterialFile } from "./types";
import { humanError, time } from "./ui";
import "./materialLibrary.css";

const terminal = new Set(["succeeded", "failed", "cancelled", "interrupted"]);
const uuid = () => crypto.randomUUID();

function parseStatusName(value: string) {
  return ({
    not_requested: "未解析", queued: "排队中", running: "解析中", ready: "可读取",
    partial: "部分可读", failed: "解析失败", unsupported: "B3/B4 读取器待提供",
    cancelled: "已取消",
  } as Record<string, string>)[value] || value;
}

export function MaterialLibraryPanel({spaceId, compact = false}: {spaceId: string; compact?: boolean}) {
  const [items, setItems] = useState<Material[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [document, setDocument] = useState<MaterialDocument>();
  const [files, setFiles] = useState<UploadedMaterialFile[]>([]);
  const [text, setText] = useState("");
  const [objectUrl, setObjectUrl] = useState("");
  const [parseResult, setParseResult] = useState<MaterialParseResult>();
  const [resultBody, setResultBody] = useState<Record<string, unknown>>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [runStatus, setRunStatus] = useState("");
  const [showDeleted, setShowDeleted] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
  const playback = useRef(0);
  const selected = items.find(item => item.id === selectedId) || items[0];

  useEffect(() => {
    folderInput.current?.setAttribute("webkitdirectory", "");
    folderInput.current?.setAttribute("directory", "");
  }, []);

  const refresh = async (preferred?: string, includeDeleted = showDeleted) => {
    setLoading(true);
    setError("");
    try {
      const response = await api.materialLibrary(spaceId, includeDeleted);
      setItems(response.items);
      setSelectedId(previous => {
        const wanted = preferred || previous || selectedId;
        return response.items.some(item => item.id === wanted) ? wanted : response.items[0]?.id || "";
      });
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void refresh(undefined, showDeleted); }, [spaceId, showDeleted]);

  useEffect(() => {
    let active = true;
    if (!selected) {
      setDocument(undefined); setFiles([]); setText(""); setObjectUrl("");
      return;
    }
    setDocument(selected.document || undefined); setFiles([]); setText(""); setObjectUrl(""); setParseResult(undefined); setResultBody(undefined);
    if (selected.lifecycle_state === "deleted") return;
    api.materialDocument(selected.id, spaceId).then(async response => {
      if (!active) return;
      setDocument(response.document);
      setFiles(response.files);
      if (response.document.media_kind === "text" || response.document.media_kind === "code") {
        const blob = await api.materialOriginal(selected.id, spaceId);
        if (active) setText(await blob.blob.text());
      } else if (response.document.media_kind === "image" || response.document.media_kind === "pdf") {
        const blob = await api.materialOriginal(selected.id, spaceId);
        if (active) setObjectUrl(URL.createObjectURL(blob.blob));
      } else if (response.document.media_kind === "directory") {
        const firstText = response.files.find(file => ["text", "code"].includes(file.media_kind));
        if (firstText) {
          const blob = await api.materialOriginalFile(selected.id, firstText.path, spaceId);
          if (active) setText(await blob.blob.text());
        }
      }
    }).catch(failure => {if (active) setError(humanError(failure));});
    return () => {active = false;};
  }, [selected?.id, selected?.lifecycle_state, spaceId]);

  useEffect(() => () => {if (objectUrl) URL.revokeObjectURL(objectUrl);}, [objectUrl]);
  useEffect(() => () => {playback.current += 1;}, []);

  const upload = async (kind: "file" | "directory", list: FileList | null) => {
    if (!list?.length || busy) return;
    const filesToUpload = Array.from(list);
    const paths = filesToUpload.map(file => (file as File & {webkitRelativePath?: string}).webkitRelativePath || file.name);
    const form = new FormData();
    form.set("kind", kind);
    form.set("request_id", uuid());
    form.set("name", kind === "file" ? filesToUpload[0].name : paths[0].split("/")[0] || "上传文件夹");
    form.set("paths", JSON.stringify(paths));
    for (const file of filesToUpload) form.append("files", file, file.name);
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await api.uploadMaterial(spaceId, form);
      setMessage(response.replayed ? "已从原上传请求恢复，没有重复写入。" : `已上传「${response.material.title}」。`);
      await refresh(response.material.id);
      setSelectedId(response.material.id);
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
      if (folderInput.current) folderInput.current.value = "";
    }
  };

  const startParse = async () => {
    if (!selected || busy) return;
    setBusy(true); setError(""); setRunStatus("排队中");
    const ticket = ++playback.current;
    try {
      const response = await api.parseMaterial(selected.id, {space_id: spaceId, request_id: uuid()});
      let run = response.run;
      setRunStatus(run.status);
      while (!terminal.has(run.status) && ticket === playback.current) {
        await new Promise(resolve => setTimeout(resolve, 650));
        run = await api.run(run.id);
        if (ticket !== playback.current) return;
        setRunStatus(run.status);
      }
      if (terminal.has(run.status)) {
        if (run.status === "succeeded") {
          const detail = await api.materialParseResult(selected.id, response.result.id, spaceId);
          setParseResult(detail.result);
          setResultBody(detail.body);
          setMessage(`解析完成：${String((detail.body.summary as {ready?: number})?.ready || 0)} 个文件可读取。`);
          await refresh(selected.id);
        } else setError(run.error || `解析 ${run.status}`);
      }
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      if (ticket === playback.current) setBusy(false);
    }
  };

  const openResult = async (resultId: string) => {
    if (!selected) return;
    setError("");
    try {
      const detail = await api.materialParseResult(selected.id, resultId, spaceId);
      setParseResult(detail.result);
      setResultBody(detail.body);
    } catch (failure) {setError(humanError(failure));}
  };

  const changeLifecycle = async (state: "active" | "deleted") => {
    if (!selected || busy) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const impact = await api.materialImpact(selected.id, state === "deleted" ? "delete" : "restore");
      if (impact.blockers.length) {
        setError(impact.blockers.map(item => item.message).join("；"));
        return;
      }
      if (state === "deleted" && !window.confirm("从资料库标记删除此资料？原件与解析结果会保留，可在显示已删除中恢复。")) return;
      await api.changeMaterialLifecycle(selected.id, {
        state,
        expected_revision: impact.lifecycle.revision,
        dependency_digest: impact.dependency_digest,
      });
      setMessage(state === "deleted" ? "资料已标记删除；原件、结果和链接审计保留。" : "资料已恢复可用。");
      setShowDeleted(true);
      await refresh(selected.id, true);
    } catch (failure) {
      setError(humanError(failure));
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

  return <section className={`material-library ${compact ? "compact" : ""}`} aria-label="上传资料库">
    <div className="material-library-heading">
      <div><strong>资料库</strong><span>上传或选择文件、文件夹</span></div>
      <div className="row-actions">
        <label className="fine-print material-library-deleted-toggle">
          <input type="checkbox" checked={showDeleted}
            onChange={event => setShowDeleted(event.target.checked)} />显示已删除
        </label>
        <button type="button" disabled={busy} onClick={() => fileInput.current?.click()}>{busy ? "处理中…" : "上传文件"}</button>
        <button type="button" disabled={busy} onClick={() => folderInput.current?.click()}>{busy ? "处理中…" : "上传文件夹"}</button>
        <input ref={fileInput} className="sr-only" type="file" multiple aria-label="选择资料文件"
          onChange={event => void upload("file", event.target.files)} />
        <input ref={folderInput} className="sr-only" type="file" multiple aria-label="选择资料文件夹"
          onChange={event => void upload("directory", event.target.files)} />
      </div>
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    {loading ? <p role="status">正在读取资料库…</p> : !items.length ? <p className="muted">还没有上传资料。文件与文件夹会保留原始字节，不会自动发送给模型。</p> : <>
      <ul className="material-library-list" aria-label="资料库条目">
        {items.map(item => <li key={item.id} className={selected?.id === item.id ? "selected" : ""}>
          <button type="button" onClick={() => setSelectedId(item.id)}>
            <span>{item.title}</span>
            <small>{item.lifecycle_state === "deleted" ? "已删除 · " : ""}{parseStatusName(item.document?.parse_status || "not_requested")} · {item.files?.length || 0} 个文件 · {item.node_link_count ? `${item.node_link_count} 个节点` : "未关联节点"}</small>
          </button>
        </li>)}
      </ul>
      {selected && <div className="material-library-detail">
        <div className="material-library-detail-heading">
          <div><strong>{selected.title}</strong><small>{document?.media_kind || "资料"} · {document ? `${Math.ceil(document.size_bytes / 1024)} KB` : time(selected.created_at)}</small></div>
          <div className="row-actions">
            {selected.lifecycle_state === "deleted"
              ? <button type="button" disabled={busy} onClick={() => void changeLifecycle("active")}>恢复资料</button>
              : <button type="button" disabled={busy} onClick={() => void changeLifecycle("deleted")}>标记删除</button>}
            <button type="button" disabled={selected.lifecycle_state === "deleted"} onClick={() => void startParse()}>{busy && runStatus ? `解析：${parseStatusName(runStatus)}` : document?.parse_status === "not_requested" ? "解析资料" : "重新解析"}</button>
            <button type="button" disabled={selected.lifecycle_state === "deleted"} onClick={() => void download()}>下载原件</button>
          </div>
        </div>
        {!!selected.skipped?.length && <details><summary>{selected.skipped.length} 个文件未纳入</summary><ul>{selected.skipped.map(item => <li key={item.path}><code>{item.path}</code> · {item.reason}</li>)}</ul></details>}
        {selected.lifecycle_state === "deleted" && <p className="notice">此资料已标记删除。原件、解析结果和节点链接审计保留；恢复前不读取正文。</p>}
        {objectUrl && document?.media_kind === "image" && <img className="material-library-image" src={objectUrl} alt={selected.title} />}
        {objectUrl && document?.media_kind === "pdf" && <iframe className="material-library-pdf" title={`PDF：${selected.title}`} src={objectUrl} sandbox="allow-scripts" />}
        {text && <pre className="material-library-text" aria-label="资料文本预览">{text}</pre>}
        {document?.media_kind === "directory" && !text && <p className="muted">目录已保存；其中没有可内嵌的文本文件。</p>}
        {document && ["docx", "pptx", "xlsx"].includes(document.media_kind) && <p className="muted">Office 原始文件已保存。B2 不提供正文或版式读取，下载后可用本地 Office 打开。</p>}
        {document && document.media_kind === "image" && <p className="fine-print">图片按原始字节保存；B2 只验证格式、尺寸与像素上限，不自动发送给模型。</p>}
        {parseResult && <details open><summary>最近解析结果 · {parseStatusName(parseResult.status)}</summary><pre>{JSON.stringify(resultBody || parseResult, null, 2)}</pre></details>}
        <div className="material-library-files"><strong>{files.length} 个纳入文件</strong>{files.map(file => <button type="button" key={file.path} onClick={() => {
          if (["text", "code"].includes(file.media_kind)) api.materialOriginalFile(selected.id, file.path, spaceId).then(value => value.blob.text()).then(setText).catch(failure => setError(humanError(failure)));
          else if (selected.document?.current_parse_result_id) void openResult(selected.document.current_parse_result_id);
        }}><code>{file.path}</code><small>{file.media_kind}</small></button>)}</div>
      </div>}
    </>}
  </section>;
}
