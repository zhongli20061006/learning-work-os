import {createElement, useEffect, useLayoutEffect, useMemo, useRef, useState} from "react";
import {controlHeaders} from "../api";
import type {SourceReferenceInput} from "../types";
import type {OfficeSelection} from "./OfficeReader";
import "./readers.css";

type Block = {block_id: number; kind?: string; text?: string; style?: string; heading_level?: number;
  rows?: string[][]; cells?: Array<Array<{col_span?: number; row_span?: number; covered?: boolean}>>;
  inlines?: Array<{kind: string; text?: string; asset_id?: string; inline_id?: string; reason?: string}>};
type Asset = {asset_id: string; mime: string; width: number; height: number};
type Props = {materialId: string; sourceSha: string; parseResultId: string; body: Record<string, unknown>;
  spaceId?: string; onSelect?: (selection: OfficeSelection) => void;
  onAskTutor?: (selection: OfficeSelection) => void; askTutorDisabled?: boolean;
  initialBlockId?: number; readOnly?: boolean; focusReading?: boolean;
  onNavigateBlock?: (blockId: number) => void};
const readingPositions = new Map<string, {id: number; offset: number}>();
const normalized = (value: string) => value.normalize("NFKC").replace(/\s+/g, " ").trim().toLocaleLowerCase();
function headingLevel(block: Block, legacy: boolean) {
  if (Number.isInteger(block.heading_level) && block.heading_level! >= 1 && block.heading_level! <= 9) return block.heading_level!;
  if (!legacy) return undefined;
  const match = /^(?:heading|标题)\s*([1-9])$/i.exec(block.style || "");
  return match ? Number(match[1]) : undefined;
}

function DocxImage({asset, materialId, parseResultId, spaceId}: {asset?: Asset; materialId: string; parseResultId: string; spaceId?: string}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    setUrl(""); setError("");
    if (!asset || !["image/png", "image/jpeg"].includes(asset.mime)) {setError("此图片格式未受支持或缺少冻结资产。"); return;}
    let alive = true, objectUrl = "";
    const controller = new AbortController();
    const path = "/api/v1/materials/" + encodeURIComponent(materialId) + "/parse-results/" + encodeURIComponent(parseResultId)
      + "/assets/" + encodeURIComponent(asset.asset_id) + (spaceId ? "?space_id=" + encodeURIComponent(spaceId) : "");
    void fetch(path, {headers: controlHeaders(), signal: controller.signal}).then(async response => {
      if (!response.ok) throw new Error("原版本图片不可读取。");
      const mime = response.headers.get("content-type")?.split(";")[0];
      if (!mime || !["image/png", "image/jpeg"].includes(mime)) throw new Error("图片类型与安全读取合同不符。");
      const blob = await response.blob();
      if (blob.size > 524288) throw new Error("图片超出读取预算。");
      if (alive) {objectUrl = URL.createObjectURL(blob); setUrl(objectUrl);}
    }).catch(failure => {if (alive && failure.name !== "AbortError") setError(failure.message);});
    return () => {alive = false; controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl);};
  }, [asset, materialId, parseResultId, spaceId]);
  return <span className="docx-inline-image" contentEditable={false} data-source-decoration="">
    {url ? <img src={url} alt="文档内嵌图片（未做文字识别）" width={asset?.width} height={asset?.height} loading="lazy" />
      : <span role={error ? "note" : "status"}>{error || "正在读取内嵌图片…"}</span>}
  </span>;
}

