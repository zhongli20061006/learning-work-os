import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { controlledApi } from "./helpers";

async function fixture(api: APIRequestContext) {
  const project = await (await api.post("/api/v1/projects", {data: {title: `V1 工作台 ${Date.now()}`, goal: "保持节点讨论和资料"}})).json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
  const space = spaces.find((item: {capabilities: string[]}) => item.capabilities.includes("learning"));
  const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
  const version = await (await api.post(`/api/v1/graphs/${graph.id}/versions`, {data: {nodes: [{client_key: "n", title: "公开资料与节点", objective: "阅读资料并提出问题", knowledge_points: ["证据"]}], edges: []}})).json();
  expect((await api.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {decision: "confirm", expected_active_version_id: null}})).ok()).toBeTruthy();
  const node = version.nodes[0];
  const detail = await (await api.post(`/api/v1/spaces/${space.id}/sessions`, {data: {title: "持续节点讨论", focus: {kind: "node", graph_version_id: version.id, node_id: node.node_id, node_revision_id: node.node_revision_id}}})).json();
  return {project, space, version, node, session: detail.session, url: `/?${new URLSearchParams({view: "learning", project: project.id, space: space.id, tab: "map", version: version.id, node: node.node_id, session: detail.session.id})}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`};
}

const selectLayout = async (page: Page, option: string) => {
  await page.getByRole("button", {name: "布局", exact: true}).click();
  await page.getByRole("group", {name: "工作台布局", exact: true}).getByRole("button", {name: option, exact: true}).click();
};

test("V1 node workspace keeps mounted resources and tutor drafts through layout changes", async ({page}, testInfo) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto(f.url);
    await expect(page.getByRole("region", {name: "节点学习工作台", exact: true})).toBeVisible();
    await expect(page.getByRole("navigation", {name: "Learning 主入口", exact: true})).toHaveCount(0);
    await expect(page.getByRole("heading", {name: "围绕能力节点学习与实践"})).toHaveCount(0);
    const writes: string[] = [];
    page.on("request", request => { if (request.method() === "POST") writes.push(request.url()); });
    const editor = page.getByLabel("给当前导师留言", {exact: true});
    await editor.fill("切换布局仍保留的草稿");
    const separator = page.getByRole("separator", {name: "调整学习区域与导师的比例"});
    const before = Number(await separator.getAttribute("aria-valuenow"));
    await separator.focus();
    await page.keyboard.press("ArrowLeft");
    await expect(separator).toHaveAttribute("aria-valuenow", String(before - 5));
    await page.screenshot({path: testInfo.outputPath("desktop.png"), fullPage: true});
    await selectLayout(page, "上下分屏");
    await expect(separator).toHaveAttribute("aria-orientation", "horizontal");
    await selectLayout(page, "仅看学习区域");
    await expect(editor).toBeHidden();
    await selectLayout(page, "恢复默认");
    await expect(editor).toHaveValue("切换布局仍保留的草稿");
    await page.getByRole("button", {name: "目标与笔记", exact: true}).click();
    await expect(page.getByLabel(`${f.node.title}的学习笔记`, {exact: true})).toBeVisible();
    await page.getByLabel(`${f.node.title}的学习笔记`, {exact: true}).fill("抽屉收起时仍保留的笔记");
    await page.getByRole("button", {name: "收起目标与笔记", exact: true}).click();
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await expect(page.getByRole("heading", {name: "在练习中应用", exact: true})).toBeVisible();
    await expect(page.getByRole("button", {name: "Python 测试工具", exact: true})).toHaveCount(0);
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await expect(page.getByRole("heading", {name: "在练习中应用", exact: true})).toBeHidden();
    await page.getByRole("button", {name: "资料 / 视频", exact: true}).click();
    await expect(editor).toHaveValue("切换布局仍保留的草稿");
    expect(writes.filter(url => /sessions$|messages$|runs$/.test(url))).toEqual([]);
    await expect(page.locator(".learning-workspace-ai .composer-footer")).toContainText("草稿会保存在当前 Session");
    let leaveQuestion = "";
    page.once("dialog", async dialog => {leaveQuestion = dialog.message(); await dialog.dismiss();});
    await page.getByRole("button", {name: /返回学习地图/}).click();
    expect(leaveQuestion).toContain("笔记尚未保存");
    await expect(page.getByRole("region", {name: "节点学习工作台", exact: true})).toBeVisible();
    await page.setViewportSize({width: 420, height: 800});
    await expect(page.getByRole("button", {name: "Tutor 面板", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "Tutor 面板", exact: true}).click();
    await expect(editor).toHaveValue("切换布局仍保留的草稿");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
    await page.screenshot({path: testInfo.outputPath("mobile.png"), fullPage: true});
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("Learning removes manual Python creation controls while saved Python exercises remain readable", async ({page}) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const created = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {data: {
      title: "已有Python练习仍保留", type: "coding", instructions: "已有练习，不执行程序",
      coding_config: {language: "python", starter_code: "print('saved')", solution: "print('saved')", test_code: "import unittest"},
    }});
    expect(created.status()).toBe(201);
    const practice = await created.json();
    const writes: {path: string; method: string}[] = [];
    page.on("request", request => {if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push({path: new URL(request.url()).pathname, method: request.method()});});
    await page.goto(f.url);
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await expect(page.getByRole("button", {name: "生成节点练习", exact: true})).toBeVisible();
    await expect(page.getByRole("button", {name: "Python 测试工具", exact: true})).toHaveCount(0);
    await page.getByRole("button", {name: "返回学习地图", exact: true}).click();
    await page.getByRole("button", {name: "练习工作区", exact: true}).click();
    await expect(page.getByText("手工创建 Python 测试练习", {exact: true})).toHaveCount(0);
    for (const label of ["练习名称", "起始代码", "参考答案", "自动测试代码"]) await expect(page.getByLabel(label, {exact: true})).toHaveCount(0);
    const savedLocation = page.waitForResponse(response => response.request().method() === "PUT" && response.url().endsWith(`/spaces/${f.space.id}/learning-resume`));
    await page.getByRole("button", {name: practice.title, exact: true}).click();
    const checkpoint = await savedLocation;
    expect(checkpoint.ok()).toBe(true);
    expect((await checkpoint.json()).target).toMatchObject({kind: "practice", practice_id: practice.id});
    await expect(page.getByLabel("Python 代码", {exact: true})).toHaveValue("print('saved')");
    await page.reload();
    await expect(page.getByLabel("Python 代码", {exact: true})).toHaveValue("print('saved')");
    expect(await (await api.get(`/api/v1/practices/${practice.id}`)).json()).toEqual(practice);
    expect(writes).toEqual([{path: `/api/v1/spaces/${f.space.id}/learning-resume`, method: "PUT"}]);
  } finally {await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose();}
});

