import { expect, test, type APIRequestContext } from "@playwright/test";
import { expectInFrame, openApp } from "./helpers";

async function createLearningProject(request: APIRequestContext) {
  const response = await request.post("/api/v1/projects", { data: {
    title: `B1 导航 ${Date.now()}`,
    goal: "验证四个 Learning 主入口与旧地址兼容",
  } });
  expect(response.ok()).toBeTruthy();
  const project = await response.json() as { id: string };
  const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
    id: string; capabilities: string[];
  }[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as { id: string };
  return { project, space, graph };
}

test("B1-A 四个 Learning 主入口职责独立且资料练习不挤入常驻导航", async ({ page, request }) => {
  const { project, space } = await createLearningProject(request);
  await openApp(page, project.id);

  const navigation = page.getByRole("navigation", { name: "Learning 主入口" });
  await expect(navigation.getByRole("button", { name: "学习概览", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "学习地图", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "学习记录", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "记忆管理", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "资料 / 视频", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "练习", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "学习概览", exact: true })).toBeVisible();

  await navigation.getByRole("button", { name: "学习地图", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`space=${space.id}`));
  expect(new URL(page.url()).searchParams.get("tab")).toBe("map");
  await expect(page.getByRole("heading", { name: "学习目标与能力地图", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "还没有已确认的能力地图", exact: true })).toBeVisible();

  await navigation.getByRole("button", { name: "学习记录", exact: true }).click();
  await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "历史与运行记录", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("tab")).toBe("records");

  await navigation.getByRole("button", { name: "记忆管理", exact: true }).click();
  await expect(page.getByRole("heading", { name: "记忆管理", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("tab")).toBe("memory");

  await page.goBack();
  await expect(page.getByRole("heading", { name: "学习记录", exact: true })).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("heading", { name: "记忆管理", exact: true })).toBeVisible();
});

test("B1-A 旧 planning 地址规范化为地图共创模式且返回地图清除候选参数", async ({ page, request }) => {
  const { project, space, graph } = await createLearningProject(request);
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
  const route = new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "planning" });
  await page.goto(`/?${route}#access=${encodeURIComponent(token)}`);

  await expect(page.getByRole("heading", { name: "路线共创", exact: true })).toBeVisible();
  const canonical = new URL(page.url());
  expect(canonical.searchParams.get("tab")).toBe("map");
  expect(canonical.searchParams.get("mode")).toBe("planning");
  expect(canonical.searchParams.has("version")).toBe(false);
  expect(graph.id).toBeTruthy();

  await page.getByRole("button", { name: "学习概览", exact: true }).click();
  await expect(page.getByRole("heading", { name: "学习概览", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("mode")).toBeNull();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "路线共创", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("mode")).toBe("planning");

  await page.getByRole("button", { name: "← 返回已启用地图", exact: true }).click();
  await expect(page.getByRole("heading", { name: "学习目标与能力地图", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("mode")).toBeNull();
  expect(new URL(page.url()).searchParams.get("version")).toBeNull();
});

test("B1-A 无 Session 的节点深链不选择最近或第一条已有讨论", async ({ page, request }) => {
  const created = await request.post("/api/v1/projects", { data: {
    title: `B1 节点精确恢复 ${Date.now()}`, goal: "验证无 Session 时不猜测历史",
  } });
  expect(created.ok()).toBeTruthy();
  const project = await created.json() as { id: string };
  const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
    id: string; capabilities: string[];
  }[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as { id: string };
  const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, { data: {
    nodes: [{ client_key: "n", title: "精确节点", objective: "不恢复猜测会话", knowledge_points: ["来源"] }], edges: [],
  }})).json() as { id: string; nodes: Array<{node_id: string; node_revision_id: string}> };
  expect((await request.post(`/api/v1/graph-versions/${version.id}/decision`, { data: {
    decision: "confirm", expected_active_version_id: null,
  }})).ok()).toBeTruthy();
  const node = version.nodes[0];
  for (const title of ["较早节点讨论", "较新节点讨论"]) {
    const response = await request.post(`/api/v1/spaces/${space.id}/sessions`, { data: {
      title, focus: { kind: "node", graph_version_id: version.id, node_id: node.node_id, node_revision_id: node.node_revision_id },
    } });
    expect(response.ok()).toBeTruthy();
  }
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
  const route = new URLSearchParams({
    view: "learning", project: project.id, space: space.id,
    tab: "map", version: version.id, node: node.node_id,
  });
  const writes: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push(request.url());
  });
  await page.goto(`/?${route}#access=${encodeURIComponent(token)}`);
  const start = page.getByRole("button", { name: "开始讨论", exact: true });
  await expect(start).toBeEnabled();
  await expect(page.getByLabel("给当前导师留言", {exact: true})).toHaveCount(0);
  await page.waitForTimeout(500);
  expect(new URL(page.url()).searchParams.has("session")).toBe(false);
  expect(writes.filter(url => /\/(sessions|learning-activities)/.test(url))).toEqual([]);
  await start.click();
  await expect(page.getByLabel("给当前导师留言", {exact: true})).toBeEnabled();
  expect(writes.filter(url => /\/(sessions|learning-activities)/.test(url))).toHaveLength(1);
  const sessions = await (await request.get(`/api/v1/spaces/${space.id}/sessions`)).json();
  expect(sessions).toHaveLength(3);
});

