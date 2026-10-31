import { expect, test } from "@playwright/test";

type Space = { id: string; capabilities: string[] };

async function createProject(request: any, title: string) {
  const created = await request.post("/api/v1/projects", { data: { title, goal: "03-A1 前端状态" } });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const spaces = (await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json()) as Space[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  return { project, space };
}

async function uploadText(request: any, spaceId: string, requestId: string, name: string, body: string) {
  const created = await request.post(`/api/v1/spaces/${spaceId}/materials/uploads`, {
    multipart: {
      kind: "file", request_id: requestId, name,
      paths: JSON.stringify([name]),
      files: { name, mimeType: "text/plain", buffer: Buffer.from(body) },
    },
  });
  expect(created.ok()).toBeTruthy();
  return (await created.json()) as { material: { id: string; title: string } };
}

async function openLibrary(page: any, projectId: string, spaceId: string) {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
  const query = new URLSearchParams({ view: "learning", project: projectId, space: spaceId, tab: "resources" });
  await page.goto(`/?${query}#access=${encodeURIComponent(token)}`);
  await expect(page.getByRole("region", { name: "上传资料库", exact: true })).toBeVisible();
}

test("03-A1 多选文件逐件上传，保留部分成功与稳定请求身份", async ({ page, request }) => {
  const { project, space } = await createProject(request, `A1 逐件上传 ${Date.now()}`);
  await openLibrary(page, project.id, space.id);

  const bodies: string[] = [];
  let rejectedOnce = false;
  await page.route("**/api/v1/spaces/*/materials/uploads", async route => {
    bodies.push(route.request().postDataBuffer()?.toString("utf8") || "");
    if (!rejectedOnce) {
      // First attempt has an unknown result: the panel must replay the same request identity.
      rejectedOnce = true;
      await route.abort("failed");
      return;
    }
    await route.continue();
  });

  await page.getByLabel("选择资料文件", { exact: true }).setInputFiles([
    { name: "first.py", mimeType: "text/x-python", buffer: Buffer.from("first = 1\n") },
    { name: "blocked.html", mimeType: "text/html", buffer: Buffer.from("<html></html>") },
    { name: "third.py", mimeType: "text/x-python", buffer: Buffer.from("third = 3\n") },
  ]);

  const library = page.getByRole("region", { name: "上传资料库", exact: true });
  const progress = library.getByLabel("上传进度", { exact: true });
  await expect(progress.locator('li[data-state="saved"]')).toHaveCount(2, { timeout: 15_000 });
  await expect(progress.locator('li[data-state="failed"]')).toHaveCount(1);
  await expect(progress.getByText(/blocked\.html/)).toBeVisible();
  await expect(library.getByRole("status")).toContainText("已上传 2 个文件；原件已保存，未自动解析。");
  await expect(library.getByRole("alert")).toContainText("1 个文件上传失败：blocked.html");
  await expect(progress.getByText("原件已保存 · 未解析").first()).toBeVisible();

  const requestIds = bodies.map(body => /name="request_id"\r\n\r\n([^\r]+)/.exec(body)?.[1]);
  expect(requestIds[0]).toBeTruthy();
  expect(requestIds[1]).toBe(requestIds[0]);
  expect(new Set(requestIds.slice(2)).size).toBe(2);

  const listed = await (await request.get(`/api/v1/spaces/${space.id}/materials/library`)).json() as {
    items: Array<{ id: string; title: string; files: Array<{ path: string }>; document: { parse_status: string } }>;
  };
  expect(listed.items).toHaveLength(2);
  expect(listed.items.every(item => item.files.length === 1)).toBeTruthy();
  expect(listed.items.every(item => item.document.parse_status === "not_requested")).toBeTruthy();
  const overview = await (await request.get(`/api/v1/projects/${project.id}/overview`)).json() as { runs: unknown[] };
  expect(overview.runs).toHaveLength(0);
  await expect(library.getByText("未解析", { exact: false }).first()).toBeVisible();
  await request.delete(`/api/v1/projects/${project.id}`);
});

test("03-A1 迟到的资料库刷新不能抢回选择或丢弃新上传项", async ({ page, request }) => {
  const { project, space } = await createProject(request, `A1 迟到刷新 ${Date.now()}`);
  let delayed = false;
  await page.route("**/api/v1/spaces/*/materials/library*", async route => {
    if (delayed) {
      await route.continue();
      return;
    }
    delayed = true;
    // Capture the current (empty) list first, then deliver it late so it is genuinely stale.
    const response = await route.fetch();
    await new Promise(resolve => setTimeout(resolve, 1500));
    await route.fulfill({response});
  });
  await openLibrary(page, project.id, space.id);

  const library = page.getByRole("region", { name: "上传资料库", exact: true });
  await page.getByLabel("选择资料文件", { exact: true }).setInputFiles({
    name: "fresh.py", mimeType: "text/x-python", buffer: Buffer.from("fresh = 1\n"),
  });
  await expect(library.locator(".material-library-list").getByRole("button", { name: /fresh\.py/ })).toBeVisible();
  await page.waitForTimeout(2200);
  // The slow initial response resolved last; it must not replace the newer list or selection.
  await expect(library.locator(".material-library-list").getByRole("button", { name: /fresh\.py/ })).toBeVisible();
  await expect(library.getByText(/还没有上传资料/)).toHaveCount(0);
  await expect(library.locator(".material-library-list li.selected")).toContainText("fresh.py");
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("fresh = 1");
  await request.delete(`/api/v1/projects/${project.id}`);
});

test("03-A1 迟到的目录文件正文不能污染新选中的资料", async ({ page, request }) => {
  const { project, space } = await createProject(request, `A1 迟到正文 ${Date.now()}`);
  const directory = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {
    multipart: {
      kind: "directory", request_id: `dir-${Date.now()}`, name: "folder",
      paths: JSON.stringify(["note.md"]),
      files: { name: "note.md", mimeType: "text/markdown", buffer: Buffer.from("OLD-DIRECTORY-BODY") },
    },
  });
  expect(directory.ok()).toBeTruthy();
  await uploadText(request, space.id, `b-${Date.now()}`, "second.py", "NEW-SECOND-BODY = 2\n");
  await page.route("**/api/v1/materials/*/original/files/*", async route => {
    await new Promise(resolve => setTimeout(resolve, 1200));
    await route.continue();
  });
  await openLibrary(page, project.id, space.id);

  const library = page.getByRole("region", { name: "上传资料库", exact: true });
  const list = library.locator(".material-library-list");
  await list.getByRole("button", { name: /folder/ }).click();
  await library.locator(".material-library-files").getByRole("button", { name: /note\.md/ }).click();
  await list.getByRole("button", { name: /second\.py/ }).click();
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("NEW-SECOND-BODY");
  await page.waitForTimeout(1600);
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("NEW-SECOND-BODY");
  await expect(library.getByLabel("资料文本预览", { exact: true })).not.toContainText("OLD-DIRECTORY-BODY");
  await request.delete(`/api/v1/projects/${project.id}`);
});

