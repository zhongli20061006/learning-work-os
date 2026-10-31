import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { controlHeaders, materialOriginalUrl } from "../api";
import "./readers.css";

// The worker bytes did not change with the server MIME fix. Use a new cache key
// so existing browsers cannot reuse the old text/plain representation.
const moduleWorkerUrl = new URL(workerUrl, window.location.href);
moduleWorkerUrl.searchParams.set("module", "javascript-v1");
pdfjs.GlobalWorkerOptions.workerSrc = moduleWorkerUrl.href;

export type PdfSelection = {page: number; quote: string};

export function PdfReader({materialId, spaceId, title, onSelect, onAskTutor, askTutorDisabled = false}: {
  materialId: string;
  spaceId: string;
  title: string;
  onSelect?: (selection: PdfSelection | null) => void;
  onAskTutor?: (selection: PdfSelection) => void;
  askTutorDisabled?: boolean;
}) {
  const [document, setDocument] = useState<PDFDocumentProxy>();
  const [pageNumber, setPageNumber] = useState(1);
  const [scale, setScale] = useState(1.1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedText, setSelectedText] = useState<{value: PdfSelection; left: number; top: number}>();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const pageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    setLoading(true); setError(""); setDocument(undefined); setPageNumber(1); setSelectedText(undefined);
    const task = pdfjs.getDocument({
      url: materialOriginalUrl(materialId, spaceId),
      httpHeaders: controlHeaders(),
      withCredentials: false,
      disableAutoFetch: true,
      rangeChunkSize: 65536,
    });
    task.promise.then(next => {
      if (!active) return;
      setDocument(next);
      setLoading(false);
    }).catch(() => {
      if (!active) return;
      setError("PDF 无法打开；仍可下载原件后在本机查看。");
      setLoading(false);
    });
    return () => { active = false; void task.destroy(); };
  }, [materialId, spaceId]);

  useEffect(() => {
    if (!document) return;
    let active = true;
    const render = async () => {
      const page = await document.getPage(pageNumber);
      if (!active) return;
      const cssViewport = page.getViewport({scale});
      const outputScale = window.devicePixelRatio || 1;
      const canvas = canvasRef.current;
      if (!canvas) return;
      const viewport = page.getViewport({scale: scale * outputScale});
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      canvas.style.width = `${Math.floor(cssViewport.width)}px`;
      canvas.style.height = `${Math.floor(cssViewport.height)}px`;
      const context = canvas.getContext("2d");
      if (!context) return;
      await page.render({canvas, canvasContext: context, viewport}).promise;
      if (!active) return;
      const layer = textRef.current;
      if (!layer) return;
      layer.replaceChildren();
      layer.style.setProperty("--total-scale-factor", String(scale * page.userUnit));
      layer.style.setProperty("--scale-round-x", "1px");
      layer.style.setProperty("--scale-round-y", "1px");
      layer.style.width = `${Math.floor(cssViewport.width)}px`;
      layer.style.height = `${Math.floor(cssViewport.height)}px`;
      const textLayer = new pdfjs.TextLayer({
        textContentSource: page.streamTextContent(),
        container: layer,
        viewport: cssViewport,
      });
      await textLayer.render();
    };
    void render().catch(() => { if (active) setError("这一页无法渲染；可调整页码或下载原件。"); });
    return () => { active = false; };
  }, [document, pageNumber, scale]);

  const clearSelection = () => {setSelectedText(undefined); onSelect?.(null);};

  const capture = () => {
    const layer = textRef.current;
    const selection = window.getSelection();
    const quote = selection?.toString().replace(/\s+/g, " ").trim() || "";
    if (!layer || !selection || selection.rangeCount === 0 || !quote) { clearSelection(); return; }
    const range = selection.getRangeAt(0);
    if (!layer.contains(range.commonAncestorContainer)) { clearSelection(); return; }
    const value = {page: pageNumber, quote: quote.slice(0, 4000)};
    const page = pageRef.current;
    if (page) {
      const bounds = page.getBoundingClientRect();
      const selected = range.getBoundingClientRect();
      const left = Math.max(8, Math.min(selected.left - bounds.left, page.clientWidth - 116));
      const top = Math.max(8, Math.min(selected.bottom - bounds.top + 6, page.clientHeight - 44));
      setSelectedText({value, left: left + page.scrollLeft, top: top + page.scrollTop});
    }
    onSelect?.(value);
  };

  const total = document?.numPages || 0;
  return <div className="pdf-reader" aria-label={`PDF 阅读器：${title}`}>
    <div className="pdf-reader-toolbar">
      <button type="button" disabled={pageNumber <= 1} onClick={() => {clearSelection(); setPageNumber(page => Math.max(1, page - 1));}}>上一页</button>
      <span aria-live="polite">{loading ? "正在打开…" : `第 ${pageNumber} / ${total || "?"} 页`}</span>
      <button type="button" disabled={!total || pageNumber >= total} onClick={() => {clearSelection(); setPageNumber(page => Math.min(total, page + 1));}}>下一页</button>
      <button type="button" disabled={scale <= 0.6} onClick={() => {clearSelection(); setScale(value => Math.max(0.6, Number((value - 0.15).toFixed(2))));}}>缩小</button>
      <button type="button" disabled={scale >= 2.5} onClick={() => {clearSelection(); setScale(value => Math.min(2.5, Number((value + 0.15).toFixed(2))));}}>放大</button>
      <span className="fine-print">选中页面文字后可引用</span>
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    <div ref={pageRef} className="pdf-reader-page">
      <canvas ref={canvasRef} />
      <div ref={textRef} className="textLayer" onMouseUp={capture} onKeyUp={capture} />
      {selectedText && onAskTutor && <div className="pdf-selection-actions"
        style={{left: selectedText.left, top: selectedText.top}}>
        <button type="button" disabled={askTutorDisabled} onMouseDown={event => event.preventDefault()}
          onClick={() => onAskTutor(selectedText.value)}>询问导师</button>
      </div>}
    </div>
  </div>;
}
