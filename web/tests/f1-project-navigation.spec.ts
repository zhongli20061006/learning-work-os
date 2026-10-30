import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { controlledApi } from "./helpers";

async function projectFixture(api: APIRequestContext, title: string) {
  const response = await api.post("/api/v1/projects", { data: { title, goal: "F1 隔离导航验证，不调用模型" } });
  expect(response.status()).toBe(201);
  const project = await response.json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as
    { id: string; name: string; capabilities: string[] }[];
  return { project, spaces };
}

async function openRoute(page: Page, route: Record<string, string>) {
  const capability = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  if (!capability) throw new Error("Missing isolated browser capability");
  await page.goto(`/?${new URLSearchParams(route)}#access=${encodeURIComponent(capability)}`);
}

function observeWrites(page: Page) {
  const writes: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method()))
      writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  return writes;
}

test("F1 Space main content excludes unrelated project cards and other Space links", async ({ page }) => {
  const api = await controlledApi();
  try {
    const a = await projectFixture(api, "F1 当前项目");
    const b = await projectFixture(api, "F1 不属于当前Space的项目卡片");
    const learning = a.spaces.find(s => s.capabilities.includes("learning"))!;
    const work = a.spaces.find(s => s.capabilities.includes("work"))!;
    for (const [title, spaceId] of [["F1 当前Space的共享阅读", learning.id], ["F1 另一Space的阅读", work.id]]) {
      const item = await (await api.post("/api/v1/learning-items", { data: { title, goal: "显式关联" } })).json();
      expect((await api.post(`/api/v1/learning-items/${item.id}/associations`, { data: { space_id: spaceId } })).status()).toBe(201);
    }
    const writes = observeWrites(page);
    await openRoute(page, { view: "projects", project: a.project.id, space: learning.id });
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { name: "空间结构", exact: true })).toBeVisible();
    await expect(main.getByRole("button", { name: "在 Learning 中打开 F1 当前Space的共享阅读", exact: true })).toBeVisible();
    await expect(main.getByRole("heading", { name: b.project.title, exact: true })).toHaveCount(0);
    await expect(main.getByRole("button", { name: "查看结构", exact: true })).toHaveCount(0);
    await expect(main.getByRole("button", { name: "在 Learning 中打开 F1 另一Space的阅读", exact: true })).toHaveCount(0);
    await page.reload();
    await expect(main.getByRole("button", { name: "在 Learning 中打开 F1 当前Space的共享阅读", exact: true })).toBeVisible();
    await expect(main.getByRole("button", { name: "查看结构", exact: true })).toHaveCount(0);
    await page.locator('nav[aria-label="面包屑"]').getByRole("button", { name: "返回项目结构", exact: true }).click();
    await expect(main.getByRole("heading", { name: "项目结构", exact: true })).toBeVisible();
    await page.locator('nav[aria-label="面包屑"]').getByRole("button", { name: "返回项目列表", exact: true }).click();
    await expect(main.getByRole("heading", { name: b.project.title, exact: true })).toBeVisible();
    expect(writes).toEqual([]);
  } finally { await api.dispose(); }
});

