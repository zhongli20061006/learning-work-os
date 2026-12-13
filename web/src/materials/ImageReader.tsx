import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { PageImageCapture } from "./PageImageQuestion";
import "./readers.css";

const MAX_PAGE_IMAGE_BYTES = 1024 * 1024;
const MAX_PAGE_IMAGE_PIXELS = 4_000_000;
const MAX_PAGE_IMAGE_EDGE = 2048;

async function exportBitmapRegion(
  bitmap: ImageBitmap,
  box: { x: number; y: number; width: number; height: number },
): Promise<{ blob: Blob; width: number; height: number; scaled: boolean }> {
  const edgeRatio = MAX_PAGE_IMAGE_EDGE / Math.max(box.width, box.height);
  const areaRatio = Math.sqrt(MAX_PAGE_IMAGE_PIXELS / Math.max(1, box.width * box.height));
  const ratio = Math.min(1, edgeRatio, areaRatio);
  const width = Math.max(1, Math.round(box.width * ratio));
  const height = Math.max(1, Math.round(box.height * ratio));
  const canvas = window.document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("浏览器无法创建图片画布。");
  ctx.drawImage(bitmap, box.x, box.y, box.width, box.height, 0, 0, width, height);
  const encode = (type: string, quality?: number) =>
    new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, quality));
  const png = await encode("image/png");
  if (png && png.size <= MAX_PAGE_IMAGE_BYTES) return { blob: png, width, height, scaled: ratio < 1 };
  for (const quality of [0.88, 0.75]) {
    const jpeg = await encode("image/jpeg", quality);
    if (jpeg && jpeg.size <= MAX_PAGE_IMAGE_BYTES) return { blob: jpeg, width, height, scaled: ratio < 1 };
  }
  throw new Error("当前图片超过 1,024 KiB 上限，请框选局部区域后重试。");
}

export type ImageRegion = {
  x: number; y: number; width: number; height: number;
  display_width: number; display_height: number; orientation: number;
};

/** EXIF orientation from the first APP1 segment; PNG/WebP report 1. */
function jpegOrientation(view: DataView): number {
  if (view.byteLength < 4 || view.getUint16(0) !== 0xffd8) return 1;
  let offset = 2;
  while (offset + 4 <= view.byteLength) {
    const marker = view.getUint16(offset);
    if ((marker & 0xff00) !== 0xff00) return 1;
    const length = view.getUint16(offset + 2);
    if (marker === 0xffe1 && offset + 10 < view.byteLength && view.getUint32(offset + 4) === 0x45786966) {
      const tiff = offset + 10;
      const little = view.getUint16(tiff) === 0x4949;
      const ifd = tiff + view.getUint32(tiff + 4, little);
      const entries = view.getUint16(ifd, little);
      for (let index = 0; index < entries; index += 1) {
        const entry = ifd + 2 + index * 12;
        if (entry + 12 > view.byteLength) return 1;
        if (view.getUint16(entry, little) === 0x0112) {
          const value = view.getUint16(entry + 8, little);
          return value >= 1 && value <= 8 ? value : 1;
        }
      }
      return 1;
    }
    offset += 2 + length;
  }
  return 1;
}

