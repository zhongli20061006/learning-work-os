import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

type Project = { id: string; title: string };
type Space = { id: string; name: string; capabilities: string[] };
type LearningItem = { id: string; title: string; goal: string; revision: number };
type Node = { node_id: string; node_revision_id: string; title: string };
type Version = { id: string; nodes: Node[] };

async function createProject(api: APIRequestContext, title: string) {
  const response = await api.post("/api/v1/projects", {
    data: { title, goal: "验证准确导航，不调用模型或执行器" },
  });
  expect(response.status()).toBe(201);
  const project = (await response.json()) as Project;
  const spacesResponse = await api.get(`/api/v1/projects/${project.id}/spaces`);
  expect(spacesResponse.ok()).toBeTruthy();
  return { project, spaces: (await spacesResponse.json()) as Space[] };
}

async function createLearningItem(api: APIRequestContext, title: string) {
  const response = await api.post("/api/v1/learning-items", {
    data: { title, goal: "持续阅读并保留原始学习记录" },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as LearningItem;
}

async function openTarget(page: Page, target: Record<string, string>) {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  if (!token) throw new Error("Playwright browser capability is missing.");
  await page.goto(`/?${new URLSearchParams(target)}#access=${encodeURIComponent(token)}`);
}

function observeMutations(page: Page) {
  const writes: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method()))
      writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  return writes;
}

function routeMatches(page: Page, expected: Record<string, string | null>) {
  const params = new URL(page.url()).searchParams;
  return Object.entries(expected).every(([key, value]) => params.get(key) === value);
}

async function createLearningMap(api: APIRequestContext, title: string) {
  const fixture = await createProject(api, title);
  const space = fixture.spaces.find(item => item.capabilities.includes("learning"));
  expect(space).toBeTruthy();
  const overview = await (await api.get(`/api/v1/projects/${fixture.project.id}/overview`)).json();
  const graph = overview.graphs[0] as { id: string; active_version_id: string | null };
  expect(graph).toBeTruthy();
  const candidate = await api.post(`/api/v1/graphs/${graph.id}/versions`, {
    data: {
      base_version_id: graph.active_version_id,
      nodes: [
        { client_key: "hello", node_id: null, title: `${title} hello.cpp`,
          objective: "理解输出语句与程序入口", knowledge_points: ["入口", "输出"] },
        { client_key: "next", node_id: null, title: `${title} 下一节点`,
          objective: "独立的另一个节点", knowledge_points: ["变量"] },
      ],
      edges: [],
    },
  });
  expect(candidate.status()).toBe(201);
  const version = (await candidate.json()) as { id: string };
  const confirmed = await api.post(`/api/v1/graph-versions/${version.id}/decision`, {
    data: { decision: "confirm", expected_active_version_id: graph.active_version_id },
  });
  expect(confirmed.ok()).toBeTruthy();
  const detail = await (await api.get(`/api/v1/spaces/${space!.id}/graph`)).json();
  return { ...fixture, space: space!, version: detail.active_version as Version };
}

async function createSession(api: APIRequestContext, space: Space, title: string,
  focus?: Record<string, string>) {
  const response = await api.post(`/api/v1/spaces/${space.id}/sessions`, { data: { title, focus } });
  expect(response.status()).toBe(201);
  return (await response.json()).session as { id: string; title: string; revision: number };
}

async function seedDiscussion(api: APIRequestContext, space: Space, title: string,
  focus?: Record<string, string>) {
  const session = await createSession(api, space, title, focus);
  const question = `历史问题：${title}`;
  const sent = await api.post(`/api/v1/sessions/${session.id}/messages`, {
    data: { content: question, request_id: `fixture-${session.id}`, expected_session_revision: session.revision },
  });
  expect(sent.status()).toBe(201);
  const run = (await sent.json()).run as { id: string };
  expect((await api.post(`/api/v1/runs/${run.id}/cancel`)).ok()).toBeTruthy();
  const draft = `原草稿：${title}`;
  expect((await api.put(`/api/v1/sessions/${session.id}/drafts/message_composer/default`, {
    data: { content: draft, expected_revision: 0 },
  })).ok()).toBeTruthy();
  return { session, question, draft };
}

function nodeFocus(version: Version, node: Node) {
  return { kind: "node", graph_version_id: version.id, node_id: node.node_id,
    node_revision_id: node.node_revision_id };
}