/** Intersect each frozen text unit independently; never quote toolbar, TOC or image labels. */
export function docxSelectionInputs(article: HTMLElement, ranges: Range[], blocks: Block[], base: Omit<SourceReferenceInput, "quote" | "locator">): SourceReferenceInput[] {
  const inputs: SourceReferenceInput[] = [];
  for (const range of ranges) {
    if (!article.contains(range.startContainer) || !article.contains(range.endContainer)) throw new Error("请只选择同一份 Word 正文中的文字。");
    let previousUnit = "";
    for (const element of article.querySelectorAll<HTMLElement>("[data-source-text]")) {
      if (!range.intersectsNode(element)) continue;
      const intersection = element.ownerDocument.createRange();
      intersection.selectNodeContents(element);
      if (range.compareBoundaryPoints(Range.START_TO_START, intersection) > 0) intersection.setStart(range.startContainer, range.startOffset);
      if (range.compareBoundaryPoints(Range.END_TO_END, intersection) < 0) intersection.setEnd(range.endContainer, range.endOffset);
      const quote = intersection.toString().replace(/\s+/g, " ").trim();
      if (!quote) continue;
      const container = element.closest<HTMLElement>("[data-block-id]");
      const id = Number(container?.dataset.blockId), block = blocks.find(item => item.block_id === id);
      if (!block) throw new Error("无法证明此选区的冻结文段身份。");
      const cell = element.closest<HTMLElement>("[data-row][data-col]");
      const source = cell ? block.rows?.[Number(cell.dataset.row)]?.[Number(cell.dataset.col)] || "" : block.text || "";
      if (!normalized(source).includes(normalized(quote))) throw new Error("选文无法在冻结原文中核对，请缩小选区。");
      const unit = id + "/" + (cell ? cell.dataset.row + "/" + cell.dataset.col : "paragraph");
      const previous = inputs[inputs.length - 1];
      // Adjacent inline runs may share a paragraph. Join only when the result is provable.
      if (previous && previousUnit === unit) {
        const joined = previous.quote + quote;
        const spaced = previous.quote + " " + quote;
        if (normalized(source).includes(normalized(joined))) {previous.quote = joined; continue;}
        if (normalized(source).includes(normalized(spaced))) {previous.quote = spaced; continue;}
      }
      inputs.push({...base, quote, locator: {kind: "docx_block", block_id: id}});
      previousUnit = unit;
    }
  }
  const unique = inputs.filter((input, index) => inputs.findIndex(other => other.locator.block_id === input.locator.block_id && other.quote === input.quote) === index);
  if (!unique.length) throw new Error("当前选区没有可核验的文字；图片不生成 OCR 引文。");
  if (unique.length > 8 || unique.some(input => input.quote.length > 4096) || unique.reduce((sum, item) => sum + item.quote.length, 0) > 16384) {
    throw new Error("选区超过引用预算（最多 8 条、每条 4096 字、共 16384 字），请缩小选区；未截断原文。");
  }
  return unique;
}

