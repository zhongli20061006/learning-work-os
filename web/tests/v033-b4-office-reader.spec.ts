import { expect, test, type Locator } from "@playwright/test";
import { buildOfficeDocument, startReaderWorker } from "./document-helpers";
import { describeReference, referenceInput } from "../src/materials/references";
import type { SourceReference } from "../src/types";

async function selectWordBlock(reader: Locator, block: number) {
  await reader.locator(`[data-block-id="${block}"] [data-source-text]`).first().evaluate(element => {
    const range=document.createRange(); range.selectNodeContents(element);
    const selection=window.getSelection(); selection?.removeAllRanges(); selection?.addRange(range);
    element.dispatchEvent(new MouseEvent("mouseup",{bubbles:true}));
    document.dispatchEvent(new Event("selectionchange"));
  });
  await reader.getByRole("button",{name:"引用选文",exact:true}).click();
}

test("Office 引用重发保留判别定位并显示格式标签", () => {
  for (const [kind, locator, label] of [
    ["docx_block", {kind: "docx_block", block_id: 2}, "文段 2"],
    ["pptx_shape", {kind: "pptx_shape", slide: 1, shape_id: 3}, "第 1 页"],
    ["xlsx_range", {kind: "xlsx_range", sheet: "成绩", range: "B2"}, "成绩"],
  ] as const) {
    const reference = {kind, material_id: "material", source_sha256: "a".repeat(64),
      parse_result_id: "result", quote: "正文", locator: {...locator, server_only: "omit"}} as unknown as SourceReference;
    expect(referenceInput(reference).locator).toEqual(locator);
    expect(describeReference(reference)).toContain(label);
  }
});

async function waitForParse(request: import("@playwright/test").APIRequestContext, materialId: string,
                             spaceId: string, statuses: string[]) {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    await new Promise(resolve => setTimeout(resolve, 300));
    const detail = await (await request.get(
      `/api/v1/materials/${materialId}/document?space_id=${spaceId}`)).json() as {
      document: { parse_status: string; current_parse_result_id?: string | null };
    };
    if (statuses.includes(detail.document.parse_status)) return detail.document;
  }
  return undefined;
}

test("03-C 页面解析立即显示正文，连续插入引用并从讨论发送", async ({ page, request }) => {
  const worker = startReaderWorker(process.env.PLAYWRIGHT_TEST_DATA_DIR!);
  try {
    const created = await request.post("/api/v1/projects", { data: {
      title: `B4 Office ${Date.now()}`, goal: "读取 Office 正文块",
    }});
    const project = await created.json() as { id: string };
    const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
      id: string; capabilities: string[];
    }[];
    const space = spaces.find(item => item.capabilities.includes("learning"))!;
    const session = await (await request.post(`/api/v1/spaces/${space.id}/sessions`, { data: {
      title: "Word 讨论",
    }})).json() as { session: { id: string } };

    const uploaded = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {
      multipart: {
        kind: "file", request_id: `docx-${Date.now()}`, name: "notes.docx",
        paths: JSON.stringify(["notes.docx"]),
        files: {name: "notes.docx",
                mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                buffer: buildOfficeDocument("docx")},
      },
    });
    expect(uploaded.ok()).toBeTruthy();
    const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
    const query = new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "resources" });
    await page.goto(`/?${query}#access=${encodeURIComponent(token)}`);
    const library = page.getByRole("region", { name: "上传资料库", exact: true });
    await library.locator(".material-library-list").getByRole("button", { name: /notes\.docx/ }).click();
    await library.getByRole("button", {name: "解析资料", exact: true}).click();
    const reader = library.getByLabel("Word 连续正文", {exact:true});
    await expect(reader).toBeVisible({timeout: 20_000});
    await expect(reader.getByText("正文第一段，包含可引用的文字。")).toBeVisible();
    await expect.poll(() => reader.getByRole("img").first().evaluate(image => (image as HTMLImageElement).naturalWidth)).toBe(8);

    await selectWordBlock(reader, 2);
    const picker = library.getByRole("region", { name: "引用到讨论", exact: true });
    await expect(picker).toBeVisible();
    await picker.getByLabel("选择目标讨论").selectOption(session.session.id);
    await picker.getByRole("button", { name: "写入该讨论草稿" }).click();
    await expect(library.getByRole("status").filter({hasText: "已写入「Word 讨论」的草稿"})).toBeVisible({timeout: 20_000});

    const draft = await (await request.get(
      `/api/v1/sessions/${session.session.id}/drafts/message_composer/default`)).json() as {
      references: Array<{kind: string; text_verified: boolean; source_text: string | null;
                         locator: {block_id: number; block_kind: string}}>;
      references_revision: number;
    };
    expect(draft.references_revision).toBe(1);
    expect(draft.references[0].kind).toBe("docx_block");
    expect(draft.references[0].locator.block_id).toBe(2);
    expect(draft.references[0].locator.block_kind).toBe("paragraph");
    expect(draft.references[0].text_verified).toBe(true);
    expect(draft.references[0].source_text).toContain("正文第一段");

    // Existing verified locators contain server-only fields and must be projected before inserting again.
    await selectWordBlock(reader, 1);
    await picker.getByRole("button", {name: "写入该讨论草稿"}).click();
    await expect.poll(async () => (await (await request.get(
      `/api/v1/sessions/${session.session.id}/drafts/message_composer/default`)).json()).references.length).toBe(2);
    if (worker) {worker.kill(); await new Promise<void>(resolve => worker.once("exit", () => resolve()));}
    const discussion = new URLSearchParams({view: "learning", project: project.id, space: space.id,
      tab: "session", session: session.session.id});
    await page.goto(`/?${discussion}#access=${encodeURIComponent(token)}`);
    await expect(page.locator(".composer-form > .source-chips")).toContainText("文段 2");
    await page.getByLabel("给当前导师留言").fill("请解释这两段");
    const sentResponse = page.waitForResponse(response => response.request().method() === "POST" &&
      response.url().endsWith(`/sessions/${session.session.id}/messages`));
    await page.getByRole("button", {name: "发送", exact: true}).click();
    expect((await sentResponse).status()).toBe(201);
    const sent = await (await request.get(`/api/v1/sessions/${session.session.id}/messages`)).json();
    expect(sent.at(-1).context_snapshot.resolved_context.source_references.map((item: {kind: string}) => item.kind))
      .toEqual(["docx_block", "docx_block"]);
    await request.delete(`/api/v1/projects/${project.id}`);
  } finally {
    worker?.kill();
  }
});

