import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

async function openMapNodeTools(page: Page) {
  const tools = page.locator(".map-node-tools");
  await expect(tools.locator(":scope > summary")).toBeVisible();
  if (await tools.getAttribute("open") === null) await tools.locator(":scope > summary").click();
}
async function openTrackedRun(page: Page) {
  const menu = page.getByLabel("运行入口", {exact: true}).locator(":scope > details");
  if (await menu.getAttribute("open") === null) await menu.locator("summary").click();
  await menu.locator(".run-tray-list > button").first().click();
}
async function showNodePractice(page: Page) {
  await page.getByRole("button", {name: /^(动手练习|生成 \/ 选择练习)$/}).click();
}

async function setNodeLayout(page: Page, label: string) {
  await page.getByRole("button", {name: "布局", exact: true}).click();
  await page.getByRole("button", {name: label, exact: true}).click();
}


type TestNode = {
  node_id: string;
  node_revision_id: string;
  title: string;
};

async function createLearningProject(request: APIRequestContext) {
  const created = await request.post("/api/v1/projects", {
    data: {
      title: `上下文能力验收 ${Date.now()}`,
      goal: "理解 Python 函数和集合，并在代码中应用",
    },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const overviewResponse = await request.get(
    `/api/v1/projects/${project.id}/overview`,
  );
  expect(overviewResponse.ok()).toBeTruthy();
  const overview = (await overviewResponse.json()) as {
    spaces: { id: string; name: string; capabilities: string[] }[];
    graphs: { id: string; active_version_id: string | null }[];
  };
  const space = overview.spaces.find((item) =>
    item.capabilities.includes("learning"),
  );
  const graph = overview.graphs[0];
  expect(space).toBeTruthy();
  expect(graph).toBeTruthy();

  const candidateResponse = await request.post(
    `/api/v1/graphs/${graph!.id}/versions`,
    {
      data: {
        base_version_id: graph!.active_version_id,
        nodes: [
          {
            client_key: "functions",
            node_id: null,
            title: "函数与边界",
            objective: "能够编写带参数与返回值的 Python 函数",
            knowledge_points: ["参数", "返回值", "边界情况"],
          },
          {
            client_key: "collections",
            node_id: null,
            title: "列表与字典",
            objective: "能够选择合适的数据结构组织信息",
            knowledge_points: ["列表", "字典"],
          },
        ],
        edges: [],
      },
    },
  );
  expect(candidateResponse.ok()).toBeTruthy();
  const candidate = (await candidateResponse.json()) as { id: string };
  const decision = await request.post(
    `/api/v1/graph-versions/${candidate.id}/decision`,
    { data: { decision: "confirm", expected_active_version_id: null } },
  );
  expect(decision.ok()).toBeTruthy();

  const graphResponse = await request.get(`/api/v1/spaces/${space!.id}/graph`);
  expect(graphResponse.ok()).toBeTruthy();
  const detail = (await graphResponse.json()) as {
    active_version: { id: string; nodes: TestNode[] };
  };
  return {
    project,
    space: space!,
    version: detail.active_version,
  };
}

async function createFocusedSession(
  request: APIRequestContext,
  spaceId: string,
  versionId: string,
  node: TestNode,
  title: string,
) {
  const response = await request.post(`/api/v1/spaces/${spaceId}/sessions`, {
    data: {
      title,
      focus: {
        kind: "node",
        graph_version_id: versionId,
        node_id: node.node_id,
        node_revision_id: node.node_revision_id,
      },
    },
  });
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as {
    session: { id: string; title: string };
  };
}

async function openFocusedTutor(page: Page, request: APIRequestContext) {
  const context = await createLearningProject(request);
  const node = context.version.nodes[0];
  const theme = await createFocusedSession(request, context.space.id, context.version.id, node, "节点草稿保护");
  const route = new URLSearchParams({
    view: "learning", project: context.project.id, space: context.space.id,
    tab: "map", version: context.version.id, node: node.node_id, session: theme.session.id,
  });
  await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
  const composer = page.getByLabel("给当前导师留言", {exact: true});
  await expect(composer).toBeEditable();
  return {...context, sessionId: theme.session.id, composer};
}

test("节点导师迟到的保存响应不能取消较新草稿的持久化", async ({page, request}) => {
  const {project, sessionId, composer} = await openFocusedTutor(page, request);
  const draftUrl = `/api/v1/sessions/${sessionId}/drafts/message_composer/default`;
  const first = "第一份节点草稿";
  const latest = "等待保存时继续写下的新内容";
  let firstSaved = false;
  let releaseFirst = () => {};
  const heldResponse = new Promise<void>(resolve => {releaseFirst = resolve;});
  await page.route(`**${draftUrl}`, async route => {
    if (route.request().method() === "PUT" && route.request().postDataJSON().content === first) {
      const response = await route.fetch();
      firstSaved = true;
      await heldResponse;
      await route.fulfill({response});
    } else await route.continue();
  });
  try {
    await page.clock.install({time: new Date("2026-10-23T00:00:00Z")});
    await page.clock.pauseAt(new Date("2026-10-23T00:00:01Z"));
    await composer.fill(first);
    await page.clock.runFor(650);
    await expect.poll(() => firstSaved).toBe(true);
    await composer.fill(latest);
    const firstAck = page.waitForResponse(response => response.url().endsWith(draftUrl)
      && response.request().method() === "PUT"
      && response.request().postDataJSON().content === first);
    releaseFirst();
    await firstAck;
    await expect.poll(async () => {
      await page.clock.runFor(700);
      return (await (await request.get(draftUrl)).json()).content;
    }).toBe(latest);
    await expect(page.getByText("草稿会保存在当前 Session", {exact: true})).toBeVisible();
    await page.reload();
    await expect(page.getByLabel("给当前导师留言", {exact: true})).toHaveValue(latest);
  } finally {
    releaseFirst();
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("重叠节点保存仍有请求等待确认时阻止退出，保存完成后可退出", async ({page, request}) => {
  const {project, sessionId, composer} = await openFocusedTutor(page, request);
  const draftUrl = `/api/v1/sessions/${sessionId}/drafts/message_composer/default`;
  const first = "尚未收到确认的节点草稿";
  const latest = "并发保存的较新节点草稿";
  let firstSaved = false;
  let shutdowns = 0;
  let releaseFirst = () => {};
  const dialogs: string[] = [];
  const heldResponse = new Promise<void>(resolve => {releaseFirst = resolve;});
  page.on("dialog", async dialog => {
    dialogs.push(dialog.message());
    await dialog.dismiss();
  });
  await page.route("**/api/v1/runtime/lifecycle", route => route.fulfill({
    json: {managed: true, closing: false, pending_runs: 0},
  }));
  await page.route("**/api/v1/runtime/shutdown", route => {
    shutdowns++;
    return route.fulfill({status: 202, json: {status: "stopping"}});
  });
  await page.route(`**${draftUrl}`, async route => {
    if (route.request().method() === "PUT" && route.request().postDataJSON().content === first) {
      const response = await route.fetch();
      firstSaved = true;
      await heldResponse;
      await route.fulfill({response});
    } else await route.continue();
  });
  try {
    await page.clock.install({time: new Date("2026-10-23T00:00:00Z")});
    await page.clock.pauseAt(new Date("2026-10-23T00:00:01Z"));
    await composer.fill(first);
    await page.clock.runFor(650);
    await expect.poll(() => firstSaved).toBe(true);
    await composer.fill(latest);
    const conflictingSave = page.waitForResponse(response => response.url().endsWith(draftUrl)
      && response.request().method() === "PUT"
      && response.request().postDataJSON().content === latest);
    await page.clock.runFor(700);
    expect((await conflictingSave).status()).toBe(409);
    await expect(page.getByRole("alert")).toBeVisible();
    const exit = page.getByRole("button", {name: "退出 Learning OS", exact: true});
    await exit.click();
    expect(dialogs).toEqual([]);
    expect(shutdowns).toBe(0);
    await expect(composer).toHaveValue(latest);
    const firstAck = page.waitForResponse(response => response.url().endsWith(draftUrl)
      && response.request().method() === "PUT"
      && response.request().postDataJSON().content === first);
    releaseFirst();
    await firstAck;
    await expect.poll(async () => {
      await page.clock.runFor(700);
      return (await (await request.get(draftUrl)).json()).content;
    }).toBe(latest);
    await expect(page.getByText("草稿会保存在当前 Session", {exact: true})).toBeVisible();
    await exit.click();
    await expect.poll(() => shutdowns).toBe(1);
    expect(dialogs).toEqual([]);
  } finally {
    releaseFirst();
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("节点草稿保存失败时取消退出保留输入，明确确认才提交停机", async ({page, request}) => {
  const {project, sessionId, composer} = await openFocusedTutor(page, request);
  const draftUrl = `/api/v1/sessions/${sessionId}/drafts/message_composer/default`;
  const text = "保存失败也不能静默丢失的节点草稿";
  let shutdowns = 0;
  let allowExit = false;
  const dialogs: string[] = [];
  await page.route("**/api/v1/runtime/lifecycle", route => route.fulfill({
    json: {managed: true, closing: false, pending_runs: 0},
  }));
  await page.route("**/api/v1/runtime/shutdown", route => {
    shutdowns++;
    return route.fulfill({status: 202, json: {status: "stopping"}});
  });
  await page.route(`**${draftUrl}`, route => route.request().method() === "PUT"
    ? route.fulfill({status: 503, json: {error: {code: "TEST_SAVE_FAILED", message: "节点草稿保存失败测试"}}})
    : route.continue());
  page.on("dialog", async dialog => {
    dialogs.push(dialog.message());
    if (allowExit) await dialog.accept();
    else await dialog.dismiss();
  });
  try {
    await composer.fill(text);
    await expect(page.getByRole("alert")).toContainText("节点草稿保存失败测试");
    const exit = page.getByRole("button", {name: "退出 Learning OS", exact: true});
    await exit.click();
    await expect.poll(() => dialogs.length).toBe(1);
    expect(dialogs[0]).toContain("节点讨论草稿尚未保存");
    expect(shutdowns).toBe(0);
    await expect(composer).toHaveValue(text);
    allowExit = true;
    await exit.click();
    await expect.poll(() => shutdowns).toBe(1);
    await expect(page.getByText("正在退出 Learning OS…", {exact: true})).toBeVisible();
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("ability focus creates a learning Session and exposes its linked coding practice", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  const practiceResponse = await request.post(
    `/api/v1/spaces/${space.id}/practices`,
    {
      data: {
        type: "coding",
        title: "函数边界小练习",
        instructions: "实现加法函数并考虑零值输入。",
        node_id: node.node_id,
        node_revision_id: node.node_revision_id,
        coding_config: {
          language: "python",
          starter_code: "def add(a, b):\n    pass",
          solution: "def add(a, b):\n    return a + b",
          test_code: "",
        },
      },
    },
  );
  expect(practiceResponse.ok()).toBeTruthy();

  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await openMapNodeTools(page);
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "围绕此能力继续" }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("session")).toBeTruthy();
    const focusedSessionId = new URL(page.url()).searchParams.get("session")!;
    const nodeRoute = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: focusedSessionId,
    });
    await page.goto(`/?${nodeRoute}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);


    await expect(page.getByRole("region", { name: `${node.title} · 节点导师讨论` })).toBeVisible();
    await expect(page.getByLabel("给当前导师留言")).toBeEnabled();
    const sessionsResponse = await request.get(
      `/api/v1/spaces/${space.id}/sessions`,
    );
    const sessions = (await sessionsResponse.json()) as {
      current_focus: { kind: string; node_id?: string };
    }[];
    expect(sessions).toHaveLength(1);
    expect(sessions[0].current_focus).toMatchObject({
      kind: "node",
      node_id: node.node_id,
    });

    await showNodePractice(page);
    const practiceCard = page.getByRole("button", {
      name: "函数边界小练习",
      exact: true,
    });
    await expect(practiceCard).toBeVisible();
    await practiceCard.click();
    await expect(page.getByLabel("Python 代码")).toHaveValue(
      "def add(a, b):\n    pass",
    );
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("confirmed map node opens node learning with exercises and one node-bound Session", async ({
  page,
  request,
}, testInfo) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  const practiceResponse = await request.post(
    `/api/v1/spaces/${space.id}/practices`,
    {
      data: {
        type: "coding",
        title: "节点学习配套练习",
        instructions: "为函数补充边界处理。",
        node_id: node.node_id,
        node_revision_id: node.node_revision_id,
        coding_config: {
          language: "python",
          starter_code: "def add(a, b):\n    pass",
          solution: "def add(a, b):\n    return a + b",
          test_code: "",
        },
      },
    },
  );
  expect(practiceResponse.ok()).toBeTruthy();

  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await openMapNodeTools(page);
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await openMapNodeTools(page);
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();
    await page.getByRole("button", {name: "开始讨论", exact: true}).click();
    await expect(page.getByLabel("给当前导师留言")).toBeEnabled();

    // The node view renders graph-version node facts, not roadmap shapes.
    await expect(
      page.getByRole("heading", { name: node.title, exact: true }),
    ).toBeVisible();
    await page.getByRole("button", {name: "目标与笔记", exact: true}).click();
    await expect(page.locator(".node-objective")).toContainText(
      "能够编写带参数与返回值的 Python 函数",
    );
    await expect(page.locator(".tag-list")).toContainText("参数");

    // The Session focus is the node, not the current Space.
    await showNodePractice(page);
    await expect(
      page.getByRole("button", { name: "节点学习配套练习" }),
    ).toBeVisible();

    const sessionsResponse = await request.get(
      `/api/v1/spaces/${space.id}/sessions`,
    );
    const sessions = (await sessionsResponse.json()) as {
      id: string;
      current_focus: {
        kind: string;
        node_id?: string;
        node_revision_id?: string;
        graph_version_id?: string;
      };
    }[];
    expect(sessions).toHaveLength(1);
    const reusedSessionId = sessions[0].id;
    expect(sessions[0].current_focus).toMatchObject({
      kind: "node",
      node_id: node.node_id,
      node_revision_id: node.node_revision_id,
      graph_version_id: version.id,
    });

    // Reopening the same node reuses that Session instead of creating another.
    await page.screenshot({
      path: testInfo.outputPath("node-learning.png"),
      fullPage: true,
    });
    await page.getByRole("button", { name: "返回学习地图" }).click();
    const reuseRoute = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: reusedSessionId,
    });
    await page.goto(`/?${reuseRoute}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await expect(page.getByLabel("给当前导师留言")).toBeEnabled();
    const reopened = (await (
      await request.get(`/api/v1/spaces/${space.id}/sessions`)
    ).json()) as unknown[];
    expect(reopened).toHaveLength(1);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("U5-A node resources persist by stable node, collapse without losing Tutor state, and use a sandboxed frame", async ({page, request}) => {
  const {project, space, version} = await createLearningProject(request);
  const node = version.nodes[0];
  const session = await createFocusedSession(request, space.id, version.id, node, "资料与 Tutor");
  const savedUrl = "https://learning-resource.test/guide";
  await page.route(savedUrl, route => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<main>isolated learning resource</main>",
  }));
  const directApi = await controlledApi();
  try {
    await openApp(page, project.id);
    await page.evaluate(nodeId => localStorage.removeItem(`learning-os-node-resource-layout:${nodeId}`), node.node_id);
    const route = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.session.id,
    });
    await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await page.getByRole("button", {name: "资料 / 视频", exact: true}).click();
    await expect(page.getByRole("region", {name: "节点学习资料", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "切换资料 / 管理", exact: true}).click();
    await page.getByLabel("网页 URL", {exact: true}).fill(savedUrl);
    await page.getByLabel("显示名称（可选）", {exact: true}).fill("函数参考");
    await page.getByRole("button", {name: "保存链接", exact: true}).click();

    const resource = page.getByTitle("学习资料：函数参考");
    await expect(resource).toBeVisible();
    await expect(resource).toHaveAttribute("sandbox", "allow-scripts");
    await expect(resource).toHaveAttribute("referrerpolicy", "no-referrer");
    await expect(page.getByRole("link", {name: "外部浏览器打开 ↗", exact: true})).toHaveAttribute("rel", "noopener noreferrer");
    await setNodeLayout(page, "上下分屏");
    const separator = page.getByRole("separator", {name: "调整学习区域与导师的比例"});
    await expect(separator).toHaveAttribute("aria-orientation", "horizontal");
    const before = Number(await separator.getAttribute("aria-valuenow"));
    await separator.press("ArrowDown");
    await expect(separator).toHaveAttribute("aria-valuenow", String(before + 5));

    const tutorEditor = page.getByLabel("给当前导师留言", {exact: true});
    await tutorEditor.fill("折叠资料后仍要保留的 Tutor 草稿");
    await setNodeLayout(page, "仅看 Tutor");
    await expect(tutorEditor).toHaveValue("折叠资料后仍要保留的 Tutor 草稿");
    await expect(resource).toBeHidden();
    await setNodeLayout(page, "恢复默认");
    await expect(separator).toHaveAttribute("aria-orientation", "vertical");
    await expect(page.locator(".node-resource-viewer-heading strong")).toHaveText("函数参考");
    await expect.poll(async () => {
      const response = await request.get(`/api/v1/sessions/${session.session.id}/drafts/message_composer/default`);
      if (!response.ok()) return "";
      return ((await response.json()) as {content: string}).content;
    }).toBe("折叠资料后仍要保留的 Tutor 草稿");
    await page.reload();
    await expect(page.getByRole("region", {name: "节点学习资料", exact: true})).toBeVisible();
    await expect(separator).toHaveAttribute("aria-orientation", "vertical");
    await page.getByRole("button", {name: "查看链接：函数参考", exact: true}).click();
    await expect(page.getByTitle("学习资料：函数参考")).toBeVisible();
    await expect(page.getByLabel("给当前导师留言", {exact: true})).toHaveValue("折叠资料后仍要保留的 Tutor 草稿");
    await setNodeLayout(page, "左右分屏");
    await page.setViewportSize({width: 390, height: 844});
    await expect(page.getByRole("separator", {name: "调整学习区域与导师的比例"})).toBeHidden();
    await expect(page.getByRole("button", {name: "Tutor 面板", exact: true})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.setViewportSize({width: 1440, height: 900});
    await expect(page.getByRole("separator", {name: "调整学习区域与导师的比例"})).toHaveAttribute("aria-orientation", "vertical");

    const api = await request.get(`/api/v1/nodes/${node.node_id}/resources`);
    expect(api.ok()).toBeTruthy();
    expect(await api.json()).toMatchObject([{node_id: node.node_id, title: "函数参考", url: savedUrl, revision: 1}]);
  } finally {
    await directApi.delete(`/api/v1/projects/${project.id}`);
    await directApi.dispose();
  }
});

test("U5-B 20-turn timeline uses message IDs for hover preview and history navigation", async ({page, request}) => {
  const {project, space, version} = await createLearningProject(request);
  const node = version.nodes[0];
  const session = await createFocusedSession(request, space.id, version.id, node, "20 轮时间轴");
  const messages = timelineMessages(session.session.id, 20);
  await page.route(`**/api/v1/sessions/${session.session.id}/messages`, route => route.request().method() === "GET"
    ? route.fulfill({json: messages}) : route.continue());
  try {
    await openApp(page, project.id);
    const route = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.session.id,
    });
    await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const ticks = page.locator(".conversation-timeline-tick");
    await expect(ticks).toHaveCount(20);
    await ticks.nth(10).scrollIntoViewIfNeeded();
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    await ticks.nth(10).hover();
    await expect(page.getByRole("tooltip")).toContainText("第 11 轮的具体问题");
    await ticks.nth(10).click();
    const target = page.locator(`[data-message-id="timeline-user-11"]`);
    await expect(target).toBeVisible();
    await expect.poll(async () => page.locator(".domain-messages").evaluate(element => element.scrollTop)).toBeGreaterThan(0);
    await page.getByRole("button", {name: "回到最新对话"}).click();
    await expect.poll(async () => page.locator(".domain-messages").evaluate(element => element.scrollTop + element.clientHeight - element.scrollHeight))
      .toBeGreaterThanOrEqual(-2);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("U5-B long timeline compresses 120 turns and lets the reader choose a stable message ID", async ({page, request}) => {
  test.setTimeout(60000);
  const {project, space, version} = await createLearningProject(request);
  const node = version.nodes[0];
  const session = await createFocusedSession(request, space.id, version.id, node, "长对话时间轴");
  const messages = timelineMessages(session.session.id, 120);
  await page.route(`**/api/v1/sessions/${session.session.id}/messages`, route => route.request().method() === "GET"
    ? route.fulfill({json: messages}) : route.continue());
  try {
    await openApp(page, project.id);
    const route = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: session.session.id,
    });
    await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const ticks = page.locator(".conversation-timeline-tick");
    await expect(ticks).toHaveCount(40);
    const group = ticks.nth(10);
    await group.click();
    const choices = page.locator(".conversation-timeline-choices");
    await expect(choices).toBeVisible();
    const questionChoice = choices.locator("button").filter({hasText: "第 31 轮"});
    await questionChoice.click();
    await expect(page.locator('[data-message-id="timeline-user-31"]')).toBeVisible();
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

function timelineMessages(sessionId: string, turns: number) {
  const stamp = new Date().toISOString();
  return Array.from({length: turns}, (_, index) => {
    const ordinal = index + 1;
    return [
      {id: `timeline-user-${ordinal}`, session_id: sessionId, seq: ordinal * 2 - 1, role: "user", content: `第 ${ordinal} 轮的具体问题：请解释这个概念的边界与可复用方法。`, created_at: stamp, updated_at: stamp},
      {id: `timeline-assistant-${ordinal}`, session_id: sessionId, seq: ordinal * 2, role: "assistant", content: `第 ${ordinal} 轮的回答。\n\n这里补充一段内容，让消息区域可以滚动定位并保持长对话高度。`, created_at: stamp, updated_at: stamp},
    ];
  }).flat();
}

test("R1 reports graph generation as queued until a candidate is actually saved", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/v1/projects", {
    data: {
      title: `地图生成状态 ${Date.now()}`,
      goal: "验证能力地图生成状态",
    },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  try {
    const overview = (await (await request.get(
      `/api/v1/projects/${project.id}/overview`,
    )).json()) as {
      spaces: { id: string; capabilities: string[] }[];
    };
    const learningSpace = overview.spaces.find((item) =>
      item.capabilities.includes("learning"),
    );
    expect(learningSpace).toBeTruthy();

    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await page.getByRole("button", {name: "路线共创", exact: true}).click();
    const planner = page.getByRole("region", { name: "路线共创", exact: true });
    await planner.getByLabel("路线讨论输入", {exact: true}).fill("能够解释 Python 函数边界");
    await planner.getByRole("button", {name: "发送", exact: true}).click();
    await expect(planner.getByRole("status").filter({hasText: "AI 任务已排队"})).toBeVisible();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await openTrackedRun(page);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toContainText(
      "候选地图生成已排队",
    );
    await expect(planner.getByLabel("候选目标", {exact: true})).toHaveCount(0);

    const graph = await (
      await request.get(`/api/v1/spaces/${learningSpace!.id}/graph`)
    ).json();
    expect(graph.active_version).toBeNull();
    expect(graph.versions).toEqual([]);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("Session history renders safe Markdown and keeps node contexts separate", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const firstNode = version.nodes[0];
  const secondNode = version.nodes[1];
  const first = await createFocusedSession(
    request,
    space.id,
    version.id,
    firstNode,
    "函数节点历史",
  );
  const second = await createFocusedSession(
    request,
    space.id,
    version.id,
    secondNode,
    "集合节点历史",
  );
  const answer = [
    "## 当前例子\n\n理解 **输入与输出**。\n\n- 参数是输入\n- 返回值是输出\n\n```python\ndef add(a, b):\n    return a + b\n```\n\n| 项目 | 含义 |\n| --- | --- |\n| 参数 | 输入 |\n\n行内公式 $x^2$。\n\n$$\nf(x)=x+1\n$$\n\n<script>window.__unsafeMarkdown=true</script>",
    "[不安全链接](javascript:alert(1))",
    "[混合大小写协议](JaVaScRiPt:marker)",
    "[实体编码协议](java&#x73;cript&#58;marker)",
    "[数据协议](DaTa&#58;text/plain,marker)",
    "[百分号编码冒号](javascript%3Amarker)",
    "![远程图片](https://example.invalid/tracker.png)",
  ].join("\n\n");
  const remoteImages: string[] = [];
  await page.route("https://example.invalid/tracker.png", async (route) => {
    remoteImages.push(route.request().url());
    await route.abort();
  });

  await page.route("**/api/v1/sessions/*/messages", async (route) => {
    const sessionId = new URL(route.request().url()).pathname.split("/").at(-2);
    if (route.request().method() !== "GET") {
      await route.continue();
      return;
    }
    if (sessionId === second.session.id) {
      await route.fulfill({ json: [] });
      return;
    }
    if (sessionId !== first.session.id) {
      await route.continue();
      return;
    }
    await route.fulfill({
      json: [
        {
          id: "markdown-user",
          session_id: first.session.id,
          seq: 1,
          role: "user",
          content: "?",
          created_at: "2026-10-10T00:00:00Z",
        },
        {
          id: "markdown-answer",
          session_id: first.session.id,
          seq: 2,
          role: "assistant",
          content: answer,
          created_at: "2026-10-10T00:00:01Z",
        },
      ],
    });
  });

  try {
    await openApp(page, project.id);
    const openSession = async (node: TestNode, sessionId: string) => {
      const route = new URLSearchParams({
        view: "learning", project: project.id, space: space.id,
        tab: "map", version: version.id, node: node.node_id, session: sessionId,
      });
      await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    };
    await openSession(firstNode, first.session.id);
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toBeVisible();
    await expect(
      page.locator(".message-assistant .markdown-body strong"),
    ).toHaveText("输入与输出");
    await expect(page.locator(".message-assistant pre code")).toContainText(
      "return a + b",
    );
    await expect(page.locator(".message-assistant table")).toContainText(
      "参数",
    );
    await expect(page.locator(".message-assistant .katex")).toHaveCount(2);
    await expect(
      page.locator(".message-assistant .markdown-image"),
    ).toContainText("远程图片");
    await expect(
      page.locator('.message-assistant a[href^="javascript:"]'),
    ).toHaveCount(0);
    for (const label of ["混合大小写协议", "实体编码协议", "数据协议"]) {
      await expect(page.getByText(label, {exact: true})).toBeVisible();
      await expect(page.getByRole("link", {name: label, exact: true})).toHaveCount(0);
    }
    const encoded = page.getByText("百分号编码冒号", {exact: true});
    await expect(encoded).toBeVisible();
    expect(await encoded.evaluate(element => !(element instanceof HTMLAnchorElement) ||
      new URL(element.href).origin === location.origin)).toBe(true);
    await expect(page.locator(".message-assistant img")).toHaveCount(0);
    expect(remoteImages).toEqual([]);
    await expect(page.locator(".message-assistant script")).toHaveCount(0);
    expect(
      await page.evaluate(
        () =>
          (window as unknown as { __unsafeMarkdown?: boolean })
            .__unsafeMarkdown,
      ),
    ).toBeUndefined();

    // Node history opens its Tutor; use the retained local Session list to
    // choose another history item rather than expecting that list inside Tutor.
    await openSession(secondNode, second.session.id);
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toHaveCount(0);
    await expect(page.locator(".session-context strong")).toContainText(
      secondNode.title,
    );
    await openSession(firstNode, first.session.id);
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toHaveCount(1);

    await page.setViewportSize({ width: 390, height: 844 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      ),
    ).toBe(false);
    await page.screenshot({
      path: "artifacts/v03-domain-session-mobile.png",
      fullPage: true,
    });
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("mastery scope selector separates general state from the Project state", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  const generalScope = "general";
  const projectScope = `project:${project.id}`;

  const reported = await request.patch(
    `/api/v1/nodes/${node.node_id}/mastery`,
    {
      data: {
        node_revision_id: node.node_revision_id,
        level: "understood",
        notes: "",
        expected_revision: 0,
        scope: projectScope,
      },
    },
  );
  expect(reported.ok()).toBeTruthy();
  expect(((await reported.json()) as { scope: string }).scope).toBe(
    projectScope,
  );

  const readAt = async (scope: string) => {
    const response = await request.get(
      `/api/v1/nodes/${node.node_id}/mastery?node_revision_id=${node.node_revision_id}&scope=${encodeURIComponent(scope)}`,
    );
    expect(response.ok()).toBeTruthy();
    return (await response.json()) as {
      scope: string;
      state: { level: string; revision: number };
    };
  };
  expect(await readAt(projectScope)).toMatchObject({
    scope: projectScope,
    state: { level: "understood", revision: 1 },
  });

  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();

    await openMapNodeTools(page);

    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    const scopeSelect = nodeCard.getByLabel("状态范围");
    const masterySelect = nodeCard.getByLabel("我的掌握度");
    await expect(scopeSelect).toHaveValue(projectScope);
    await expect(masterySelect).toHaveValue("understood");

    // Switching the range loads the general state instead of the Project state.
    const graphRefresh = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/v1/spaces/${space.id}/graph`) &&
        response.request().method() === "GET",
    );
    await scopeSelect.selectOption(generalScope);
    await expect(masterySelect).toHaveValue("unknown");
    // Background map reads return the Project summary, which must not replace
    // the state explicitly selected by the user. Wait for its rendered response.
    await graphRefresh;
    await page.evaluate(
      () =>
        new Promise<void>((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    );
    await expect(scopeSelect).toHaveValue(generalScope);
    await expect(masterySelect).toHaveValue("unknown");
    expect(await readAt(projectScope)).toMatchObject({
      scope: projectScope,
      state: { level: "understood", revision: 1 },
    });

    // A general write creates the general row and never changes the Project row.
    await masterySelect.selectOption("applied");
    await expect
      .poll(async () => (await readAt(generalScope)).state.level)
      .toBe("applied");
    expect(await readAt(generalScope)).toMatchObject({
      scope: generalScope,
      state: { revision: 1 },
    });
    expect(await readAt(projectScope)).toMatchObject({
      scope: projectScope,
      state: { level: "understood", revision: 1 },
    });

    // Reopening the map defaults back to the Project range and keeps both states.
    await openApp(page, project.id);
    await page.reload();
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await openMapNodeTools(page);
    const reopened = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await expect(reopened.getByLabel("状态范围")).toHaveValue(projectScope);
    await expect(reopened.getByLabel("我的掌握度")).toHaveValue("understood");
    expect(await readAt(generalScope)).toMatchObject({
      scope: generalScope,
      state: { level: "applied", revision: 1 },
    });
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("saved Python practice keeps its node binding after manual creation UI removal", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await openMapNodeTools(page);
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await openMapNodeTools(page);
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();

    // Node-generated exercises are the creation path; previously saved Python
    // exercises retain their exact node binding and remain accessible.
    await showNodePractice(page);
    const nodePanel = page.locator(".node-practice");
    await expect(nodePanel).toBeVisible();
    await expect(
      nodePanel.getByText("当前节点还没有关联练习。", {exact: false}),
    ).toBeVisible();
    await expect(nodePanel.getByRole("button", { name: "Python 测试工具", exact: true })).toHaveCount(0);
    const saved = await request.post(`/api/v1/spaces/${space.id}/practices`, {data: {
      title: "节点内函数小练习", instructions: "实现一个带返回值的函数", type: "coding",
      node_id: node.node_id, node_revision_id: node.node_revision_id,
      coding_config: {language: "python", starter_code: "def solve(value):\n    pass\n", solution: "def solve(value):\n    return value\n", test_code: "import unittest"},
    }});
    expect(saved.status()).toBe(201);

    // The created practice must carry the node binding in the server response.
    await expect
      .poll(
        async () => {
          const response = await request.get(
            `/api/v1/spaces/${space.id}/overview`,
          );
          const overview = (await response.json()) as {
            practices: {
              title: string;
              node_id: string | null;
              node_revision_id: string | null;
            }[];
          };
          return overview.practices.find(
            (item) => item.title === "节点内函数小练习",
          );
        },
        { message: "创建的练习必须绑定当前节点" },
      )
      .toMatchObject({
        node_id: node.node_id,
        node_revision_id: node.node_revision_id,
      });

    // Returning to the node shows the practice inside its panel.
    await page.getByRole("button", { name: "返回学习地图", exact: true }).click();
    await page.reload();
    await openMapNodeTools(page);
    const reopenedCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await reopenedCard.getByRole("button", { name: "进入节点学习" }).click();
    await showNodePractice(page);
    await expect(
      page
        .locator(".node-practice")
        .getByRole("button", { name: "节点内函数小练习", exact: true }),
    ).toBeVisible();
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("节点导师发送后清空已发送草稿，重开仍可继续同一 Session", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "学习地图", exact: true }).click();
    await openMapNodeTools(page);
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await openMapNodeTools(page);
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();
    await page.getByRole("button", { name: "开始讨论", exact: true }).click();
    await expect(page.getByLabel("给当前导师留言")).toBeEnabled();
    const currentSessions = await (await request.get(`/api/v1/spaces/${space.id}/sessions`)).json() as {id: string}[];
    expect(currentSessions).toHaveLength(1);
    const createdSessionId = currentSessions[0].id;
    const reopened = new URL(page.url());
    reopened.searchParams.set("session", createdSessionId);
    const nodeSessionUrl = reopened.href;

    const composer = page.getByLabel("给当前导师留言");
    const question = "返回值为什么会影响调用方的下一步？";
    const draftUrl = `/api/v1/sessions/${createdSessionId}/drafts/message_composer/default`;
    await composer.fill(question);
    await expect.poll(async () => (await (await request.get(draftUrl)).json()).content).toBe(question);
    await page.route("**/api/v1/runs/*/events**", (route) =>
      route.fulfill({ status: 503, body: "temporary event interruption" }),
    );
    const sendResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/sessions/") &&
        response.url().endsWith("/messages") &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "发送", exact: true }).click();
    const sent = (await (await sendResponse).json()) as { run: { id: string } };
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await openTrackedRun(page);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    const reconnect = page.getByRole("button", { name: "重连事件" });
    await expect(reconnect).toBeVisible();
    await reconnect.click();
    await expect(reconnect).toBeVisible();
    await page.getByRole("button", { name: "取消运行" }).click();
    await expect
      .poll(async () => {
        const response = await request.get(`/api/v1/runs/${sent.run.id}`);
        return ((await response.json()) as { status: string }).status;
      })
      .toBe("cancelled");

    const sessionsResponse = await request.get(
      `/api/v1/spaces/${space.id}/sessions`,
    );
    let sessions = (await sessionsResponse.json()) as { id: string }[];
    await expect
      .poll(async () => {
        const response = await request.get(
          `/api/v1/spaces/${space.id}/sessions`,
        );
        sessions = (await response.json()) as { id: string }[];
        return sessions.length;
      })
      .toBe(1);
    expect(sessions[0].id).toBe(createdSessionId);
    const sessionId = createdSessionId;
    await expect
      .poll(async () => {
        const response = await request.get(draftUrl);
        return ((await response.json()) as { content: string }).content;
      })
      .toBe("");
    const messagesResponse = await request.get(
      `/api/v1/sessions/${sessionId}/messages`,
    );
    expect(await messagesResponse.json()).toEqual(
      expect.arrayContaining([expect.objectContaining({ role: "user", content: question })]),
    );

    await page.getByRole("button", { name: "关闭运行详情" }).click();
    await page.getByRole("button", { name: "返回学习地图" }).click();

    await page.route("**/api/v1/sessions/*/messages", async (route) => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      const rows = (await response.json()) as Record<string, unknown>[];
      rows.push({
        id: "assistant-markdown-example",
        session_id: sessionId,
        seq: 2,
        role: "assistant",
        content: "**关键点**\n\n- 先看返回值\n- 再看调用方\n\n`x + y`",
        created_at: new Date().toISOString(),
      });
      await route.fulfill({ response, json: rows });
    });

    await page.goto(nodeSessionUrl);
    await expect(composer).toHaveValue("");
    const currentDraft = (await (
      await request.get(draftUrl)
    ).json()) as { revision: number };
    const preservedText = "我想保留这条还没有发送的问题。";
    await composer.fill(preservedText);
    const externalEdit = await request.put(draftUrl, {
      data: {
        content: "另一个视图中的较新草稿",
        expected_revision: currentDraft.revision,
      },
    });
    expect(externalEdit.ok()).toBeTruthy();
    await page.getByRole("button", { name: "发送", exact: true }).click();
    await expect(page.getByRole("alert")).toContainText("Draft changed");
    await expect(composer).toHaveValue(preservedText);
    const unchangedMessages = await request.get(
      `/api/v1/sessions/${sessionId}/messages`,
    );
    expect(await unchangedMessages.json()).toHaveLength(1);

    const assistantMessage = page
      .locator(".message-assistant")
      .filter({ hasText: "关键点" });
    await expect(
      assistantMessage.locator(".markdown-body strong"),
    ).toContainText("关键点");
    await expect(assistantMessage.locator("li")).toHaveCount(2);
    await expect(assistantMessage.locator("code")).toContainText("x + y");
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("U4 node Tutor reports a running wait until its persisted text-delta evidence arrives", async ({page, request}) => {
  const {project, space, version} = await createLearningProject(request);
  const node = version.nodes[0];
  const created = await createFocusedSession(request, space.id, version.id, node, "U4 Tutor 状态");
  const sessionId = created.session.id;
  let generationStarted = false;
  const run = {
    id: "u4-node-chat", project_id: project.id, session_id: sessionId,
    kind: "chat", status: "running", result: {}, input_data: {},
    permission_level: 0, cancel_requested: false,
    progress: {generation_started: false},
  };
  const userMessage = {
    id: "u4-node-message", session_id: sessionId, seq: 1, role: "user",
    content: "导师状态探测问题", run_id: run.id,
    created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
  };
  try {
    await page.route(`**/api/v1/sessions/${sessionId}`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      const detail = await response.json();
      detail.runs = [{...run, progress: {generation_started: generationStarted}}];
      await route.fulfill({response, json: detail});
    });
    await page.route(`**/api/v1/sessions/${sessionId}/messages`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      await route.fulfill({response, json: [userMessage]});
    });
    await openApp(page, project.id);
    const route = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "map", version: version.id, node: node.node_id, session: sessionId,
    });
    await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const state = page.getByLabel("AI 回复状态", {exact: true});
    await expect(state).toContainText("正在等待回复");
    await expect(state).not.toContainText("思考中");
    generationStarted = true;
    await expect(state).toContainText("正在生成", {timeout: 5000});
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("重开节点练习可查看既有提交记录而不会再次创建运行", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  const practiceResponse = await request.post(
    `/api/v1/spaces/${space.id}/practices`,
    {
      data: {
        type: "coding",
        title: "可恢复的练习报告",
        instructions: "实现 add 函数。",
        node_id: node.node_id,
        node_revision_id: node.node_revision_id,
        coding_config: {
          language: "python",
          starter_code: "def add(a, b):\n    pass",
          solution: "def add(a, b):\n    return a + b",
          test_code:
            "import unittest\nfrom solution import add\nclass AddTests(unittest.TestCase):\n    def test_add(self): self.assertEqual(add(1, 2), 3)",
        },
      },
    },
  );
  expect(practiceResponse.ok()).toBeTruthy();
  const practice = (await practiceResponse.json()) as { id: string };
  const session = await createFocusedSession(request, space.id, version.id, node, "练习报告 Session");
  const route = new URLSearchParams({
    view: "learning", project: project.id, space: space.id,
    tab: "map", version: version.id, node: node.node_id, session: session.session.id,
  });
  const nodeUrl = `/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`;

  try {
    await openApp(page, project.id);
    await page.goto(nodeUrl);
    const createdAttempt = await request.post(
      `/api/v1/practices/${practice.id}/attempts`,
      {
        data: {
          submission: { language: "python", code: "def add(a, b): return a+b" },
          session_id: session.session.id,
        },
      },
    );
    expect(createdAttempt.status()).toBe(201);
    const attempt = (await createdAttempt.json()) as {
      attempt: { run_id: string };
    };

    await page.reload();
    await showNodePractice(page);
    await page
      .locator(".node-practice")
      .getByRole("button", { name: "可恢复的练习报告" })
      .click();
    const editedCode = "def add(a, b):\n    return a + b";
    const editor = page.getByLabel("Python 代码");
    await editor.fill(editedCode);
    await expect
      .poll(async () => {
        const response = await request.get(
          `/api/v1/sessions/${session.session.id}/drafts/practice_code/${practice.id}`,
        );
        return ((await response.json()) as { content: string }).content;
      })
      .toBe(editedCode);

    await page.goto(nodeUrl);
    await showNodePractice(page);
    await page
      .locator(".node-practice")
      .getByRole("button", { name: "可恢复的练习报告" })
      .click();
    await expect(page.getByLabel("Python 代码")).toHaveValue(editedCode);

    const history = page.locator(".practice-history");
    const historyEntry = history.getByRole("button").first();
    await expect(historyEntry).toContainText("查看报告");
    await historyEntry.click();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    expect(attempt.attempt.run_id).toBeTruthy();

    const attemptsResponse = await request.get(
      `/api/v1/practices/${practice.id}/attempts`,
    );
    expect(await attemptsResponse.json()).toHaveLength(1);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});