export function DocxReader({materialId, sourceSha, parseResultId, body, spaceId, onSelect, onAskTutor, askTutorDisabled = false, initialBlockId, readOnly = false, focusReading = false, onNavigateBlock}: Props) {
  const document = (body.document && typeof body.document === "object" ? body.document : {}) as Record<string, unknown>;
  const blocks = useMemo(() => (document.blocks || []) as Block[], [document.blocks]);
  const assets = (document.assets || body.assets || []) as Asset[];
  const articleRef = useRef<HTMLElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const readerRef = useRef<HTMLElement>(null);
  const toolbarRef = useRef<HTMLDivElement>(null);
  const positions = useRef(readOnly ? new Map<string, {id: number; offset: number}>() : readingPositions);
  const restoring = useRef(false);
  const identity = [materialId, sourceSha, parseResultId].join("/");
  const [selected, setSelected] = useState<OfficeSelection>();
  const [selectionError, setSelectionError] = useState("");
  const [fontSize, setFontSize] = useState(17);
  const [tocOpen, setTocOpen] = useState(false);
  const headings = blocks.map(block => ({block, level: headingLevel(block, document.reader_structure_version !== 1)})).filter(item => item.level);
  const [floating, setFloating] = useState(false);
  const [toolbarHeight, setToolbarHeight] = useState(55);
  const [toolbarTop, setToolbarTop] = useState(8);

  useLayoutEffect(() => {
    const toolbar = toolbarRef.current;
    if (!toolbar) return;
    const observer = new ResizeObserver(() => {if (toolbar.clientHeight) setToolbarHeight(toolbar.offsetHeight);});
    observer.observe(toolbar);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    setSelected(undefined); setSelectionError(""); setFloating(false);
    const scroll = scrollRef.current;
    const remembered = positions.current.get(identity);
    const id = initialBlockId ?? remembered?.id;
    const block = id !== undefined && articleRef.current?.querySelector<HTMLElement>('[data-block-id="' + id + '"]');
    if (scroll && block) scroll.scrollTop += block.getBoundingClientRect().top - scroll.getBoundingClientRect().top - (initialBlockId !== undefined ? 0 : remembered?.offset || 0);
  }, [identity, initialBlockId, blocks]);

  useLayoutEffect(() => {
    const scroll = scrollRef.current;
    if (!scroll) return;
    let frame = 0, release = 0;
    const restore = () => {
      if (!scroll.clientWidth || !scroll.clientHeight) return;
      const anchor = positions.current.get(identity);
      if (!anchor) return;
      restoring.current = true;
      cancelAnimationFrame(frame); cancelAnimationFrame(release);
      frame = requestAnimationFrame(() => {
        const block = articleRef.current?.querySelector<HTMLElement>('[data-block-id="' + anchor.id + '"]');
        if (block) scroll.scrollTop += block.getBoundingClientRect().top - scroll.getBoundingClientRect().top - anchor.offset;
        release = requestAnimationFrame(() => {restoring.current = false;});
      });
    };
    const observer = new ResizeObserver(restore);
    observer.observe(scroll); restore();
    return () => {observer.disconnect(); cancelAnimationFrame(frame); cancelAnimationFrame(release); restoring.current = false;};
  }, [identity, fontSize, focusReading]);

  useEffect(() => {
    if (readOnly) return;
    const capture = () => {
      const selection = window.getSelection(), article = articleRef.current;
      if (!selection || !selection.rangeCount || selection.isCollapsed || !article) {
        if (toolbarRef.current?.contains(window.document.activeElement)) return;
        setSelected(undefined); setFloating(false); return;
      }
      // Clicking controls must retain the captured immutable selection.
      if (!article.contains(selection.anchorNode)) {
        if (!toolbarRef.current?.contains(window.document.activeElement)) {setSelected(undefined); setFloating(false);}
        return;
      }
      try {
        const ranges = Array.from({length: selection.rangeCount}, (_, index) => selection.getRangeAt(index).cloneRange());
        const inputs = docxSelectionInputs(article, ranges, blocks, {material_id: materialId, source_sha256: sourceSha, parse_result_id: parseResultId});
        const readerBounds = readerRef.current?.getBoundingClientRect();
        if (readerBounds) {
          const bounds = ranges[ranges.length - 1].getBoundingClientRect();
          setToolbarTop(Math.max(toolbarHeight + 8, Math.min(bounds.bottom - readerBounds.top + 8, readerBounds.height - toolbarHeight - 8)));
        }
        setSelected({input: inputs[0], inputs, label: inputs.length === 1 ? "文段 " + inputs[0].locator.block_id + " · " + inputs[0].quote.length + " 字" : inputs.length + " 条文段引用"});
        setSelectionError(""); setFloating(true);
      } catch (failure) {setSelected(undefined); setFloating(false); setSelectionError(failure instanceof Error ? failure.message : "无法核对选区。");}
    };
    window.document.addEventListener("selectionchange", capture);
    return () => window.document.removeEventListener("selectionchange", capture);
  }, [identity, blocks, materialId, sourceSha, parseResultId, readOnly, toolbarHeight]);

  const remember = () => {
    setFloating(false);
    const scroll = scrollRef.current, article = articleRef.current;
    if (!scroll || !article || !scroll.clientHeight || restoring.current) return;
    const top = scroll.getBoundingClientRect().top;
    const block = Array.from(article.querySelectorAll<HTMLElement>("[data-block-id]")).find(element => element.getBoundingClientRect().bottom >= top);
    if (block) {
      positions.current.set(identity, {id: Number(block.dataset.blockId), offset: block.getBoundingClientRect().top - top});
      if (positions.current.size > 100) positions.current.delete(positions.current.keys().next().value!);
    }
  };
  const jump = (id: number) => {
    const scroll = scrollRef.current, block = articleRef.current?.querySelector<HTMLElement>('[data-block-id="' + id + '"]');
    if (scroll && block) {
      scroll.scrollTop += block.getBoundingClientRect().top - scroll.getBoundingClientRect().top - 12;
      block.focus({preventScroll: true}); onNavigateBlock?.(id);
    }
    setTocOpen(false);
  };
  const renderText = (block: Block) => block.inlines?.length
    ? block.inlines.map((inline, index) => inline.kind === "text"
      ? <span data-source-text="" key={index}>{inline.text}</span>
      : inline.kind === "image" ? <DocxImage key={index} asset={assets.find(asset => asset.asset_id === inline.asset_id)} materialId={materialId} parseResultId={parseResultId} spaceId={spaceId} /> : <span key={index} data-source-decoration="" className="docx-unsupported">（未支持的内嵌内容：{inline.reason || "结构不可读取"}）</span>)
    : <span data-source-text="">{block.text}</span>;
  if (!blocks.length) return <p className="muted">这份 Word 没有可读取的正文块。</p>;
  return <section ref={readerRef} className="docx-reader" aria-label="Word 连续正文" data-source-identity={identity}
    onKeyDown={event => {
      if (event.key === "Escape" && (floating || tocOpen)) {event.stopPropagation(); setFloating(false); setTocOpen(false); toolbarRef.current?.focus();}
      if (!readOnly && event.key === "Enter" && event.shiftKey) {
        const block = (event.target as HTMLElement).closest<HTMLElement>("[data-block-id]");
        if (!block || !articleRef.current?.contains(block)) return;
        event.preventDefault(); const range = window.document.createRange(); range.selectNodeContents(block);
        const selection = window.getSelection(); selection?.removeAllRanges(); selection?.addRange(range);
      }
    }}>
    <div className="docx-toolbar-slot" style={{height: toolbarHeight}}>
    <div ref={toolbarRef} className={"docx-reader-toolbar" + (floating ? " has-selection" : "")} style={floating ? {top: toolbarTop} : undefined} role="toolbar" aria-label="Word 阅读与选区操作" tabIndex={-1}>
      <button type="button" aria-expanded={tocOpen} onClick={() => setTocOpen(value => !value)}>目录</button>
      <label>文字 <select aria-label="Word 文字大小" value={fontSize} onChange={event => setFontSize(Number(event.target.value))}>
        <option value={15}>较小</option><option value={17}>标准</option><option value={20}>较大</option><option value={23}>大字</option>
      </select></label>
      {!readOnly && <>
        <button type="button" disabled={!selected || !onSelect} onPointerDown={event => event.preventDefault()} onClick={() => selected && onSelect?.(selected)}>引用选文</button>
        {onAskTutor && <button type="button" disabled={!selected || askTutorDisabled} onPointerDown={event => event.preventDefault()} onClick={() => selected && onAskTutor(selected)}>询问导师</button>}
        <span className="fine-print" aria-live="polite">{selected ? selected.label : "Tab 定位文段，Shift+Enter 选段后引用"}</span>
      </>}
    </div>
    </div>
    {tocOpen && <nav className="docx-toc" aria-label="Word 目录">{headings.length
      ? headings.map(({block, level}) => <button key={block.block_id} type="button" style={{paddingInlineStart: 12 + (level! - 1) * 12}} onClick={() => jump(block.block_id)}>{block.text || "（无标题文字）"}</button>)
      : <p className="fine-print">原解析结果没有可证明层级的标题，暂无目录。</p>}</nav>}
    {selectionError && <p role="alert" className="error-text">{selectionError}</p>}
    <div ref={scrollRef} className="docx-reader-scroll" onScroll={remember}>
      <article ref={articleRef} className="docx-document" aria-label="Word 正文" style={{fontSize}}>
        {document.reader_structure_version !== 1 && <p className="docx-support-note" data-source-decoration="">旧解析结果仅含文字与表格；内嵌图需用户主动重新解析，当前未补抓。</p>}
        {blocks.map(block => {
          const attributes = {"data-block-id": block.block_id, tabIndex: readOnly ? -1 : 0, key: block.block_id,
            className: initialBlockId === block.block_id ? "docx-block is-highlighted" : "docx-block"};
          if (block.kind === "table") return <div {...attributes} className={attributes.className + " docx-table-scroll"}>
            <table className="docx-table"><tbody>{(block.rows || []).map((row, ri) => <tr key={ri}>{row.map((cell, ci) => {
              const metadata = block.cells?.[ri]?.[ci];
              return metadata?.covered ? null : <td key={ci} data-row={ri} data-col={ci} colSpan={metadata?.col_span || 1} rowSpan={metadata?.row_span || 1}><span data-source-text="">{cell}</span></td>;
            })}</tr>)}</tbody></table>
          </div>;
          const level = headingLevel(block, document.reader_structure_version !== 1);
          return createElement(level ? "h" + Math.min(level, 6) : "p", attributes, renderText(block));
        })}
      </article>
    </div>
  </section>;
}
