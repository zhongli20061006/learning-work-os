import {useEffect, useRef} from "react";
import type { SourceReferenceInput } from "../types";
import {DocxReader} from "./DocxReader";
import type {ReadingLocator} from "../learning/resumeApi";
import "./readers.css";

export type OfficeSelection = {input: SourceReferenceInput; label: string; inputs?: SourceReferenceInput[]};

type Props = {
  kind: "docx" | "pptx" | "xlsx";
  materialId: string;
  sourceSha: string;
  parseResultId: string;
  body: Record<string, unknown>;
  onSelect: (selection: OfficeSelection) => void;
  onAskTutor?: (selection: OfficeSelection) => void;
  askTutorDisabled?: boolean;
  spaceId?: string;
  focusReading?: boolean;
  initialLocator?: ReadingLocator;
  onNavigate?: (locator: Pick<ReadingLocator, "kind" | "block_id" | "slide" | "sheet">) => void;
};

function quoteOf(text: unknown): string {
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, 4000);
}

function tableText(rows: unknown): string {
  if (!Array.isArray(rows)) return "";
  return rows.map(row => (Array.isArray(row) ? row.map(cell => String(cell ?? "")).join(" · ") : ""))
    .filter(Boolean).join(" / ");
}

/** Deterministic block/shape/cell selection: no text range is mapped onto a server offset. */
export function OfficeReader({kind, materialId, sourceSha, parseResultId, body, onSelect, onAskTutor, askTutorDisabled, spaceId, focusReading, initialLocator, onNavigate}: Props) {
  const reader = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!initialLocator || !reader.current) return;
    const elements = Array.from(reader.current.querySelectorAll<HTMLElement>("[data-resume-slide], [data-resume-sheet]"));
    const target = elements.find(element => initialLocator.kind === "pptx_slide"
      ? element.dataset.resumeSlide === String(initialLocator.slide)
      : initialLocator.kind === "xlsx_sheet" && element.dataset.resumeSheet === initialLocator.sheet);
    target?.scrollIntoView({block: "start"});
  }, [materialId, sourceSha, parseResultId, initialLocator?.kind, initialLocator?.slide, initialLocator?.sheet]);
  const document = (body.document && typeof body.document === "object"
    ? body.document as Record<string, unknown> : {});
  const base = (locator: Record<string, unknown>, quote: string): OfficeSelection => ({
    input: {material_id: materialId, source_sha256: sourceSha, parse_result_id: parseResultId,
            quote, locator},
    label: kind === "docx"
      ? `文段 ${String(locator.block_id)} · ${quote.length} 字`
      : kind === "pptx"
        ? `第 ${String(locator.slide)} 页形状 ${String(locator.shape_id)} · ${quote.length} 字`
        : `工作表「${String(locator.sheet)}」${String(locator.range)}`,
  });

  if (kind === "docx") {
    return <DocxReader materialId={materialId} sourceSha={sourceSha} parseResultId={parseResultId}
      body={body} spaceId={spaceId} onSelect={onSelect} onAskTutor={onAskTutor} askTutorDisabled={askTutorDisabled} focusReading={focusReading}
      initialBlockId={initialLocator?.kind === "docx_block" ? initialLocator.block_id : undefined}
      onNavigateBlock={block_id => onNavigate?.({kind: "docx_block", block_id})} />;
  }

  if (kind === "pptx") {
    const slides = (document.slides as Array<Record<string, unknown>> | undefined) ?? [];
    if (!slides.length) return <p className="muted">这份演示文稿没有可引用的形状。</p>;
    return <div ref={reader} className="office-reader" aria-label="演示文稿形状">
      {slides.map(slide => <section key={String(slide.slide)} data-resume-slide={String(slide.slide)}>
        {onNavigate ? <button type="button" className="office-slide-heading" onClick={() => onNavigate({kind: "pptx_slide", slide: Number(slide.slide)})}>第 {String(slide.slide)} 页</button>
          : <strong className="office-slide-heading">第 {String(slide.slide)} 页</strong>}
        {((slide.shapes as Array<Record<string, unknown>> | undefined) ?? []).map(shape => {
          const text = shape.kind === "table" ? tableText(shape.rows) : String(shape.text ?? "");
          return <div className="office-block" key={`${String(slide.slide)}-${String(shape.shape_id)}`}>
            <div className="office-block-heading">
              <small>{String(shape.name || "形状")} · {String(shape.kind || "")}</small>
              <button type="button" disabled={!quoteOf(text)}
                onClick={() => onSelect(base({kind: "pptx_shape", slide: slide.slide, shape_id: shape.shape_id}, quoteOf(text)))}>引用此形状</button>
              {onAskTutor && <button type="button" disabled={askTutorDisabled || !quoteOf(text)} onClick={() => onAskTutor(base({kind: "pptx_shape", slide: slide.slide, shape_id: shape.shape_id}, quoteOf(text)))}>询问导师</button>}
            </div>
            <p>{text || "（无文字）"}</p>
          </div>;
        })}
      </section>)}
    </div>;
  }

  const sheets = (document.sheets as Array<Record<string, unknown>> | undefined) ?? [];
  if (!sheets.length) return <p className="muted">这份工作簿没有可引用的单元格。</p>;
  return <div ref={reader} className="office-reader" aria-label="工作表单元格">
    {sheets.map(sheet => <section key={String(sheet.name)} data-resume-sheet={String(sheet.name)}>
      {onNavigate ? <button type="button" className="office-slide-heading" onClick={() => onNavigate({kind: "xlsx_sheet", sheet: String(sheet.name)})}>{String(sheet.name)} · {String(sheet.dimension || "范围未知")}</button>
        : <strong className="office-slide-heading">{String(sheet.name)} · {String(sheet.dimension || "范围未知")}</strong>}
      <table className="office-table"><tbody>
        {((sheet.cells as Array<Record<string, unknown>> | undefined) ?? []).map(cell =>
          <tr key={String(cell.ref)}>
            <th scope="row">{String(cell.ref)}</th>
            <td>{String(cell.value ?? cell.formula ?? "")}{cell.formula && !cell.cached ? "（公式，无缓存值）" : ""}</td>
            <td><button type="button" onClick={() => onSelect(base(
              {kind: "xlsx_range", sheet: sheet.name, range: String(cell.ref)},
              quoteOf(cell.value ?? cell.formula)))}>引用</button>
              {onAskTutor && <button type="button" disabled={askTutorDisabled || !quoteOf(cell.value ?? cell.formula)} onClick={() => onAskTutor(base({kind: "xlsx_range", sheet: sheet.name, range: String(cell.ref)}, quoteOf(cell.value ?? cell.formula)))}>询问导师</button>}</td>
          </tr>)}
      </tbody></table>
    </section>)}
  </div>;
}
