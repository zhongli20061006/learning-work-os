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

test("4.2 Explore 按项目和阅读能力显示入口，选择之前不打开空间", async ({page, request}) => {
  await page.setViewportSize({width:390,height:844});
  const a = await projectFixture(request, "未开启阅读的项目");
  const b = await projectFixture(request, "阅读资料项目");
  const target = b.spaces.find(s => s.capabilities.includes("reading"))!;
  try {
    const writes = observeWrites(page);
    await page.route("**/api/v1/projects", route => route.fulfill({json:[a.project,b.project]}));
    await page.route(`**/projects/${a.project.id}/overview`, async route => {
      const result = await route.fetch();
      const data = await result.json();
      await route.fulfill({json:{...data,spaces:data.spaces.map((s: {id:string},i: number) =>
        i ? {...s,lifecycle_state:"archived"} : {...s,capabilities:["work"]})}});
    });
    await openRoute(page, {view:"explore"});
    const main = page.getByRole("main");
    const pick = main.getByLabel("探索项目");
    await expect(pick).toHaveValue("");
    await expect(main).not.toContainText("先创建项目");
    await pick.selectOption(a.project.id);
    const manage = main.getByRole("button",{name:"管理项目空间"});
    await expect(manage).toBeVisible();
    await expect(main.getByRole("button",{name:/进入阅读：/})).toHaveCount(0);
    await manage.click();
    await expect(main.getByRole("heading",{name:"项目空间",exact:true})).toBeVisible();
    await expect(main).not.toContainText("Project Space");
    await page.goBack();
    await expect(pick).toHaveValue(a.project.id);
    await pick.selectOption(b.project.id);
    const read = main.getByRole("button",{name:"进入阅读：" + target.name,exact:true});
    await expect(read).toBeVisible();
    await expect(manage).toHaveCount(0);
    await expect(main).not.toContainText("先创建项目");
    expect(new URL(page.url()).searchParams.get("space")).toBeNull();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await read.click();
    await expect(page).toHaveURL(new RegExp("space=" + target.id));
    expect(new URL(page.url()).searchParams.get("project")).toBe(b.project.id);
    expect(writes).toEqual([]);
  } finally {
    await request.delete("/api/v1/projects/" + a.project.id);
    await request.delete("/api/v1/projects/" + b.project.id);
  }
});

test("4.2 Explore 读取失败、重试和确无项目分开显示", async ({page}) => {
  let fail = true;
  await page.route("**/api/v1/projects", route => fail
    ? route.fulfill({status:503,json:{detail:"项目读取失败"}}) : route.fulfill({json:[]}));
  await openRoute(page, {view:"explore"});
  const main = page.getByRole("main");
  const create = main.getByRole("button",{name:"新建项目",exact:true});
  await expect(main.getByRole("heading",{name:"暂时无法读取项目"})).toBeVisible();
  await expect(create).toHaveCount(0);
  fail = false;
  await main.getByRole("button",{name:"重试读取"}).click();
  await expect(create).toBeVisible();
  await expect(main.getByLabel("探索项目")).toHaveCount(0);
  await create.click();
  await expect(page.getByRole("dialog",{name:"新建项目"})).toBeVisible();
});

test("route navigation to a project avoids duplicate overview requests while selector still loads overview", async ({ page }) => {
  const api = await controlledApi();
  const created: string[] = [];
  try {
    const a = await projectFixture(api, "路由去重项目 A");
    const b = await projectFixture(api, "路由去重项目 B");
    created.push(a.project.id, b.project.id);
    const bLearning = b.spaces.find(s => s.capabilities.includes("learning"))!;
    const counts = new Map<string, number>();
    page.on("request", req => {
      if (req.method() !== "GET") return;
      const match = new URL(req.url()).pathname.match(/^\/api\/v1\/projects\/([^/]+)\/overview$/);
      if (match) counts.set(match[1], (counts.get(match[1]) || 0) + 1);
    });
    await openRoute(page, { view: "learning", project: b.project.id, space: bLearning.id });
    await expect(page.getByRole("button", { name: "学习概览", exact: true })).toBeVisible();
    await page.getByRole("navigation", { name: "主导航", exact: true })
      .getByRole("button", { name: "Learning", exact: true }).click();
    const select = page.getByLabel("选择项目", { exact: true });
    await expect(select).toBeVisible();
    counts.clear();
    await select.selectOption(a.project.id);
    await expect.poll(() => counts.get(a.project.id) || 0).toBe(1);
    counts.clear();
    await page.goBack();
    await expect(page.getByRole("button", { name: "学习概览", exact: true })).toBeVisible();
    await page.waitForTimeout(100);
    expect(counts.get(b.project.id)).toBe(1);
  } finally {
    for (const id of created) await api.delete(`/api/v1/projects/${id}`).catch(() => {});
    await api.dispose();
  }
});