test("节点资料插入同步到已挂载 Tutor 并保留正文后随首轮发送", async ({page, request}) => {
  const worker = startReaderWorker(process.env.PLAYWRIGHT_TEST_DATA_DIR!);
  try {
    const project = await (await request.post("/api/v1/projects", {data: {title: `节点引用 ${Date.now()}`}})).json();
    const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((item: {capabilities: string[]}) => item.capabilities.includes("learning"));
    const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
      nodes: [{client_key: "n", title: "引用节点", objective: "阅读 Word", knowledge_points: ["引用"]}], edges: [],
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
      kind: "file", request_id: `node-docx-${Date.now()}`, name: "node.docx", paths: JSON.stringify(["node.docx"]),
      files: {name: "node.docx", mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        buffer: buildOfficeDocument("docx")},
    }});
    expect(upload.ok()).toBeTruthy();
    const material = (await upload.json()).material;
    expect((await request.post(`/api/v1/materials/${material.id}/parse`, {data: {
      space_id: space.id, request_id: `node-parse-${Date.now()}`,
    }})).ok()).toBeTruthy();
    expect((await waitForParse(request, material.id, space.id, ["ready", "partial"]))?.current_parse_result_id).toBeTruthy();
    if (worker) {worker.kill(); await new Promise<void>(resolve => worker.once("exit", () => resolve()));}
    const query = new URLSearchParams({view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.id});
    await page.setViewportSize({width: 1440, height: 1100});
    await page.goto(`/?${query}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const composer = page.getByLabel("给当前导师留言", {exact: true});
    await expect(composer).toBeEditable();
    await composer.fill("保留我正在编辑的问题");
    const library = page.getByRole("region", {name: "上传资料库", exact: true});

    await selectWordBlock(library.getByLabel("Word 连续正文", {exact:true}), 2);
    const picker = library.getByRole("region", {name: "引用到讨论", exact: true});
    await expect.soft(picker.getByLabel("选择目标讨论")).toHaveValue("");
    await picker.getByLabel("选择目标讨论").selectOption(session.id);
    await picker.getByRole("button", {name: "写入该讨论草稿"}).click();
    await expect(page.locator(".composer-form > .source-chips")).toContainText("文段 2");
    await expect(composer).toHaveValue("保留我正在编辑的问题");
    const savedQuestion = page.waitForResponse(item => item.request().method() === "PUT" &&
      item.url().endsWith(`/sessions/${session.id}/drafts/message_composer/default`));
    await composer.fill("插入引用后继续编辑的问题");
    expect((await savedQuestion).ok()).toBeTruthy();
    await page.evaluate(() => new Promise(requestAnimationFrame));
    const response = page.waitForResponse(item => item.request().method() === "POST" &&
      item.url().endsWith(`/sessions/${session.id}/messages`));
    await page.getByRole("button", {name: "发送", exact: true}).click();
    expect((await response).status()).toBe(201);
    const sent = await (await request.get(`/api/v1/sessions/${session.id}/messages`)).json();
    expect(sent.at(-1).content).toBe("插入引用后继续编辑的问题");
    expect(sent.at(-1).context_snapshot.resolved_context.source_references[0].kind).toBe("docx_block");
    await request.delete(`/api/v1/projects/${project.id}`);
  } finally {worker?.kill();}
});