for (const count of [20, 120]) test(`V1 ${count}-turn timeline has fixed 15px spacing and retains exact ID selection`, async ({page}) => {
  const api = await controlledApi();
  const f = await fixture(api);
  const stamp = "2026-10-24T01:00:00Z";
  const messages = Array.from({length: count}, (_, i) => [
    {id: `v1-u-${i}`, session_id: f.session.id, seq: i * 2 + 1, role: "user", content: `第${i + 1}个问题`, created_at: stamp, updated_at: stamp},
    {id: `v1-a-${i}`, session_id: f.session.id, seq: i * 2 + 2, role: "assistant", content: "足够长的解释。".repeat(20), created_at: stamp, updated_at: stamp},
  ]).flat();
  try {
    await page.route(`**/api/v1/sessions/${f.session.id}/messages`, route => route.fulfill({json: messages}));
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto(f.url);
    const ticks = page.locator(".conversation-timeline-tick");
    await expect(ticks).toHaveCount(count === 20 ? 20 : 40);
    const spacing = await ticks.evaluateAll(items => items.slice(1).map((item, i) => item.getBoundingClientRect().top - items[i].getBoundingClientRect().top));
    expect(spacing.every(value => value >= 14 && value <= 16)).toBeTruthy();
    await ticks.nth(10).click();
    if (count === 120) {
      const choices = page.locator(".conversation-timeline-choices");
      await expect(choices).toBeVisible();
      await choices.getByRole("button", {name: /^第 31 轮/}).click();
      await expect(page.locator('[data-message-id="v1-u-30"]')).toBeVisible();
    }
    await expect(ticks.nth(10)).toHaveAttribute("aria-current", "location");
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V1 resource adapters isolate public video permissions and retain a loaded frame", async ({page}) => {
  const api = await controlledApi(); const f = await fixture(api);
  try {
    const practice = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {data: {
      title: "视频学习后的选择题", instructions: "学习资料与练习切换", type: "quiz",
      node_id: f.node.node_id, node_revision_id: f.node.node_revision_id,
      interaction_config: {schema_version: 1, definition: {steps: [{id: "check", kind: "choice_prediction",
        prompt: "选出视频涉及的主题", choices: [{id: "a", label: "函数"}, {id: "b", label: "集合"}]}], files: []},
        grading: {check: {answer: "a"}}},
    }});
    expect(practice.status()).toBe(201);
    await page.route("https://player.bilibili.com/**", route => route.fulfill({contentType: "text/html", body: "<p>Adapter contract fixture; no actual playback.</p>"}));
    await page.route("https://example.com/**", route => route.fulfill({contentType: "text/html", body: "<p>Document fixture</p>"}));
    await page.goto(f.url);
    await page.getByRole("button", {name: "切换资料 / 管理", exact: true}).click();
    await page.getByLabel("网页 URL", {exact: true}).fill("https://www.bilibili.com/video/BV1B7411m7LV?p=2&t=31");
    await page.getByLabel("显示名称（可选）", {exact: true}).fill("公开教学视频");
    await page.getByRole("button", {name: "保存链接", exact: true}).click();
    const frame = page.getByTitle("学习资料：公开教学视频", {exact: true});
    await expect(frame).toHaveAttribute("src", "https://player.bilibili.com/player.html?bvid=BV1B7411m7LV&autoplay=0&p=2&t=31");
    await expect(frame).toHaveAttribute("sandbox", "allow-scripts allow-same-origin");
    await expect(frame).toHaveAttribute("allow", "fullscreen https://player.bilibili.com");
    await frame.evaluate(element => element.setAttribute("data-mounted-check", "same-frame"));
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await page.getByRole("button", {name: "视频学习后的选择题", exact: true}).click();
    await expect(page.getByTestId("practice-workspace")).toBeVisible();
    await expect(frame).toBeHidden();
    await page.getByRole("button", {name: "资料 / 视频", exact: true}).click();
    await expect(frame).toHaveAttribute("data-mounted-check", "same-frame");
    await page.getByRole("button", {name: "切换资料", exact: true}).click();
    if (await page.locator(".node-resource-manage").getAttribute("open") === null) await page.getByText("添加资料链接", {exact: true}).click();
    await page.getByLabel("网页 URL", {exact: true}).fill("https://example.com/reference");
    await page.getByLabel("显示名称（可选）", {exact: true}).fill("普通文档");
    await page.getByRole("button", {name: "保存链接", exact: true}).click();
    const documentFrame = page.getByTitle("学习资料：普通文档", {exact: true});
    await expect(documentFrame).toHaveAttribute("sandbox", "allow-scripts");
    await expect(documentFrame).not.toHaveAttribute("allow", /fullscreen/);
    await page.getByRole("button", {name: "关闭资料", exact: true}).click();
    await expect(documentFrame).toHaveCount(0);
    await expect(page.getByRole("link", {name: "外部浏览器打开 ↗", exact: true})).toHaveAttribute("rel", "noopener noreferrer");
    await page.getByRole("button", {name: "重新加载", exact: true}).click();
    await expect(documentFrame).toBeVisible();
    await page.getByRole("button", {name: "切换资料", exact: true}).click();
    if (await page.locator(".node-resource-manage").getAttribute("open") === null) await page.getByText("添加资料链接", {exact: true}).click();
    await page.getByLabel("网页 URL", {exact: true}).fill("https://user:password@example.com/private");
    await page.getByRole("button", {name: "保存链接", exact: true}).click();
    await expect(page.getByRole("alert")).toContainText("不含用户名或密码");
    expect(await (await api.get(`/api/v1/nodes/${f.node.node_id}/resources`)).json()).toHaveLength(2);
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V1 successful run toast expires with hover pause while details remain explicitly reachable", async ({page}) => {
  const api = await controlledApi(); const f = await fixture(api);
  const id = "v1-success-run";
  const run = {id, project_id: f.project.id, kind: "node_practice_generate", status: "succeeded", result: {}, input_data: {}, permission_level: 0, cancel_requested: false, approvals: [], created_at: "2026-10-24T01:00:00Z", updated_at: "2026-10-24T01:00:00Z"};
  try {
    await page.route(`**/api/v1/nodes/${f.node.node_id}/practices/generate`, route => route.fulfill({status: 201, json: run}));
    await page.route(`**/api/v1/runs/${id}`, route => route.fulfill({json: run}));
    await page.route(`**/api/v1/runs/${id}/artifacts`, route => route.fulfill({json: []}));
    await page.route(`**/api/v1/runs/${id}/events**`, route => route.fulfill({contentType: "text/event-stream", body: ""}));
    await page.goto(f.url);
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await page.clock.install();
    await page.getByRole("button", {name: "生成节点练习", exact: true}).click();
    const toast = page.locator(".run-status-summary > .alert");
    await expect(toast).toBeVisible();
    await toast.hover();
    await page.clock.runFor(4500);
    await expect(toast).toBeVisible();
    await page.mouse.move(0, 0);
    await page.clock.runFor(4100);
    await expect(toast).toHaveCount(0);
    const tray = page.getByLabel("运行入口", {exact: true});
    await tray.locator("summary").click();
    await tray.getByRole("button", {name: /运行 v1-succe/}).click();
    await expect(page.getByRole("dialog", {name: "运行详情", exact: true})).toBeVisible();
    await page.clock.runFor(5000);
    await expect(page.getByRole("dialog", {name: "运行详情", exact: true})).toBeVisible();
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V1 Work keeps its original operations discoverable in workspace tools", async ({page}) => {
  const api = await controlledApi(); const f = await fixture(api);
  try {
    const spaces = await (await api.get(`/api/v1/projects/${f.project.id}/spaces`)).json();
    const work = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("work"));
    await page.goto(`/?view=work&project=${f.project.id}&space=${work.id}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await expect(page.getByRole("navigation", {name: "Learning 主入口", exact: true})).toBeHidden();
    await page.getByText(/^工作区工具 ·/).click();
    const nav = page.getByRole("navigation", {name: "Work 工作区", exact: true});
    for (const name of ["项目阅读", "讨论", "Proposal 与 Task", "记忆与成果"]) await expect(nav.getByRole("button", {name, exact: true})).toBeVisible();
    await nav.getByRole("button", {name: "Proposal 与 Task", exact: true}).click();
    await expect(page.getByRole("button", {name: "生成 AI 方案草稿", exact: true})).toBeVisible();
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V1-V4 a node interaction stays inside its immutable node workspace with the tutor draft", async ({page}, testInfo) => {
  const api = await controlledApi(); const f = await fixture(api);
  try {
    const response = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {data: {
      title: "节点内修改 hello.cpp", instructions: "只编辑，不执行", type: "quiz", node_id: f.node.node_id, node_revision_id: f.node.node_revision_id,
      interaction_config: {schema_version: 1, definition: {steps: [{id: "edit", kind: "code_task", prompt: "修改返回值", file_ids: ["main"]}], files: [{id: "main", path: "hello.cpp", language: "cpp", starter_text: "int main(){return 5;}"}]}, grading: {edit: {required_fragments: ["return 6"]}}},
    }});
    expect(response.status()).toBe(201); const practice = await response.json();
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto(f.url);
    const tutor = page.getByLabel("给当前导师留言", {exact: true});
    await tutor.fill("对比修改时要保留的导师问题");
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await page.getByRole("button", {name: "节点内修改 hello.cpp", exact: true}).click();
    const workspace = page.getByTestId("practice-workspace");
    const editor = workspace.getByRole("textbox", {name: "hello.cpp", exact: true});
    await expect(editor).toBeVisible();
    expect(new URL(page.url()).searchParams.get("node")).toBe(f.node.node_id);
    expect(new URL(page.url()).searchParams.get("version")).toBe(f.version.id);
    expect(new URL(page.url()).searchParams.get("practice")).toBe(practice.id);
    await expect(tutor).toHaveValue("对比修改时要保留的导师问题");
    await editor.fill("int main(){return 6;}");
    await page.getByRole("button", {name: "资料 / 视频", exact: true}).click();
    await page.getByRole("button", {name: "动手练习", exact: true}).click();
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    await expect.poll(async () => (await (await api.get(`/api/v1/sessions/${f.session.id}/drafts/message_composer/default`)).json()).content).toBe("对比修改时要保留的导师问题");
    await page.reload();
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(tutor).toHaveValue("对比修改时要保留的导师问题");
    expect(await (await api.get(`/api/v1/spaces/${f.space.id}/sessions`)).json()).toHaveLength(1);
    await page.screenshot({path: testInfo.outputPath("integrated-node-practice.png"), fullPage: true});
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V1-V4 a mismatched node practice deep link does not substitute a different workspace", async ({page}) => {
  const api = await controlledApi(); const f = await fixture(api);
  try {
    const response = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {data: {title: "无节点归属的选择题", instructions: "不能恢复到其他节点", type: "quiz",
      interaction_config: {schema_version: 1, definition: {steps: [{id: "choice", kind: "choice_prediction", prompt: "选择", choices: [{id: "a", label: "选项A"}, {id: "b", label: "选项B"}]}], files: []}, grading: {choice: {answer: "a"}}},
    }});
    expect(response.status()).toBe(201); const practice = await response.json();
    const address = new URL(f.url, "http://127.0.0.1:5174"); address.searchParams.set("practice", practice.id);
    const writes: string[] = [];
    page.on("request", request => {if (!["GET", "HEAD", "OPTIONS"].includes(request.method()) && request.url().includes("/api/v1/")) writes.push(request.url());});
    await page.goto(address.pathname + address.search + address.hash);
    await expect(page.getByRole("alert")).toContainText("不属于此节点版本");
    await expect(page.getByTestId("practice-workspace")).toHaveCount(0);
    await expect(page.getByRole("region", {name: "节点学习工作台", exact: true})).toBeVisible();
    expect(writes).toEqual([]);
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});

test("V3 planning-managed candidates open their revision owner from the map", async ({page}) => {
  const api = await controlledApi(); const f = await fixture(api);
  try {
    const path = `/api/v1/graphs/${f.version.graph_id}/planning`;
    const started = await api.post(path, {data: {expected_revision: 0, request_id: crypto.randomUUID()}});
    expect(started.status()).toBe(200); const state = await started.json();
    const saved = await api.post(path + "/candidates", {data: {expected_revision: state.workspace.revision, source_candidate_version_id: null, request_id: crypto.randomUUID(),
      goal: "由路线共创确认的新目标", nodes: [{client_key: "new", node_id: null, title: "新增路线节点", objective: "保留原active", knowledge_points: []}], edges: []}});
    expect(saved.status()).toBe(201); const next = await saved.json();
    expect(next.candidate.planning_managed).toBe(true);
    const writes: string[] = [];
    page.on("request", request => {if (!["GET", "HEAD", "OPTIONS"].includes(request.method()) && request.url().includes("/api/v1/")) writes.push(request.url());});
    await page.goto(`/?view=learning&project=${f.project.id}&space=${f.space.id}&tab=map#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const card = page.locator(".candidate-version").filter({hasText: "新增路线节点"});
    await expect(card).toContainText("由路线共创确认的新目标");
    await expect(card.getByRole("button", {name: "确认并启用", exact: true})).toHaveCount(0);
    await card.getByRole("button", {name: "打开路线共创", exact: true}).click();
    await expect(page.getByLabel("候选目标", {exact: true})).toHaveValue("由路线共创确认的新目标");
    expect(new URL(page.url()).searchParams.get("version")).toBe(next.candidate.id);
    expect(new URL(page.url()).searchParams.get("tab")).toBe("map");
    expect(new URL(page.url()).searchParams.get("mode")).toBe("planning");
    expect(writes).toEqual([]);
  } finally { await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose(); }
});
test("node practice fits its two-pane workbench and a shortcut starts the discussion once", async ({page}) => {
  test.setTimeout(90_000);
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const starter = "int main() {\n  // TODO: " + "Review the return value before making any change. ".repeat(4) + "\n  return 5;\n}";
    const response = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {data: {
      title: "节点练习布局与快捷提问",
      instructions: "用最小改动返回指定值。",
      type: "quiz", node_id: f.node.node_id, node_revision_id: f.node.node_revision_id,
      interaction_config: {schema_version: 1, definition: {steps: [
        {id: "edit", kind: "code_task", prompt: "将返回值改为 6", file_ids: ["main"]},
        {id: "predict", kind: "choice_prediction", prompt: "预测默认返回值", choices: [{id: "a", label: "5"}, {id: "b", label: "6"}]},
        {id: "lab", kind: "step_lab", prompt: "观察入口", choices: [{id: "entry", label: "找到入口"}]},
      ], files: [{id: "main", path: "main.cpp", language: "cpp", starter_text: starter}]},
      grading: {edit: {required_fragments: ["return 6"]}, predict: {answer: "a"}, lab: {answer: ["entry"]}}},
    }});
    expect(response.status()).toBe(201);
    const practice = await response.json();
    const address = new URL(f.url, "http://127.0.0.1:5174");
    address.searchParams.set("practice", practice.id);
    const writes: string[] = [];
    page.on("request", request => {
      if (request.method() !== "GET" && request.url().includes("/api/v1/")) writes.push(request.url());
    });
    await page.setViewportSize({width: 1440, height: 780});
    await page.goto(address.pathname + address.search + address.hash);

    const workspace = page.getByTestId("practice-workspace");
    const rail = page.getByRole("complementary", {name: "学习 AI 侧栏", exact: true});
    const stepTab = rail.getByRole("tab", {name: "步骤辅导", exact: true});
    const tutorTab = rail.getByRole("tab", {name: "节点导师", exact: true});
    const coach = rail.getByRole("complementary", {name: "AI 练习协作", exact: true});
    await expect(stepTab).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("complementary", {name: "AI 练习协作", exact: true})).toHaveCount(1);
    await expect(workspace.getByRole("complementary", {name: "AI 练习协作", exact: true})).toHaveCount(0);
    const frame = (await workspace.boundingBox())!;
    const steps = workspace.getByRole("navigation", {name: "练习步骤"});
    await expect(steps.getByRole("button")).toHaveCount(3);
    for (const tab of await steps.getByRole("button").all()) {
      const box = (await tab.boundingBox())!;
      expect(box.y).toBeGreaterThanOrEqual(Math.max(0, frame.y));
      expect(box.y + box.height).toBeLessThanOrEqual(Math.min(780, frame.y + frame.height));
    }
    const editor = workspace.getByRole("textbox", {name: "main.cpp", exact: true});
    await expect(editor).toContainText("TODO");
    expect((await workspace.getByRole("region", {name: "练习文件编辑器"}).boundingBox())!.width).toBeGreaterThan(560);
    const scroller = workspace.locator(".cm-scroller");
    await expect.poll(() => scroller.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);

    const start = coach.getByRole("button", {name: "开始讨论", exact: true});
    const hint = coach.getByRole("button", {name: "给我提示", exact: true});
    await expect(start).toBeVisible();
    const gap = (await hint.boundingBox())!.y - (await start.boundingBox())!.y;
    expect(gap).toBeLessThan(150);
    await editor.press("Control+End");
    for (let i = 0; i < 3; i++) await editor.press("ArrowLeft");
    for (let i = 0; i < "return 5".length; i++) await editor.press("Shift+ArrowLeft");
    await expect(coach.getByText("选中片段 · 8 字符", {exact: true})).toBeVisible();
    expect(writes).toEqual([]);

    const binding = page.waitForResponse(res => res.request().method() === "POST" && res.url().endsWith("/learning-activities/sessions"));
    const sent = page.waitForResponse(res => res.request().method() === "POST" && res.url().endsWith(`/practices/${practice.id}/assist`));
    await hint.click();
    const [opened, assisted] = await Promise.all([binding, sent]);
    expect(opened.ok()).toBe(true);
    expect(assisted.status()).toBe(201);
    const discussion = await opened.json();
    expect(assisted.request().postDataJSON()).toMatchObject({
      session_id: discussion.session.id, expected_session_revision: discussion.session.revision,
      expected_activity_revision: discussion.revision, step_id: "edit", action: "hint", selected_text: "return 5",
    });
    const discussionMessages = coach.getByRole("region", {name: "练习持续讨论讨论", exact: true});
    await expect(discussionMessages.getByText("请给我提示", {exact: true})).toBeVisible();
    expect(writes.filter(url => url.endsWith("/learning-activities/sessions"))).toHaveLength(1);
    expect(writes.filter(url => url.endsWith("/assist"))).toHaveLength(1);
    const launcher = resolve("../backend/.venv/Scripts/python.exe");
    const base = process.env.PLAYWRIGHT_BASE_PYTHON;
    execFileSync(base || launcher, ["-B", resolve("tests/f2_model_fixture.py"), "--data-dir", process.env.PLAYWRIGHT_TEST_DATA_DIR!,
      "--run-id", (await assisted.json()).id, "--interactive"], {
      cwd: resolve("../backend"), encoding: "utf8", timeout: 30_000,
      env: {...process.env, ...(base ? {__PYVENV_LAUNCHER__: launcher} : {})},
    });
    await expect(discussionMessages.getByText("已结合选中片段解释返回值；仅供学习参考，未执行程序。", {exact: true})).toBeVisible();

    const practiceQuestion = coach.getByRole("textbox", {name: "练习问题", exact: true});
    await practiceQuestion.fill("保留步骤辅导草稿");
    await tutorTab.click();
    const tutor = rail.getByRole("textbox", {name: "给当前导师留言", exact: true});
    await expect(tutor).toBeVisible();
    await tutor.fill("保留节点导师草稿");
    await expect.poll(async () => (await (await api.get(`/api/v1/sessions/${f.session.id}/drafts/message_composer/default`)).json()).content).toBe("保留节点导师草稿");
    const beforeTheme = writes.slice();
    const beforeUrl = page.url();
    await page.getByRole("group", {name: "快捷切换主题"}).getByRole("button",{name:"深色极客"}).click();
    await page.getByRole("button",{name:"布局",exact:true}).click();
    await page.getByRole("button",{name:"上下分屏",exact:true}).click();
    await page.getByRole("button",{name:"布局",exact:true}).click();
    await page.getByRole("button",{name:"左右分屏",exact:true}).click();
    await expect(tutor).toHaveValue("保留节点导师草稿");
    await expect(workspace.getByRole("textbox",{name:"main.cpp"})).toBeVisible();
    expect(page.url()).toBe(beforeUrl);
    expect(writes).toEqual(beforeTheme);
    await expect(coach).toBeHidden();
    await stepTab.click();
    await expect(practiceQuestion).toHaveValue("保留步骤辅导草稿");
    await expect(coach.getByLabel("查看活动讨论历史", {exact:true})).toHaveValue(discussion.session.id);
    await tutorTab.click();
    await expect(tutor).toHaveValue("保留节点导师草稿");
    await page.getByRole("button", {name: "资料 / 视频", exact: true}).click();
    await page.getByRole("button", {name: "动手练习", exact: true}).click();
    await expect(stepTab).toHaveAttribute("aria-selected", "true");
    await expect(practiceQuestion).toHaveValue("保留步骤辅导草稿");

    const submitted = page.waitForResponse(res => res.request().method() === "POST" && res.url().endsWith(`/practices/${practice.id}/assist`));
    await coach.getByRole("button", {name: "解释这一步", exact: true}).click();
    expect((await submitted).status()).toBe(201);
    await expect(practiceQuestion).toHaveValue("");
    const history = coach.getByLabel("查看活动讨论历史", {exact: true});
    await coach.getByRole("button", {name: "开启新一轮", exact: true}).click();
    await expect(history).not.toHaveValue(discussion.session.id);
    await history.selectOption(discussion.session.id);
    await expect(practiceQuestion).toHaveValue("");
    await expect(practiceQuestion).not.toBeEditable();
  } finally {await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose();}
});


