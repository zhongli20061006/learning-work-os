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
