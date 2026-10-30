import { expect, test } from "@playwright/test";
import { controlledApi } from "./helpers";

test.beforeEach(async ({ page }) => {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
  await page.addInitScript((value) => localStorage.setItem("learning-os-control", value), token);
});

test("U1 Learning 首页优先通用学习入口且新建不预填 Python", async ({ page }) => {
  await page.goto("/tests/u1-home-harness.html?mode=home");
  await expect(page.getByRole("heading", { name: "从一个问题开始学习", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "新建学习", exact: true }).click();
  await expect(page.getByLabel("学习名称")).toHaveValue("");
  await expect(page.getByLabel("学习名称")).not.toHaveAttribute("placeholder", /Python/);
  await page.getByLabel("学习名称").fill("理解概率与不确定性");
  await page.getByRole("button", { name: "无关重绘" }).click();
  await expect(page.getByLabel("学习名称")).toHaveValue("理解概率与不确定性");
});

test("U1 最近学习无访问记录时明确区分最近更新且不写业务", async ({ page }) => {
  const mutations: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/") && request.method() !== "GET") mutations.push(request.method());
  });
  await page.goto("/tests/u1-home-harness.html?mode=recent");
  await expect(page.getByRole("heading", { name: "继续最近学习", exact: true })).toBeVisible();
  await expect(page.getByText("尚无最近打开记录；下方学习列表按最近更新排列", { exact: true })).toBeVisible();
  expect(mutations).toEqual([]);
});

test("U1 最近学习校验独立条目节点及会话并隔离失效上下文", async ({ page }) => {
  const api = await controlledApi();
  try {
    const item = await (await api.post("/api/v1/learning-items", { data: { title: "最近概率学习", goal: "独立入口" } })).json();
    const project = await (await api.post("/api/v1/projects", { data: { title: "最近节点上下文", goal: "只读恢复" } })).json();
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((entry: { capabilities: string[] }) => entry.capabilities.includes("learning"));
    const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const candidate = await (await api.post(`/api/v1/graphs/${graph.id}/versions`, { data: {
      base_version_id: null, nodes: [{ client_key: "probability", title: "条件概率节点", objective: "理解条件概率", knowledge_points: [] }], edges: [],
    } })).json();
    const confirmed = await (await api.post(`/api/v1/graph-versions/${candidate.id}/decision`, { data: {
      decision: "confirm", expected_active_version_id: null,
    } })).json();
    const theme = await (await api.post(`/api/v1/spaces/${space.id}/sessions`, { data: { title: "条件概率原会话" } })).json();
    const records = [
      { route: { view: "learning", item: item.id }, openedAt: new Date().toISOString() },
      { route: { view: "learning", project: project.id, space: space.id, node: confirmed.nodes[0].node_id, version: confirmed.id }, openedAt: new Date().toISOString() },
      { route: { view: "learning", project: project.id, space: space.id, session: theme.session.id }, openedAt: new Date().toISOString() },
      { route: { view: "learning", item: "00000000-0000-0000-0000-000000000000" }, openedAt: new Date().toISOString() },
      { route: { view: "work", item: item.id }, openedAt: new Date().toISOString() },
      { route: { view: "learning", project: "00000000-0000-0000-0000-000000000000", space: space.id, session: theme.session.id }, openedAt: new Date().toISOString() },
    ];
    await page.addInitScript((value) => localStorage.setItem("learning-os-recent-learning-v1", JSON.stringify(value)), records);
    const mutations: string[] = [];
    page.on("request", (request) => { if (request.url().includes("/api/") && request.method() !== "GET") mutations.push(request.method()); });
    await page.goto("/tests/u1-home-harness.html?mode=recent");
    await expect(page.getByRole("button", { name: "继续最近 最近概率学习", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "继续最近 条件概率节点", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "继续最近 条件概率原会话", exact: true })).toBeVisible();
    await expect(page.getByText("部分最近入口已不可用，可从学习列表重新选择", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /^继续最近 / })).toHaveCount(3);
    await expect(page.getByLabel("recent-target")).toHaveText("");
    await page.getByRole("button", { name: "继续最近 最近概率学习", exact: true }).click();
    await expect(page.getByLabel("recent-target")).toHaveText(JSON.stringify({ view: "learning", item: item.id }));
    expect(mutations).toEqual([]);
  } finally { await api.dispose(); }
});

