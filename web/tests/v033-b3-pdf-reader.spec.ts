import { expect, test } from "@playwright/test";
import { spawn } from "node:child_process";
import { startReaderWorker, textPdf } from "./document-helpers";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webDir = resolve(fileURLToPath(new URL(".", import.meta.url)), "..");
const backendDir = resolve(webDir, "../backend");
const backendPython = resolve(backendDir, ".venv", "Scripts", "python.exe");

test("03-B PDF 阅读器渲染页面、选文引用并写入讨论草稿", async ({ page, request }) => {
  await page.emulateMedia({colorScheme: "dark"});
  const dataDir = process.env.PLAYWRIGHT_TEST_DATA_DIR!;
  let worker: ReturnType<typeof spawn> | undefined;
  if (existsSync(backendPython)) {
    worker = spawn(backendPython, ["-B", "-m", "src.runtime.worker"], {
      cwd: backendDir,
      env: {...process.env, LEARNING_OS_DATA_DIR: dataDir},
      stdio: "ignore",
      windowsHide: true,
    });
  }
  try {
    const created = await request.post("/api/v1/projects", { data: {
      title: `B3 PDF ${Date.now()}`, goal: "阅读、选文与引用",
    }});
    const project = await created.json() as { id: string };
    const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
      id: string; capabilities: string[];
    }[];
    const space = spaces.find(item => item.capabilities.includes("learning"))!;
    const session = await (await request.post(`/api/v1/spaces/${space.id}/sessions`, { data: {
      title: "PDF 讨论",
    }})).json() as { session: { id: string } };

    const uploaded = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {
      multipart: {
        kind: "file", request_id: `pdf-${Date.now()}`, name: "paper.pdf",
        paths: JSON.stringify(["paper.pdf"]),
        files: {name: "paper.pdf", mimeType: "application/pdf",
                buffer: textPdf("Alpha page text", "Beta page text")},
      },
    });
    expect(uploaded.ok()).toBeTruthy();
    const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
    const query = new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "resources" });
    await page.goto(`/?${query}#access=${encodeURIComponent(token)}`);
    const library = page.getByRole("region", { name: "上传资料库", exact: true });
    await library.locator(".material-library-list").getByRole("button", { name: /paper\.pdf/ }).click();
    await library.getByRole("button", {name: "解析资料", exact: true}).click();
    await expect(library.getByRole("status").filter({hasText: "解析完成"})).toBeVisible({timeout: 20_000});
    const reader = library.getByLabel(/PDF 阅读器/);
    await expect(reader).toBeVisible();
    await expect(reader.getByText(/第 1 \/ 2 页/)).toBeVisible({timeout: 20_000});
    await expect(page.locator(".app-shell > .sidebar")).toHaveCSS("background-color", "rgb(242, 241, 236)");
    await expect(page.locator(".app-shell > .sidebar")).toHaveCSS("width", "248px");
    expect(await reader.locator(".textLayer span").first().evaluate(element =>
      parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThan(0);

    const firstSpan = reader.locator(".textLayer span").first();
    await firstSpan.scrollIntoViewIfNeeded();
    const box = (await firstSpan.boundingBox())!;
    await page.mouse.move(box.x + 1, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width - 1, box.y + box.height / 2, {steps: 16});
    await page.mouse.up();
    const selectedText = await page.evaluate(() => window.getSelection()?.toString() || "");
    const retainedSelections = await page.evaluate(async () => {
      const span = document.querySelector(".pdf-reader .textLayer span")!;
      const samples: string[] = [];
      for (let i = 0; i < 12; i++) {await new Promise(requestAnimationFrame); samples.push(JSON.stringify({text:window.getSelection()?.toString(),connected:span?.isConnected,width:document.querySelector(".pdf-reader-page")?.clientWidth,height:document.querySelector(".pdf-reader-page")?.clientHeight,focus:document.activeElement?.tagName}));}
      return samples;
    });
    expect(retainedSelections.every(text => text.includes("Alpha"))).toBeTruthy();

    expect(selectedText).toContain("Alpha");
    const quick = page.getByRole("group", {name:"快捷切换主题"});
    const canvas = reader.locator(".pdf-page-content > canvas");
    const tone = reader.locator(".pdf-tone");
    const sample = () => reader.evaluate(el => {
      const canvas = el.querySelector("canvas")!;
      const rect = el.querySelector(".textLayer span")!.getBoundingClientRect();
      const range = window.getSelection()?.rangeCount ? window.getSelection()!.getRangeAt(0).getBoundingClientRect() : null;
      return {text: window.getSelection()?.toString(), x:rect.x, y:rect.y, width:rect.width,
        selection:range && [range.x,range.y,range.width,range.height],
        page: el.querySelector<HTMLInputElement>('[aria-label="PDF 页码"]')!.value,
        zoom: el.querySelector<HTMLInputElement>('[aria-label="PDF 缩放百分比"]')!.value,
        pixels:canvas.toDataURL()};
    });
    const before = await sample();
    const traffic: string[] = [];
    page.on("request", r => {
      if (/\/api\/v1\//.test(r.url()) && (r.method() !== "GET" || /\/(original|document)\b/.test(r.url()))) traffic.push(r.url());
    });
    await expect(tone).toBeHidden();
    await quick.getByRole("button",{name:"深色极客"}).click();
    await expect(canvas).toHaveCSS("filter", /invert/);
    await expect(tone).toHaveText("原稿白底");
    await expect(firstSpan).toHaveCSS("color", "rgba(0, 0, 0, 0)");
    await expect(reader.locator(".pdf-reader-toolbar")).toHaveCSS("filter", "none");
    expect(await sample()).toEqual(before);
    await tone.click();
    await expect(canvas).toHaveCSS("filter", "none");
    await expect(tone).toHaveText("柔和反色");
    await quick.getByRole("button",{name:"轻科技蓝"}).click();
    await expect(tone).toBeHidden();
    await quick.getByRole("button",{name:"深色极客"}).click();
    await expect(canvas).toHaveCSS("filter", "none");
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem("learning-os-ui-preferences-v1")!).pdfTone)).toBe("original");
    await tone.click();
    await expect(canvas).toHaveCSS("filter", /invert/);
    expect(await sample()).toEqual(before);
    expect(traffic).toEqual([]);

    await reader.locator(".pdf-selection-actions").getByRole("button", {name: "询问导师", exact: true}).click();
    const picker = library.getByRole("region", { name: "引用到讨论", exact: true });
    await expect(picker.getByLabel("选择目标讨论")).toHaveValue("");
    await expect(picker.getByLabel("选择目标讨论")).toBeFocused();
    const beforeWrite = await (await request.get(
      `/api/v1/sessions/${session.session.id}/drafts/message_composer/default`)).json();
    expect(beforeWrite.references).toEqual([]);
    await expect(picker).toBeVisible();
    await expect(picker.getByText(/第 1 页/)).toBeVisible();
    await picker.getByLabel("选择目标讨论").selectOption(session.session.id);
    await picker.getByRole("button", { name: "写入该讨论草稿" }).click();
    await expect(library.getByRole("status").filter({hasText: "已写入「PDF 讨论」的草稿"})).toBeVisible({timeout: 20_000});

    const draft = await (await request.get(
      `/api/v1/sessions/${session.session.id}/drafts/message_composer/default`)).json() as {
      references: Array<{kind: string; text_verified: boolean; locator: {page: number}; quote: string}>;
      references_revision: number;
    };
    expect(draft.references_revision).toBe(1);
    expect(draft.references[0].kind).toBe("pdf_page");
    expect(draft.references[0].locator.page).toBe(1);
    expect(draft.references[0].text_verified).toBe(true);
    expect(draft.references[0].quote).toContain("Alpha");

    await reader.getByRole("button", {name:"发本页图提问"}).click();
    const thumb = library.locator(".page-image-thumb img");
    await expect(thumb).toBeVisible();
    await expect(thumb).toHaveCSS("filter","none");
    expect(await thumb.evaluate(async (img: HTMLImageElement) => {
      await img.decode();
      const context = document.createElement("canvas").getContext("2d")!;
      context.drawImage(img,0,0);
      return Array.from(context.getImageData(0,0,1,1).data);
    })).toEqual([255,255,255,255]);
    await library.locator(".page-image-question").getByRole("button", {name:"取消",exact:true}).click();
    expect(traffic.filter(url => url.includes("page-image") && !url.includes("preflight"))).toEqual([]);

    // Parsing has finished; stop this worker before queuing chat so no provider can be called.
    if (worker) {worker.kill(); await new Promise<void>(resolve => worker.once("exit", () => resolve()));}

    // The Tutor composer shows the verified reference and sends it with the message.
    const discussion = new URLSearchParams({
      view: "learning", project: project.id, space: space.id, tab: "session", session: session.session.id,
    });
    await page.goto(`/?${discussion}#access=${encodeURIComponent(token)}`);
    const chips = page.locator(".composer-form > .source-chips");
    await expect(chips).toBeVisible({timeout: 20_000});
    await expect(chips.getByText("paper.pdf")).toBeVisible();
    await page.getByLabel("给当前导师留言").fill("这段文字讲了什么？");
    await page.getByRole("button", {name: "发送", exact: true}).click();
    await expect(page.getByText("这段文字讲了什么？")).toBeVisible({timeout: 20_000});
    await expect(chips).toHaveCount(0);

    const messages = await (await request.get(`/api/v1/sessions/${session.session.id}/messages`)).json() as Array<{
      role: string;
      content: string;
      context_snapshot: {resolved_context: {source_references: Array<{
        kind: string; text_verified: boolean; source_text: string | null;
      }>}};
    }>;
    const sent = messages.filter(item => item.role === "user").at(-1)!;
    expect(sent.content).toBe("这段文字讲了什么？");
    const frozen = sent.context_snapshot.resolved_context.source_references[0];
    expect(frozen.kind).toBe("pdf_page");
    expect(frozen.text_verified).toBe(true);
    expect(frozen.source_text).toContain("Alpha");
    await request.delete(`/api/v1/projects/${project.id}`);
  } finally {
    worker?.kill();
  }
});

