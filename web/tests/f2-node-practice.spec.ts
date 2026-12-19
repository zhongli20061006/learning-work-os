import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { controlledApi } from "./helpers";

test("F2 legacy C++ node question keeps text AI review after refresh without Python fallback", async ({ page }) => {
  const api = await controlledApi();
  const p = await (await api.post("/api/v1/projects", { data: { title: `F2 C++ ${Date.now()}`, goal: "学习C++编译环境" } })).json();
  try {
    const spaces = await (await api.get(`/api/v1/projects/${p.id}/spaces`)).json();
    const space = spaces.find((s: { capabilities: string[] }) => s.capabilities.includes("learning"));
    const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const version = await (await api.post(`/api/v1/graphs/${graph.id}/versions`, { data: { nodes: [{ client_key: "compiler", title: "搭建C++编译环境", objective: "安装C++编译器并解释编译过程", knowledge_points: ["编译器"] }], edges: [] } })).json();
    expect((await api.post(`/api/v1/graph-versions/${version.id}/decision`, { data: { decision: "confirm", expected_active_version_id: null } })).ok()).toBeTruthy();
    const node = version.nodes[0];
    await page.goto(`/?${new URLSearchParams({ view: "learning", project: p.id, space: space.id, tab: "map", node: node.node_id, version: version.id })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await expect(page.getByRole("region", { name: "节点学习工作台", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "目标与笔记", exact: true }).click();
    const learningNotes = "已区分编译器与编辑器，下一步检查编译器版本。";
    await page.getByLabel(`${node.title}的学习状态`, { exact: true }).selectOption("understood");
    await page.getByLabel(`${node.title}的学习笔记`, { exact: true }).fill(learningNotes);
    await page.getByRole("button", { name: "保存状态与笔记", exact: true }).click();
    await expect(page.getByRole("button", { name: "保存状态与笔记", exact: true })).toBeEnabled();
    await expect(page.getByLabel(`${node.title}的学习状态`, { exact: true })).toHaveValue("understood");
    // New node UI explicitly requests interactive exercises. Exercise the retained
    // legacy API default here, then open its real saved question from the node.
    const generationResponse = await api.post(`/api/v1/nodes/${node.node_id}/practices/generate`, { data: {
      space_id: space.id, graph_version_id: version.id, node_revision_id: node.node_revision_id, request_id: crypto.randomUUID(),
    } });
    expect(generationResponse.status()).toBe(201);
    const run = await generationResponse.json();
    const drive = (runId: string) => execFileSync(resolve("../backend/.venv/Scripts/python.exe"), [resolve("tests/f2_model_fixture.py"), "--data-dir", process.env.PLAYWRIGHT_TEST_DATA_DIR!, "--run-id", runId], { cwd: resolve("../backend"), encoding: "utf8", timeout: 30000 });
    drive(run.id);
    await page.reload();
    await page.getByRole("button", { name: "生成 / 选择练习", exact: true }).click();
    await page.getByRole("button", { name: "编译环境检查练习", exact: true }).click();
    await expect(page.getByRole("heading", { name: "编译环境检查练习", exact: true })).toBeVisible();
    await expect(page.getByLabel("Python 代码", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "运行测试", exact: true })).toHaveCount(0);
    const practiceId = new URL(page.url()).searchParams.get("practice");
    expect(practiceId).toBeTruthy();
    await page.getByLabel("你的回答", { exact: true }).fill("安装g++并使用g++ --version检查版本，再编译main.cpp。");
    const reviewed = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(`/practices/${practiceId}/attempts`));
    await page.getByRole("button", { name: "提交 AI 点评", exact: true }).click();
    const review = await (await reviewed).json();
    drive(review.run.id);
    await expect(page.getByText("编译步骤清楚", { exact: true })).toBeVisible();
    await expect(page.getByText("仅评阅文本，未执行代码或验证本机环境。", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "编译环境检查练习", exact: true })).toBeVisible();
    await expect(page.getByLabel("你的回答", { exact: true })).toHaveValue("安装g++并使用g++ --version检查版本，再编译main.cpp。");
    await expect(page.getByText("编译步骤清楚", { exact: true })).toBeVisible();
    expect(await (await api.get(`/api/v1/practices/${practiceId}/attempts`)).json()).toHaveLength(1);
    await page.getByRole("button", { name: "返回学习节点", exact: true }).click();
    expect(new URL(page.url()).searchParams.get("node")).toBe(node.node_id);
    expect(new URL(page.url()).searchParams.get("version")).toBe(version.id);
    if (!(await page.getByLabel(`${node.title}的学习笔记`, { exact: true }).isVisible())) await page.getByRole("button", { name: "目标与笔记", exact: true }).click();
    await expect(page.getByLabel(`${node.title}的学习笔记`, { exact: true })).toHaveValue(learningNotes);
    await expect(page.getByLabel(`${node.title}的学习状态`, { exact: true })).toHaveValue("understood");
  } finally { await api.delete(`/api/v1/projects/${p.id}`); await api.dispose(); }
});

test("F2 a missing Practice deep link never falls back to another question or writes a Session", async ({ page }) => {
  const api = await controlledApi();
  const p = await (await api.post("/api/v1/projects", { data: { title: `F2 路由边界 ${Date.now()}`, goal: "验证只读恢复" } })).json();
  try {
    const spaces = await (await api.get(`/api/v1/projects/${p.id}/spaces`)).json();
    const space = spaces.find((s: { capabilities: string[] }) => s.capabilities.includes("learning"));
    expect((await api.post(`/api/v1/spaces/${space.id}/practices`, { data: { title: "另一道明确的Python练习", instructions: "不能在无效深链接下自动选中", type: "coding", coding_config: { language: "python", starter_code: "pass", solution: "pass", test_code: "import unittest" } } })).status()).toBe(201);
    const writes: string[] = [];
    page.on("request", request => { if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push(request.url()); });
    await page.goto(`/?${new URLSearchParams({ view: "learning", project: p.id, space: space.id, tab: "practice", practice: "00000000-0000-0000-0000-000000000000" })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await expect(page.getByRole("alert")).toContainText("练习不存在或不属于当前 Space");
    await expect(page.getByRole("heading", { name: "另一道明确的Python练习", exact: true })).toHaveCount(0);
    await expect(page.getByLabel("Python 代码", { exact: true })).toHaveCount(0);
    await page.reload();
    await expect(page.getByRole("alert")).toContainText("练习不存在或不属于当前 Space");
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${space.id}/sessions`)).json()).toEqual([]);
  } finally { await api.delete(`/api/v1/projects/${p.id}`); await api.dispose(); }
});

test("F2 a delayed review acknowledgement preserves a newer unsaved answer and its leave confirmation", async ({ page }) => {
  const api = await controlledApi();
  const p = await (await api.post("/api/v1/projects", { data: { title: `F2 点评草稿竞态 ${Date.now()}`, goal: "验证提交确认期间继续编辑" } })).json();
  let release = () => {};
  try {
    const spaces = await (await api.get(`/api/v1/projects/${p.id}/spaces`)).json();
    const space = spaces.find((s: { capabilities: string[] }) => s.capabilities.includes("learning"));
    const created = await api.post(`/api/v1/spaces/${space.id}/practices`, { data: { title: "确认期间保留回答", instructions: "解释函数返回值", type: "coding", coding_config: { language: "python", starter_code: "pass", solution: "pass", test_code: "import unittest" } } });
    expect(created.status()).toBe(201);
    const practice = await created.json();
    const original = "def solve(value):\n    return value";
    const newer = "def solve(value):\n    # 点评提交后继续修改\n    return value + 1";
    let started!: () => void;
    const held = new Promise<void>(resolve => { started = resolve; });
    const gate = new Promise<void>(resolve => { release = resolve; });
    await page.route(`**/api/v1/practices/${practice.id}/attempts`, async route => {
      if (route.request().method() !== "POST") { await route.continue(); return; }
      const response = await route.fetch();
      expect(response.status()).toBe(201);
      started();
      await gate;
      await route.fulfill({ response });
    });
    await page.goto(`/?${new URLSearchParams({ view: "learning", project: p.id, space: space.id, tab: "practice", practice: practice.id })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const editor = page.getByLabel("Python 代码", { exact: true });
    await editor.fill(original);
    await page.getByRole("button", { name: "提交 AI 点评", exact: true }).click();
    await held;
    await editor.fill(newer);
    const acknowledged = page.waitForResponse(response => response.url().endsWith(`/practices/${practice.id}/attempts`) && response.request().method() === "POST");
    release();
    await acknowledged;
    await expect(page.getByRole("button", { name: "停止生成", exact: true })).toBeVisible();
    await expect(page.getByText("查看这次提交的回答", { exact: true })).toBeVisible();
    const attempts = await (await api.get(`/api/v1/practices/${practice.id}/attempts`)).json();
    expect(attempts).toHaveLength(1);
    expect(attempts[0].submission.text).toBe(original);
    await expect(editor).toHaveValue(newer);
    const confirmations: string[] = [];
    page.on("dialog", async dialog => { confirmations.push(dialog.message()); await dialog.dismiss(); });
    await page.getByRole("navigation", { name: "Learning 主入口", exact: true }).getByRole("button", { name: "学习地图", exact: true }).click();
    await expect.poll(() => confirmations).toHaveLength(1);
    expect(confirmations[0]).toContain("回答尚未保存");
    expect(new URL(page.url()).searchParams.get("practice")).toBe(practice.id);
    await expect(editor).toHaveValue(newer);
  } finally { release(); await api.delete(`/api/v1/projects/${p.id}`); await api.dispose(); }
});