test("opening run details from practice popover closes it cleanly and practice renders KaTeX math", async ({page}) => {
  const api = await controlledApi();
  const f = await fixture(api);
  const runId = "practice-failed-diagnostic";
  const failedRun = {
    id: runId,
    project_id: f.project.id,
    kind: "node_practice_generate",
    status: "failed",
    result: {},
    input_data: {},
    error: "节点练习生成被输出上限截断（reason=max_output_tokens，输出 4096 tokens）。",
    permission_level: 0,
    cancel_requested: false,
    approvals: [],
    created_at: "2026-10-24T01:00:00Z",
    updated_at: "2026-10-24T01:01:00Z",
  };
  const eventStream = [
    "event: model_incomplete",
    `data: ${JSON.stringify({id: "ev-1", seq: 1, type: "model_incomplete", created_at: "2026-10-24T01:00:55Z", payload: {reason: "max_output_tokens", output_tokens: 4096}})}`,
    "",
    "",
  ].join("\n");
  try {
    const mathPractice = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {
      data: {
        title: "向量与线性组合练习",
        instructions: "观察向量 $\\vec{v} = 2\\vec{u}_1 + 3\\vec{u}_2$ 的线性组合。",
        type: "quiz",
        node_id: f.node.node_id,
        node_revision_id: f.node.node_revision_id,
        interaction_config: {
          schema_version: 1,
          definition: {
            steps: [
              {
                id: "math-choice",
                kind: "choice_prediction",
                prompt: "若 $\\vec{u}_1 = \\begin{bmatrix}1\\\\0\\end{bmatrix}$，请选择正确结果：",
                choices: [
                  {id: "a", label: "线性组合 $\\vec{a} \\cdot \\vec{b}$"},
                  {id: "b", label: "零向量 $\\vec{0}$"},
                ],
              },
            ],
            files: [],
          },
          grading: {"math-choice": {answer: "a"}},
        },
      },
    });
    expect(mathPractice.status()).toBe(201);
    await page.route(`**/api/v1/nodes/${f.node.node_id}/practices/generate`, route => route.fulfill({status: 201, json: failedRun}));
    await page.route(`**/api/v1/runs/${runId}`, route => route.fulfill({json: failedRun}));
    await page.route(`**/api/v1/runs/${runId}/artifacts`, route => route.fulfill({json: []}));
    await page.route(`**/api/v1/runs/${runId}/events**`, route => route.fulfill({contentType: "text/event-stream", body: eventStream}));

    await page.setViewportSize({width: 1440, height: 900});
    await page.goto(f.url);
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    const popover = page.locator("#learning-workspace-practice-entry");
    await expect(popover).toBeVisible();
    await popover.getByRole("button", {name: "生成节点练习", exact: true}).click();
    const openDetailsButton = popover.getByRole("button", {name: "查看运行详情", exact: true});
    await expect(openDetailsButton).toBeVisible();
    await openDetailsButton.click();

    await expect(popover).toBeHidden();
    const dialog = page.getByRole("dialog", {name: "运行详情", exact: true});
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("max_output_tokens");
    await expect(dialog.locator(".event-log")).toBeVisible();
    await expect(dialog.locator(".event-log")).toContainText("model_incomplete");

    const layers = await page.evaluate(() => {
      const backdrop = document.querySelector<HTMLElement>(".run-backdrop");
      const entry = document.querySelector<HTMLElement>(".learning-workspace-entry-popover");
      return {
        backdropZ: backdrop ? Number(getComputedStyle(backdrop).zIndex) : 0,
        entryZ: entry ? Number(getComputedStyle(entry).zIndex) : 0,
      };
    });
    expect(layers.backdropZ).toBeGreaterThan(layers.entryZ);

    await dialog.getByRole("button", {name: "关闭运行详情", exact: true}).click();
    await expect(dialog).toHaveCount(0);
    await expect(popover).toBeHidden();
    const activeHidden = await page.evaluate(() => Boolean(document.activeElement?.closest("[hidden]")));
    expect(activeHidden).toBe(false);

    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    await expect(popover).toBeVisible();
    await popover.getByRole("button", {name: "向量与线性组合练习", exact: true}).click();
    await expect(popover).toBeHidden();
    const workspace = page.getByTestId("practice-workspace");
    await expect(workspace.locator(".practice-step-description .katex").first()).toBeVisible();
    await expect(workspace.locator(".practice-option .katex").first()).toBeVisible();
    await expect(page.getByRole("button", {name: "动手练习", exact: true})).toBeVisible();
    await expect(page.getByRole("button", {name: "更换练习", exact: true})).toHaveAttribute("aria-expanded", "false");
  } finally {await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose();}
});