test("PDF 选区询问导师显示原 Tutor、保留草稿且只在主动发送后写消息", async ({page, request}) => {
  const worker = startReaderWorker(process.env.PLAYWRIGHT_TEST_DATA_DIR!);
  try {
    const project = await (await request.post("/api/v1/projects", {data: {title: `节点引用 ${Date.now()}`}})).json();
    const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((item: {capabilities: string[]}) => item.capabilities.includes("learning"));
    const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
      nodes: [{client_key: "n", title: "引用节点", objective: "阅读 PDF", knowledge_points: ["引用"]}], edges: [],
    }})).json();
    expect((await request.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {
      decision: "confirm", expected_active_version_id: null,
    }})).ok()).toBeTruthy();
    const node = version.nodes[0];
    const session = (await (await request.post(`/api/v1/spaces/${space.id}/sessions`, {data: {
      title: "准确节点讨论", focus: {kind: "node", graph_version_id: version.id,
        node_id: node.node_id, node_revision_id: node.node_revision_id},
    }})).json()).session;
    const upload = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {multipart: {
      kind: "file", request_id: `node-pdf-${Date.now()}`, name: "node.pdf", paths: JSON.stringify(["node.pdf"]),
      files: {name: "node.pdf", mimeType: "application/pdf",
        buffer: textPdf("Alpha page text", "Beta page text")},
    }});
    expect(upload.ok()).toBeTruthy();
    const material = (await upload.json()).material;
    expect((await request.post(`/api/v1/materials/${material.id}/parse`, {data: {
      space_id: space.id, request_id: `node-parse-${Date.now()}`,
    }})).ok()).toBeTruthy();
    await expect.poll(async () => (await (await request.get(`/api/v1/materials/${material.id}/document?space_id=${space.id}`)).json()).document.current_parse_result_id, {timeout: 20_000}).toBeTruthy();
    if (worker) {worker.kill(); await new Promise<void>(resolve => worker.once("exit", () => resolve()));}
    const query = new URLSearchParams({view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.id});
    await page.setViewportSize({width: 1440, height: 1100});
    await page.goto(`/?${query}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const composer = page.getByLabel("给当前导师留言", {exact: true});
    await expect(composer).toBeEditable();
    await composer.fill("保留我正在编辑的问题");
    const library = page.getByRole("region", {name: "上传资料库", exact: true});
    await page.getByRole("button", {name: "布局", exact: true}).click();
    await page.getByRole("button", {name: "仅看学习区域", exact: true}).click();
    const reader = library.getByLabel(/PDF 阅读器/);
    await expect(reader.getByText(/第 1 \/ 2 页/)).toBeVisible();
    await reader.getByLabel("PDF 缩放模式").selectOption("page");
    await expect.poll(()=>reader.locator(".pdf-reader-page").evaluate(el=>el.querySelector("canvas")!.getBoundingClientRect().height-el.clientHeight)).toBeLessThanOrEqual(0);
    const nodeSpan=reader.locator(".textLayer span").first();
    await nodeSpan.scrollIntoViewIfNeeded();
    const nodeBox=(await nodeSpan.boundingBox())!;
    const viewportBefore=await reader.locator(".pdf-reader-page").evaluate(el=>({width:el.clientWidth,height:el.clientHeight}));
    await page.mouse.move(nodeBox.x+1,nodeBox.y+nodeBox.height/2);await page.mouse.down();
    await page.mouse.move(nodeBox.x+nodeBox.width-1,nodeBox.y+nodeBox.height/2,{steps:16});await page.mouse.up();
    const nativeSamples=await page.evaluate(async()=>{
      const span=document.querySelector(".pdf-reader .textLayer span")!;const samples=[];
      for(let i=0;i<12;i++){await new Promise(requestAnimationFrame);samples.push({text:window.getSelection()?.toString(),connected:span?.isConnected,width:document.querySelector(".pdf-reader-page")?.clientWidth,height:document.querySelector(".pdf-reader-page")?.clientHeight});}
      return samples;
    });
    expect(nativeSamples.every(sample=>sample.height===viewportBefore.height && sample.width===viewportBefore.width)).toBeTruthy();
    expect(nativeSamples.every(sample=>sample.text?.includes("Alpha"))).toBeTruthy();
    await reader.locator(".pdf-selection-actions").getByRole("button", {name: "询问导师", exact: true}).click();
    await expect(composer).toBeVisible();
    await expect(composer).toBeFocused();
    await expect(page.locator(".composer-form > .source-chips")).toContainText("第 1");
    expect((await (await request.get(`/api/v1/sessions/${session.id}/messages`)).json()).length).toBe(0);
    const draft = await (await request.get(`/api/v1/sessions/${session.id}/drafts/message_composer/default`)).json();
    expect(draft.references[0].kind).toBe("pdf_page");
    expect(draft.references[0].quote).toContain("Alpha");
    await expect(composer).toHaveValue("保留我正在编辑的问题");
    const repeatSpan=reader.locator(".textLayer span").first();await repeatSpan.scrollIntoViewIfNeeded();
    const repeatBox=(await repeatSpan.boundingBox())!;
    await page.mouse.move(repeatBox.x+1,repeatBox.y+repeatBox.height/2);await page.mouse.down();
    await page.mouse.move(repeatBox.x+repeatBox.width-1,repeatBox.y+repeatBox.height/2,{steps:16});await page.mouse.up();
    const repeated=await page.evaluate(async()=>{const samples=[];for(let i=0;i<12;i++){await new Promise(requestAnimationFrame);samples.push(window.getSelection()?.toString()||"");}return samples;});
    expect(repeated.every(text=>text.includes("Alpha"))).toBeTruthy();
    await library.getByRole("region",{name:"引用到讨论",exact:true}).getByRole("button",{name:"移除",exact:true}).click();

    await composer.fill("插入引用后继续编辑的问题");
    const response = page.waitForResponse(item => item.request().method() === "POST" &&
      item.url().endsWith(`/sessions/${session.id}/messages`));
    await page.getByRole("button", {name: "发送", exact: true}).click();
    expect((await response).status()).toBe(201);
    const sent = await (await request.get(`/api/v1/sessions/${session.id}/messages`)).json();
    expect(sent.at(-1).content).toBe("插入引用后继续编辑的问题");
    expect(sent.at(-1).context_snapshot.resolved_context.source_references[0].kind).toBe("pdf_page");
    // With an empty composer and a narrow screen, reveal the same Tutor and prefill
    // a question without creating another Session or sending another message.
    await page.setViewportSize({width: 500, height: 1000});
    await page.getByRole("button", {name: "学习区域", exact: true}).click();
    await reader.getByRole("button", {name: "下一页", exact: true}).click();
    await expect(reader.locator(".pdf-selection-actions").getByRole("button", {name: "询问导师", exact: true})).toHaveCount(0);
    await expect(reader.locator(".textLayer")).toContainText("Beta page text");
    await page.evaluate(() => {
      const layer = document.querySelector(".pdf-reader .textLayer")!;
      const range = document.createRange(); range.selectNodeContents(layer.querySelector("span")!);
      const selection = window.getSelection()!; selection.removeAllRanges(); selection.addRange(range);
      layer.dispatchEvent(new PointerEvent("pointerup", {bubbles: true}));
    });
    await reader.locator(".pdf-selection-actions").getByRole("button", {name: "询问导师", exact: true}).click();
    await expect(composer).toBeVisible();
    await expect(composer).toHaveValue("请解释这段内容。");
    await expect(composer).toBeFocused();
    expect((await (await request.get(`/api/v1/sessions/${session.id}/messages`)).json()).length).toBe(1);
    expect((await (await request.get(`/api/v1/spaces/${space.id}/sessions`)).json()).length).toBe(1);
    await request.delete(`/api/v1/projects/${project.id}`);
  } finally {worker?.kill();}
});

test("2.3 概览选择非首份 PDF，仅首次成功阅读保存位置", async ({page, request}) => {
  const project = await (await request.post("/api/v1/projects", {data: {
    title: "原件阅读", goal: "从概览直达第二份",
  }})).json();
  const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
  const space = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("learning"));
  const root = `/api/v1/spaces/${space.id}`;
  for (const name of ["alpha.pdf", "beta.pdf"]) {
    const upload = await request.post(root + "/materials/uploads", {multipart: {
      kind: "file", request_id: crypto.randomUUID(), name, paths: JSON.stringify([name]),
      files: {name, mimeType: "application/pdf", buffer: textPdf(name)},
    }});
    expect(upload.ok()).toBeTruthy();
  }
  const {items} = await (await request.get(root + "/materials/library")).json();
  const target = items[1];
  const reads: string[] = [];
  const writes: string[] = [];
  page.on("request", req => {
    const path = new URL(req.url()).pathname;
    if (/\/(document|original|file|parse)$/.test(path)) reads.push(path);
    if (req.method() === "PUT" && path === root + "/learning-resume")
      writes.push(req.postDataJSON().target.material_id);
  });
  const home = {view: "learning", project: project.id, space: space.id};
  await page.goto(`/?${new URLSearchParams(home)}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
  const button = page.getByRole("button", {name: "打开资料 " + target.title, exact: true});
  await expect(button).toBeEnabled();
  const saved = page.waitForResponse(r => r.request().method() === "PUT" && r.url().endsWith("/learning-resume"));
  await button.click();
  const check = async () => {
    const library = page.getByRole("region", {name: "上传资料库"});
    await expect(library.locator(".material-library-detail-heading strong")).toHaveText(target.title);
    const reader = library.getByLabel(/PDF 阅读器/);
    await expect(reader.locator(".textLayer")).toContainText(target.title, {timeout: 15000});
    expect((await reader.locator("canvas").first().boundingBox())?.width).toBeGreaterThan(0);
    expect(Object.fromEntries(new URL(page.url()).searchParams)).toEqual({...home, tab: "resources", material: target.id});
    expect(reads).toContain(`/api/v1/materials/${target.id}/document`);
    expect(reads).toContain(`/api/v1/materials/${target.id}/original`);
    expect(reads.some(path => path.includes(items[0].id) || /\/(file|parse)$/.test(path))).toBe(false);
  };
  await check();
  expect((await saved).ok()).toBeTruthy();
  await page.reload();
  await check();
  expect(writes).toEqual([target.id]);
  await page.goBack();
  await page.route("**/materials/*/document?*", route => route.fulfill({json: {document: null, files: []}}));
  await button.click();
  await expect(page.getByText(/资料缺少匹配的文档/)).toBeVisible();
  expect(writes).toEqual([target.id]);
});

