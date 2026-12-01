import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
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
    await page.getByRole("button", {name: "练习入口", exact: true}).click();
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