/** Delay the actual API response, preserving its real ownership and lifecycle result. */
async function holdGet(page: Page, path: string) {
  let start!: () => void;
  let release!: () => void;
  let finish!: () => void;
  const started = new Promise<void>(resolve => { start = resolve; });
  const gate = new Promise<void>(resolve => { release = resolve; });
  const finished = new Promise<void>(resolve => { finish = resolve; });
  let held = false;
  const pattern = `**${path}`;
  await page.route(pattern, async route => {
    if (route.request().method() !== "GET" || held) { await route.continue(); return; }
    held = true;
    const response = await route.fetch();
    start();
    await gate;
    try { await route.fulfill({ response }); }
    catch { /* Navigation may abort this request; the old response must stay harmless. */ }
    finally { finish(); }
  });
  return { started, release, finished, remove: () => page.isClosed() ? Promise.resolve() : page.unroute(pattern) };
}

async function flushBrowserUpdates(page: Page) {
  await page.evaluate(() => new Promise<void>(resolve =>
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
}

test("U1 root ignores the old project-learning preference and opens the general learning home", async ({ page }) => {
  const api = await controlledApi();
  const { project } = await createProject(api, "U1 旧 Python 项目上下文");
  try {
    await page.addInitScript(id => {
      localStorage.setItem("learning-os-project", id);
      localStorage.setItem("learning-os-learning-context", "project");
    }, project.id);
    const writes = observeMutations(page);
    await openApp(page);
    await expect(page.getByRole("heading", { name: "从一个问题开始学习", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "学习地图", exact: true })).toHaveCount(0);
    expect(new URL(page.url()).searchParams.has("project")).toBe(false);
    expect(writes).toEqual([]);
    const overview = await (await api.get(`/api/v1/projects/${project.id}/overview`)).json();
    expect(overview.runs).toEqual([]);
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("U1 an independent learning deep link and refresh restore the same saved item without writes", async ({ page }) => {
  const api = await controlledApi();
  const item = await createLearningItem(api, "U1 统计学阅读");
  try {
    const writes = observeMutations(page);
    await openTarget(page, { view: "learning", item: item.id });
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveValue(item.goal);
    await page.reload();
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveValue(item.goal);
    expect(new URL(page.url()).searchParams.get("item")).toBe(item.id);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/learning-items/${item.id}`)).json()).toEqual(item);
  } finally {
    await api.dispose();
  }
});

test("U1 a Space-linked learning item returns to that exact Space and then its logical parents", async ({ page }) => {
  const api = await controlledApi();
  const target = await createProject(api, "U1 关联浏览来源");
  const other = await createProject(api, "U1 不应被恢复的旧项目");
  const space = target.spaces.find(item => item.capabilities.includes("learning"))!;
  const item = await createLearningItem(api, "U1 共享的统计学阅读");
  const association = await api.post(`/api/v1/learning-items/${item.id}/associations`, {
    data: { space_id: space.id },
  });
  expect(association.status()).toBe(201);
  const beforeAssociations = await (await api.get(`/api/v1/learning-items/${item.id}/associations`)).json();
  try {
    await page.addInitScript(id => {
      localStorage.setItem("learning-os-project-structure", id);
      localStorage.setItem("learning-os-project", id);
    }, other.project.id);
    const writes = observeMutations(page);
    await openTarget(page, { view: "projects", project: target.project.id, space: space.id });
    await expect(page.getByRole("heading", { name: "空间结构", exact: true })).toBeVisible();
    await expect(page.getByText(`${target.project.title} / ${space.name}`, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: `在 Learning 中打开 ${item.title}`, exact: true }).click();
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    // A refresh must retain the browsed Space independently of the item's origin.
    await page.reload();
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await expect(page.getByRole("heading", { name: "空间结构", exact: true })).toBeVisible();
    await expect.poll(() => routeMatches(page, {
      view: "projects", project: target.project.id, space: space.id,
    })).toBe(true);
    await page.locator('nav[aria-label="面包屑"]')
      .getByRole("button", { name: "返回项目结构", exact: true }).click();
    await expect(page.getByRole("heading", { name: "项目结构", exact: true })).toBeVisible();
    await expect.poll(() => routeMatches(page, { view: "projects", project: target.project.id, space: null })).toBe(true);
    await page.locator('nav[aria-label="面包屑"]')
      .getByRole("button", { name: "返回项目列表", exact: true }).click();
    await expect.poll(() => routeMatches(page, { view: "projects", project: null, space: null })).toBe(true);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/learning-items/${item.id}`)).json()).toEqual(item);
    expect(await (await api.get(`/api/v1/learning-items/${item.id}/associations`)).json()).toEqual(beforeAssociations);
  } finally {
    await api.delete(`/api/v1/projects/${target.project.id}`);
    await api.delete(`/api/v1/projects/${other.project.id}`);
    await api.dispose();
  }
});

test("U1 browser history restores real visits and rejecting a dirty back keeps both URL and input", async ({ page }) => {
  const api = await controlledApi();
  const item = await createLearningItem(api, "U1 浏览器历史中的学习");
  try {
    const writes = observeMutations(page);
    await openApp(page);
    await page.getByRole("button", { name: `继续学习 ${item.title}`, exact: true }).click();
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await expect(page.getByRole("button", { name: "新建任务", exact: true })).toBeVisible();
    await expect.poll(() => routeMatches(page, { view: "work", item: null })).toBe(true);
    await page.goBack();
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await page.goForward();
    await expect(page.getByRole("button", { name: "新建任务", exact: true })).toBeVisible();
    await page.goBack();
    const draft = "离开被拒绝时应保留的本地草稿";
    await page.getByLabel("学习目标", { exact: true }).fill(draft);
    const dialogPromise = page.waitForEvent("dialog");
    const back = page.goBack();
    const dialog = await dialogPromise;
    expect(dialog.type()).toBe("confirm");
    await dialog.dismiss();
    await back;
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveValue(draft);
    // Rejecting an explicit navigation must preserve the same address too.
    page.once("dialog", next => void next.dismiss());
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveValue(draft);
    // Accepting back discards only the local edit, without inserting a duplicate visit.
    page.once("dialog", next => void next.accept());
    await page.goBack();
    await expect.poll(() => routeMatches(page, { view: "learning", item: null })).toBe(true);
    await expect(page.getByRole("button", { name: "新建学习", exact: true })).toBeVisible();
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveCount(0);
    await page.goForward();
    await expect(page.getByLabel("学习目标", { exact: true })).toHaveValue(item.goal);
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    await page.getByRole("navigation", { name: "主导航", exact: true })
      .getByRole("button", { name: "Learning", exact: true }).click();
    const recent = page.getByRole("button", { name: `继续最近 ${item.title}`, exact: true });
    await expect(recent).toBeVisible();
    await recent.click();
    await expect(page.getByLabel("学习名称", { exact: true })).toHaveValue(item.title);
    await expect.poll(() => routeMatches(page, { view: "learning", item: item.id })).toBe(true);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/learning-items/${item.id}`)).json()).toEqual(item);
  } finally {
    await api.dispose();
  }
});

test("U1 a paused Work Session deep link and refresh only read its existing history and draft", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const api = await controlledApi();
  const { project, spaces } = await createProject(api, "U1 Work 只读恢复");
  const space = spaces.find(item => item.capabilities.includes("work"))!;
  const session = await createSession(api, space, "U1 已暂停的工作主会话");
  const draft = "暂停后保留的目标讨论，不因导航发送";
  expect((await api.put(`/api/v1/sessions/${session.id}/drafts/message_composer/default`, {
    data: { content: draft, expected_revision: 0 },
  })).ok()).toBeTruthy();
  expect((await api.patch(`/api/v1/sessions/${session.id}`, {
    data: { status: "paused", expected_revision: session.revision },
  })).ok()).toBeTruthy();
  const before = await (await api.get(`/api/v1/sessions/${session.id}`)).json();
  const usage = await (await api.get("/api/v1/usage")).json();
  try {
    const writes = observeMutations(page);
    await openTarget(page, { view: "work", project: project.id, space: space.id, session: session.id });
    const composer = page.getByLabel("和 Work Agent 讨论", { exact: true });
    await expect(composer).toHaveValue(draft);
    await expect(composer).toBeDisabled();
    await expect(page.getByRole("region", { name: "主工作区", exact: true })
      .getByRole("heading", { name: session.title, exact: true, level: 2 })).toBeVisible();
    await page.reload();
    await expect(composer).toHaveValue(draft);
    await expect(composer).toBeDisabled();
    await expect.poll(() => routeMatches(page, { view: "work", project: project.id,
      space: space.id, session: session.id })).toBe(true);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/sessions/${session.id}`)).json()).toEqual(before);
    expect(await (await api.get("/api/v1/usage")).json()).toEqual(usage);
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("U1 a node deep link and refresh restore its original focused Session and message without creating or resuming", async ({ page }) => {
  const api = await controlledApi();
  const { project, space, version } = await createLearningMap(api, "U1 C++基础历史");
  const node = version.nodes[0];
  const session = await createSession(api, space, "U1 原 hello.cpp 讨论", {
    kind: "node", graph_version_id: version.id, node_id: node.node_id,
    node_revision_id: node.node_revision_id,
  });
  const question = "原讨论：main 里的输出语句会做什么？";
  const sent = await api.post(`/api/v1/sessions/${session.id}/messages`, {
    data: { content: question, request_id: `u1-fixture-${session.id}`, expected_session_revision: session.revision },
  });
  expect(sent.status()).toBe(201);
  const run = (await sent.json()).run as { id: string };
  expect((await api.post(`/api/v1/runs/${run.id}/cancel`)).ok()).toBeTruthy();
  const draft = "下一次继续原问题的草稿";
  expect((await api.put(`/api/v1/sessions/${session.id}/drafts/message_composer/default`, {
    data: { content: draft, expected_revision: 0 },
  })).ok()).toBeTruthy();
  expect((await api.patch(`/api/v1/sessions/${session.id}`, {
    data: { status: "paused", expected_revision: session.revision },
  })).ok()).toBeTruthy();
  const beforeSessions = await (await api.get(`/api/v1/spaces/${space.id}/sessions`)).json();
  const beforeMessages = await (await api.get(`/api/v1/sessions/${session.id}/messages`)).json();
  const beforeUsage = await (await api.get("/api/v1/usage")).json();
  try {
    const writes = observeMutations(page);
    await openTarget(page, { view: "learning", project: project.id, space: space.id,
      version: version.id, node: node.node_id, session: session.id });
    await expect(page.getByRole("heading", {name: node.title, exact: true})).toBeVisible();
    await expect(page.getByText(question, { exact: true })).toBeVisible();
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(draft);
    await page.reload();
    await expect(page.getByText(question, { exact: true })).toBeVisible();
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(draft);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${space.id}/sessions`)).json()).toEqual(beforeSessions);
    expect(await (await api.get(`/api/v1/sessions/${session.id}/messages`)).json()).toEqual(beforeMessages);
    expect(await (await api.get("/api/v1/usage")).json()).toEqual(beforeUsage);
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("U1 node URLs create no missing Session and reject mismatched project, Space or version instead of falling back", async ({ page }) => {
  const api = await controlledApi();
  const target = await createLearningMap(api, "U1 准确节点");
  const other = await createLearningMap(api, "U1 禁止回落节点");
  const node = target.version.nodes[1];
  try {
    const writes = observeMutations(page);
    const route = { view: "learning", project: target.project.id, space: target.space.id,
      version: target.version.id, node: node.node_id };
    await openTarget(page, route);
    await expect(page.getByRole("heading", {name: node.title, exact: true})).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", {name: node.title, exact: true})).toBeVisible();
    expect(await (await api.get(`/api/v1/spaces/${target.space.id}/sessions`)).json()).toEqual([]);
    for (const invalid of [
      { ...route, project: "00000000-0000-4000-8000-000000000000" },
      { ...route, space: other.space.id },
      { ...route, version: other.version.id },
    ]) {
      await openTarget(page, invalid);
      await expect(page.getByRole("heading", { name: "无法打开此页面", exact: true })).toBeVisible();
      await expect(page.getByRole("alert").filter({
        hasText: /导航|目标|地址|项目|Space|版本|节点|无法|不存在|不可用|not found|does not belong/i,
      }).first()).toBeVisible();
      await expect(page.getByRole("heading", {name: node.title, exact: true})).toHaveCount(0);
      for (const foreignNode of other.version.nodes)
        await expect(page.getByRole("heading", {name: foreignNode.title, exact: true})).toHaveCount(0);
      expect(routeMatches(page, invalid)).toBe(true);
    }
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${target.space.id}/sessions`)).json()).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${other.space.id}/sessions`)).json()).toEqual([]);
  } finally {
    await api.delete(`/api/v1/projects/${target.project.id}`);
    await api.delete(`/api/v1/projects/${other.project.id}`);
    await api.dispose();
  }
});

test("U1 a delayed node-history restore never exposes or saves the previous node's Session", async ({ page }) => {
  const api = await controlledApi();
  const f = await createLearningMap(api, "U1 节点异步隔离");
  const [a, b] = f.version.nodes;
  const discussionA = await seedDiscussion(api, f.space, "U1 节点 A 的原讨论", nodeFocus(f.version, a));
  const discussionB = await seedDiscussion(api, f.space, "U1 节点 B 的原讨论", nodeFocus(f.version, b));
  let held: Awaited<ReturnType<typeof holdGet>> | undefined;
  try {
    await openTarget(page, { view: "learning", project: f.project.id, space: f.space.id,
      version: f.version.id, node: b.node_id, session: discussionB.session.id });
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(discussionB.draft);
    await openTarget(page, { view: "learning", project: f.project.id, space: f.space.id,
      version: f.version.id, node: a.node_id, session: discussionA.session.id });
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(discussionA.draft);
    await expect(page.getByText(discussionA.question, { exact: true })).toBeVisible();
    const beforeA = await (await api.get(`/api/v1/sessions/${discussionA.session.id}`)).json();
    const writes = observeMutations(page);
    held = await holdGet(page, `/api/v1/sessions/${discussionB.session.id}/messages`);
    await page.goBack();
    await held.started;
    await expect(page.getByText(discussionA.question, { exact: true })).toHaveCount(0);
    await expect.poll(async () => {
      const composer = page.getByLabel("给当前导师留言", { exact: true });
      return !(await composer.count()) || !(await composer.isEnabled());
    }).toBe(true);
    expect(writes).toEqual([]);
    held.release();
    await held.finished;
    await expect(page.getByText(discussionB.question, { exact: true })).toBeVisible();
    const composer = page.getByLabel("给当前导师留言", { exact: true });
    await expect(composer).toHaveValue(discussionB.draft);
    const newDraft = "继续 B：这段输入只能保存到节点 B 的原 Session";
    await composer.fill(newDraft);
    await expect.poll(async () => (await (await api.get(
      `/api/v1/sessions/${discussionB.session.id}/drafts/message_composer/default`,
    )).json()).content).toBe(newDraft);
    expect(await (await api.get(`/api/v1/sessions/${discussionA.session.id}`)).json()).toEqual(beforeA);
    expect(writes.every(write => write === `PUT /api/v1/sessions/${discussionB.session.id}/drafts/message_composer/default`)).toBe(true);
  } finally {
    held?.release();
    await held?.remove();
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

test("U1 late explicit node binding cannot replace a newly selected tab or top-level page", async ({ page }) => {
  test.setTimeout(60_000);
  const api = await controlledApi();
  const f = await createLearningMap(api, "U1 晚到节点绑定");
  const [a, b] = f.version.nodes;
  const discussionA = await seedDiscussion(api, f.space, "U1 晚到 A", nodeFocus(f.version, a));
  const discussionB = await seedDiscussion(api, f.space, "U1 晚到 B", nodeFocus(f.version, b));
  let held: Awaited<ReturnType<typeof holdGet>> | undefined;
  try {
    const writes = observeMutations(page);
    held = await holdGet(page, `/api/v1/sessions/${discussionB.session.id}/messages`);
    await openTarget(page, { view: "learning", project: f.project.id, space: f.space.id,
      version: f.version.id, node: b.node_id, session: discussionB.session.id });
    await held.started;
    await page.getByRole("button", {name: "返回学习地图", exact: true}).click();
    await page.getByRole("button", {name: "练习工作区", exact: true}).click();
    await expect.poll(() => routeMatches(page, { tab: "practice", node: null })).toBe(true);
    held.release();
    await held.finished;
    await flushBrowserUpdates(page);
    await expect(page.getByRole("heading", { name: "节点练习", exact: true })).toBeVisible();
    expect(routeMatches(page, { view: "learning", tab: "practice", node: null })).toBe(true);
    await held.remove();
    held = undefined;
    await page.getByRole("navigation", { name: "主导航", exact: true })
      .getByRole("button", { name: "Work", exact: true }).click();
    await expect(page.getByRole("button", { name: "新建任务", exact: true })).toBeVisible();
    expect(routeMatches(page, { view: "work", project: null, space: null, node: null })).toBe(true);
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/sessions/${discussionA.session.id}`)).json()).toBeTruthy();
  } finally {
    held?.release();
    await held?.remove();
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

test("U1 foreign or missing Session history targets cannot keep the old Work Session writable", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  test.setTimeout(60_000);
  const api = await controlledApi();
  const target = await createProject(api, "U1 Session 深链隔离");
  const other = await createProject(api, "U1 另一项目 Session");
  const space = target.spaces.find(entry => entry.capabilities.includes("work"))!;
  const foreignSpace = other.spaces.find(entry => entry.capabilities.includes("work"))!;
  const current = await seedDiscussion(api, space, "U1 不得被错误深链继续写入的会话");
  const foreign = await createSession(api, foreignSpace, "U1 外部项目会话");
  const before = await (await api.get(`/api/v1/sessions/${current.session.id}`)).json();
  let held: Awaited<ReturnType<typeof holdGet>> | undefined;
  try {
    const writes = observeMutations(page);
    for (const invalidId of [foreign.id, "00000000-0000-4000-8000-000000000000"]) {
      await openTarget(page, { view: "work", project: target.project.id, space: space.id, session: invalidId });
      await expect(page.getByRole("alert").filter({ hasText: /会话|不属于|无法|not found|was not found/i }).first()).toBeVisible();
      await page.getByRole("navigation", { name: "主导航", exact: true })
        .getByRole("button", { name: "Work", exact: true }).click();
      await expect(page.getByRole("button", { name: "新建任务", exact: true })).toBeVisible();
      await page.getByRole("navigation", { name: "项目 Space", exact: true })
        .getByRole("button", { name: new RegExp(`^${space.name} `) }).click();
      await page.getByRole("button", { name: `打开主会话 ${current.session.title}`, exact: true }).click();
      await expect(page.getByLabel("和 Work Agent 讨论", { exact: true })).toHaveValue(current.draft);
      await expect(page.getByText(current.question, { exact: true })).toBeVisible();
      held = await holdGet(page, `/api/v1/sessions/${invalidId}`);
      // Browser history can jump directly to an earlier entry in the same Space.
      await page.evaluate(() => history.go(-3));
      await held.started;
      await expect(page.getByText(current.question, { exact: true })).toHaveCount(0);
      await expect.poll(async () => {
        const composer = page.getByLabel("和 Work Agent 讨论", { exact: true });
        return !(await composer.count()) || !(await composer.isEnabled());
      }).toBe(true);
      held.release();
      await held.finished;
      await expect(page.getByRole("heading", { name: "无法打开此页面", exact: true })).toBeVisible();
      await expect(page.getByLabel("和 Work Agent 讨论", { exact: true })).toHaveCount(0);
      expect(routeMatches(page, { view: "work", project: target.project.id, space: space.id, session: invalidId })).toBe(true);
      await held.remove();
      held = undefined;
    }
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/sessions/${current.session.id}`)).json()).toEqual(before);
  } finally {
    held?.release();
    await held?.remove();
    await api.delete(`/api/v1/projects/${target.project.id}`);
    await api.delete(`/api/v1/projects/${other.project.id}`);
    await api.dispose();
  }
});

test("2.2 错误修订返回干净地图并允许刷新", async ({page}) => {
  const api = await controlledApi();
  const {project, space, version} = await createLearningMap(api, "修订检查");
  try {
    const home = {view: "learning", project: project.id, space: space.id, tab: "map"};
    await openTarget(page, {...home, version: version.id, node: version.nodes[0].node_id, nodeRevision: crypto.randomUUID()});
    await expect(page.getByText(/节点或已确认地图版本不属于/)).toBeVisible();
    await page.getByRole("button", {name: "返回能力地图", exact: true}).click();
    await expect(page.getByRole("heading", {name: "学习目标与能力地图"})).toBeVisible();
    expect(Object.fromEntries(new URL(page.url()).searchParams)).toEqual(home);
    await page.reload();
    await expect(page.getByRole("heading", {name: "学习目标与能力地图"})).toBeVisible();
    const invalid: Record<string, string>[] = [
      {practiceSession: crypto.randomUUID()}, {position: '{"kind":"practice"}'}, {material: crypto.randomUUID()},
    ];
    for (const extra of invalid) {
      await openTarget(page, {...home, ...extra});
      await expect(page.getByRole("heading", {name: "无法打开此页面"})).toBeVisible();
    }
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("2.4 抽屉键盘循环、遮罩、嵌套弹窗及导航焦点", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await openApp(page);
  const toggle = page.locator(".mobile-toggle");
  const close = page.getByRole("button", {name: "关闭导航菜单"});
  const drawer = page.getByRole("dialog", {name: "导航菜单", exact: true});
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(close).toBeFocused();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(drawer).toHaveAttribute("aria-modal", "true");
  expect(await toggle.getAttribute("aria-controls")).toBe(await drawer.getAttribute("id"));
  await expect(page.locator(".workspace")).toHaveAttribute("inert", "");
  await page.keyboard.press("Shift+Tab");
  await expect(drawer.getByRole("button", {name: "退出 Learning OS"})).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(close).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(toggle).toBeFocused();
  await toggle.click();
  await page.mouse.click(365, 310);
  await expect(toggle).toBeFocused();
  await toggle.click();
  const create = drawer.getByRole("button", {name: "新建项目"});
  await create.click();
  const modal = page.getByRole("dialog", {name: "新建项目"});
  await expect(modal).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(modal).toHaveCount(0);
  await expect(create).toBeFocused();
  await drawer.getByRole("button", {name: "Work", exact: true}).click();
  await expect(drawer).toHaveCount(0);
  await expect(page.locator("#main-content")).toBeFocused();
  await toggle.click();
  await page.goBack();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("#main-content")).toBeFocused();
  await page.setViewportSize({width: 640, height: 844});
  await toggle.click();
  await page.setViewportSize({width: 641, height: 844});
  await expect(drawer).toHaveCount(0);
  await expect(page.locator(".workspace")).not.toHaveAttribute("inert", "");
  expect(await page.evaluate(() => document.body.style.overflow)).toBe("");
});

test("2.4 拒绝离开则保留移动导航、焦点和草稿", async ({page}) => {
  const api = await controlledApi();
  const item = await createLearningItem(api, "移动草稿");
  try {
    await page.setViewportSize({width: 390, height: 844});
    await openTarget(page, {view: "learning", item: item.id});
    await page.getByLabel("学习目标", {exact: true}).fill("暂不离开");
    await page.locator(".mobile-toggle").click();
    const work = page.getByRole("button", {name: "Work", exact: true});
    page.once("dialog", dialog => dialog.dismiss());
    await work.click();
    await expect(work).toBeFocused();
    await expect(page.locator(".mobile-toggle")).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(page.getByLabel("学习目标", {exact: true})).toHaveValue("暂不离开");
  } finally {
    await api.dispose();
  }
});

test("2.4 移动端新建成功但空间查询失败时可直接进入项目结构", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await openApp(page);
  await page.locator(".mobile-toggle").click();
  await page.locator(".sidebar").getByRole("button", {name: "新建项目", exact: true}).click();
  const modal = page.getByRole("dialog", {name: "新建项目"});
  await modal.getByLabel("项目名称").fill("移动项目");
  await modal.getByLabel("学习或工作目标").fill("进入结构");
  let posts = 0;
  page.on("request", req => {
    if (req.method() === "POST" && req.url().endsWith("/api/v1/projects")) posts++;
  });
  await page.route("**/projects/*/spaces", route => route.fulfill({status: 503, json: {detail: "不可读"}}), {times: 1});
  await modal.getByRole("button", {name: "创建项目", exact: true}).click();
  await expect(page.getByText("项目已创建，选择工作空间")).toBeVisible();
  await expect(page.locator(".mobile-toggle")).toHaveAttribute("aria-expanded", "false");
  await page.getByRole("button", {name: "查看项目结构", exact: true}).click();
  await expect(page.getByRole("heading", {name: "项目结构", exact: true})).toBeVisible();
  expect(posts).toBe(1);
});
