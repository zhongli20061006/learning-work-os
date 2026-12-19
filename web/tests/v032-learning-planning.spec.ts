import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openApp } from "./helpers";

async function createPlanningProject(request: APIRequestContext) {
  const created = await request.post("/api/v1/projects", { data: {
    title: `路线共创验收 ${Date.now()}`, goal: "从零学习 C++，每周三小时",
  } });
  expect(created.ok()).toBeTruthy();
  const project = await created.json() as { id: string };
  const response = await request.get(`/api/v1/projects/${project.id}/spaces`);
  const spaces = await response.json() as { id: string; capabilities: string[] }[];
  const space = spaces.find(value => value.capabilities.includes("learning"))!;
  const graph = (await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as { id: string };
  return { project, space, graph };
}

async function openPlanning(page: Page, projectId: string) {
  await openApp(page, projectId);
  await page.getByRole("button", { name: "路线共创", exact: true }).click();
  await expect(page.getByRole("heading", { name: "路线共创", exact: true })).toBeVisible();
}

async function editNode(page: Page, title: string) {
  const card = page.getByRole("region", { name: "候选路线编辑", exact: true })
    .locator("article.planner-node-card").filter({ hasText: title });
  await expect(card).toBeVisible();
  if (!await card.getByLabel("节点 1 标题", { exact: true }).isVisible()) {
    await card.getByRole("button", { name: "编辑", exact: true }).click();
  }
}

test("显式开始、手工候选、刷新恢复、确认和新一轮调整保护旧 active", async ({ page, request }) => {
  const { project, graph } = await createPlanningProject(request);
  const path = `/api/v1/graphs/${graph.id}/planning`;
  await openPlanning(page, project.id);
  expect((await (await request.get(path)).json()).workspace).toBeNull();
  await page.getByRole("button", { name: "或从空白手动创建", exact: true }).click();
  await page.getByLabel("候选目标", { exact: true }).fill("能阅读和修改 hello.cpp");
  await page.getByRole("button", { name: "手动添加节点", exact: true }).click();
  await page.getByLabel("节点 1 标题", { exact: true }).fill("输出与变量");
  await page.getByLabel("节点 1 目标", { exact: true }).fill("能用 cout 输出变量");
  await page.getByLabel("节点 1 知识点", { exact: true }).fill("cout\n变量");
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已保存新候选");
  const first = await (await request.get(path)).json();
  expect(first.workspace.base_active_version_id).toBeNull();
  const sid = first.session.id;
  await page.getByLabel("路线讨论输入", { exact: true }).fill("我已有 Python 基础");
  await expect.poll(async () => {
    const draft = await request.get(`/api/v1/sessions/${sid}/drafts/message_composer/default`);
    return (await draft.json()).content;
  }).toBe("我已有 Python 基础");
  await page.reload();
  await expect(page.getByRole("heading", { name: "路线共创", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("tab")).toBe("map");
  expect(new URL(page.url()).searchParams.get("mode")).toBe("planning");
  await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("能阅读和修改 hello.cpp");
  await expect(page.getByLabel("路线讨论输入", { exact: true })).toHaveValue("我已有 Python 基础");
  expect((await (await request.get(path)).json()).session.id).toBe(sid);
  await editNode(page, "输出与变量");
  await page.getByLabel("节点 1 标题", { exact: true }).fill("hello.cpp 实作");
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已保存新候选");
  const second = await (await request.get(path)).json();
  expect(second.candidate.id).not.toBe(first.candidate.id);
  await page.locator("details.planner-diff > summary").click();
  await expect(page.getByRole("heading", { name: "当前预览", exact: true })).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "确认启用此路线", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已确认启用");
  const confirmed = await (await request.get(path)).json();
  expect(confirmed.workspace.base_active_version_id).toBe(second.candidate.id);
  await page.getByRole("button", { name: "开始新一轮讨论", exact: true }).click();
  await expect(page.getByLabel("路线讨论输入", { exact: true })).toHaveValue("");
  await editNode(page, "hello.cpp 实作");
  await page.getByLabel("节点 1 标题", { exact: true }).fill("继续练习输出");
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已保存新候选");
  const adjustment = await (await request.get(path)).json();
  expect(adjustment.workspace.base_active_version_id).toBe(second.candidate.id);
  expect(adjustment.session.id).not.toBe(sid);
  expect(adjustment.sessions.some((item: { session: { id: string } }) => item.session.id === sid)).toBeTruthy();
});

test("并发保存冲突保留本地输入，刷新状态不覆盖未保存编辑", async ({ page, request }) => {
  const { project, graph } = await createPlanningProject(request);
  const path = `/api/v1/graphs/${graph.id}/planning`;
  await openPlanning(page, project.id);
  await page.getByRole("button", { name: "或从空白手动创建", exact: true }).click();
  await page.getByLabel("候选目标", { exact: true }).fill("本地输入必须保留");
  await page.getByRole("button", { name: "手动添加节点", exact: true }).click();
  await page.getByLabel("节点 1 标题", { exact: true }).fill("本地变量节点");
  await page.getByLabel("节点 1 目标", { exact: true }).fill("理解变量");
  const state = await (await request.get(path)).json();
  const remote = await request.post(path + "/candidates", { data: { expected_revision: state.workspace.revision,
    source_candidate_version_id: null, request_id: crypto.randomUUID(), goal: "另一个页面保存",
    nodes: [{ client_key: "other", title: "远程节点", objective: "远程目标", knowledge_points: [] }], edges: [],
  } });
  expect(remote.status()).toBe(201);
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("revision");
  await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("本地输入必须保留");
  await page.getByRole("button", { name: "刷新状态（保留编辑）", exact: true }).click();
  await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("本地输入必须保留");
  await expect(page.getByRole("button", { name: "保存为新候选", exact: true })).toBeVisible();
  await page.getByLabel("路线讨论输入", { exact: true }).fill("保留我手动填写的目标");
  await expect(page.getByRole("region", { name: "路线共创", exact: true })
    .getByRole("button", { name: "发送", exact: true })).toBeEnabled();
});

test("带候选版本的规划深链可以返回地图并刷新，保留已启用地图与候选", async ({ page, request }) => {
  const { project, space, graph } = await createPlanningProject(request);
  const path = `/api/v1/graphs/${graph.id}/planning`;
  await openPlanning(page, project.id);
  await page.getByRole("button", { name: "或从空白手动创建", exact: true }).click();
  await page.getByLabel("候选目标", { exact: true }).fill("返回地图后旧路线仍可学习");
  await page.getByRole("button", { name: "手动添加节点", exact: true }).click();
  await page.getByLabel("节点 1 标题", { exact: true }).fill("已经启用的节点");
  await page.getByLabel("节点 1 目标", { exact: true }).fill("能返回当前启用的地图继续学习");
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已保存新候选");
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "确认启用此路线", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("候选路线已确认启用");
  const active = await (await request.get(path)).json();
  await editNode(page, "已经启用的节点");
  await page.getByLabel("节点 1 标题", { exact: true }).fill("保留但尚未启用的改版");
  await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("已保存新候选");
  const saved = await (await request.get(path)).json();
  await page.goto(`/?${new URLSearchParams({ view: "learning", project: project.id, space: space.id,
    tab: "planning", version: saved.candidate.id, session: saved.session.id })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
  await expect(page.getByRole("region", { name: "候选路线编辑", exact: true })
    .locator("article.planner-node-card").filter({ hasText: "保留但尚未启用的改版" })).toBeVisible();
  const writes: string[] = [];
  page.on("request", req => { if (req.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(req.method())) writes.push(req.url()); });
  await page.getByRole("button", { name: "学习地图", exact: true }).click();
  await expect.poll(() => new URL(page.url()).searchParams.get("tab")).toBe("map");
  for (const key of ["node", "version", "session", "practice"]) expect(new URL(page.url()).searchParams.has(key)).toBe(false);
  await expect(page.getByRole("application", { name: "学习地图画布", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "已经启用的节点，未评估", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("application", { name: "学习地图画布", exact: true })).toBeVisible();
  const after = await (await request.get(path)).json();
  expect(after.active_version.id).toBe(active.active_version.id);
  expect(after.candidate.id).toBe(saved.candidate.id);
  expect(after.workspace.revision).toBe(saved.workspace.revision);
  expect(writes).toEqual([]);
});
