import {expect, test, type Page} from "@playwright/test";

test("续学位置响应未知时用同一请求确认，当前原文保留", async ({page}) => {
  await readingFixture(page);
  const writes: Record<string, unknown>[] = [];
  await page.route("**/api/v1/spaces/reading-space/learning-resume", async route => {
    if (route.request().method() === "GET") return route.fulfill({json: {revision: 7}});
    writes.push(route.request().postDataJSON());
    if (writes.length === 1) return route.abort("connectionreset");
    return route.fulfill({json: {revision: 8}});
  });
  await page.goto("/tests/v033-b6-reading-harness.html");
  const reader = page.getByLabel("Word 连续正文", {exact: true});
  await expect(reader.getByText("仍在阅读旧解析结果的原文")).toBeVisible();
  await reader.getByRole("button", {name: "目录", exact: true}).click();
  await reader.getByRole("button", {name: "原结果第一章", exact: true}).click();
  await page.getByRole("button", {name: "确认原续学位置"}).click();
  await expect.poll(() => writes.length).toBe(2);
  expect(writes[1]).toEqual(writes[0]);
  await expect(reader.getByText("仍在阅读旧解析结果的原文")).toBeVisible();
});

async function readingFixture(page: Page, missingTarget = false) {
  const writes: Array<{method: string; path: string; body: Record<string, unknown>}> = [];
  const results: string[] = [];
  const documents: string[] = [];
  const document = {material_id: "reading-material", source_kind: "uploaded_file", media_kind: "docx",
    source_sha256: "a".repeat(64), size_bytes: 200, mime_type: "application/octet-stream",
    parse_status: "ready", current_parse_result_id: "new-result", revision: 2};
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() !== "GET") writes.push({method: request.method(), path, body: request.postDataJSON()});
    let body: unknown;
    if (path.endsWith("/materials/library")) body = {space_id: "reading-space", total: 1, items: [{
      id: missingTarget ? "different-material" : "reading-material", title: "原版本笔记", uploaded: true, document, files: [], lifecycle_state: "active",
    }]};
    else if (path.endsWith("/document")) {
      documents.push(path);
      body = {document, files: []};
    }
    else if (path.includes("/parse-results/")) {
      results.push(path);
      body = {result: {id: "old-result", material_id: "reading-material", source_sha256: document.source_sha256, status: "ready"},
        body: {document: {reader_structure_version: 1, blocks: [
          {block_id: 1, kind: "heading", heading_level: 1, text: "原结果第一章"},
          {block_id: 2, kind: "heading", heading_level: 1, text: "原结果第二章"},
          {block_id: 3, kind: "paragraph", text: "仍在阅读旧解析结果的原文"},
        ]}}};
    } else if (path.endsWith("/learning-resume")) body = {revision: 7, target: null, locator: null, sessions: {}, available: true};
    else throw new Error("Unexpected fixture request " + path);
    await route.fulfill({contentType: "application/json", body: JSON.stringify(body)});
  });
  return {writes, results, documents};
}

test("原文恢复读取准确旧解析版本，目录显式选择才保存续学位置", async ({page}) => {
  const state = await readingFixture(page);
  await page.goto("/tests/v033-b6-reading-harness.html");
  const reader = page.getByLabel("Word 连续正文", {exact: true});
  await expect(reader.getByText("仍在阅读旧解析结果的原文")).toBeVisible();
  expect(state.results).toEqual(["/api/v1/materials/reading-material/parse-results/old-result"]);
  expect(state.writes).toEqual([]);
  await reader.getByRole("button", {name: "目录", exact: true}).click();
  await reader.getByRole("button", {name: "原结果第一章", exact: true}).click();
  await expect.poll(() => state.writes.length).toBe(1);
  expect(state.writes[0]).toMatchObject({method: "PUT", path: "/api/v1/spaces/reading-space/learning-resume",
    body: {target: {kind: "material", material_id: "reading-material"}, expected_revision: 7,
      locator: {kind: "docx_block", source_sha256: "a".repeat(64), parse_result_id: "old-result", block_id: 1}}});
});

test("原件摘要失配时显示原因并停止恢复正文", async ({page}) => {
  const state = await readingFixture(page);
  await page.goto("/tests/v033-b6-reading-harness.html?badHash=1");
  await expect(page.getByRole("alert")).toContainText("文件摘要不匹配");
  await expect(page.getByLabel("Word 连续正文", {exact: true})).toHaveCount(0);
  expect(state.results).toEqual([]);
  expect(state.writes).toEqual([]);
});

test("原资料不在当前库中时显示不可用，保留其他资料为显式选择", async ({page}) => {
  const state = await readingFixture(page, true);
  await page.goto("/tests/v033-b6-reading-harness.html");
  await expect(page.getByRole("alert")).toContainText("原阅读资料已不可用");
  await expect(page.getByLabel("Word 连续正文", {exact: true})).toHaveCount(0);
  await expect(page.locator(".material-library-list").getByRole("button")).toHaveCount(1);
  expect(state.documents).toEqual([]);
  expect(state.results).toEqual([]);
  expect(state.writes).toEqual([]);
});

test("尚无解析的原阅读位置不自动读取后来生成的解析结果", async ({page}) => {
  const state = await readingFixture(page);
  await page.goto("/tests/v033-b6-reading-harness.html?unparsed=1");
  await expect(page.getByText("原阅读位置尚未绑定解析结果，请明确选择此资料的当前版本或重新解析。")).toBeVisible();
  await expect(page.getByLabel("Word 连续正文", {exact: true})).toHaveCount(0);
  expect(state.documents).toEqual(["/api/v1/materials/reading-material/document"]);
  expect(state.results).toEqual([]);
  expect(state.writes).toEqual([]);
});