test("概览指定乙题，选择、地址、续学和刷新一致，取消换题保留回答", async ({page, request}) => {
  const {project, space} = await createLearningProject(request);
  const writes: string[] = [];
  try {
    const ids: string[] = [];
    for (const title of ["练习甲", "练习乙"]) {
      const created = await request.post(`/api/v1/spaces/${space.id}/practices`, {data: {
        title, type: "coding", instructions: "练习目标 " + title,
        coding_config: {language: "python", starter_code: "pass", solution: "pass", test_code: "import unittest"},
      }});
      expect(created.ok()).toBeTruthy();
      ids.push((await created.json()).id);
    }
    // The API does not promise list order. Make the first entry deterministic.
    await page.route(`**/spaces/${space.id}/overview`, async route => {
      const response = await route.fetch();
      const data = await response.json();
      data.practices.sort((a: {id: string}, b: {id: string}) => ids.indexOf(a.id) - ids.indexOf(b.id));
      await route.fulfill({response, json: data});
    });
    const resume = `/api/v1/spaces/${space.id}/learning-resume`;
    page.on("request", req => {
      if (req.method() === "PUT" && new URL(req.url()).pathname === resume)
        writes.push(req.postDataJSON().target.practice_id);
    });
    await openApp(page, project.id);
    await expect(page.getByRole("button", {name: /练习甲.*打开练习/})).toBeVisible();
    await page.getByRole("button", {name: "打开练习工作区"}).click();
    await expect(page.locator(".practice-picker .active")).toHaveText("练习甲");
    await page.getByRole("button", {name: "学习概览", exact: true}).click();
    await expect(page.getByRole("heading", {name: "学习概览"})).toBeVisible();
    await page.reload();
    await expect(page.getByRole("button", {name: /练习乙.*打开练习/})).toBeVisible();
    expect(writes).toEqual([]);
    const saved = page.waitForResponse(r => new URL(r.url()).pathname === resume && r.request().method() === "PUT");
    await page.getByRole("button", {name: /练习乙.*打开练习/}).click();
    expect((await saved).ok()).toBeTruthy();
    const expectSecond = async () => {
      await expect(page.locator(".practice-editor h3")).toHaveText("练习乙");
      await expect(page.locator(".practice-picker .active")).toHaveText("练习乙");
      expect(new URL(page.url()).searchParams.get("practice")).toBe(ids[1]);
      expect(writes).toEqual([ids[1]]);
    };
    await expectSecond();
    await page.reload();
    await expectSecond();
    const editor = page.getByLabel("Python 代码", {exact: true});
    await editor.fill("# 保留这份回答");
    let confirmations = 0;
    page.on("dialog", async dialog => { confirmations++; await dialog.dismiss(); });
    await page.locator(".practice-picker").getByRole("button", {name: "练习甲"}).click();
    expect(confirmations).toBe(1);
    await expect(editor).toHaveValue("# 保留这份回答");
    await expectSecond();
    const stored = await (await request.get(resume)).json();
    expect(stored.target.practice_id).toBe(ids[1]);
    expect(stored.revision).toBe(1);
  } finally {
    await page.close();
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("概览拒绝无效题目地址时保持原页，不推进续学", async ({page, request}) => {
  const {project, space} = await createLearningProject(request);
  try {
    await page.route(`**/spaces/${space.id}/overview`, async route => {
      const response = await route.fetch();
      const data = await response.json();
      data.practices = [{id: "invalid-id", space_id: space.id, title: "无效题目", type: "coding"}];
      await route.fulfill({response, json: data});
    });
    const writes: string[] = [];
    page.on("request", req => {
      if (req.method() === "PUT" && req.url().endsWith("/learning-resume")) writes.push(req.url());
    });
    await openApp(page, project.id);
    const invalid = page.getByRole("button", {name: /无效题目.*打开练习/});
    await expect(invalid).toBeVisible();
    const original = page.url();
    await invalid.click();
    await expect(page.getByRole("heading", {name: "学习概览"})).toBeVisible();
    expect(page.url()).toBe(original);
    expect(writes).toEqual([]);
  } finally {
    await page.close();
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("2.1 Learning 侧栏只列可进入的学习空间，直达也校验能力", async ({page, request}) => {
  const {project, space} = await createLearningProject(request);
  const other = crypto.randomUUID();
  await page.route(`**/projects/${project.id}/overview`, async route => {
    const response = await route.fetch();
    const data = await response.json();
    const copy = data.spaces.find((s: {id: string}) => s.id === space.id);
    data.spaces.push(
      {...copy, id: other, name: "只阅读", capabilities: ["reading"]},
      {...copy, id: crypto.randomUUID(), name: "已归档学习", lifecycle_state: "archived"},
      {...copy, id: crypto.randomUUID(), name: "只学习", capabilities: ["learning"]},
    );
    await route.fulfill({response, json: data});
  });
  await openApp(page, project.id);
  const sidebar = page.getByRole("navigation", {name: "项目 Space"});
  await expect(sidebar.getByText("只学习")).toBeVisible();
  await expect(sidebar.getByRole("button")).toHaveCount(2);
  await page.goto(`/?view=learning&project=${project.id}&space=${other}`);
  await expect(page.getByText("此 Space 不支持所指定的页面。")).toBeVisible();
});

for (const entry of ["work", "learning", "projects", "fallback"] as const) {
  test(`2.1 新建项目保留来源 ${entry}`, async ({page, request}) => {
    await openApp(page);
    const view = entry === "fallback" ? "work" : entry;
    await page.goto("/?view=" + view);
    if (entry === "fallback") await page.route("**/projects/*/spaces", route => route.fulfill({json: []}));
    await page.locator("main").getByRole("button", {name: /新建(学习)?项目/}).first().click();
    const modal = page.getByRole("dialog");
    await modal.getByLabel("项目名称").fill("来源 " + entry);
    await modal.getByLabel("学习或工作目标").fill("检查新建后入口");
    const saved = page.waitForResponse(r => r.url().endsWith("/api/v1/projects") && r.request().method() === "POST");
    await modal.getByRole("button", {name: "创建项目", exact: true}).click();
    const project = await (await saved).json();
    if (entry === "fallback") {
      await expect(page.getByText("项目已创建，选择工作空间")).toBeVisible();
      await page.getByRole("button", {name: "查看项目结构", exact: true}).click();
    }
    await expect(page).toHaveURL(new RegExp("project=" + project.id));
    const params = new URL(page.url()).searchParams;
    expect(params.get("view")).toBe(entry === "fallback" ? "projects" : view);
    if (entry === "work" || entry === "learning") {
      const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
      expect(spaces.find((s: {id: string}) => s.id === params.get("space")).capabilities).toContain(view);
    }
  });
}

for (const target of ["map", "records", "session", "memory"]) {
  test(`2.2 Explore 切换 ${target} 后保持准确地址`, async ({page, request}) => {
    const {project, space} = await createLearningProject(request);
    const reading = target === "memory" ? await (await request.post(`/api/v1/projects/${project.id}/spaces`, {
      data: {name: "仅阅读", preset: "custom", capabilities: ["reading"]},
    })).json() : space;
    const root = {view: "explore", project: project.id, space: reading.id, tab: "resources"};
    await page.goto(`/?${new URLSearchParams(root)}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const name = {map: "学习地图", records: "学习记录", session: "阅读讨论", memory: "记忆管理"}[target]!;
    const button = page.getByRole("button", {name, exact: true});
    if (target === "memory") await expect(page.getByRole("button", {name: "学习地图"})).toHaveCount(0);
    await button.click({timeout: 5000});
    const expected = {...root, tab: target, view: ["map","records"].includes(target) ? "learning" : "explore"};
    const check = async () => {
      await expect(button).toHaveAttribute("aria-current", "page");
      expect(Object.fromEntries(new URL(page.url()).searchParams)).toEqual(expected);
    };
    await check();
    await page.reload();
    await check();
    await page.goBack();
    await expect(page.getByRole("button", {name: "资料工作区", exact: true})).toHaveAttribute("aria-current", "page");
    expect(Object.fromEntries(new URL(page.url()).searchParams)).toEqual(root);
    await page.goForward();
    await check();
  });
}

for (const scenario of ["valid", "expired", "empty", "active", "retry"]) {
  test(`概览主卡 ${scenario} 只提供一个明确下一步`, async ({page, request}) => {
    await page.setViewportSize({width: 390, height: 844});
    const {project, space, graph} = await createLearningProject(request);
    if (scenario === "active") {
      const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
        nodes: [{client_key: "n", title: "向量", objective: "理解向量", knowledge_points: ["方向"]}], edges: [],
      }})).json();
      expect((await request.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {
        decision: "confirm", expected_active_version_id: null,
      }})).ok()).toBeTruthy();
    }
    let reads = 0;
    const writes: string[] = [];
    page.on("request", r => {if (["POST","PUT","PATCH"].includes(r.method())) writes.push(r.url());});
    await page.route(`**/spaces/${space.id}/learning-resume`, async route => {
      reads++;
      if (scenario === "retry" && reads === 1) return route.fulfill({status: 503, json: {detail: "稍后再试"}});
      await route.fulfill({json: {revision: 1, sessions: {}, available: scenario === "valid", title: "向量的投影",
        target: ["valid","expired"].includes(scenario) ? {kind: "material", material_id: crypto.randomUUID()} : null,
        reason: scenario === "expired" ? "RESUME_SOURCE_CHANGED" : null}});
    });
    await openApp(page, project.id);
    const card = page.locator(".learning-overview-lead");
    if (scenario === "retry") await card.getByRole("button", {name: "重试读取"}).click({timeout: 5000});
    const action = card.locator("button.primary");
    await expect(action).toHaveText(scenario === "valid" ? "打开上次学习位置" : scenario === "expired" ?
      "查看学习记录" : scenario === "active" ? "打开学习地图" : "路线共创");
    if (scenario === "expired") await expect(card).not.toContainText("RESUME_SOURCE_CHANGED");
    await expectInFrame(page, action, ".learning-overview-lead");
    expect(reads).toBe(scenario === "retry" ? 2 : 1);
    expect(writes).toEqual([]);
  });
}
