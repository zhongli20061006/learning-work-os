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
  await page.getByRole("tab", {name:"通用偏好"}).click();
  await page.getByRole("group", {name:"外观主题"}).getByRole("button", {name:"深色极客"}).click();
  await expect(page.locator(":root")).toHaveAttribute("data-theme", "tech-dark");
  await page.getByRole("tab", {name:"历史与运行记录"}).click();
  await expect(page.getByRole("heading", {name:"历史与运行记录"})).toBeVisible();
  await expect(page.getByRole("tabpanel").getByRole("button", {name:"运行",exact:true})).toBeVisible();
});

for (const entry of ["学习记录", "设置与用量"]) {
  for (const status of ["queued", "awaiting_approval", "awaiting_review"]) {
    test(`历史运行只读 · ${entry} · ${status}`, async ({page, request}) => {
      // Initialize the isolated provider row before settings and usage load concurrently.
      if (entry === "设置与用量") expect((await request.get("/api/v1/settings")).ok()).toBeTruthy();
      const project = await (await request.post("/api/v1/projects", {
        data: {title: "历史运行 " + status, goal: "历史只读检查"},
      })).json();
      const id = "history-run-" + status;
      const time = "2026-12-01T00:00:00Z";
      const writes: string[] = [];
      try {
        await page.route("**/api/v1/history?*", route => route.fulfill({json: {
          items: [{id, type: "run", title: "我的历史运行", status, created_at: time, updated_at: time,
            origin: {kind: "project", label: project.title}, relations: [],
            detail_target: {kind: "run", view: null, run_id: id}, can_continue: false}],
          next_cursor: null,
        }}));
        await page.route("**/api/v1/runs/" + id, route => route.fulfill({json: {
          id, project_id: project.id, kind: "exercise", status, created_at: time, updated_at: time,
          permission_level: 0, input_data: {}, result: {}, cancel_requested: false,
          approvals: status === "awaiting_approval"
            ? [{id: "approval", kind: "等待授权", payload: {}, status: "pending", can_accept: true}] : [],
        }}));
        await page.route(`**/runs/${id}/artifacts`, route => route.fulfill({json: []}));
        await page.route(`**/runs/${id}/events**`, route =>
          route.fulfill({contentType: "text/event-stream", body: ""}));
        page.on("request", req => {
          if (req.method() === "POST" && /\/(cancel|decision|accept)$/.test(new URL(req.url()).pathname))
            writes.push(req.url());
        });
        await openApp(page, project.id);
        await page.getByRole("button", {name: entry, exact: true}).click();
        if (entry === "学习记录") {
          await expect(page.getByText("这里只显示当前空间的学习记录。打开历史不会继续已暂停的讨论。")).toBeVisible();
          await expect(page.getByRole("main")).not.toContainText(/服务端分页|真实来源/);
        }
        await page.getByRole("button", {name: /我的历史运行/}).click();
        await page.getByRole("button", {name: "查看只读运行详情"}).click();
        const dialog = page.getByRole("dialog", {name: "运行详情"});
        const check = async () => {
          await expect(dialog.locator(".run-status")).toContainText(id.slice(0, 8));
          if (status === "awaiting_approval") await expect(dialog.getByText("等待授权")).toBeVisible();
          await expect(dialog.getByRole("button", {name: /取消运行|批准本次操作|拒绝本次操作|验收并应用成果|拒绝并取消成果/})).toHaveCount(0);
          await expect(dialog.getByRole("checkbox")).toHaveCount(0);
          await expect(dialog.getByText(/此处为历史只读详情/)).toBeVisible();
          await dialog.getByRole("button", {name: "关闭运行详情"}).click();
        };
        await check();
        const tray = page.getByLabel("运行入口", {exact: true});
        await tray.locator(":scope > details > summary").click();
        await tray.locator(".run-tray-list button").click();
        await check();
        await page.getByRole("navigation", {name: "主导航"}).getByRole("button", {name: "Learning", exact: true}).click();
        await expect(page).toHaveURL(/view=learning$/);
        if (await tray.locator(":scope > details").getAttribute("open") === null)
          await tray.locator(":scope > details > summary").click();
        await tray.locator(".run-tray-list button").click();
        await check();
        expect(writes).toEqual([]);
      } finally {
        await page.close();
        await request.delete(`/api/v1/projects/${project.id}`);
      }
    });
  }
}

test("history sort and saved model settings do not trigger false unsaved-form confirmation", async ({ page }) => {
  const dialogs: string[] = [];
  let acceptConfirm = false;
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    if (acceptConfirm) void dialog.accept();
    else void dialog.dismiss();
  });

  await openApp(page);
  await page.getByRole("button", { name: "设置与用量", exact: true }).click();
  await expect(page.getByRole("heading", { name: "历史与运行记录" })).toBeVisible();

  await page.getByLabel("时间排序").selectOption("created_at_asc");
  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "Learning", exact: true }).click();
  await expect(page).toHaveURL(/view=learning$/);
  expect(dialogs).toEqual([]);

  await page.getByRole("button", { name: "设置与用量", exact: true }).click();
  await page.getByRole("tab", { name: "模型与 API", exact: true }).click();
  const dailyLimit = page.getByLabel("每日 Token 上限");
  await dailyLimit.fill("900000");

  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "Learning", exact: true }).click();
  expect(dialogs).toHaveLength(1);
  expect(dialogs[0]).toContain("尚未保存");
  await expect(page).toHaveURL(/view=settings/);

  await page.getByRole("button", { name: "保存设置", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "设置已保存" })).toBeVisible();

  dialogs.length = 0;
  acceptConfirm = false;
  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "Learning", exact: true }).click();
  await expect(page).toHaveURL(/view=learning$/);
  expect(dialogs).toEqual([]);
});