test("generated node practice immediately appears in the node practice list without page reload", async ({page}) => {
  const api = await controlledApi();
  const f = await fixture(api);
  const runId = `practice-refresh-${Date.now()}`;
  let succeededRun: Record<string, unknown> | undefined;
  try {
    await page.route(`**/api/v1/nodes/${f.node.node_id}/practices/generate`, async route => {
      const created = await api.post(`/api/v1/spaces/${f.space.id}/practices`, {
        data: {
          title: "即时刷新生成练习",
          instructions: "验证节点生成后无需整页刷新即可出现在练习列表中。",
          type: "quiz",
          node_id: f.node.node_id,
          node_revision_id: f.node.node_revision_id,
          interaction_config: {
            schema_version: 1,
            definition: {
              steps: [{
                id: "step-1",
                kind: "choice_prediction",
                prompt: "选择正确答案",
                choices: [{id: "a", label: "选项 A"}, {id: "b", label: "选项 B"}],
              }],
              files: [],
            },
            grading: {"step-1": {answer: "a"}},
          },
        },
      });
      expect(created.status()).toBe(201);
      const practice = await created.json();
      succeededRun = {
        id: runId,
        project_id: f.project.id,
        kind: "node_practice_generate",
        status: "succeeded",
        result: {practice_id: practice.id},
        input_data: {
          request: {
            space_id: f.space.id,
            graph_version_id: f.version.id,
            node_id: f.node.node_id,
            node_revision_id: f.node.node_revision_id,
          },
        },
        error: null,
        permission_level: 0,
        cancel_requested: false,
        approvals: [],
        created_at: "2026-10-24T01:00:00Z",
        updated_at: "2026-10-24T01:01:00Z",
      };
      await route.fulfill({status: 201, json: succeededRun});
    });
    await page.route(`**/api/v1/runs/${runId}`, route => route.fulfill({json: succeededRun}));
    await page.route(`**/api/v1/runs/${runId}/artifacts`, route => route.fulfill({json: []}));
    await page.route(`**/api/v1/runs/${runId}/events**`, route => route.fulfill({contentType: "text/event-stream", body: ""}));

    await page.setViewportSize({width: 1440, height: 900});
    await page.goto(f.url);
    await page.getByRole("button", {name: "生成 / 选择练习", exact: true}).click();
    const popover = page.locator("#learning-workspace-practice-entry");
    await expect(popover).toBeVisible();
    await expect(popover.getByText("当前节点还没有关联练习", {exact: false})).toBeVisible();
    await popover.getByRole("button", {name: "生成节点练习", exact: true}).click();

    await expect(page.getByRole("heading", {name: "即时刷新生成练习", exact: true})).toBeVisible();
    await expect(page.getByRole("button", {name: "更换练习", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "更换练习", exact: true}).click();
    await expect(popover).toBeVisible();
    await expect(popover.getByRole("button", {name: "即时刷新生成练习", exact: true})).toBeVisible();
  } finally {await api.delete(`/api/v1/projects/${f.project.id}`); await api.dispose();}
});
