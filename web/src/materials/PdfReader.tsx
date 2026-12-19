import {useEffect, useRef, useState} from "react";
import * as pdfjs from "pdfjs-dist";
import type {PDFDocumentProxy, RenderTask} from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import {controlHeaders, materialOriginalUrl} from "../api";
import type {PageImageCapture} from "./PageImageQuestion";
import {setUiPreference, usePdfTone, useTheme} from "../uiPreferences";
import "./readers.css";

const moduleWorkerUrl = new URL(workerUrl, window.location.href);
moduleWorkerUrl.searchParams.set("module", "javascript-v1");
pdfjs.GlobalWorkerOptions.workerSrc = moduleWorkerUrl.href;

const MAX_PAGE_IMAGE_BYTES = 1024 * 1024;
const MAX_PAGE_IMAGE_PIXELS = 4_000_000;
const MAX_PAGE_IMAGE_EDGE = 2048;

async function canvasToBoundedBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  const encode = (type: string, quality?: number) =>
    new Promise<Blob | null>(resolve => canvas.toBlob(resolve, type, quality));
  const png = await encode("image/png");
  if (png && png.size <= MAX_PAGE_IMAGE_BYTES) return png;
  for (const quality of [0.88, 0.75]) {
    const jpeg = await encode("image/jpeg", quality);
    if (jpeg && jpeg.size <= MAX_PAGE_IMAGE_BYTES) return jpeg;
  }
  throw new Error("此页图像在安全清晰度下超过 1,024 KiB 上限，密集扫描页暂不压缩成模糊图；请改用文字引用。");
}

export type PdfSelection = {page: number; quote: string};
type ZoomMode = "width" | "page" | "manual";
type Position = {page: number; mode: ZoomMode; scale: number};
// Tab-local UI state, bounded and containing no document text.
const readingPositions = new Map<string, Position>();

