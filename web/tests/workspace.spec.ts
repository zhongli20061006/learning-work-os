import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { controlledApi, openApp } from "./helpers";

async function openSpacePage(page: Page, projectId: string, spaceId: string, view: string, tab: string) {
  const route = new URLSearchParams({view, project: projectId, space: spaceId, tab});
  await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
}

async function openTrackedRun(page: Page) {
  const tray = page.getByLabel("运行入口", {exact: true});
  const menu = tray.locator(":scope > details");
  if (await menu.getAttribute("open") === null) await menu.locator("summary").click();
  await menu.locator(".run-tray-list > button").first().click();
}

test("S2-C Space creates an independent manual Task and keeps Work identity", async ({
  page,
}) => {
  const api = await controlledApi();
  try {
    const project = await (
      await api.post("/api/v1/projects", {
        data: { title: "S2-C 手工任务组织", goal: "直接在 Space 中创建" },
      })
    ).json();
    const spaces = await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json();
    await page.addInitScript(
      ({ projectId }) => {
        localStorage.setItem("learning-os-project-structure", projectId);
        localStorage.removeItem("learning-os-space-structure");
      },
      { projectId: project.id, spaceId: spaces[0].id },
    );
    await openApp(page);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page.locator(".project-grid .panel").filter({has: page.getByRole("heading", {name: project.title, exact: true})}).getByRole("button", {name: "查看结构", exact: true}).click();
    await page
      .getByRole("button", { name: `进入 Space ${spaces[0].name}` })
      .click();
    await expect(page.getByRole("heading", { name: "空间结构" })).toBeVisible();
    await page.getByLabel("Space 新任务名称").fill("直接准备蛋白质数据集");
    await page.getByLabel("Space 任务说明").fill("整理样本，不启动执行器");
    await page.getByLabel("Space 任务完成标准").fill("样本表可重新打开");
    const createdResponse = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/v1/spaces/${spaces[0].id}/tasks`) &&
        response.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "在此 Space 创建任务", exact: true })
      .click();
    const created = await (await createdResponse).json();
    expect(created.project_id).toBeNull();
    expect(created.space_id).toBeNull();
    expect(created.creation_kind).toBe("manual");
    expect(created.origin).toBe("work");
    await page
      .getByRole("button", { name: "在 Work 中打开 直接准备蛋白质数据集" })
      .click();
    await expect(page.getByLabel("任务名称")).toHaveValue(
      "直接准备蛋白质数据集",
    );
    const associations = await (
      await api.get(`/api/v1/work-items/${created.id}/associations`)
    ).json();
    expect(associations).toHaveLength(1);
    expect(associations[0].space_id).toBe(spaces[0].id);
    expect(
      (await (await api.get(`/api/v1/projects/${project.id}/overview`)).json())
        .runs,
    ).toEqual([]);
  } finally {
    await api.dispose();
  }
});

test("S2-B shares one paused Session and Material with read-only history and reversible association", async ({
  page,
}) => {
  const api = await controlledApi();
  try {
    const origin = await (
      await api.post("/api/v1/projects", {
        data: { title: "共享来源项目", goal: "保持原始上下文" },
      })
    ).json();
    const target = await (
      await api.post("/api/v1/projects", {
        data: { title: "共享目标项目", goal: "关联同一个内容" },
      })
    ).json();
    const originSpaces = await (
      await api.get(`/api/v1/projects/${origin.id}/spaces`)
    ).json();
    await page.addInitScript((projectId) => {
      localStorage.setItem("learning-os-project-structure", projectId);
      localStorage.removeItem("learning-os-space-structure");
    }, origin.id);
    const mutations: string[] = [];
    page.on("request", (request) => {
      if (
        request.method() !== "GET" &&
        /\/sessions\/[^/]+\/(resume|messages|drafts|evidence)/.test(
          request.url(),
        )
      )
        mutations.push(request.url());
    });
    await openApp(page);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page.locator(".project-grid .panel").filter({has: page.getByRole("heading", {name: origin.title, exact: true})}).getByRole("button", {name: "查看结构", exact: true}).click();
    await page
      .getByRole("button", { name: `进入 Space ${originSpaces[0].name}` })
      .click();
    await page.getByLabel("Space 新 Session 名称").fill("跨项目只读讨论");
    const sessionResponse = page.waitForResponse(
      (response) =>
        response
          .url()
          .endsWith(`/api/v1/spaces/${originSpaces[0].id}/sessions`) &&
        response.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "在此 Space 创建 Session", exact: true })
      .click();
    expect((await sessionResponse).status()).toBe(201);
    const created = await (await sessionResponse).json();
    await expect(
      page.getByRole("button", { name: "在原 Space 打开 跨项目只读讨论" }),
    ).toBeVisible();
    const afterCreatingSession = await (
      await api.get(`/api/v1/projects/${origin.id}/overview`)
    ).json();
    expect(afterCreatingSession.runs).toEqual([]);
    const messageResponse = await api.post(
      `/api/v1/sessions/${created.session.id}/messages`,
      {
        data: {
          content: "来源讨论：Python 函数使用返回值。",
          request_id: `history-${Date.now()}`,
          expected_session_revision: created.session.revision,
        },
      },
    );
    expect(messageResponse.status()).toBe(201);
    const historicalMessage = (await messageResponse.json()).message;
    const paused = await (
      await api.patch(`/api/v1/sessions/${created.session.id}`, {
        data: { status: "paused", expected_revision: created.session.revision },
      })
    ).json();
    await page.getByRole("button", {name: "在原 Space 打开 跨项目只读讨论"}).click();
    await expect(page).toHaveURL(new RegExp(`session=${created.session.id}`));
    await expect(page.getByRole("heading", {name: "跨项目只读讨论", exact: true})).toBeVisible();
    const afterOriginOpen = (await (await api.get(`/api/v1/sessions/${created.session.id}`)).json()).session;
    expect(afterOriginOpen).toMatchObject({status: "paused", revision: paused.revision});
    expect(mutations).toEqual([]);
    await page.goBack();
    await page
      .getByLabel("Space 材料目录")
      .fill(
        fileURLToPath(new URL("./fixtures/reading-project/", import.meta.url)),
      );
    const materialResponse = page.waitForResponse(
      (response) =>
        response
          .url()
          .endsWith(`/api/v1/spaces/${originSpaces[0].id}/materials/import`) &&
        response.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "导入到当前 Space", exact: true })
      .click();
    expect((await materialResponse).status()).toBe(201);
    const material = await (await materialResponse).json();
    const sourceMaterial = await (
      await api.get(`/api/v1/shared-content/material/${material.id}`)
    ).json();
    expect(sourceMaterial.associations).toHaveLength(1);
    expect(sourceMaterial.associations[0].space_id).toBe(originSpaces[0].id);
    const runsBeforeSharing = (
      await (await api.get(`/api/v1/projects/${origin.id}/overview`)).json()
    ).runs;
    await page
      .getByRole("navigation", { name: "面包屑" })
      .getByRole("button", { name: "返回项目列表", exact: true })
      .click();
    await page
      .locator(".project-grid .panel")
      .filter({ has: page.getByRole("heading", { name: target.title, exact: true }) })
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await page.getByLabel("共享内容类型").selectOption("session");
    await page.getByLabel("要关联的内容").selectOption(created.session.id);
    await page
      .getByRole("button", { name: "关联到当前项目", exact: true })
      .click();
    await page
      .getByRole("button", { name: "查看共享 Session 跨项目只读讨论" })
      .click();
    await expect(page.getByText("共享 Session 只读")).toBeVisible();
    await expect(
      page
        .getByRole("dialog")
        .getByRole("definition")
        .filter({ hasText: `${origin.title} / ${originSpaces[0].name}` }),
    ).toBeVisible();
    await expect(
      page
        .getByRole("dialog")
        .getByText(historicalMessage.content, { exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("给当前导师留言")).toHaveCount(0);
    expect(mutations).toEqual([]);
    const afterReading = await (
      await api.get(`/api/v1/sessions/${created.session.id}`)
    ).json();
    expect(afterReading.session.status).toBe("paused");
    expect(afterReading.session.revision).toBe(paused.revision);
    expect(
      (await (await api.get(`/api/v1/projects/${origin.id}/overview`)).json())
        .runs,
    ).toEqual(runsBeforeSharing);
    const historyAfterReading = await (
      await api.get(`/api/v1/sessions/${created.session.id}/messages`)
    ).json();
    expect(historyAfterReading).toHaveLength(1);
    expect(historyAfterReading[0].context_snapshot.id).toBe(
      historicalMessage.context_snapshot.id,
    );
    await page.getByRole("button", { name: "关闭对话框" }).click();
    await page.getByLabel("共享内容类型").selectOption("material");
    await page.getByLabel("要关联的内容").selectOption(material.id);
    await page
      .getByRole("button", { name: "关联到当前项目", exact: true })
      .click();
    await page
      .getByRole("button", { name: `查看共享材料 ${material.title}` })
      .click();
    await page.getByRole("button", { name: "只读文件 tools.py" }).click();
    await expect(
      page.getByText("def count_words", { exact: false }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: `移除内容关联 ${target.title}` })
      .click();
    await expect(
      page.getByRole("button", {
        name: `移除内容关联 ${target.title}`,
        exact: true,
      }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", {
        name: `移除内容关联 ${origin.title} / ${originSpaces[0].name}`,
        exact: true,
      }),
    ).toBeVisible();
    const remainingMaterial = await (
      await api.get(`/api/v1/shared-content/material/${material.id}`)
    ).json();
    expect(remainingMaterial.content.id).toBe(material.id);
    expect(remainingMaterial.associations).toHaveLength(1);
    expect(remainingMaterial.associations[0].space_id).toBe(originSpaces[0].id);
    await page.getByRole("button", { name: "关闭对话框" }).click();
    const protectedDeletion = await api.delete(`/api/v1/projects/${origin.id}`);
    expect(protectedDeletion.status()).toBe(409);
    expect((await protectedDeletion.json()).error.code).toBe(
      "CONTENT_RETAINED",
    );
    expect(mutations).toEqual([]);
    await page
      .getByRole("button", { name: "查看共享 Session 跨项目只读讨论" })
      .click();
    expect(
      (
        await api.patch(`/api/v1/projects/${origin.id}`, {
          data: { status: "paused" },
        })
      ).status(),
    ).toBe(200);
    await page
      .getByRole("button", { name: "返回来源 Space 继续", exact: true })
      .click();
    await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
      "来源项目已暂停或完成",
    );
    expect(mutations).toEqual([]);
    expect(
      (await (await api.get(`/api/v1/sessions/${created.session.id}`)).json())
        .session.revision,
    ).toBe(paused.revision);
    expect(
      (
        await api.patch(`/api/v1/projects/${origin.id}`, {
          data: { status: "active" },
        })
      ).status(),
    ).toBe(200);
    await page
      .getByRole("button", { name: "返回来源 Space 继续", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "跨项目只读讨论", exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("给当前导师留言")).toBeVisible();
    const continued = await (
      await api.get(`/api/v1/sessions/${created.session.id}`)
    ).json();
    expect(continued.session.space_id).toBe(originSpaces[0].id);
    expect(continued.session.status).toBe("active");
    expect(continued.session.revision).toBe(paused.revision + 1);
    expect(mutations.filter((url) => url.endsWith("/resume"))).toHaveLength(1);
    expect(mutations.filter((url) => !url.endsWith("/resume"))).toEqual([]);
  } finally {
    await api.dispose();
  }
});

test("S2-C manual node creates a candidate preserving previous nodes and edges until explicit confirmation", async ({
  page,
}) => {
  const api = await controlledApi();
  try {
    const project = await (
      await api.post("/api/v1/projects", {
        data: { title: "S2-C 手工节点", goal: "保留现有能力关系" },
      })
    ).json();
    const overview = await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json();
    const space = overview.spaces.find((item: { capabilities: string[] }) =>
      item.capabilities.includes("learning"),
    );
    const graph = await (
      await api.get(`/api/v1/spaces/${space.id}/graph`)
    ).json();
    const oldCandidate = await (
      await api.post(`/api/v1/graphs/${graph.graph.id}/versions`, {
        data: {
          base_version_id: null,
          nodes: [
            {
              client_key: "one",
              node_id: null,
              title: "已有节点一",
              objective: "保持第一节点",
              knowledge_points: [],
            },
            {
              client_key: "two",
              node_id: null,
              title: "已有节点二",
              objective: "保持第二节点",
              knowledge_points: [],
            },
          ],
          edges: [
            { source_key: "one", target_key: "two", kind: "prerequisite" },
          ],
        },
      })
    ).json();
    const active = await (
      await api.post(`/api/v1/graph-versions/${oldCandidate.id}/decision`, {
        data: { decision: "confirm", expected_active_version_id: null },
      })
    ).json();
    await page.addInitScript((projectId) => {
      localStorage.setItem("learning-os-project-structure", projectId);
      localStorage.removeItem("learning-os-space-structure");
    }, project.id);
    await openApp(page);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page.locator(".project-grid .panel").filter({has: page.getByRole("heading", {name: project.title, exact: true})}).getByRole("button", {name: "查看结构", exact: true}).click();
    await page
      .getByRole("button", { name: `进入 Space ${space.name}` })
      .click();
    await page.getByLabel("Space 新节点名称").fill("新建手工节点");
    await page.getByLabel("Space 节点目标").fill("用户显式确认后生效");
    await page.getByLabel("Space 节点知识点").fill("参数\n返回值");
    await page
      .getByRole("button", { name: "保存节点候选", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "确认节点候选", exact: true }),
    ).toBeVisible();
    const beforeConfirm = await (
      await api.get(`/api/v1/spaces/${space.id}/graph`)
    ).json();
    expect(beforeConfirm.graph.active_version_id).toBe(active.id);
    await page
      .getByRole("button", { name: "确认节点候选", exact: true })
      .click();
    await expect(
      page.getByRole("status").filter({ hasText: "节点候选已确认" }),
    ).toBeVisible();
    const result = await (
      await api.get(`/api/v1/spaces/${space.id}/graph`)
    ).json();
    expect(
      result.active_version.nodes.map((node: { title: string }) => node.title),
    ).toEqual(["已有节点一", "已有节点二", "新建手工节点"]);
    expect(result.active_version.edges).toEqual(active.edges);
    expect(
      result.active_version.nodes
        .slice(0, 2)
        .map((node: { node_id: string }) => node.node_id),
    ).toEqual(active.nodes.map((node: { node_id: string }) => node.node_id));
    expect(
      (await (await api.get(`/api/v1/projects/${project.id}/overview`)).json())
        .runs,
    ).toEqual([]);
  } finally {
    await api.dispose();
  }
});

test("S1-W independent Work saves and changes lifecycle without Project or Runtime", async ({
  page,
}) => {
  const api = await controlledApi();
  const projectsBefore = await (await api.get("/api/v1/projects")).json();
  let releaseList!: () => void;
  const listReady = new Promise<void>((resolve) => {
    releaseList = resolve;
  });
  await page.route("**/api/v1/work-items", async (route) => {
    if (route.request().method() === "GET") await listReady;
    await route.continue();
  });
  await page.route("**/api/v1/projects", (route) => route.abort());
  await page.route("**/api/v1/runtime/status", (route) => route.abort());
  await openApp(page);
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "新建任务", exact: true }),
  ).toBeDisabled();
  releaseList();
  await page.getByRole("button", { name: "新建任务", exact: true }).click();
  await page.getByLabel("任务名称").fill("Prepare protein dataset");
  await page.getByLabel("任务说明").fill("整理蛋白质数据集");
  await page.getByLabel("完成标准").fill("数据集已去重并保存");
  const creation = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/work-items") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "保存任务", exact: true }).click();
  const created = await (await creation).json();
  expect(created.project_id).toBeNull();
  expect(created.creation_kind).toBe("manual");
  expect(created.origin).toBe("work");
  for (const status of ["in_progress", "completed", "planned"]) {
    await page.getByLabel("任务状态").selectOption(status);
    await page.getByRole("button", { name: "保存任务", exact: true }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "任务已保存" }),
    ).toBeVisible();
  }
  await page.getByLabel("任务说明").fill("完成清洗后继续补充样本");
  await page.getByRole("button", { name: "保存任务", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "任务已保存" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "返回任务列表", exact: true }).click();
  await page.reload();
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await page
    .getByRole("button", { name: /重开任务 Prepare protein dataset/ })
    .click();
  await expect(page.getByLabel("任务说明")).toHaveValue(
    "完成清洗后继续补充样本",
  );
  await expect(page.getByLabel("任务状态")).toHaveValue("planned");
  const persisted = await (
    await api.get(`/api/v1/work-items/${created.id}`)
  ).json();
  expect(persisted.id).toBe(created.id);
  expect(persisted.revision).toBe(5);
  expect(await (await api.get("/api/v1/projects")).json()).toEqual(
    projectsBefore,
  );
  await expect(
    page.getByRole("button", { name: /启动.*执行|启动 Codex/ }),
  ).toHaveCount(0);
  await api.dispose();
});

test("S1-W save failure and version conflict preserve the task draft", async ({
  page,
}) => {
  const api = await controlledApi();
  const response = await api.post("/api/v1/work-items", {
    data: { title: "草稿保护任务", instructions: "原有说明" },
  });
  expect(response.status()).toBe(201);
  const task = await response.json();
  await openApp(page);
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await page.getByRole("button", { name: /重开任务 草稿保护任务/ }).click();
  await page.getByLabel("任务说明").fill("未保存的任务说明");
  await page.route(`**/api/v1/work-items/${task.id}`, (route) =>
    route.request().method() === "PATCH"
      ? route.fulfill({
          status: 503,
          json: {
            error: { code: "UNAVAILABLE", message: "任务保存服务暂时不可用" },
          },
        })
      : route.continue(),
  );
  await page.getByRole("button", { name: "保存任务", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("任务保存服务暂时不可用");
  await expect(page.getByLabel("任务说明")).toHaveValue("未保存的任务说明");
  await page.unroute(`**/api/v1/work-items/${task.id}`);
  expect(
    (
      await api.patch(`/api/v1/work-items/${task.id}`, {
        data: {
          instructions: "其他窗口保存",
          expected_revision: task.revision,
        },
      })
    ).status(),
  ).toBe(200);
  await page.getByRole("button", { name: "保存任务", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("版本");
  await expect(page.getByLabel("任务说明")).toHaveValue("未保存的任务说明");
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByRole("button", { name: "Learning", exact: true }).click();
  await expect(page.getByLabel("任务说明")).toHaveValue("未保存的任务说明");
  page.once("dialog", (dialog) => dialog.accept());
  await page
    .getByRole("button", { name: "重新读取已保存内容", exact: true })
    .click();
  await expect(page.getByLabel("任务说明")).toHaveValue("其他窗口保存");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await api.dispose();
});

test("S1-L independent Learning persists without Project or Runtime availability", async ({
  page,
}) => {
  const api = await controlledApi();
  const beforeProjects = await (await api.get("/api/v1/projects")).json();
  await page.route("**/api/v1/projects", (route) => route.abort());
  await page.route("**/api/v1/runtime/status", (route) => route.abort());
  await openApp(page);
  await expect(
    page.getByRole("button", { name: "新建学习", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "新建学习", exact: true }).click();
  await page.getByLabel("学习名称").fill("Python Fundamentals");
  await page.getByLabel("学习目标").fill("理解 Python 的基础概念");
  const save = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/learning-items") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "保存学习", exact: true }).click();
  const created = await (await save).json();
  expect(created.space_id).toBeNull();
  expect(created.origin).toBe("learning");
  await expect(
    page.getByRole("status").filter({ hasText: "学习已保存" }),
  ).toBeVisible();
  await page.getByLabel("学习目标").fill("理解函数与返回值");
  await page.getByRole("button", { name: "保存学习", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "学习已保存" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "返回学习列表", exact: true }).click();
  await page.reload();
  await page
    .getByRole("button", { name: /继续学习 Python Fundamentals/ })
    .click();
  await expect(page.getByLabel("学习目标")).toHaveValue("理解函数与返回值");
  const persisted = await (
    await api.get(`/api/v1/learning-items/${created.id}`)
  ).json();
  expect(persisted.id).toBe(created.id);
  expect(persisted.revision).toBe(2);
  expect(await (await api.get("/api/v1/projects")).json()).toEqual(
    beforeProjects,
  );
  await api.dispose();
});

test("S1-L stale save keeps the draft and leaving requires confirmation", async ({
  page,
}) => {
  const api = await controlledApi();
  const response = await api.post("/api/v1/learning-items", {
    data: { title: "版本冲突学习", goal: "已保存的目标" },
  });
  expect(response.status()).toBe(201);
  const item = await response.json();
  await openApp(page);
  await page.getByRole("button", { name: /继续学习 版本冲突学习/ }).click();
  await page.getByLabel("学习目标").fill("当前标签页的草稿");
  expect(
    (
      await api.patch(`/api/v1/learning-items/${item.id}`, {
        data: { goal: "另一标签页已保存", expected_revision: 1 },
      })
    ).status(),
  ).toBe(200);
  await page.getByRole("button", { name: "保存学习", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "版本" }),
  ).toBeVisible();
  await expect(page.getByLabel("学习目标")).toHaveValue("当前标签页的草稿");
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByRole("button", { name: "返回学习列表", exact: true }).click();
  await expect(page.getByLabel("学习目标")).toHaveValue("当前标签页的草稿");
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await expect(page.getByLabel("学习目标")).toHaveValue("当前标签页的草稿");
  page.once("dialog", (dialog) => dialog.accept());
  await page
    .getByRole("button", { name: "重新读取已保存内容", exact: true })
    .click();
  await expect(page.getByLabel("学习目标")).toHaveValue("另一标签页已保存");
  await api.dispose();
});

test("S1-L failed save reports the error without clearing the editor", async ({
  page,
}) => {
  await openApp(page);
  await page.getByRole("button", { name: "新建学习", exact: true }).click();
  await page.getByLabel("学习名称").fill("失败时保留内容");
  await page.getByLabel("学习目标").fill("仍然留在页面的草稿");
  await page.route("**/api/v1/learning-items", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 503,
          json: {
            error: { code: "UNAVAILABLE", message: "保存服务暂时不可用" },
          },
        })
      : route.continue(),
  );
  await page.getByRole("button", { name: "保存学习", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "保存服务暂时不可用" }),
  ).toBeVisible();
  await expect(page.getByLabel("学习名称")).toHaveValue("失败时保留内容");
  await expect(page.getByLabel("学习目标")).toHaveValue("仍然留在页面的草稿");
});

test("S2-LA opens the same Learning item from a Project Space and keeps it after unlinking", async ({
  page,
}) => {
  const api = await controlledApi();
  try {
    const learningTitle = `Python Fundamentals ${Date.now()}`;
    const renamedTitle = `Python Foundations ${Date.now()}`;
    const itemResponse = await api.post("/api/v1/learning-items", {
      data: { title: learningTitle, goal: "Learn once, use anywhere" },
    });
    expect(itemResponse.status()).toBe(201);
    const item = (await itemResponse.json()) as { id: string; title: string };

    const projectResponse = await api.post("/api/v1/projects", {
      data: { title: `关联验证项目 ${Date.now()}`, goal: "组织学习内容" },
    });
    expect(projectResponse.status()).toBe(201);
    const project = (await projectResponse.json()) as {
      id: string;
      title: string;
    };
    const spaceResponse = await api.post(
      `/api/v1/projects/${project.id}/spaces`,
      {
        data: {
          name: "Model Experiment Space",
          preset: "custom",
          capabilities: [],
        },
      },
    );
    expect(spaceResponse.status()).toBe(201);
    const space = (await spaceResponse.json()) as { id: string; name: string };

    await openApp(page);
    await page.getByRole("button", { name: "Learning", exact: true }).click();
    await page
      .getByRole("button", { name: `继续学习 ${item.title}`, exact: true })
      .click();
    await page
      .getByRole("button", { name: "管理项目关联", exact: true })
      .click();
    const dialog = page.getByRole("dialog", {
      name: `管理项目关联：${item.title}`,
    });
    await dialog.getByLabel("关联到 Project").selectOption(project.id);
    await dialog.getByLabel("关联到 Space").selectOption(space.id);
    await dialog.getByRole("button", { name: "添加关联", exact: true }).click();
    await expect(
      dialog.getByText(`${project.title} / ${space.name}`),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "关闭对话框" }).click();

    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: project.title, exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "关联学习内容" }),
    ).toBeVisible();
    const projectItem = page.getByRole("button", {
      name: `在 Learning 中打开 ${item.title}`,
    });
    await expect(projectItem).toBeVisible();
    await projectItem.click();
    await expect(page.getByLabel("学习名称")).toHaveValue(item.title);
    await page.getByLabel("学习名称").fill(renamedTitle);
    await page.getByRole("button", { name: "保存学习", exact: true }).click();
    await expect(page.getByRole("status")).toContainText("学习已保存");

    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: project.title, exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await page
      .getByRole("button", { name: "进入 Space Model Experiment Space" })
      .click();
    await expect(
      page.getByRole("heading", { name: "关联学习内容" }),
    ).toBeVisible();
    const spaceItem = page.getByRole("button", {
      name: `在 Learning 中打开 ${renamedTitle}`,
    });
    await expect(spaceItem).toBeVisible();
    await spaceItem.click();
    await expect(page.getByLabel("学习名称")).toHaveValue(renamedTitle);

    await page
      .getByRole("button", { name: "管理项目关联", exact: true })
      .click();
    const updatedDialog = page.getByRole("dialog", {
      name: `管理项目关联：${renamedTitle}`,
    });
    await updatedDialog
      .getByRole("button", {
        name: `移除关联 ${project.title} / ${space.name}`,
      })
      .click();
    await expect(updatedDialog.getByText("还没有项目关联")).toBeVisible();
    await updatedDialog.getByRole("button", { name: "关闭对话框" }).click();

    const persisted = await api.get(`/api/v1/learning-items/${item.id}`);
    expect(persisted.status()).toBe(200);
    expect((await persisted.json()).title).toBe(renamedTitle);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: project.title, exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await expect(page.getByText("还没有关联学习内容")).toBeVisible();
  } finally {
    await api.dispose();
  }
});

test("S2-WT opens the same manual Task from a Project Space and keeps it after unlinking", async ({
  page,
}) => {
  const api = await controlledApi();
  try {
    const taskTitle = `Prepare protein dataset ${Date.now()}`;
    const renamedTitle = `Prepare dataset ${Date.now()}`;
    const itemResponse = await api.post("/api/v1/work-items", {
      data: { title: taskTitle, instructions: "Clean and split" },
    });
    expect(itemResponse.status()).toBe(201);
    const item = (await itemResponse.json()) as { id: string; title: string };

    const projectResponse = await api.post("/api/v1/projects", {
      data: { title: `任务关联项目 ${Date.now()}`, goal: "组织手工任务" },
    });
    expect(projectResponse.status()).toBe(201);
    const project = (await projectResponse.json()) as {
      id: string;
      title: string;
    };
    const spaceResponse = await api.post(
      `/api/v1/projects/${project.id}/spaces`,
      {
        data: {
          name: "Data Pipeline Space",
          preset: "custom",
          capabilities: [],
        },
      },
    );
    expect(spaceResponse.status()).toBe(201);
    const space = (await spaceResponse.json()) as { id: string; name: string };

    await openApp(page);
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await page
      .getByRole("button", { name: `重开任务 ${item.title}`, exact: true })
      .click();
    await page
      .getByRole("button", { name: "管理项目关联", exact: true })
      .click();
    const dialog = page.getByRole("dialog", {
      name: `管理项目关联：${item.title}`,
    });
    await dialog.getByLabel("关联到 Project").selectOption(project.id);
    await dialog.getByLabel("关联到 Space").selectOption(space.id);
    await dialog.getByRole("button", { name: "添加关联", exact: true }).click();
    await expect(
      dialog.getByText(`${project.title} / ${space.name}`),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "关闭对话框" }).click();

    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .locator("section")
      .filter({ hasText: project.title })
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await expect(page.getByRole("heading", { name: "关联任务" })).toBeVisible();
    const projectTask = page.getByRole("button", {
      name: `在 Work 中打开 ${item.title}`,
    });
    await expect(projectTask).toBeVisible();
    await projectTask.click();
    await expect(page.getByLabel("任务名称")).toHaveValue(item.title);
    await page.getByLabel("任务名称").fill(renamedTitle);
    await page.getByRole("button", { name: "保存任务", exact: true }).click();
    await expect(page.getByRole("status")).toContainText("任务已保存");

    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: project.title, exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await page
      .getByRole("button", { name: "进入 Space Data Pipeline Space" })
      .click();
    await expect(page.getByRole("heading", { name: "关联任务" })).toBeVisible();
    const spaceTask = page.getByRole("button", {
      name: `在 Work 中打开 ${renamedTitle}`,
    });
    await expect(spaceTask).toBeVisible();
    await spaceTask.click();
    await expect(page.getByLabel("任务名称")).toHaveValue(renamedTitle);

    await page
      .getByRole("button", { name: "管理项目关联", exact: true })
      .click();
    const updatedDialog = page.getByRole("dialog", {
      name: `管理项目关联：${renamedTitle}`,
    });
    await updatedDialog
      .getByRole("button", {
        name: `移除关联 ${project.title} / ${space.name}`,
      })
      .click();
    await expect(updatedDialog.getByText("还没有项目关联")).toBeVisible();
    await updatedDialog.getByRole("button", { name: "关闭对话框" }).click();

    const persisted = await api.get(`/api/v1/work-items/${item.id}`);
    expect(persisted.status()).toBe(200);
    expect((await persisted.json()).title).toBe(renamedTitle);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: project.title, exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await expect(page.getByText("还没有关联任务")).toBeVisible();
  } finally {
    await api.dispose();
  }
});

test("S1-P Projects creates and browses Spaces without Runtime or Learning/Work coupling", async ({
  page,
}) => {
  const api = await controlledApi();
  const learningResponse = await api.post("/api/v1/learning-items", {
    data: { title: "独立学习记录", goal: "保持原有学习身份" },
  });
  expect(learningResponse.status()).toBe(201);
  const learningBefore = await (await api.get("/api/v1/learning-items")).json();
  const workResponse = await api.post("/api/v1/work-items", {
    data: {
      title: "独立工作任务",
      instructions: "保持原有工作身份",
      acceptance_criteria: "任务仍然独立",
    },
  });
  expect(workResponse.status()).toBe(201);
  const workBefore = await (await api.get("/api/v1/work-items")).json();

  try {
    await openApp(page);
    await page.getByRole("button", { name: "项目", exact: true }).click();
    let runtimeRequestedAfterEnteringProjects = false;
    const executionRequests: string[] = [];
    page.on("request", (request) => {
      if (request.url().includes("/api/v1/runtime/status"))
        runtimeRequestedAfterEnteringProjects = true;
      if (
        request.method() === "POST" &&
        /\/api\/v1\/(?:sessions|runs|projects\/[^/]+\/navigator)(\/|$)/.test(
          request.url(),
        )
      )
        executionRequests.push(request.url());
    });
    await page.route("**/api/v1/runtime/status", (route) => route.abort());

    await page
      .getByRole("button", { name: "新建项目", exact: true })
      .first()
      .click();
    await page.getByLabel("项目名称").fill("Protein Design Research");
    await page.getByLabel("学习或工作目标").fill("整理蛋白质研究工作");
    const createProject = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/projects") &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "创建项目", exact: true }).click();
    const projectResponse = await createProject;
    expect(projectResponse.status()).toBe(201);
    const project = (await projectResponse.json()) as { id: string };
    await expect(page.getByRole("heading", { name: "项目结构" })).toBeVisible({
      timeout: 4_000,
    });
    expect(runtimeRequestedAfterEnteringProjects).toBe(false);
    await expect(
      page.getByText("Learning · Reading", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("Work · Reading", { exact: true }),
    ).toBeVisible();

    await page.getByRole("button", { name: "新建 Space", exact: true }).click();
    await page.getByLabel("Space 名称").fill("Model Experiment Space");
    for (const capability of ["Learning", "Reading", "Work"])
      await expect(
        page.getByRole("checkbox", { name: capability }),
      ).not.toBeChecked();
    const createSpace = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/v1/projects/${project.id}/spaces`) &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "创建 Space", exact: true }).click();
    const spaceResponse = await createSpace;
    expect(spaceResponse.status()).toBe(201);
    const space = (await spaceResponse.json()) as {
      id: string;
      capabilities: string[];
    };
    expect(space.capabilities).toEqual([]);
    await expect(
      page.getByRole("button", { name: /进入 Space Model Experiment Space/ }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: /进入 Space Model Experiment Space/ })
      .click();
    await expect(page.getByRole("heading", { name: "空间结构" })).toBeVisible();
    await expect(page.getByText("未启用能力", { exact: true })).toBeVisible();
    await page.getByRole("navigation", { name: "面包屑", exact: true })
      .getByRole("button", { name: "返回项目结构", exact: true })
      .click();
    await page.reload();
    await page.getByRole("button", { name: "项目", exact: true }).click();
    await page
      .getByRole("heading", { name: "Protein Design Research", exact: true })
      .locator("..")
      .getByRole("button", { name: "查看结构", exact: true })
      .click();
    await expect(page.getByRole("heading", { name: "项目结构" })).toBeVisible();
    await expect(
      page.getByRole("button", { name: /进入 Space Model Experiment Space/ }),
    ).toBeVisible();

    const persistedSpaces = (await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json()) as { id: string; capabilities: string[] }[];
    expect(persistedSpaces.map(({ id }) => id)).toContain(space.id);
    expect(
      persistedSpaces.find((item) => item.id === space.id)?.capabilities,
    ).toEqual([]);
    const overview = (await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as { recent_sessions: unknown[]; runs: unknown[] };
    expect(overview.recent_sessions).toEqual([]);
    expect(overview.runs).toEqual([]);
    expect(executionRequests).toEqual([]);
    expect(await (await api.get("/api/v1/learning-items")).json()).toEqual(
      learningBefore,
    );
    expect(await (await api.get("/api/v1/work-items")).json()).toEqual(
      workBefore,
    );
  } finally {
    await api.dispose();
  }
});