test("03-A1 错过切换的解析完成回调不得写进当前资料", async ({ page, request }) => {
  const { project, space } = await createProject(request, `A1 迟到解析 ${Date.now()}`);
  const first = await uploadText(request, space.id, `parse-a-${Date.now()}`, "first.py", "FIRST = 1\n");
  await uploadText(request, space.id, `parse-b-${Date.now()}`, "second.py", "SECOND = 2\n");

  // The browser harness starts the API without a Worker, so this case drives the
  // completion callbacks with controlled, delayed responses instead of a real Run.
  let resultId = "";
  await page.route("**/api/v1/materials/*/parse", async route => {
    const response = await route.fetch();
    const body = await response.json() as { result?: { id?: string } };
    resultId = body.result?.id || resultId;
    await route.fulfill({response});
  });
  await page.route("**/api/v1/runs/*", async route => {
    const response = await route.fetch();
    const body = await response.json() as Record<string, unknown>;
    await new Promise(resolve => setTimeout(resolve, 900));
    await route.fulfill({response, json: {...body, status: "succeeded", error: null}});
  });
  await page.route("**/api/v1/materials/*/parse-results/*", async route => {
    await new Promise(resolve => setTimeout(resolve, 900));
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        result: {id: resultId, status: "ready", parser_name: "local-material-reader"},
        body: {summary: {ready: 1}},
      }),
    });
  });
  await openLibrary(page, project.id, space.id);

  const library = page.getByRole("region", { name: "上传资料库", exact: true });
  const list = library.locator(".material-library-list");
  await list.getByRole("button", { name: /first\.py/ }).click();
  await library.getByRole("button", { name: "解析资料", exact: true }).click();
  await list.getByRole("button", { name: /second\.py/ }).click();
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("SECOND = 2");
  await page.waitForTimeout(3200);
  await expect(list.locator("li.selected").getByText(/second\.py/)).toBeVisible();
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("SECOND = 2");
  await expect(library.getByText(/最近解析结果/)).toHaveCount(0);
  await expect(library.getByText(/解析完成：/)).toHaveCount(0);
  // The Run itself is real; only this panel's completion callback was dropped.
  const runs = await (await request.get(`/api/v1/projects/${project.id}/overview`)).json() as {
    runs: Array<{ kind: string; status: string }>;
  };
  expect(runs.runs.some(run => run.kind === "material_parse")).toBeTruthy();
  expect(first.material.id).toBeTruthy();
  await request.delete(`/api/v1/projects/${project.id}`);
});
