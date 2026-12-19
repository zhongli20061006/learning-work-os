import type { SourceReference, SourceReferenceInput } from "../types";

/** Project a verified reference back to the exact caller-supplied input shape.
 *
 * The stored locator also carries server-derived facts (page count, labels, original
 * pixel sizes); the request model forbids unknown fields, so only the input keys are
 * sent back and the server re-derives the rest.
 */
export function referenceInput(reference: SourceReference): SourceReferenceInput {
  const locator = reference.locator;
  const fields: Record<SourceReference["kind"], string[]> = {
    pdf_page: ["page"],
    image_region: ["x", "y", "width", "height", "display_width", "display_height", "orientation"],
    docx_block: ["block_id"],
    pptx_shape: ["slide", "shape_id"],
    xlsx_range: ["sheet", "range"],
  };
  const position: Record<string, unknown> = {kind: reference.kind};
  for (const key of fields[reference.kind]) position[key] = locator[key];
  return {
    material_id: reference.material_id,
    source_sha256: reference.source_sha256,
    parse_result_id: reference.parse_result_id,
    quote: reference.quote,
    locator: position,
  };
}

export function describeReference(reference: SourceReference): string {
  if (reference.kind === "pdf_page") {
    const page = reference.locator.page;
    const count = reference.locator.page_count;
    return `第 ${String(page)}${count ? ` / ${String(count)}` : ""} 页`;
  }
  if (reference.kind === "docx_block") return `文段 ${String(reference.locator.block_id)}`;
  if (reference.kind === "pptx_shape") return `第 ${String(reference.locator.slide)} 页 · 形状 ${String(reference.locator.shape_id)}`;
  if (reference.kind === "xlsx_range") return `工作表「${String(reference.locator.sheet)}」${String(reference.locator.range)}`;
  const width = reference.locator.width;
  const height = reference.locator.height;
  return `图片区域 ${String(width)}×${String(height)}`;
}