test("project creation and Learning / Work navigation preserve project stage", async ({
  page,
}) => {
  const api = await controlledApi();
  await openApp(page);
  await expect(
    page.getByRole("heading", { name: "Learning OS" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "新建项目", exact: true })
    .first()
    .click();
  await page.getByLabel("项目名称").fill(`对象模型项目 ${Date.now()}`);
  await page
    .getByLabel("学习或工作目标")
    .fill("掌握 Python Agent 并交付可验收改进");
  const createResponsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/projects") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "创建项目", exact: true }).click();
  const createResponse = await createResponsePromise;
  expect(createResponse.status()).toBe(201);
  const createdProject = (await createResponse.json()) as {
    id: string;
    stage: string;
  };
  expect(createdProject.stage).toBe("learning");

  await expect(
    page.getByRole("heading", { name: "学习概览", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "新建任务", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "项目 Space", exact: true })
    .getByRole("button", { name: "工作 Work" })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "开始工作",
      exact: true,
    }),
  ).toBeVisible();

  const persistedResponse = await api.get(
    `/api/v1/projects/${createdProject.id}`,
  );
  expect(persistedResponse.status()).toBe(200);
  const persistedProject = (await persistedResponse.json()) as {
    stage: string;
  };
  expect(persistedProject.stage).toBe(createdProject.stage);
  await api.delete(`/api/v1/projects/${createdProject.id}`);
  await api.dispose();
});

