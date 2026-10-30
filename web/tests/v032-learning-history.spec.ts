import { expect, test } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

test("从真实历史恢复已完成的规划讨论与候选，全程不恢复会话或调用模型", async ({ page }) => {
  const api = await controlledApi();
  try {
    const name = `路线历史恢复 ${Date.now()}`;
    const project = await (await api.post("/api/v1/projects", { data: { title: name, goal: "学习 C++" } })).json();
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const space = spaces.find((value: { capabilities: string[] }) => value.capabilities.includes("learning"));
    const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph;
    const path = `/api/v1/graphs/${graph.id}/planning`;
    const firstResponse = await api.post(path, { data: { expected_revision: 0, request_id: crypto.randomUUID(), start_new_session: false } });
    expect(firstResponse.status()).toBe(200);
    const first = await firstResponse.json();
    const savedResponse = await api.post(path + "/candidates", { data: {
      expected_revision: 1, source_candidate_version_id: null, request_id: crypto.randomUUID(), goal: "恢复原始候选目标",
      nodes: [{ client_key: "cpp", title: "变量实作", objective: "能输出变量", knowledge_points: ["cout"] }], edges: [],
    } });
    expect(savedResponse.status()).toBe(201);
    const saved = await savedResponse.json();
    const pausedResponse = await api.patch(`/api/v1/sessions/${first.session.id}`, { data: {
      status: "completed", expected_revision: first.session.revision,
    } });
    expect(pausedResponse.status()).toBe(200);
    const writes: string[] = [];
    page.on("request", request => {
      if (request.method() !== "GET" && request.url().includes("/api/v1/")) writes.push(request.url());
    });
    await openApp(page);
    await page.getByRole("button", { name: "设置与用量", exact: true }).click();
    await page.getByRole("button", { name: "会话", exact: true }).click();
    await page.getByLabel("搜索标题、目标或来源").fill(name);
    await page.getByRole("button", { name: "搜索", exact: true }).click();
    await page.getByRole("button", { name: new RegExp(`路线共创.*${name}`) }).click();
    await expect(page.getByText("路线共创 · 原讨论与候选版本", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "查看原会话", exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`session=${first.session.id}`));
    await expect(page).toHaveURL(new RegExp(`version=${saved.candidate.id}`));
    await expect(page).toHaveURL(/tab=map/);
    await expect(page).toHaveURL(/mode=planning/);
    await expect(page.getByLabel("候选目标", { exact: true })).toHaveValue("恢复原始候选目标");
    await expect(page.getByLabel("路线讨论输入", { exact: true })).toBeDisabled();
    expect(writes).toEqual([]);
    const after = await (await api.get(`/api/v1/sessions/${first.session.id}`)).json();
    expect(after.session.status).toBe("completed");
    expect((await (await api.get(path)).json()).workspace.revision).toBe(2);
  } finally { await api.dispose(); }
});
