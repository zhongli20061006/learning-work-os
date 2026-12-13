import { execFileSync, spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const webDir = resolve(fileURLToPath(new URL(".", import.meta.url)), "..");
export const backendDir = resolve(webDir, "../backend");
export const backendPython = resolve(backendDir, ".venv", "Scripts", "python.exe");

/**
 * Start one reader Worker child against the isolated test data directory.
 *
 * The Playwright API server intentionally runs no Worker, so specs that need a real
 * parse own a short-lived Worker with the same database and remove it in `finally`.
 */
export function startReaderWorker(dataDir: string): ChildProcess | undefined {
  if (!existsSync(backendPython)) return undefined;
  return spawn(backendPython, ["-B", "-m", "src.runtime.worker"], {
    cwd: backendDir,
    env: {...process.env, LEARNING_OS_DATA_DIR: dataDir},
    stdio: "ignore",
    windowsHide: true,
  });
}

/** Generate an OOXML fixture with the pinned reader libraries, never with handcrafted XML. */
export function buildOfficeDocument(kind: "docx" | "pptx" | "xlsx", options: {truncatedParagraph?: boolean} = {}): Buffer {
  const script = [
    "import io, sys",
    "kind = sys.argv[1]",
    "buffer = io.BytesIO()",
    "if kind == 'docx':",
    "    import docx",
    "    document = docx.Document()",
    "    document.add_heading('第一章 标题', level=1)",
    "    document.add_paragraph('正文第一段，包含可引用的文字。')",
    "    from PIL import Image",
    "    picture = io.BytesIO(); Image.new('RGB', (8, 6), 'navy').save(picture, format='PNG')",
    "    document.add_picture(io.BytesIO(picture.getvalue()))",
    "    if sys.argv[2] == 'partial': document.add_paragraph('长' * 21000)",
    "    buffer_obj = buffer",
    "    document.save(buffer_obj)",
    "elif kind == 'pptx':",
    "    import pptx",
    "    presentation = pptx.Presentation()",
    "    slide = presentation.slides.add_slide(presentation.slide_layouts[5])",
    "    slide.shapes.title.text = '演示标题'",
    "    presentation.save(buffer)",
    "else:",
    "    import openpyxl",
    "    workbook = openpyxl.Workbook()",
    "    sheet = workbook.active",
    "    sheet.title = '成绩'",
    "    sheet['A1'] = '姓名'",
    "    sheet['B1'] = '分数'",
    "    sheet['A2'] = '张三'",
    "    sheet['B2'] = 92",
    "    workbook.save(buffer)",
    "sys.stdout.buffer.write(buffer.getvalue())",
  ].join("\n");
  return execFileSync(backendPython, ["-c", script, kind, options.truncatedParagraph ? "partial" : "complete"],
    {cwd: backendDir, maxBuffer: 16 * 1024 * 1024});
}

/** Minimal single/multi-page text PDF so the reader has real selectable text. */
export function textPdf(...pages: string[]): Buffer {
  const escape = (value: string) => value.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
  const bodies = new Map<number, Buffer>();
  bodies.set(1, Buffer.from("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"));
  bodies.set(3, Buffer.from("3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"));
  const kids: string[] = [];
  let next = 4;
  for (const text of pages) {
    const pageId = next;
    const contentId = next + 1;
    next += 2;
    kids.push(`${pageId} 0 R`);
    const stream = Buffer.from(`BT /F1 18 Tf 72 720 Td (${escape(text)}) Tj ET`, "latin1");
    bodies.set(pageId, Buffer.from(
      `${pageId} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] ` +
      `/Resources << /Font << /F1 3 0 R >> >> /Contents ${contentId} 0 R >>\nendobj\n`));
    bodies.set(contentId, Buffer.concat([
      Buffer.from(`${contentId} 0 obj\n<< /Length ${stream.length} >>\nstream\n`), stream,
      Buffer.from("\nendstream\nendobj\n"),
    ]));
  }
  bodies.set(2, Buffer.from(`2 0 obj\n<< /Type /Pages /Kids [${kids.join(" ")}] /Count ${kids.length} >>\nendobj\n`));
  const chunks: Buffer[] = [Buffer.from("%PDF-1.4\n")];
  const offsets = new Map<number, number>();
  let size = chunks[0].length;
  for (const id of [...bodies.keys()].sort((left, right) => left - right)) {
    offsets.set(id, size);
    const body = bodies.get(id)!;
    chunks.push(body);
    size += body.length;
  }
  const total = Math.max(...bodies.keys()) + 1;
  let xref = `xref\n0 ${total}\n0000000000 65535 f \n`;
  for (let id = 1; id < total; id += 1) xref += `${String(offsets.get(id) ?? 0).padStart(10, "0")} 00000 n \n`;
  chunks.push(Buffer.from(`${xref}trailer\n<< /Size ${total} /Root 1 0 R >>\nstartxref\n${size}\n%%EOF\n`));
  return Buffer.concat(chunks);
}