test("confirmed ability starts a focused Session whose composer draft survives reload", async ({
  page,
}) => {
  const api = await controlledApi();
  const created = await api.post("/api/v1/projects", {
    data: {
      title: `能力 Session ${Date.now()}`,
      goal: "理解函数抽象并将它应用到项目代码",
    },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };

  try {
    const overview = (await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as {
      spaces: { id: string; capabilities: string[] }[];
      graphs: { id: string; active_version_id: string | null }[];
    };
    const learningSpace = overview.spaces.find((space) =>
      space.capabilities.includes("learning"),
    );
    const graph = overview.graphs[0];
    expect(learningSpace).toBeTruthy();
    expect(graph).toBeTruthy();

    const candidateResponse = await api.post(
      `/api/v1/graphs/${graph!.id}/versions`,
      {
        data: {
          base_version_id: null,
          nodes: [
            {
              client_key: "functions",
              node_id: null,
              title: "函数抽象",
              objective: "能够编写并调用带参数和返回值的 Python 函数",
              knowledge_points: ["parameter", "return"],
            },
          ],
          edges: [],
        },
      },
    );
    expect(candidateResponse.ok()).toBeTruthy();
    const candidate = (await candidateResponse.json()) as { id: string };
    const confirmed = await api.post(
      `/api/v1/graph-versions/${candidate.id}/decision`,
      { data: { decision: "confirm", expected_active_version_id: null } },
    );
    expect(confirmed.ok()).toBeTruthy();

    await openApp(page, project.id);
    const activeGraph = await (await api.get(`/api/v1/spaces/${learningSpace!.id}/graph`)).json() as {
      active_version: { id: string; nodes: { node_id: string }[] };
    };
    const activeNode = activeGraph.active_version.nodes[0];
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    const tools = page.locator(".map-node-tools");
    if (await tools.getAttribute("open") === null) await tools.locator(":scope > summary").click();
    await page.locator(".capability-node").filter({hasText: "函数抽象"})
      .getByRole("button", { name: "围绕此能力继续" }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("session")).toBeTruthy();
    const sessionId = new URL(page.url()).searchParams.get("session")!;
    const nodeRoute = new URLSearchParams({
      view: "learning", project: project.id, space: learningSpace!.id,
      tab: "map", version: activeGraph.active_version.id, node: activeNode.node_id, session: sessionId,
    });
    await page.goto(`/?${nodeRoute}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await expect(
      page.getByRole("heading", { name: "函数抽象", exact: true, level: 1 }),
    ).toBeVisible();

    const composer = page.getByLabel("给当前导师留言");
    const draftText = "我理解参数的概念，但还不确定如何设计返回值。";
    await composer.fill(draftText);

    const sessions = (await (
      await api.get(`/api/v1/spaces/${learningSpace!.id}/sessions`)
    ).json()) as { id: string; current_focus: { node_id?: string } }[];
    expect(sessions).toHaveLength(1);
    expect(sessions[0].current_focus.node_id).toBeTruthy();
    await expect.poll(async () => (await (await api.get(
      `/api/v1/sessions/${sessions[0].id}/drafts/message_composer/default`,
    )).json()) as {content: string; revision: number}).toMatchObject({content: draftText, revision: 1});

    await page.reload();
    await expect(page.getByLabel("给当前导师留言")).toHaveValue(draftText);
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("snapshot reading annotations feed an approved Proposal and delivery Task", async ({
  page,
}) => {
  const api = await controlledApi();
  const created = await api.post("/api/v1/projects", {
    data: {
      title: `快照与交付 ${Date.now()}`,
      goal: "阅读项目代码并把发现转成可验收工作",
    },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const source = fileURLToPath(
    new URL("./fixtures/reading-project/", import.meta.url),
  );

  try {
    const imported = await api.post(
      `/api/v1/projects/${project.id}/materials/import`,
      { data: { path: source } },
    );
    expect(imported.ok()).toBeTruthy();
    const material = (await imported.json()) as { id: string };
    const spaces = (await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json()) as { id: string; capabilities: string[] }[];
    const sourceSpace = spaces.find((space) => space.capabilities.includes("learning"))!;
    const deliverySpace = spaces.find((space) => space.capabilities.includes("work"))!;

    await openApp(page, project.id);
    await openSpacePage(page, project.id, sourceSpace.id, "learning", "resources");
    await page.getByRole("button", { name: "tools.py", exact: true }).click();
    await page
      .getByRole("button", { name: "选择第 4 行", exact: true })
      .click();
    await page.getByLabel("标注内容").fill("这段逻辑需要覆盖连续空白输入。");
    await page.getByRole("button", { name: "保存 L4–L4 标注" }).click();
    await expect(
      page.getByText("这段逻辑需要覆盖连续空白输入。"),
    ).toBeVisible();

    await expect(page.getByRole("status")).toContainText("标注已保存");
    await openSpacePage(page, project.id, deliverySpace.id, "work", "work");
    await page.getByLabel("方案标题").fill("验证分词边界");
    await page.getByLabel("目标", { exact: true }).fill("检查空字符串和连续空白的行为");
    await page.getByLabel("验收标准").fill("空字符串返回 0，两个单词返回 2");
    await page.getByLabel("关联阅读材料").selectOption(material.id);
    await page.getByRole("button", { name: "保存 Proposal 草稿" }).click();
    await expect(page.getByText("验证分词边界", { exact: true })).toBeVisible();
    const taskResponsePromise = page.waitForResponse(
      (response) =>
        /\/api\/v1\/proposals\/[^/]+\/decision$/.test(response.url()) &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "确认并创建 Task" }).click();
    const taskResponse = await taskResponsePromise;
    expect(taskResponse.status()).toBe(200);
    expect((await taskResponse.json()).tasks).toHaveLength(1);
    await expect(
      page.getByRole("heading", { name: "验证分词边界", exact: true }),
    ).toBeVisible();

    const overview = (await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as {
      project: { stage: string };
      tasks: { acceptance_criteria: string; space_id: string }[];
      spaces: { id: string; capabilities: string[] }[];
    };
    const workSpace = overview.spaces.find((space) =>
      space.capabilities.includes("work"),
    );
    expect(overview.project.stage).toBe("learning");
    expect(overview.tasks).toHaveLength(1);
    expect(overview.tasks[0].space_id).toBe(workSpace?.id);
    expect(overview.tasks[0].acceptance_criteria).toBe(
      "空字符串返回 0，两个单词返回 2",
    );
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("Work can queue an AI Proposal draft from a learning source Space", async ({
  page,
}) => {
  const api = await controlledApi();
  const projectResponse = await api.post("/api/v1/projects", {
    data: {
      title: `AI 方案入口 ${Date.now()}`,
      goal: "从材料生成待审阅的交付方案",
    },
  });
  expect(projectResponse.ok()).toBeTruthy();
  const project = (await projectResponse.json()) as { id: string };
  const source = fileURLToPath(
    new URL("./fixtures/reading-project/", import.meta.url),
  );
  let runId = "";

  try {
    const imported = await api.post(
      `/api/v1/projects/${project.id}/materials/import`,
      { data: { path: source } },
    );
    expect(imported.ok()).toBeTruthy();
    const material = (await imported.json()) as { id: string };
    const spaces = (await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json()) as { id: string; capabilities: string[] }[];
    const sourceSpace = spaces.find((item) =>
      item.capabilities.includes("learning"),
    );
    const workSpace = spaces.find((item) =>
      item.capabilities.includes("work"),
    );
    expect(sourceSpace).toBeTruthy();
    expect(workSpace).toBeTruthy();

    await openApp(page, project.id);
    await openSpacePage(page, project.id, workSpace!.id, "work", "work");
    await page.getByLabel("AI 方案来源 Space").selectOption(sourceSpace!.id);
    await page.getByLabel("AI 方案关联材料").selectOption(material.id);
    await page.getByLabel("AI 方案目标").fill("检查分词器对空白输入的处理");

    const generationPromise = page.waitForResponse(
      (response) =>
        /\/api\/v1\/projects\/[^/]+\/proposals\/generate$/.test(
          response.url(),
        ) && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "生成 AI 方案草稿" }).click();
    const response = await generationPromise;
    expect(response.status()).toBe(201);
    const run = (await response.json()) as {
      id: string;
      kind: string;
      status: string;
      input_data: Record<string, unknown>;
    };
    runId = run.id;
    expect(run.kind).toBe("proposal");
    expect(run.status).toBe("queued");
    expect(run.input_data).toMatchObject({
      goal: "检查分词器对空白输入的处理",
      material_id: material.id,
      space_id: sourceSpace!.id,
    });
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await openTrackedRun(page);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    await expect(
      page.getByText("AI 方案生成已排队，等待 Worker 处理。"),
    ).toBeVisible();
    await expect(page.getByRole("dialog", { name: "运行详情" }).getByText(run.id.slice(0, 8))).toBeVisible();
  } finally {
    if (runId) await api.post(`/api/v1/runs/${runId}/cancel`);
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("Work reopens the same Coder review and requires review before apply", async ({
  page,
}) => {
  const api = await controlledApi();
  const projectResponse = await api.post("/api/v1/projects", {
    data: {
      title: `重开 Coder 审阅 ${Date.now()}`,
      goal: "保留任务运行和成果审阅历史",
    },
  });
  expect(projectResponse.ok()).toBeTruthy();
  const project = (await projectResponse.json()) as { id: string };
  const source = fileURLToPath(
    new URL("./fixtures/reading-project/", import.meta.url),
  );
  let runId = "";

  try {
    const imported = await api.post(
      `/api/v1/projects/${project.id}/materials/import`,
      { data: { path: source } },
    );
    expect(imported.ok()).toBeTruthy();
    const material = (await imported.json()) as { id: string };
    const spaces = (await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json()) as { id: string; capabilities: string[] }[];
    const sourceSpace = spaces.find((item) =>
      item.capabilities.includes("learning"),
    );
    const workSpace = spaces.find((item) =>
      item.capabilities.includes("work"),
    );
    const proposalResponse = await api.post(
      `/api/v1/projects/${project.id}/proposals`,
      {
        data: {
          space_id: sourceSpace!.id,
          title: "审阅任务",
          goal: "只在隔离副本改动",
          acceptance_criteria: "保留差异、测试和审阅记录",
          material_id: material.id,
        },
      },
    );
    expect(proposalResponse.ok()).toBeTruthy();
    const proposal = (await proposalResponse.json()) as {
      id: string;
      version: number;
    };
    const confirmation = await api.post(
      `/api/v1/proposals/${proposal.id}/decision`,
      {
        data: {
          decision: "confirm",
          expected_version: proposal.version,
          delivery_space_id: workSpace!.id,
        },
      },
    );
    expect(confirmation.ok()).toBeTruthy();
    const task = (await confirmation.json()).tasks[0] as {
      id: string;
      title: string;
    };
    const started = await api.post(`/api/v1/tasks/${task.id}/runs`, {
      data: { permission_level: 0, network_enabled: false },
    });
    expect(started.ok()).toBeTruthy();
    const queuedRun = (await started.json()) as {
      id: string;
      project_id: string;
      task_id: string;
      kind: string;
      status: string;
      input_data: Record<string, unknown>;
      result: Record<string, unknown>;
      permission_level: number;
      cancel_requested: boolean;
      created_at: string;
      updated_at: string;
    };
    runId = queuedRun.id;
    const reviewRun = {
      ...queuedRun,
      status: "awaiting_review",
      result: { test_status: "passed", changed_files: ["tools.py"] },
      approvals: [],
    };
    let runReads = 0;
    const initialOverview = (await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as {
      runs: { id: string; status: string; result: Record<string, unknown> }[];
    };
    const reviewOverview = {
      ...initialOverview,
      runs: initialOverview.runs.map((run) =>
        run.id === runId ? { ...run, ...reviewRun } : run,
      ),
    };
    await page.route(`**/api/v1/projects/${project.id}/overview`, async (route) =>
      route.fulfill({ json: reviewOverview }),
    );
    await page.route(`**/api/v1/runs/${runId}`, async (route) => {
      if (route.request().method() === "GET") {
        runReads += 1;
        await route.fulfill({ json: reviewRun });
      } else {
        await route.continue();
      }
    });
    await page.route(`**/api/v1/runs/${runId}/artifacts`, async (route) => {
      await route.fulfill({
        json: [
          {
            id: "isolated-diff",
            kind: "diff",
            path: "tools.py",
            content: "- return len(value)\n+ return len(value.split())",
          },
          {
            id: "isolated-report",
            kind: "test_report",
            path: null,
            content: '{"status":"passed","tests":2}',
          },
        ],
      });
    });
    await page.route(`**/api/v1/runs/${runId}/events**`, async (route) => {
      await route.fulfill({ status: 200, contentType: "text/event-stream", body: ": done\n\n" });
    });

    await openApp(page, project.id);
    await openSpacePage(page, project.id, workSpace!.id, "work", "work");
    const taskCard = page
      .locator(".work-object")
      .filter({ has: page.getByRole("button", { name: "查看运行差异" }) });
    await expect(taskCard.getByRole("heading", { name: task.title })).toBeVisible();
    await expect(
      page.getByText(
        "Codex 尚未通过当前原生沙箱执行验证，执行入口保持停用。你仍可查看任务和重开已有运行记录。",
      ),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "验收并应用", exact: true }),
    ).toHaveCount(0);
    await page.getByRole("button", { name: "查看运行差异" }).click();
    const reviewCheckbox = page.getByLabel("我已检查差异与验收标准");
    const applyButton = page.getByRole("button", { name: "验收并应用成果" });
    await expect(reviewCheckbox).not.toBeChecked();
    await expect(applyButton).toBeDisabled();
    await expect(page.getByText("test_report", { exact: true })).toBeVisible();
    await reviewCheckbox.check();
    await expect(applyButton).toBeEnabled();
    await page.getByRole("button", { name: "关闭运行详情" }).click();

    const readsBeforeReload = runReads;
    await page.reload();
    await page.getByRole("button", { name: "查看运行差异" }).click();
    await expect(page.getByText("+ return len(value.split())")).toBeVisible();
    await expect.poll(() => runReads).toBeGreaterThan(readsBeforeReload);
    const finalOverview = (await (
      await api.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as { runs: { id: string }[] };
    expect(finalOverview.runs.filter((run) => run.id === runId)).toHaveLength(1);
  } finally {
    if (runId) await api.post(`/api/v1/runs/${runId}/cancel`);
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("settings keep the provider key masked and show configurable budgets", async ({
  page,
}) => {
  await openApp(page);
  await page.getByRole("button", { name: "设置与用量" }).click();
  await expect(page.getByRole("heading", { name: "历史与运行记录" })).toBeVisible();
  await page.getByRole("tab", { name: "模型与 API", exact: true }).click();
  await expect(page.getByLabel("DeepSeek API Key")).toHaveAttribute(
    "type",
    "password",
  );
  await expect(page.getByLabel("每日 Token 上限")).toBeVisible();
  await expect(page.getByLabel("价格生效日期")).toBeVisible();
  await expect(page.getByRole("heading", { name: "本机执行环境" })).not.toBeVisible();
  await page.getByRole("tab", { name: "执行环境", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "本机执行环境" }),
  ).toBeVisible();
  await page.getByRole("tab", { name: "通用偏好", exact: true }).click();
  await expect(page.getByRole("heading", { name: "通用偏好" })).toBeVisible();
});