export function PdfReader({materialId, spaceId, title, onSelect, onAskTutor, askTutorDisabled = false,
  onAskPageImage, askPageImageDisabled = false,
  initialPage, sourceSha = "", parseResultId = "", onNavigatePage, onRead}: {
  materialId: string; spaceId: string; title: string;
  onSelect?: (selection: PdfSelection | null) => void;
  onAskTutor?: (selection: PdfSelection) => void; askTutorDisabled?: boolean;
  onAskPageImage?: (capture: PageImageCapture) => void; askPageImageDisabled?: boolean;
  initialPage?: number;
  sourceSha?: string; parseResultId?: string;
  onNavigatePage?: (page: number) => void;
  onRead?: (id: string, success: boolean) => void;
}) {
  const tone = usePdfTone();
  const dark = useTheme() === "tech-dark";
  const identity = [spaceId, materialId, sourceSha, parseResultId].join("/");
  const positions = useRef(initialPage === undefined ? readingPositions : new Map<string, Position>());
  const [document, setDocument] = useState<PDFDocumentProxy>();
  const [position, setPosition] = useState<Position>({page: initialPage ?? 1, mode: "width", scale: 1});
  const [displayScale, setDisplayScale] = useState(1);
  const displayZoom = Math.round(displayScale * 100);
  const [pageInput, setPageInput] = useState(() => String(initialPage ?? 1));
  const [zoomInput, setZoomInput] = useState("100");
  const [size, setSize] = useState({width: 0, height: 0});
  const [loading, setLoading] = useState(true);
  const [capturing, setCapturing] = useState(false);
  const [error, setError] = useState("");
  const [selectionError, setSelectionError] = useState("");
  const [selectedText, setSelectedText] = useState<PdfSelection>();
  const [selectionPosition, setSelectionPosition] = useState({left: 8, top: 8});
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const renderQueue = useRef<Promise<unknown>>(Promise.resolve());
  const positionIdentity = useRef("");

  useEffect(() => {
    if (positionIdentity.current === identity) {
      positions.current.set(identity, position);
      if (positions.current.size > 100) positions.current.delete(positions.current.keys().next().value!);
    }
  }, [identity, position]);
  useEffect(() => {
    let active = true;
    setLoading(true); setError(""); setDocument(undefined); setSelectedText(undefined);
    positionIdentity.current = identity;
    const remembered = positions.current.get(identity);
    setPosition(initialPage === undefined && remembered ? remembered : {page: initialPage ?? 1, mode: "width", scale: 1});
    const task = pdfjs.getDocument({url: materialOriginalUrl(materialId, spaceId),
      httpHeaders: controlHeaders(), withCredentials: false, disableAutoFetch: true, rangeChunkSize: 65536});
    void task.promise.then(next => {
      if (!active) return;
      if (initialPage !== undefined && (initialPage < 1 || initialPage > next.numPages)) {
        onRead?.(materialId, false);
        setError("原 PDF 页码已不可读取，请重新选择阅读位置。"); setLoading(false); return;
      }
      setDocument(next);
      setPosition(previous => ({...previous, page: Math.max(1, Math.min(next.numPages, previous.page))}));
      setLoading(false);
    }).catch(() => {
      if (active) {onRead?.(materialId, false); setError("PDF 无法打开；仍可下载原件后在本机查看。"); setLoading(false);}
    });
    return () => {active = false; void task.destroy();};
  }, [identity, materialId, spaceId, initialPage]);

  useEffect(() => {
    setPageInput(String(position.page));
  }, [position.page]);
  useEffect(() => {
    setZoomInput(String(displayZoom));
  }, [displayZoom]);

  useEffect(() => {
    const node = scrollRef.current;
    if (!node) return;
    let frame = 0;
    const measure = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (node.clientWidth <= 0 || node.clientHeight <= 0) return;
        const width = node.clientWidth - 12, height = node.clientHeight - 12;
        setSize(previous => previous.width === width && previous.height === height ? previous : {width, height});
      });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(node); measure();
    return () => {observer.disconnect(); cancelAnimationFrame(frame);};
  }, []);

  useEffect(() => {
    if (!document || !size.width || !size.height) return;
    let active = true;
    let canvasTask: RenderTask | undefined;
    let textTask: InstanceType<typeof pdfjs.TextLayer> | undefined;
    // Cancellation must settle before the next render reuses the canvas.
    const render = async () => {
      if (!active) return;
      const page = await document.getPage(position.page);
      if (!active) return;
      const natural = page.getViewport({scale: 1});
      const fitWidth = size.width / natural.width;
      const scale = position.mode === "manual" ? position.scale : position.mode === "page"
        ? Math.min(fitWidth, size.height / natural.height) : fitWidth;
      const viewport = page.getViewport({scale});
      const outputScale = Math.min(window.devicePixelRatio || 1, 2);
      const canvas = canvasRef.current, layer = textRef.current;
      if (!canvas || !layer) return;
      setError(""); setDisplayScale(scale);
      layer.replaceChildren();
      const pixelViewport = page.getViewport({scale: scale * outputScale});
      canvas.width = Math.ceil(pixelViewport.width); canvas.height = Math.ceil(pixelViewport.height);
      canvas.style.width = viewport.width + "px"; canvas.style.height = viewport.height + "px";
      const context = canvas.getContext("2d");
      if (!context) return;
      canvasTask = page.render({canvas, canvasContext: context, viewport: pixelViewport});
      await canvasTask.promise;
      if (!active) return;
      onRead?.(materialId, true);
      layer.style.setProperty("--total-scale-factor", String(scale * page.userUnit));
      layer.style.setProperty("--scale-round-x", "1px"); layer.style.setProperty("--scale-round-y", "1px");
      layer.style.width = viewport.width + "px"; layer.style.height = viewport.height + "px";
      textTask = new pdfjs.TextLayer({textContentSource: page.streamTextContent(), container: layer, viewport});
      await textTask.render();
    };
    const next = renderQueue.current.catch(() => undefined).then(render);
    renderQueue.current = next;
    void next.catch(failure => {
      if (active && failure?.name !== "RenderingCancelledException") {
        onRead?.(materialId, false);
        setError("这一页无法渲染；可调整页码或下载原件。");
      }
    });
    return () => {active = false; canvasTask?.cancel(); textTask?.cancel();};
  }, [document, position, size]);

  const clearSelection = () => {setSelectedText(undefined); setSelectionError(""); onSelect?.(null);};
  const capture = () => {
    const layer = textRef.current, selection = window.getSelection();
    const quote = selection?.toString().replace(/\s+/g, " ").trim() || "";
    if (!layer || !selection || !selection.rangeCount || !quote || !layer.contains(selection.getRangeAt(0).commonAncestorContainer)) {
      clearSelection(); return;
    }
    if (quote.length > 4096) {clearSelection(); setSelectionError("选文超过单条引用 4096 字限制，请缩小选区；未截断原文。"); return;}
    const value = {page: position.page, quote};
    const scroll = scrollRef.current;
    if (scroll) {
      const bounds = scroll.getBoundingClientRect(), rect = selection.getRangeAt(0).getBoundingClientRect();
      setSelectionPosition({left: Math.max(8, Math.min(rect.left - bounds.left, scroll.clientWidth - 132)) + scroll.scrollLeft,
        top: Math.max(8, Math.min(rect.bottom - bounds.top + 6, scroll.clientHeight - 42)) + scroll.scrollTop});
    }
    setSelectionError(""); setSelectedText(value); onSelect?.(value);
  };
  const total = document?.numPages || 0;
  const go = (page: number) => {
    const next = Math.max(1, Math.min(total || 1, page));
    clearSelection(); setPosition(value => ({...value, page: next})); scrollRef.current?.scrollTo(0, 0);
    if (total && next !== position.page) onNavigatePage?.(next);
  };
  const zoom = (scale: number) => {clearSelection(); setPosition(value => ({...value, mode: "manual", scale: Math.min(4, Math.max(.25, scale))}));};
  const commitPageInput = () => {
    const trimmed = pageInput.trim();
    const parsed = Number(trimmed);
    if (!trimmed || !Number.isFinite(parsed)) {
      setPageInput(String(position.page));
      return;
    }
    const next = Math.max(1, Math.min(total || 1, Math.round(parsed)));
    setPageInput(String(next));
    go(next);
  };
  const commitZoomInput = () => {
    const trimmed = zoomInput.trim();
    const parsed = Number(trimmed);
    if (!trimmed || !Number.isFinite(parsed)) {
      setZoomInput(String(displayZoom));
      return;
    }
    const nextPercent = Math.min(400, Math.max(25, Math.round(parsed)));
    setZoomInput(String(nextPercent));
    zoom(nextPercent / 100);
  };
  const capturePageImage = async () => {
    if (!document || !onAskPageImage || capturing) return;
    setCapturing(true); setError("");
    try {
      const page = await document.getPage(position.page);
      const natural = page.getViewport({scale: 1});
      const edgeScale = MAX_PAGE_IMAGE_EDGE / Math.max(natural.width, natural.height);
      const areaScale = Math.sqrt(MAX_PAGE_IMAGE_PIXELS / Math.max(1, natural.width * natural.height));
      const scale = Math.min(2, edgeScale, areaScale);
      const viewport = page.getViewport({scale});
      const offscreen = window.document.createElement("canvas");
      offscreen.width = Math.max(1, Math.ceil(viewport.width));
      offscreen.height = Math.max(1, Math.ceil(viewport.height));
      const context = offscreen.getContext("2d");
      if (!context) throw new Error("浏览器无法创建 PDF 页面画布。");
      await page.render({canvas: offscreen, canvasContext: context, viewport}).promise;
      const blob = await canvasToBoundedBlob(offscreen);
      onAskPageImage({
        sourceKind: "pdf_page",
        label: `第 ${position.page} / ${document.numPages} 页`,
        blob,
        width: offscreen.width,
        height: offscreen.height,
        scaled: scale < 2,
        locator: {kind: "pdf_page", page: position.page},
      });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "无法生成本页图片预览；仍可继续本地阅读。");
    } finally {
      setCapturing(false);
    }
  };
  return <div className="pdf-reader" data-pdf-tone={tone} aria-label={"PDF 阅读器：" + title} data-zoom-mode={position.mode}>
    <div className="pdf-reader-toolbar">
      <button type="button" disabled={position.page <= 1} onClick={() => go(position.page - 1)}>上一页</button>
      <label>页码 <input aria-label="PDF 页码" type="number" min="1" max={total || 1} value={pageInput}
        onChange={event => {
          const raw = event.target.value;
          setPageInput(raw);
          const page = Number(raw);
          if (raw.trim() && Number.isInteger(page) && page >= 1 && (!total || page <= total)) go(page);
        }}
        onBlur={commitPageInput}
        onKeyDown={event => {if (event.key === "Enter") {event.preventDefault(); commitPageInput();}}} /></label>
      <span aria-live="polite">{loading ? "正在打开…" : "第 " + position.page + " / " + (total || "?") + " 页"}</span>
      <button type="button" disabled={!total || position.page >= total} onClick={() => go(position.page + 1)}>下一页</button>
      <select aria-label="PDF 缩放模式" value={position.mode} onChange={event => {clearSelection(); setPosition(value => ({...value, mode: event.target.value as ZoomMode, scale: displayScale}));}}>
        <option value="width">适宽</option><option value="page">适页</option><option value="manual">手动缩放</option>
      </select>
      <button type="button" aria-label="缩小 PDF" disabled={displayScale <= .25} onClick={() => zoom(displayScale - .15)}>−</button>
      <label><input aria-label="PDF 缩放百分比" type="number" min="25" max="400" value={zoomInput}
        onChange={event => {
          const raw = event.target.value;
          setZoomInput(raw);
          const value = Number(raw);
          if (raw.trim() && Number.isFinite(value) && value >= 25 && value <= 400) zoom(value / 100);
        }}
        onBlur={commitZoomInput}
        onKeyDown={event => {if (event.key === "Enter") {event.preventDefault(); commitZoomInput();}}} />%</label>
      <button type="button" aria-label="放大 PDF" disabled={displayScale >= 4} onClick={() => zoom(displayScale + .15)}>+</button>
      {onAskTutor && <button type="button" disabled={!selectedText || askTutorDisabled} onPointerDown={event => event.preventDefault()}
        onClick={() => selectedText && onAskTutor(selectedText)}>询问导师</button>}
      {onAskPageImage && <button type="button" disabled={loading || !document || capturing || askPageImageDisabled}
        onClick={() => void capturePageImage()}>{capturing ? "生成预览中…" : "发本页图提问"}</button>}
      <button type="button" className="pdf-tone" disabled={!dark} onPointerDown={event => event.preventDefault()}
        onClick={() => setUiPreference("pdfTone", tone === "soft" ? "original" : "soft")}>
        {tone === "soft" ? "原稿白底" : "柔和反色"}
      </button>
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    {selectionError && <p className="error-text" role="alert">{selectionError}</p>}
    <div ref={scrollRef} className="pdf-reader-page" tabIndex={0} onPointerUp={capture} onKeyUp={capture}>
      <div className="pdf-page-content"><canvas ref={canvasRef} /><div ref={textRef} className="textLayer" /></div>
      {selectedText && onAskTutor && <div className="pdf-selection-actions" style={selectionPosition}
        onPointerUp={event => event.stopPropagation()} onKeyUp={event => event.stopPropagation()}>
        <button type="button" disabled={askTutorDisabled} onPointerDown={event => event.preventDefault()}
          onClick={() => onAskTutor(selectedText)}>询问导师</button>
      </div>}
    </div>
  </div>;
}
