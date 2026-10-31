import type { SourceReferenceInput } from "../types";
import "./readers.css";

export type OfficeSelection = {input: SourceReferenceInput; label: string};

type Props = {
  kind: "docx" | "pptx" | "xlsx";
  materialId: string;
  sourceSha: string;
  parseResultId: string;
  body: Record<string, unknown>;
  onSelect: (selection: OfficeSelection) => void;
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
export function OfficeReader({kind, materialId, sourceSha, parseResultId, body, onSelect}: Props) {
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
    const blocks = (document.blocks as Array<Record<string, unknown>> | undefined) ?? [];
    if (!blocks.length) return <p className="muted">这份 Word 没有可引用的正文块。</p>;
    return <div className="office-reader" aria-label="Word 正文块">
      {blocks.map(block => {
        const text = block.kind === "table" ? tableText(block.rows) : String(block.text ?? "");
        return <div className="office-block" key={String(block.block_id)}>
          <div className="office-block-heading">
            <small>{block.kind === "heading" ? `标题 · ${String(block.style ?? "")}` : block.kind === "table" ? `表格 · ${String(block.row_count ?? "")} 行` : "正文"}</small>
            <button type="button" disabled={!quoteOf(text)}
              onClick={() => onSelect(base({kind: "docx_block", block_id: block.block_id}, quoteOf(text)))}>引用此段</button>
          </div>
          {block.kind === "table"
            ? <table className="office-table"><tbody>
              {(block.rows as string[][] | undefined ?? []).map((row, index) =>
                <tr key={index}>{row.map((cell, column) => <td key={column}>{cell}</td>)}</tr>)}
            </tbody></table>
            : <p>{String(block.text ?? "")}</p>}
        </div>;
      })}
    </div>;
  }

  if (kind === "pptx") {
    const slides = (document.slides as Array<Record<string, unknown>> | undefined) ?? [];
    if (!slides.length) return <p className="muted">这份演示文稿没有可引用的形状。</p>;
    return <div className="office-reader" aria-label="演示文稿形状">
      {slides.map(slide => <section key={String(slide.slide)}>
        <strong className="office-slide-heading">第 {String(slide.slide)} 页</strong>
        {((slide.shapes as Array<Record<string, unknown>> | undefined) ?? []).map(shape => {
          const text = shape.kind === "table" ? tableText(shape.rows) : String(shape.text ?? "");
          return <div className="office-block" key={`${String(slide.slide)}-${String(shape.shape_id)}`}>
            <div className="office-block-heading">
              <small>{String(shape.name || "形状")} · {String(shape.kind || "")}</small>
              <button type="button" disabled={!quoteOf(text)}
                onClick={() => onSelect(base({kind: "pptx_shape", slide: slide.slide, shape_id: shape.shape_id}, quoteOf(text)))}>引用此形状</button>
            </div>
            <p>{text || "（无文字）"}</p>
          </div>;
        })}
      </section>)}
    </div>;
  }

  const sheets = (document.sheets as Array<Record<string, unknown>> | undefined) ?? [];
  if (!sheets.length) return <p className="muted">这份工作簿没有可引用的单元格。</p>;
  return <div className="office-reader" aria-label="工作表单元格">
    {sheets.map(sheet => <section key={String(sheet.name)}>
      <strong className="office-slide-heading">{String(sheet.name)} · {String(sheet.dimension || "范围未知")}</strong>
      <table className="office-table"><tbody>
        {((sheet.cells as Array<Record<string, unknown>> | undefined) ?? []).map(cell =>
          <tr key={String(cell.ref)}>
            <th scope="row">{String(cell.ref)}</th>
            <td>{String(cell.value ?? cell.formula ?? "")}{cell.formula && !cell.cached ? "（公式，无缓存值）" : ""}</td>
            <td><button type="button" onClick={() => onSelect(base(
              {kind: "xlsx_range", sheet: sheet.name, range: String(cell.ref)},
              quoteOf(cell.value ?? cell.formula)))}>引用</button></td>
          </tr>)}
      </tbody></table>
    </section>)}
  </div>;
}