test("PDF page and zoom percentage inputs allow intermediate backspace and clamp on commit", async ({page, request}) => {
  const project = await (await request.post("/api/v1/projects", {data: {
    title: `PDF 编辑 ${Date.now()}`, goal: "验证页码与缩放输入框",
  }})).json();
  try {
    const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("learning"));
    const upload = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {multipart: {
      kind: "file", request_id: crypto.randomUUID(), name: "two-pages.pdf", paths: JSON.stringify(["two-pages.pdf"]),
      files: {name: "two-pages.pdf", mimeType: "application/pdf", buffer: textPdf("Page One", "Page Two")},
    }});
    expect(upload.ok()).toBeTruthy();

    const query = new URLSearchParams({view: "learning", project: project.id, space: space.id, tab: "resources"});
    await page.goto(`/?${query}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const library = page.getByRole("region", {name: "上传资料库", exact: true});
    await library.locator(".material-library-list").getByRole("button", {name: /two-pages\.pdf/}).click();

    const reader = library.getByLabel(/PDF 阅读器/);
    await expect(reader.getByText(/第 1 \/ 2 页/)).toBeVisible({timeout: 15_000});

    const pageInput = reader.getByLabel("PDF 页码");
    await pageInput.click();
    await pageInput.press("Backspace");
    await expect(pageInput).toHaveValue("");
    await pageInput.pressSequentially("2");
    await expect(pageInput).toHaveValue("2");
    await expect(reader.getByText(/第 2 \/ 2 页/)).toBeVisible();

    await pageInput.fill("99");
    await pageInput.blur();
    await expect(pageInput).toHaveValue("2");

    const zoomInput = reader.getByLabel("PDF 缩放百分比");
    await zoomInput.fill("100");
    await expect(zoomInput).toHaveValue("100");
    await zoomInput.click();
    await zoomInput.press("Backspace");
    await expect(zoomInput).toHaveValue("10");
    await zoomInput.press("Backspace");
    await expect(zoomInput).toHaveValue("1");
    await zoomInput.pressSequentially("50");
    await expect(zoomInput).toHaveValue("150");

    await zoomInput.fill("999");
    await zoomInput.press("Enter");
    await expect(zoomInput).toHaveValue("400");
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});
