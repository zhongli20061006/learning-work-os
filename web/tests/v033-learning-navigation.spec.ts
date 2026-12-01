import { expect, test, type APIRequestContext } from "@playwright/test";
import { openApp } from "./helpers";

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
