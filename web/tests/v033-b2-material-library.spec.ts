import { expect, test } from "@playwright/test";

test("B2 上传资料库、文本原件与节点多关联/解除不触发模型", async ({ page, request }) => {
  const created = await request.post("/api/v1/projects", { data: {
    title: `B2 资料库 ${Date.now()}`, goal: "验证上传、原件、解析边界和节点关联",
  }});
  expect(created.ok()).toBeTruthy();
  const project = await created.json() as { id: string };
  const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
    id: string; capabilities: string[];
  }[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as { id: string };
  const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, { data: {
    nodes: [{ client_key: "b2", title: "资料关联节点", objective: "读取上传资料", knowledge_points: ["原件"] }],
    edges: [],
  }})).json() as { id: string; nodes: Array<{node_id: string; node_revision_id: string}> };
  expect((await request.post(`/api/v1/graph-versions/${version.id}/decision`, { data: {
    decision: "confirm", expected_active_version_id: null,
  }})).ok()).toBeTruthy();
  const node = version.nodes[0];
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
  const resources = new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "resources" });
  await page.goto(`/?${resources}#access=${encodeURIComponent(token)}`);
  await expect(page.getByRole("heading", { name: "上传资料库", exact: true })).toBeVisible();
  await page.getByLabel("选择资料文件", { exact: true }).setInputFiles({
    name: "example.py", mimeType: "text/x-python", buffer: Buffer.from("answer = 42\n"),
  });
  const library = page.getByRole("region", { name: "上传资料库", exact: true });
  await expect(library.locator(".material-library-list").getByRole("button", { name: /example\.py/ })).toBeVisible();
  await expect(library.getByText(/未关联节点/)).toBeVisible();
  await expect(library.getByLabel("资料文本预览", { exact: true })).toContainText("answer = 42");
  await expect(library.getByText("未解析", { exact: false }).first()).toBeVisible();
  await expect(library.getByRole("button", { name: "解析资料", exact: true })).toBeVisible();
  page.once("dialog", dialog => void dialog.accept());
  await library.getByRole("button", { name: "标记删除", exact: true }).click();
  await expect(library.getByText(/此资料已标记删除/)).toBeVisible();
  await expect(library.getByRole("button", { name: "恢复资料", exact: true })).toBeVisible();
  await library.getByRole("button", { name: "恢复资料", exact: true }).click();
  await expect(library.getByText("资料已恢复可用。", { exact: true })).toBeVisible();
  await expect(library.getByRole("button", { name: "标记删除", exact: true })).toBeVisible();

  const libraryResponse = await request.get(`/api/v1/spaces/${space.id}/materials/library`);
  expect(libraryResponse.ok()).toBeTruthy();
  const libraryBody = await libraryResponse.json() as { items: Array<Record<string, unknown>> };
  expect(libraryBody.items).toHaveLength(1);
  expect(libraryBody.items[0].source_path).toBeUndefined();
  expect(libraryBody.items[0].snapshot_path).toBeUndefined();
  const materialId = String(libraryBody.items[0].id);
  const overview = await (await request.get(`/api/v1/projects/${project.id}/overview`)).json() as {
    materials: Array<Record<string, unknown>>;
  };
  expect(overview.materials.find(item => item.id === materialId)?.source_path).toBeUndefined();
  const runsBefore = await (await request.get(`/api/v1/projects/${project.id}/overview`)).json() as { runs: unknown[] };

  const nodeRoute = new URLSearchParams({
    view: "learning", project: project.id, space: space.id,
    tab: "map", version: version.id, node: node.node_id,
  });
  await page.goto(`/?${nodeRoute}#access=${encodeURIComponent(token)}`);
  await expect(page.getByRole("region", { name: "节点学习工作台", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "切换资料 / 管理", exact: true }).click();
  const nodeMaterials = page.getByRole("region", { name: "节点资料库文件", exact: true });
  await expect(nodeMaterials.getByLabel("选择要关联的资料", { exact: true })).toBeVisible();
  await nodeMaterials.getByLabel("选择要关联的资料", { exact: true }).selectOption(materialId);
  await nodeMaterials.getByRole("button", { name: "关联资料", exact: true }).click();
  await expect(nodeMaterials.getByRole("button", { name: "解除关联", exact: true })).toBeVisible();
  await expect(nodeMaterials.getByText(/关联 v1/)).toBeVisible();
  const linked = await (await request.get(`/api/v1/nodes/${node.node_id}/materials`)).json() as {
    items: Array<{revision: number; material_id: string}>;
  };
  expect(linked.items).toHaveLength(1);
  expect(linked.items[0]).toMatchObject({ revision: 1, material_id: materialId });

  await page.reload();
  await expect(page.getByRole("region", { name: "节点学习工作台", exact: true })).toBeVisible();
  const management = page.getByRole("button", { name: "切换资料 / 管理", exact: true });
  if (await management.getAttribute("aria-expanded") === "false") await management.click();
  const reloaded = page.getByRole("region", { name: "节点资料库文件", exact: true });
  await expect(reloaded.getByRole("button", { name: "解除关联", exact: true })).toBeVisible();
  await reloaded.getByRole("button", { name: "解除关联", exact: true }).click();
  await expect(reloaded.getByRole("button", { name: "解除关联", exact: true })).toHaveCount(0);
  const unlinked = await (await request.get(`/api/v1/nodes/${node.node_id}/materials`)).json() as {items: unknown[]};
  expect(unlinked.items).toHaveLength(0);
  // Removing the last link advances the collection even though there are no row versions left.
  await reloaded.getByRole("button", { name: "关联资料", exact: true }).click();
  await expect(reloaded.getByRole("button", { name: "解除关联", exact: true })).toBeVisible();
  await expect(reloaded.getByText(/关联 v3/)).toBeVisible();
  await reloaded.getByRole("button", { name: "解除关联", exact: true }).click();
  await expect(reloaded.getByRole("button", { name: "解除关联", exact: true })).toHaveCount(0);
  const runsAfter = await (await request.get(`/api/v1/projects/${project.id}/overview`)).json() as { runs: unknown[] };
  expect(runsAfter.runs).toHaveLength(runsBefore.runs.length);
  await request.delete(`/api/v1/projects/${project.id}`);
});

test("2.3 概览空态可以进入资料库，已删除的资料不回落到其他上传", async ({page, request}) => {
  const project = await (await request.post("/api/v1/projects", {data: {title: "空资料", goal: "边界"}})).json();
  const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
  const space = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("learning"));
  const root = `/?view=learning&project=${project.id}&space=${space.id}`;
  await page.goto(root + "#access=" + encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!));
  await expect(page.getByText("还没有资料", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "打开资料库", exact: true}).click();
  await expect(page.getByRole("region", {name: "上传资料库"})).toBeVisible();
  const id = crypto.randomUUID();
  const reads: string[] = [];
  page.on("request", r => {
    if (r.url().includes("/document?") || r.method() === "PUT") reads.push(r.url());
  });
  await page.route(`**/spaces/${space.id}/overview`, async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.materials = [{id, title: "已删除", uploaded: true, lifecycle_state: "deleted"}];
    await route.fulfill({response, json: data});
  });
  await page.route("**/materials/library", route => route.fulfill({json: {
    items: [{id: crypto.randomUUID(), uploaded: true, title: "其他上传"}],
  }}));
  await page.goto(root + "&tab=resources&material=" + id);
  await expect(page.getByText(/原资料不存在/)).toBeVisible();
  await expect(page.getByText("其他上传")).toBeVisible();
  await expect(page.locator(".material-library-detail")).toHaveCount(0);
  expect(reads).toEqual([]);
});
