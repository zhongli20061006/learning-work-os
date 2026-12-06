import { expect, test, type Locator } from "@playwright/test";
import { buildOfficeDocument, startReaderWorker } from "./document-helpers";
import { describeReference, referenceInput } from "../src/materials/references";
import type { SourceReference } from "../src/types";

async function selectWordBlock(reader: Locator, block: number, action = "引用选文") {
  await reader.locator(`[data-block-id="${block}"] [data-source-text]`).first().evaluate(element => {
    const range=document.createRange(); range.selectNodeContents(element);
    const selection=window.getSelection(); selection?.removeAllRanges(); selection?.addRange(range);
    element.dispatchEvent(new MouseEvent("mouseup",{bubbles:true}));
    document.dispatchEvent(new Event("selectionchange"));
  });
  await reader.getByRole("button",{name:action,exact:true}).click();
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

test("节点上传自动关联部分可读 Word，划词询问导师后直接发送", async ({page, request}) => {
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
    const start = await request.post(`/api/v1/spaces/${space.id}/learning-activities/sessions`, {data: {
      target: {kind: "node", graph_version_id: version.id, node_id: node.node_id, node_revision_id: node.node_revision_id},
      mode: "reuse_or_start", expected_activity_revision: 0, request_id: "node-reading",
    }});
    expect(start.ok()).toBeTruthy();
    const {session} = await start.json();
    const query = new URLSearchParams({view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.id});
    await page.setViewportSize({width: 1440, height: 1100});
    await page.goto(`/?${query}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const composer = page.getByLabel("给当前导师留言", {exact: true});
    await expect(composer).toBeEditable();
    const library = page.getByRole("region", {name: "上传资料库", exact: true});
    await library.getByRole("button", {name: "切换资料 / 管理"}).click();
    await library.getByLabel("选择资料文件", {exact: true}).setInputFiles({
      name: "node.docx", mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      buffer: buildOfficeDocument("docx", {truncatedParagraph: true}),
    });
    await expect(library.getByText("已上传 1 个文件并关联到当前节点；原件已保存，未自动解析。")).toBeVisible();
    const linked = library.getByRole("region", {name: "节点资料库文件"});
    await expect(linked.getByRole("listitem")).toContainText("node.docx");
    await expect(linked.getByText("尚未把上传资料关联到本节点。", {exact: false})).toHaveCount(0);
    await expect(library.getByRole("list", {name: "资料库条目"})).toContainText("1 个节点");
    await library.getByRole("button", {name: "解析资料", exact: true}).click();
    await expect(library.getByRole("list", {name: "上传进度"})).toContainText("原件已保存 · 部分可读", {timeout: 20000});
    await expect(linked).toContainText("docx · 部分可读 · 关联 v");
    await library.getByText("解析详情 · 部分可读", {exact: true}).click();
    await expect(library.locator("details[open] pre")).toContainText("truncated");
    await library.getByRole("button", {name: "关闭资料管理"}).click();
    if (worker) {worker.kill(); await new Promise<void>(resolve => worker.once("exit", () => resolve()));}

    await composer.fill("保留我正在编辑的问题  \n");
    await selectWordBlock(library.getByLabel("Word 连续正文", {exact:true}), 2, "询问导师");
    await expect(page.locator(".composer-form .reference-draft .source-chips")).toContainText("文段 2");
    await expect(composer).toHaveValue("保留我正在编辑的问题  \n");
    await expect(composer).toBeFocused();
    const response = page.waitForResponse(item => item.request().method() === "POST" &&
      item.url().endsWith(`/sessions/${session.id}/messages`));
    await page.getByRole("button", {name: "发送", exact: true}).click();
    expect((await response).status()).toBe(201);
    const sent = await (await request.get(`/api/v1/sessions/${session.id}/messages`)).json();
    expect(sent.at(-1).content).toBe("保留我正在编辑的问题");
    expect(sent.at(-1).context_snapshot.resolved_context.source_references[0].kind).toBe("docx_block");
    await request.delete(`/api/v1/projects/${project.id}`);
  } finally {worker?.kill();}
});