test("U1 最近学习慢请求超过十秒后隔离失败并保留其他入口", async ({ page }) => {
  const api = await controlledApi();
  let release: () => void = () => undefined;
  try {
    const valid = await (await api.post("/api/v1/learning-items", { data: { title: "仍可继续的学习", goal: "有效目标" } })).json();
    const slow = await (await api.post("/api/v1/learning-items", { data: { title: "延迟的学习", goal: "等待超时" } })).json();
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route(`**/api/v1/learning-items/${slow.id}`, async (route) => {
      const response = await route.fetch();
      await held;
      await route.fulfill({ response }).catch(() => undefined);
    });
    await page.addInitScript((records) => localStorage.setItem("learning-os-recent-learning-v1", JSON.stringify(records)),
      [valid, slow].map((item) => ({ route: { view: "learning", item: item.id }, openedAt: new Date().toISOString() })));
    await page.goto("/tests/u1-home-harness.html?mode=recent");
    await expect(page.getByRole("button", { name: "继续最近 仍可继续的学习", exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("部分最近入口已不可用，可从学习列表重新选择", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "继续最近 延迟的学习", exact: true })).not.toBeVisible();
    await expect(page.getByLabel("recent-target")).toHaveText("");
  } finally { release(); await api.dispose(); }
});

for (const mode of ["learning", "work"] as const) {
  test(`U1 ${mode} 新建保存后通知路由且重绘不清空未保存表单`, async ({ page }) => {
    await page.goto(`/tests/u1-home-harness.html?mode=${mode}`);
    await page.getByRole("button", { name: mode === "learning" ? "新建学习" : "新建任务", exact: true }).click();
    const title = `新建路由内容 ${mode} ${Date.now()}`;
    const name = page.getByLabel(mode === "learning" ? "学习名称" : "任务名称");
    await name.fill(title);
    await page.getByRole("button", { name: "无关重绘" }).click();
    await expect(name).toHaveValue(title);
    await page.getByRole("button", { name: mode === "learning" ? "保存学习" : "保存任务", exact: true }).click();
    await expect(page.getByLabel("opened", { exact: true })).toHaveText("1");
    await expect(name).toHaveValue(title);
  });

  test(`U1 ${mode} 外部打开不循环回调、父级返回退出编辑且能前进同一条目`, async ({ page }) => {
    const api = await controlledApi();
    try {
      const title = `导航原条目 ${mode} ${Date.now()}`;
      const response = await api.post(`/api/v1/${mode === "learning" ? "learning-items" : "work-items"}`, {
        data: mode === "learning" ? { title, goal: "通用学习" }
          : { title, instructions: "独立任务", acceptance_criteria: "可返回", status: "planned" },
      });
      expect(response.status()).toBe(201);
      const item = await response.json();
      await page.goto(`/tests/u1-home-harness.html?mode=${mode}&item=${item.id}`);
      const name = page.getByLabel(mode === "learning" ? "学习名称" : "任务名称");
      await expect(name).toHaveValue(title);
      await expect(page.getByLabel("opened", { exact: true })).toHaveText("0");
      await page.getByRole("button", { name: "模拟父级返回" }).click();
      await expect(name).not.toBeVisible();
      await page.getByRole("button", { name: "模拟父级前进" }).click();
      await expect(name).toHaveValue(title);
      await expect(page.getByLabel("opened", { exact: true })).toHaveText("0");
      await page.getByRole("button", { name: mode === "learning" ? "返回学习列表" : "返回任务列表", exact: true }).click();
      await expect(page.getByLabel("closed", { exact: true })).toHaveText("1");
      await page.getByRole("button", { name: `${mode === "learning" ? "继续学习" : "重开任务"} ${title}`, exact: true }).click();
      await expect(name).toHaveValue(title);
      await expect(page.getByLabel("opened", { exact: true })).toHaveText("1");
    } finally { await api.dispose(); }
  });
}
