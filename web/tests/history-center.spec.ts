import { expect, test } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

test("U2 history filters records and opens the exact paused Work Session read-only", async ({ page }) => {
  const api = await controlledApi();
  const projectTitle = `历史中心项目 ${Date.now()}`;
  let projectId = "";
  try {
    const projectResponse = await api.post("/api/v1/projects", {
      data: { title: projectTitle, goal: "验证历史来源路由" },
    });
    expect(projectResponse.status()).toBe(201);
    const project = await projectResponse.json();
    projectId = project.id;
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const workSpace = spaces.find((space: { capabilities: string[] }) => space.capabilities.includes("work"));
    expect(workSpace).toBeTruthy();
    const sessionResponse = await api.post(`/api/v1/spaces/${workSpace.id}/sessions`, {
      data: { title: "历史可恢复的 Work Session" },
    });
    expect(sessionResponse.status()).toBe(201);
    const created = await sessionResponse.json();
    const session = await (await api.patch(`/api/v1/sessions/${created.session.id}`, {
      data: { status: "paused", expected_revision: created.session.revision },
    })).json();
    const mutations: string[] = [];
    const dialogs: string[] = [];
    page.on("dialog", (dialog) => {
      dialogs.push(dialog.message());
      void dialog.dismiss();
    });
    page.on("request", (request) => {
      if (request.method() !== "GET" && request.url().includes(`/sessions/${session.id}/resume`)) {
        mutations.push(request.url());
      }
    });

    await openApp(page);
    await page.getByRole("button", { name: "设置与用量", exact: true }).click();
    await expect(page.getByRole("heading", { name: "历史与运行记录" })).toBeVisible();
    await page.getByRole("button", { name: "会话", exact: true }).click();
    await page.getByLabel("搜索标题、目标或来源").fill("历史可恢复");
    await page.getByRole("button", { name: "搜索", exact: true }).click();
    const record = page.getByRole("button", { name: /历史可恢复的 Work Session/ });
    await expect(record).toBeVisible();
    await record.click();
    await expect(page.getByRole("heading", { name: "历史可恢复的 Work Session", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "返回原会话", exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`view=work.*project=${project.id}.*space=${workSpace.id}.*session=${session.id}`));
    expect(dialogs).toEqual([]);
    await expect.poll(() => mutations).toEqual([]);
    await expect(page.getByRole("region", { name: "主工作区" }).getByRole("heading", { name: "历史可恢复的 Work Session", level: 2 })).toBeVisible();

    await page.goBack();
    await expect(page.getByRole("heading", { name: "历史与运行记录" })).toBeVisible();
  } finally {
    if (projectId) await api.delete(`/api/v1/projects/${projectId}`).catch(() => undefined);
    await api.dispose();
  }
});

test("U2 history and model settings stay available when execution status fails", async ({ page }) => {
  await openApp(page);
  await page.route("**/api/v1/runtime/status", (route) => route.fulfill({
    status: 503,
    contentType: "application/json",
    body: JSON.stringify({ error: { code: "TEST_UNAVAILABLE", message: "测试用环境状态不可用" } }),
  }));
  await page.getByRole("button", { name: "设置与用量", exact: true }).click();
  await page.getByLabel("搜索标题、目标或来源").fill(`无匹配-${Date.now()}`);
  await page.getByRole("button", { name: "搜索", exact: true }).click();
  await expect(page.getByRole("heading", { name: "没有匹配的历史记录" })).toBeVisible();
  await page.getByRole("tab", { name: "模型与 API", exact: true }).click();
  await expect(page.getByLabel("DeepSeek API Key")).toHaveAttribute("type", "password");
  await page.getByRole("tab", { name: "执行环境", exact: true }).click();
  await expect(page.getByRole("tabpanel").getByRole("alert")).toHaveText("测试用环境状态不可用");
});