export function ImageReader({materialId, spaceId, title, onSelect, onAskPageImage, askPageImageDisabled = false}: {
  materialId: string;
  spaceId: string;
  title: string;
  onSelect?: (region: ImageRegion | null) => void;
  onAskPageImage?: (capture: PageImageCapture) => void;
  askPageImageDisabled?: boolean;
}) {
  const [bitmap, setBitmap] = useState<ImageBitmap>();
  const [orientation, setOrientation] = useState(1);
  const [scale, setScale] = useState(1);
  const [region, setRegion] = useState<{x: number; y: number; width: number; height: number}>();
  const [capturing, setCapturing] = useState(false);
  const [error, setError] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drag = useRef<{x: number; y: number} | null>(null);

  useEffect(() => {
    let active = true;
    setError(""); setRegion(undefined); setBitmap(undefined);
    void (async () => {
      try {
        const blob = await api.materialOriginal(materialId, spaceId);
        const buffer = await blob.blob.arrayBuffer();
        const view = new DataView(buffer);
        const detected = jpegOrientation(view);
        const next = await createImageBitmap(blob.blob, {imageOrientation: "from-image"});
        const fit = Math.min(1, 720 / Math.max(next.width, next.height));
        if (!active) { next.close(); return; }
        setOrientation(detected);
        setBitmap(next);
        setScale(Number(fit.toFixed(3)) || 1);
      } catch {
        if (active) setError("图片无法解码；仍可下载原件后在本机查看。");
      }
    })();
    return () => { active = false; };
  }, [materialId, spaceId]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!bitmap || !canvas) return;
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    canvas.style.width = `${Math.round(bitmap.width * scale)}px`;
    canvas.style.height = `${Math.round(bitmap.height * scale)}px`;
    const context = canvas.getContext("2d");
    if (!context) return;
    const paint = () => {
      context.clearRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0);
      if (!region) return;
      const colors = getComputedStyle(canvas);
      context.strokeStyle = colors.getPropertyValue("--media-stroke").trim();
      context.lineWidth = Math.max(1, 2 / scale);
      context.strokeRect(region.x, region.y, region.width, region.height);
      context.fillStyle = colors.getPropertyValue("--media-fill").trim();
      context.fillRect(region.x, region.y, region.width, region.height);
    };
    paint();
    if (!region) return;
    const observer = new MutationObserver(paint);
    observer.observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]});
    return () => observer.disconnect();
  }, [bitmap, region, scale]);

  const point = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return {x: 0, y: 0};
    const rect = canvas.getBoundingClientRect();
    const x = Math.round((event.clientX - rect.left) / scale);
    const y = Math.round((event.clientY - rect.top) / scale);
    return {
      x: Math.min(Math.max(0, x), canvas.width),
      y: Math.min(Math.max(0, y), canvas.height),
    };
  };

  const emit = (value: {x: number; y: number; width: number; height: number}) => {
    if (!bitmap) return;
    onSelect?.({
      x: value.x, y: value.y, width: value.width, height: value.height,
      display_width: bitmap.width, display_height: bitmap.height, orientation,
    });
  };

  const buildCapture = async (mode: "full" | "region", activeRegion = region) => {
    if (!bitmap) throw new Error("图片尚未加载完成。");
    const useRegion = mode === "region" && activeRegion;
    const box = useRegion
      ? activeRegion
      : {x: 0, y: 0, width: bitmap.width, height: bitmap.height};
    const exported = await exportBitmapRegion(bitmap, box);
    return {
      sourceKind: (useRegion ? "image_region" : "image_full") as "image_region" | "image_full",
      label: useRegion
        ? `图片选区 ${activeRegion.width} × ${activeRegion.height}`
        : `整张图片 ${bitmap.width} × ${bitmap.height}`,
      blob: exported.blob,
      width: exported.width,
      height: exported.height,
      scaled: exported.scaled,
      locator: useRegion
        ? {
            kind: "image_region",
            x: activeRegion.x,
            y: activeRegion.y,
            width: activeRegion.width,
            height: activeRegion.height,
            display_width: bitmap.width,
            display_height: bitmap.height,
            orientation,
          }
        : {kind: "image_full"},
    };
  };

  const openPageImage = async () => {
    if (!bitmap || !onAskPageImage || capturing) return;
    setCapturing(true); setError("");
    try {
      const snapshotRegion = region ? {...region} : undefined;
      const initial = await buildCapture(snapshotRegion ? "region" : "full", snapshotRegion);
      onAskPageImage({
        ...initial,
        canSwitchFull: Boolean(snapshotRegion),
        switchMode: snapshotRegion ? (mode) => buildCapture(mode, snapshotRegion) : undefined,
      });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "无法生成图片预览；仍可继续本地查看。");
    } finally {
      setCapturing(false);
    }
  };

  return <div className="image-reader" aria-label={`图片阅读器：${title}`}>
    <div className="image-reader-toolbar">
      <button type="button" disabled={!bitmap || scale <= 0.2} onClick={() => setScale(value => Math.max(0.2, Number((value - 0.1).toFixed(2))))}>缩小</button>
      <span aria-live="polite">{bitmap ? `${bitmap.width} × ${bitmap.height} · ${Math.round(scale * 100)}%` : "正在解码…"}</span>
      <button type="button" disabled={!bitmap || scale >= 3} onClick={() => setScale(value => Math.min(3, Number((value + 0.1).toFixed(2))))}>放大</button>
      <button type="button" disabled={!region} onClick={() => {setRegion(undefined); onSelect?.(null);}}>清除选框</button>
      <button type="button" disabled={!region} onClick={() => region && emit(region)}>引用此区域</button>
      {onAskPageImage && <button type="button" disabled={!bitmap || capturing || askPageImageDisabled} onClick={() => void openPageImage()}>{capturing ? "生成预览中…" : "发本页图提问"}</button>}
      <span className="fine-print">引用只发位置；点击「发本页图提问」可在确认后发送图片像素</span>
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    {region && <p className="fine-print">已选区域：x {region.x} · y {region.y} · {region.width} × {region.height}</p>}
    <div className="image-reader-scroll">
      <canvas ref={canvasRef}
        onPointerDown={event => {
          const start = point(event);
          drag.current = start;
          setRegion(undefined);
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={event => {
          const start = drag.current;
          if (!start) return;
          const current = point(event);
          setRegion({
            x: Math.min(start.x, current.x), y: Math.min(start.y, current.y),
            width: Math.abs(current.x - start.x), height: Math.abs(current.y - start.y),
          });
        }}
        onPointerUp={event => {
          const start = drag.current;
          drag.current = null;
          event.currentTarget.releasePointerCapture(event.pointerId);
          if (!start || !region || region.width < 4 || region.height < 4) { setRegion(undefined); onSelect?.(null); return; }
          emit(region);
        }} />
    </div>
  </div>;
}
