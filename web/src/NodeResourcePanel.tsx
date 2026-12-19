import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { domainApi } from "./domainApi";
import type { Draft, LearningNodeResource, SessionMessage } from "./domainTypes";
import type { Material, NodeMaterialLink, Run } from "./types";
import { humanError } from "./ui";
import { MaterialLibraryPanel, parseStatusName } from "./MaterialLibraryPanel";
import type {ReadingLocator} from "./learning/resumeApi";
import type {ActivityTarget} from "./learning/activityApi";

import { learningResourceTarget } from "./learningResources";

export function NodeResourcePanel({nodeId, spaceId, selectedId, onSelect, onReferencesSaved, onPageImageSent, tutorSessionId, tutorBusy, managementOpen, onManagementOpenChange, focusReading, initialMaterialId, initialLocator, nodeTarget}: {
  nodeId: string; spaceId: string; selectedId: string; onSelect: (id: string) => void;
  tutorSessionId?: string; tutorBusy?: boolean; managementOpen: boolean; focusReading?: boolean; onManagementOpenChange: (open: boolean) => void;
  onReferencesSaved?: (sessionId: string, draft: Draft, focusTutor?: boolean) => void;
  onPageImageSent?: (sessionId: string, result: {message: SessionMessage; run: Run | null}) => void;
  initialMaterialId?: string; initialLocator?: ReadingLocator; nodeTarget?: Extract<ActivityTarget, {kind: "node"}>;
}) {
  const [showLink, setShowLink] = useState(false);
  const [resources, setResources] = useState<LearningNodeResource[]>([]);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [closed, setClosed] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [frameStatus, setFrameStatus] = useState("");
  const [uploadedLinks, setUploadedLinks] = useState<NodeMaterialLink[]>([]);
  const [collectionRevision, setCollectionRevision] = useState(0);
  const [libraryItems, setLibraryItems] = useState<Material[]>([]);
  const [materialChoice, setMaterialChoice] = useState("");
  const [materialBusy, setMaterialBusy] = useState(false);
  const [libraryRefreshSignal, setLibraryRefreshSignal] = useState(0);
  const libraryRead = useRef(0);
  const selectRef = useRef(onSelect);
  const selectedRef = useRef(selectedId);
  selectRef.current = onSelect;
  selectedRef.current = selectedId;
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    domainApi.nodeResources(nodeId, controller.signal).then(items => {
      if (controller.signal.aborted) return;
      setResources(items);
      if (!items.some(item => item.id === selectedRef.current)) selectRef.current(items[0]?.id || "");
    }).catch(failure => {if (!controller.signal.aborted) setError(humanError(failure));})
      .finally(() => {if (!controller.signal.aborted) setLoading(false);});
    return () => controller.abort();
  }, [nodeId]);
  useEffect(() => {setClosed(false); setFrameStatus("");}, [selectedId]);
  const refreshUploaded = async () => {
    const ticket = ++libraryRead.current;
    try {
      const [links, library] = await Promise.all([api.nodeMaterials(nodeId), api.materialLibrary(spaceId)]);
      if (ticket !== libraryRead.current) return;
      setUploadedLinks(links.items);
      setCollectionRevision(links.collection_revision);
      setLibraryItems(library.items);
      const available = library.items.filter(item => !links.items.some(link => link.material_id === item.id));
      setMaterialChoice(previous => available.some(item => item.id === previous)
        ? previous : available[0]?.id || "");
    } catch (failure) {
      if (ticket === libraryRead.current) setError(humanError(failure));
    }
  };
  useEffect(() => {
    void refreshUploaded();
    return () => {libraryRead.current++;};
  }, [nodeId, spaceId]);
  const autoLinkUploaded = async (materialIds: string[]) => {
    setMaterialBusy(true);
    setError("");
    const failed: string[] = [];
    let linked = 0;
    try {
      let collection = await api.nodeMaterials(nodeId);
      let revision = collection.collection_revision;
      const existing = new Set(collection.items.map(link => link.material_id));
      for (const materialId of materialIds) {
        if (existing.has(materialId)) {linked++; continue;}
        try {
          const result = await api.linkNodeMaterial(nodeId, {
            material_id: materialId, request_id: crypto.randomUUID(), expected_revision: revision,
          });
          revision = result.link.revision;
          existing.add(materialId);
          linked++;
        } catch (failure) {
          // Recover the collection version after a concurrent link or an unknown response.
          const latest = await api.nodeMaterials(nodeId).catch(() => undefined);
          if (latest) {
            collection = latest;
            revision = collection.collection_revision;
            for (const link of collection.items) existing.add(link.material_id);
          }
          if (latest?.items.some(link => link.material_id === materialId)) linked++;
          else failed.push(`${materialId}（${humanError(failure)}）`);
        }
      }
      return {linked, failed};
    } finally {
      await refreshUploaded();
      setMaterialBusy(false);
    }
  };
  const linkUploaded = async () => {
    if (!materialChoice || materialBusy) return;
    setMaterialBusy(true); setError("");
    try {
      await api.linkNodeMaterial(nodeId, {
        material_id: materialChoice, request_id: crypto.randomUUID(), expected_revision: collectionRevision,
      });
      await refreshUploaded();
      setLibraryRefreshSignal(value => value + 1);
    } catch (failure) {setError(humanError(failure));}
    finally {setMaterialBusy(false);}
  };
  const unlinkUploaded = async (link: NodeMaterialLink) => {
    if (materialBusy) return;
    setMaterialBusy(true); setError("");
    try {
      await api.unlinkNodeMaterial(nodeId, link.id, {
        request_id: crypto.randomUUID(), expected_revision: link.revision,
      });
      await refreshUploaded();
      setLibraryRefreshSignal(value => value + 1);
    } catch (failure) {setError(humanError(failure));}
    finally {setMaterialBusy(false);}
  };
  const reload = async (preferredId?: string) => {
    const items = await domainApi.nodeResources(nodeId);
    setResources(items);
    onSelect(preferredId && items.some((item) => item.id === preferredId)
      ? preferredId : items[0]?.id || "");
  };

  const add = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextUrl = url.trim();
    if (!nextUrl || saving) return;
    const target = learningResourceTarget(nextUrl);
    if (!target) {setError("只接受不含用户名或密码的 HTTP(S) 资料地址。"); return;}
    if (!target.embedUrl && target.reason?.startsWith("本应用")) {setError(target.reason); return;}
    setSaving(true);
    setError("");
    try {
      const resource = await domainApi.createNodeResource(nodeId, {
        url: nextUrl,
        ...(title.trim() ? {title: title.trim()} : {}),
      });
      await reload(resource.id);
      setUrl("");
      setTitle("");
      setClosed(false); setShowLink(true);
    } catch (failure) {
      setError(humanError(failure));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (resource: LearningNodeResource) => {
    if (!window.confirm(`从「${resource.title}」节点资料中移除此链接？`)) return;
    setError("");
    try {
      await domainApi.deleteNodeResource(nodeId, resource);
      await reload(selectedId === resource.id ? undefined : selectedId);
    } catch (failure) {
      setError(humanError(failure));
    }
  };

  const selected = resources.find(item => item.id === selectedId);
  const target = selected ? learningResourceTarget(selected.url) : undefined;
  const management = <>
    <details className="node-resource-manage" open={!resources.length}>
      <summary>添加资料链接</summary>
      <form className="node-resource-add" onSubmit={event => void add(event)}>
        <label>网页 URL<input type="url" value={url} onChange={event => setUrl(event.target.value)} placeholder="https://…" required /></label>
        <label>显示名称（可选）<input value={title} onChange={event => setTitle(event.target.value)} maxLength={200} /></label>
        <button type="submit" disabled={saving}>{saving ? "保存中…" : "保存链接"}</button>
      </form>
    </details>
    {error && <p className="error-text" role="alert">{error}</p>}
    {loading ? <p role="status">正在读取节点资料…</p> : !resources.length ? <p className="muted">保存文档或 B 站公开 BV 视频链接，边学习边和导师讨论。</p> :
      <ul className="node-resource-list">
        {resources.map(resource => {
          const safe = learningResourceTarget(resource.url);
          return <li key={resource.id} className={selectedId === resource.id ? "selected" : ""}>
            <button type="button" className="node-resource-select" onClick={() => {onSelect(resource.id); setClosed(false); setShowLink(true); onManagementOpenChange(false);}}>{resource.title}</button>
            {safe && <a href={safe.externalUrl} target="_blank" rel="noopener noreferrer" aria-label={`在外部浏览器打开：${resource.title}`}>↗</a>}
            <button type="button" className="quiet" aria-label={`移除资料：${resource.title}`} onClick={() => void remove(resource)}>移除</button>
          </li>;
        })}
      </ul>}
    <section className="node-uploaded-materials" aria-label="节点资料库文件">
      <strong>资料库文件</strong>
      {uploadedLinks.length ? <ul className="node-material-links">
        {uploadedLinks.map(link => <li key={link.id}>
          <span>{link.material.title}<small>{link.material.document?.media_kind || "资料"} · {parseStatusName(link.material.document?.parse_status || "not_requested")} · 关联 v{link.revision}</small></span>
          <button type="button" className="quiet" disabled={materialBusy} onClick={() => void unlinkUploaded(link)}>解除关联</button>
        </li>)}
      </ul> : <p className="muted">尚未把上传资料关联到本节点。解除关联不会删除资料库原件或其他节点链接。</p>}
      {!!libraryItems.length && <div className="node-material-link-add">
        <select aria-label="选择要关联的资料" value={materialChoice} onChange={event => setMaterialChoice(event.target.value)}>
          {libraryItems.map(item => <option key={item.id} value={item.id} disabled={uploadedLinks.some(link => link.material_id === item.id)}>
            {item.title}{uploadedLinks.some(link => link.material_id === item.id) ? "（已关联）" : ""}
          </option>)}
        </select>
        <button type="button" disabled={materialBusy || !materialChoice || uploadedLinks.some(link => link.material_id === materialChoice)} onClick={() => void linkUploaded()}>关联资料</button>
      </div>}
    </section>
  </>;
  return <section className="node-resource-pane node-resource-workspace" aria-label="节点学习资料">
    {showLink && !focusReading && <button className="quiet node-resource-link-toggle" onClick={() => {setShowLink(false); onManagementOpenChange(true);}}>切换资料</button>}
    {selected && !focusReading && <button className="quiet node-resource-link-toggle" onClick={() => setShowLink(value => !value)}>{showLink ? "返回资料库正文" : `查看链接：${selected.title}`}</button>}
    <div className="node-resource-viewer" hidden={!showLink || !selected}>
      <div className="node-resource-viewer-heading">
        <strong>{selected?.title}</strong>
        {target && <a href={target.externalUrl} target="_blank" rel="noopener noreferrer">外部浏览器打开 ↗</a>}
        <button onClick={() => {setClosed(false); setReloadKey(value => value + 1); setFrameStatus("");}}>重新加载</button>
        <button onClick={() => setClosed(true)}>关闭资料</button>
      </div>
      <p className="node-resource-viewer-status">{target?.reason || (!target ? "此链接不符合安全地址规则，已停止内嵌。" : closed ? "资料已关闭，重新加载可再次打开。" : frameStatus || "正在加载。若空白、受限或无法播放，请使用外部浏览器打开。")}</p>
      {!closed && target?.embedUrl && <iframe key={`${selected?.id}:${reloadKey}`} title={`学习资料：${selected?.title}`}
        src={target.embedUrl} sandbox={target.kind === "bilibili" ? "allow-scripts allow-same-origin" : "allow-scripts"}
        allow={target.kind === "bilibili" ? "fullscreen https://player.bilibili.com" : undefined}
        referrerPolicy="no-referrer" loading="lazy"
        onLoad={() => setFrameStatus("页面已触发加载；实际显示与播放请自行查看。受阻时可外部打开。")}
        onError={() => setFrameStatus("资料加载失败，请重新加载或使用外部浏览器打开。")}
      />}
    </div>
    <div className="node-resource-library-host" hidden={showLink && Boolean(selected)}>
      <MaterialLibraryPanel spaceId={spaceId} compact presentation="workspace"
        initialMaterialId={initialMaterialId} initialLocator={initialLocator} nodeTarget={nodeTarget}
        managementOpen={managementOpen} focusReading={focusReading} onManagementOpenChange={onManagementOpenChange}
        managementContent={management} onSelectMaterial={() => setShowLink(false)}
        onMaterialsUploaded={autoLinkUploaded} onLibraryChanged={() => void refreshUploaded()} refreshSignal={libraryRefreshSignal}
        onReferencesSaved={onReferencesSaved} onPageImageSent={onPageImageSent} tutorSessionId={tutorSessionId} tutorBusy={tutorBusy} />
    </div>

    <p className="fine-print node-resource-footnote">链接保存于当前节点；上传文件属于当前 Space，关联关系见资料管理。跨域阅读位置与视频进度不自动同步，视频不自动播放。</p>
  </section>;
}
