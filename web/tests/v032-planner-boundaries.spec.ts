import { expect, test } from "@playwright/test";
import { controlledApi } from "./helpers";

test("规划深链拒绝同一用户可访问但不属于此图的Session，读取正文前失败", async ({ page }) => {
  const api = await controlledApi();
  try {
    async function project(title: string) {
      const project = await (await api.post("/api/v1/projects", { data: { title, goal: "学习 C++" } })).json();
      const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
      const space = spaces.find((item: { capabilities: string[] }) => item.capabilities.includes("learning"));
      const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
      return { space, graph };
    }
    const own = await project(`规划归属 ${Date.now()}`);
    const foreign = await project(`外部规划归属 ${Date.now()}`);
    const start = await api.post(`/api/v1/graphs/${own.graph.id}/planning`, { data: {
      expected_revision: 0, start_new_session: false, request_id: crypto.randomUUID(),
    } });
    expect(start.status()).toBe(200);
    const {session: ownSession} = await start.json();
    const foreignSession = (await (await api.post(`/api/v1/spaces/${foreign.space.id}/sessions`, {
      data: { title: "FOREIGN_SESSION_MUST_NOT_DISPLAY" },
    })).json()).session;
    await api.put(`/api/v1/sessions/${foreignSession.id}/drafts/message_composer/default`, { data: {
      content: "FOREIGN_DRAFT_MUST_NOT_DISPLAY", expected_revision: 0,
    } });
    const bodyReads: string[] = [];
    page.on("request", request => {
      if (request.url().includes(`/sessions/${foreignSession.id}`)) bodyReads.push(request.url());
    });
    const query = new URLSearchParams({ graph: own.graph.id, session: foreignSession.id });
    await page.goto(`/tests/v032-planner-scope-harness.html?${query}#access=${process.env.PLAYWRIGHT_CONTROL_CAPABILITY}`);
    await expect(page.getByRole("alert")).toContainText("不属于当前路线");
    expect(bodyReads).toEqual([]);
    await expect(page.getByText("FOREIGN_SESSION_MUST_NOT_DISPLAY", { exact: true })).toHaveCount(0);
    await expect(page.getByLabel("路线讨论输入", { exact: true })).toBeDisabled();
    await page.route(url => url.pathname === `/api/v1/sessions/${ownSession.id}`,
      route => route.fulfill({status: 503, json: {error: {code: "UNAVAILABLE", message: "模拟讨论读取失败"}}}), {times: 1});
    await page.getByRole("button", {name: "切回当前路线讨论", exact: true}).click();
    await expect(page.getByRole("alert")).toContainText("模拟讨论读取失败");
    await expect(page.getByLabel("路线讨论输入", { exact: true })).toBeEditable();
    await page.getByRole("button", {name: "重试读取", exact: true}).click();
    await expect(page.getByRole("alert")).toHaveCount(0);
    expect(bodyReads).toEqual([]);
  } finally { await api.dispose(); }
});

test("同图切到历史候选后，先前手工保存的迟到真实ACK不会覆盖历史预览", async ({ page }) => {
  const api = await controlledApi();
  let release = () => {};
  try {
    const project = await (await api.post("/api/v1/projects", { data: { title: `规划迟到隔离 ${Date.now()}`, goal: "学习" } })).json();
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((item: { capabilities: string[] }) => item.capabilities.includes("learning"));
    const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const path = `/api/v1/graphs/${graph.id}/planning`;
    const state = await (await api.post(path, { data: { expected_revision: 0, request_id: crypto.randomUUID(), start_new_session: false } })).json();
    async function save(revision: number, goal: string, source: string | null) {
      const response = await api.post(path + "/candidates", { data: { expected_revision: revision,
        request_id: crypto.randomUUID(), source_candidate_version_id: source, goal,
        nodes: [{ client_key: "node", title: goal, objective: "理解变量", knowledge_points: [] }], edges: [],
      } });
      expect(response.status()).toBe(201);
      return response.json();
    }
    const historic = await save(1, "历史候选目标", null);
    const current = await save(2, "当前候选目标", historic.candidate.id);
    const query = new URLSearchParams({ graph: graph.id, session: state.session.id,
      version: current.candidate.id, historic: historic.candidate.id });
    await page.goto(`/tests/v032-planner-scope-harness.html?${query}#access=${process.env.PLAYWRIGHT_CONTROL_CAPABILITY}`);
    await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("当前候选目标");
    let signal = () => {};
    const started = new Promise<void>(resolve => { signal = resolve; });
    const held = new Promise<void>(resolve => { release = resolve; });
    await page.route(`**${path}/candidates`, async route => {
      const response = await route.fetch();
      signal();
      await held;
      await route.fulfill({ response });
    });
    await page.getByLabel("候选目标", { exact: true }).fill("旧页面请求保存的目标");
    await page.getByRole("button", { name: "保存为新候选", exact: true }).click();
    await started;
    await page.getByRole("button", { name: "查看历史候选", exact: true }).click();
    await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("历史候选目标");
    const responseSeen = page.waitForResponse(response => response.url().endsWith(path + "/candidates") && response.request().method() === "POST");
    release();
    await responseSeen;
    await page.waitForTimeout(200);
    await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("历史候选目标");
    await expect(page.getByLabel("路线版本预览", { exact: true })).toHaveValue(historic.candidate.id);
  } finally { release(); await api.dispose(); }
});
