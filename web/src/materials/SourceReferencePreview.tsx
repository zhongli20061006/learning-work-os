import {lazy, Suspense, useEffect, useRef, useState} from "react";
import {api} from "../api";
import type {SourceReference} from "../types";
import {humanError} from "../ui";
import {describeReference} from "./references";
const PdfReader = lazy(() => import("./PdfReader").then(module => ({default: module.PdfReader})));
const DocxReader = lazy(() => import("./DocxReader").then(module => ({default: module.DocxReader})));

/** Never resolves a historical locator through the latest parse result. */
export function SourceReferencePreview({reference, spaceId, onClose}: {reference: SourceReference; spaceId?: string; onClose: () => void}) {
  const [text, setText] = useState("");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [image, setImage] = useState("");
  const [docxBody, setDocxBody] = useState<Record<string, unknown>>();
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {const previous = window.document.activeElement as HTMLElement; closeButton.current?.focus();
    const close = (event: KeyboardEvent) => {if (event.key === "Escape") onClose();};
    window.addEventListener("keydown", close); return () => {window.removeEventListener("keydown", close); previous?.focus();};}, []);
  useEffect(() => {
    let alive = true; let url = "";
    setReady(false); setText(""); setError(""); setImage(""); setDocxBody(undefined);
    void (async () => {
      try {
        if (reference.hidden) throw new Error("原资料已关闭，不能定位正文。");
        const current = await api.materialDocument(reference.material_id, spaceId);
        if (current.document.source_sha256 !== reference.source_sha256) throw new Error("原件版本不匹配；没有跳转到当前版本。");
        if (reference.kind === "image_region") {
          const response = await api.materialOriginal(reference.material_id, spaceId);
          url = URL.createObjectURL(response.blob); if (alive) setImage(url);
        } else if (reference.kind === "pdf_page" && !reference.parse_result_id) {
          // Unparsed scanned PDFs can still jump back to their verified original page.
        } else {
          if (!reference.parse_result_id) throw new Error("缺少原始解析版本。");
          const result = await api.materialParseResult(reference.material_id, reference.parse_result_id, spaceId);
          if (result.result.source_sha256 !== reference.source_sha256) throw new Error("原解析版本与原件不匹配。");
          const body = result.body.document as Record<string, unknown> | undefined;
          const position = reference.locator;
          if (reference.kind === "docx_block") {
            const block = (body?.blocks as Array<Record<string, unknown>> | undefined)?.find(item => item.block_id === position.block_id);
            if (!block) throw new Error("原版本文段不存在。");
            if (alive) setDocxBody(result.body);
          } else if (reference.kind === "pptx_shape") {
            const slide = (body?.slides as Array<Record<string, unknown>> | undefined)?.find(item => item.slide === position.slide);
            const shape = (slide?.shapes as Array<Record<string, unknown>> | undefined)?.find(item => item.shape_id === position.shape_id);
            if (!shape) throw new Error("原版本形状不存在。");
            if (alive) setText(String(shape.text || JSON.stringify(shape.rows || [])));
          } else if (reference.kind === "xlsx_range") {
            const sheet = (body?.sheets as Array<Record<string, unknown>> | undefined)?.find(item => item.name === position.sheet);
            const coordinates = (value: string) => {const match = /^([A-Z]+)([0-9]+)$/i.exec(value); if (!match) return [0, 0];
              return [match[1].toUpperCase().split("").reduce((column, char) => column * 26 + char.charCodeAt(0) - 64, 0), Number(match[2])];};
            const range = String(position.range).split(":"); const start = coordinates(range[0]); const end = coordinates(range[1] || range[0]);
            const cells = (sheet?.cells as Array<Record<string, unknown>> | undefined)?.filter(item => {const [column, row] = coordinates(String(item.ref));
              return column >= start[0] && column <= end[0] && row >= start[1] && row <= end[1];});
            if (!cells?.length) throw new Error("原版本单元格不存在。");
            if (alive) setText(cells.map(cell => `${String(cell.ref)}: ${String(cell.value ?? cell.formula ?? "")}`).join("\n"));
          }
        }
        if (alive) setReady(true);
      } catch (failure) {if (alive) setError(humanError(failure));}
    })();
    return () => {alive = false; if (url) URL.revokeObjectURL(url);};
  }, [reference, spaceId]);
  return <section role="dialog" aria-modal="true" aria-label="原版本引用定位" className="source-reference-preview">
    <button ref={closeButton} type="button" onClick={onClose}>关闭原文定位</button>
    <h3>{reference.material_title} · {describeReference(reference)}</h3>
    <p className="fine-print">原件 {reference.source_sha256.slice(0, 12)} · 解析版本 {reference.parse_result_id || "原始图片"}</p>
    {error ? <p role="alert">{error}</p> : !ready ? <p role="status">正在核对原版本…</p> : reference.kind === "pdf_page" && spaceId
      ? <Suspense fallback={<p>正在打开原页…</p>}><PdfReader materialId={reference.material_id} spaceId={spaceId} title={reference.material_title} initialPage={Number(reference.locator.page)} sourceSha={reference.source_sha256} parseResultId={reference.parse_result_id || ""} /></Suspense>
      : docxBody ? <Suspense fallback={<p>正在打开原文段…</p>}><DocxReader materialId={reference.material_id} spaceId={spaceId} sourceSha={reference.source_sha256}
          parseResultId={reference.parse_result_id || ""} body={docxBody} initialBlockId={Number(reference.locator.block_id)} readOnly /></Suspense>
      : image ? <figure><svg role="img" aria-label="原始图片与引用区域" viewBox={`0 0 ${Number(reference.locator.display_width)} ${Number(reference.locator.display_height)}`}>
        <image href={image} width={Number(reference.locator.display_width)} height={Number(reference.locator.display_height)} />
        <rect x={Number(reference.locator.x)} y={Number(reference.locator.y)} width={Number(reference.locator.width)} height={Number(reference.locator.height)} fill="var(--media-fill)" stroke="var(--media-stroke)" strokeWidth="2" />
      </svg><figcaption>{describeReference(reference)}</figcaption></figure>
      : <pre className="pre-wrap">{text || reference.source_text || "此位置没有可读文字。"}</pre>}
  </section>;
}