test("F1 delayed Space reads cannot replace the next Project structure", async ({ page }) => {
  const api = await controlledApi();
  let release = () => {};
  try {
    const a = await projectFixture(api, "F1 慢响应项目 A");
    const b = await projectFixture(api, "F1 切换后项目 B");
    for (const [fixture, name] of [[a, "F1 A专属Space"], [b, "F1 B专属Space"]] as const) {
      expect((await api.post(`/api/v1/projects/${fixture.project.id}/spaces`, {
        data: { name, preset: "custom", capabilities: [] },
      })).status()).toBe(201);
    }
    let started!: () => void;
    const held = new Promise<void>(resolve => { started = resolve; });
    const gate = new Promise<void>(resolve => { release = resolve; });
    let finished!: () => void;
    const done = new Promise<void>(resolve => { finished = resolve; });
    await page.route(`**/api/v1/projects/${a.project.id}/spaces`, async route => {
      const response = await route.fetch();
      started();
      await gate;
      try { await route.fulfill({ response }); } catch { /* an aborted old read is also safe */ }
      finally { finished(); }
    });
    await openRoute(page, { view: "projects" });
    const main = page.getByRole("main");
    await main.locator(".panel").filter({ has: page.getByRole("heading", { name: a.project.title, exact: true }) })
      .getByRole("button", { name: "查看结构", exact: true }).click();
    await held;
    await page.locator('nav[aria-label="面包屑"]').getByRole("button", { name: "返回项目列表", exact: true }).click();
    await main.locator(".panel").filter({ has: page.getByRole("heading", { name: b.project.title, exact: true }) })
      .getByRole("button", { name: "查看结构", exact: true }).click();
    await expect(main.getByRole("button", { name: "进入 Space F1 B专属Space", exact: true })).toBeVisible();
    release();
    await done;
    await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    await expect(main.getByRole("button", { name: "进入 Space F1 B专属Space", exact: true })).toBeVisible();
    await expect(main.getByRole("button", { name: "进入 Space F1 A专属Space", exact: true })).toHaveCount(0);
    expect(new URL(page.url()).searchParams.get("project")).toBe(b.project.id);
  } finally { release(); await api.dispose(); }
});

test("F1 history restores the exact node Tutor and preserves logical parents after refresh", async ({ page }) => {
  const api = await controlledApi();
  try {
    const fixture = await projectFixture(api, "F1 节点历史项目");
    const space = fixture.spaces.find(s => s.capabilities.includes("learning"))!;
    const graph = await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json();
    const candidate = await api.post(`/api/v1/graphs/${graph.graph.id}/versions`, { data: {
      base_version_id: graph.graph.active_version_id,
      nodes: [{ client_key: "compiler", title: "F1 安装C++编译器", objective: "确认编译器与编辑器安装并识别命令", knowledge_points: ["编译环境"] }],
      edges: [],
    } });
    expect(candidate.status()).toBe(201);
    const versionId = (await candidate.json()).id;
    expect((await api.post(`/api/v1/graph-versions/${versionId}/decision`, { data: {
      decision: "confirm", expected_active_version_id: graph.graph.active_version_id,
    } })).ok()).toBeTruthy();
    const version = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).active_version;
    const node = version.nodes[0];
    const created = await (await api.post(`/api/v1/spaces/${space.id}/sessions`, { data: {
      title: "F1 继续指定节点历史", focus: { kind: "node", graph_version_id: versionId,
        node_id: node.node_id, node_revision_id: node.node_revision_id },
    } })).json();
    expect((await api.patch(`/api/v1/sessions/${created.session.id}`, { data: {
      expected_revision: created.session.revision, status: "paused",
    } })).ok()).toBeTruthy();
    const writes = observeWrites(page);
    await openRoute(page, { view: "settings" });
    await page.getByLabel("搜索标题、目标或来源").fill("F1 继续指定节点历史");
    await page.getByRole("button", { name: "搜索", exact: true }).click();
    await page.getByRole("button", { name: /F1 继续指定节点历史/ }).click();
    await page.getByRole("button", { name: "返回原会话", exact: true }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("node")).toBe(node.node_id);
    await expect(page.getByRole("heading", { name: node.title, exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: node.title, exact: true })).toBeVisible();
    expect(new URL(page.url()).searchParams.get("session")).toBe(created.session.id);
    expect(new URL(page.url()).searchParams.get("version")).toBe(versionId);
    await page.getByRole("button", { name: "返回学习地图", exact: true }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("node")).toBeNull();
    expect(new URL(page.url()).searchParams.get("tab")).toBe("map");
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await expect(page.getByRole("heading", { name: "空间结构", exact: true })).toBeVisible();
    await page.locator('nav[aria-label="面包屑"]').getByRole("button", { name: "返回项目结构", exact: true }).click();
    await expect(page.getByRole("heading", { name: "项目结构", exact: true })).toBeVisible();
    await page.locator('nav[aria-label="面包屑"]').getByRole("button", { name: "返回项目列表", exact: true }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("project")).toBeNull();
    expect(writes).toEqual([]);
  } finally { await api.dispose(); }
});
