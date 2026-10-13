import { expect, test, type APIRequestContext } from "@playwright/test";
import { openApp } from "./helpers";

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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "围绕此能力继续" }).click();

    await expect(page.getByText("当前焦点")).toBeVisible();
    await expect(page.locator(".session-context strong")).toContainText(
      node.title,
    );
    await expect(
      page.getByRole("navigation", { name: "面包屑" }),
    ).toContainText("Learning");
    await expect(
      page.getByRole("navigation", { name: "面包屑" }),
    ).toContainText(space.name);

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

    await page.getByRole("button", { name: "练习", exact: true }).click();
    const practiceHeading = page.getByRole("heading", {
      name: "Python 练习",
      exact: true,
    });
    await expect(
      practiceHeading,
      `当前页面内容：\n${await page.locator("body").innerText()}`,
    ).toBeVisible();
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
}) => {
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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();

    // The node view renders graph-version node facts, not roadmap shapes.
    await expect(
      page.getByRole("heading", { name: node.title, exact: true }),
    ).toBeVisible();
    await expect(page.locator(".node-objective")).toContainText(
      "能够编写带参数与返回值的 Python 函数",
    );
    await expect(page.locator(".tag-list")).toContainText("参数");

    // The Session focus is the node, not the current Space.
    await expect(page.locator(".session-context strong")).toContainText(
      node.title,
    );
    await expect(
      page.getByRole("button", { name: "节点学习配套练习" }),
    ).toBeVisible();

    const sessionsResponse = await request.get(
      `/api/v1/spaces/${space.id}/sessions`,
    );
    const sessions = (await sessionsResponse.json()) as {
      current_focus: {
        kind: string;
        node_id?: string;
        node_revision_id?: string;
        graph_version_id?: string;
      };
    }[];
    expect(sessions).toHaveLength(1);
    expect(sessions[0].current_focus).toMatchObject({
      kind: "node",
      node_id: node.node_id,
      node_revision_id: node.node_revision_id,
      graph_version_id: version.id,
    });

    // Reopening the same node reuses that Session instead of creating another.
    await page.screenshot({
      path: "artifacts/s2r-node-learning.png",
      fullPage: true,
    });
    await page.getByRole("button", { name: "返回能力地图" }).click();
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();
    await expect(page.locator(".session-context strong")).toContainText(
      node.title,
    );
    const reopened = (await (
      await request.get(`/api/v1/spaces/${space.id}/sessions`)
    ).json()) as unknown[];
    expect(reopened).toHaveLength(1);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    await page.getByLabel("目标能力").fill("能够解释 Python 函数边界");
    await page.getByRole("button", { name: "生成候选地图", exact: true }).click();

    await expect(page.locator('.alert.success[role="status"]')).toContainText(
      "候选地图生成已提交，等待执行完成",
    );
    await expect(page.getByRole("dialog", { name: "运行详情" })).toContainText(
      "候选地图生成已排队",
    );
    await expect(page.getByText("还没有已确认的能力地图")).toBeVisible();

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
  const answer =
    "## 当前例子\n\n理解 **输入与输出**。\n\n- 参数是输入\n- 返回值是输出\n\n```python\ndef add(a, b):\n    return a + b\n```\n\n| 项目 | 含义 |\n| --- | --- |\n| 参数 | 输入 |\n\n行内公式 $x^2$。\n\n$$\nf(x)=x+1\n$$\n\n<script>window.__unsafeMarkdown=true</script>\n\n[不安全链接](javascript:alert(1))\n\n![远程图片](https://example.invalid/tracker.png)";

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
    await page.getByRole("button", { name: "Session 与导师" }).click();
    await page.getByRole("button", { name: "函数节点历史" }).click();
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
    await expect(page.locator(".message-assistant script")).toHaveCount(0);
    expect(
      await page.evaluate(
        () =>
          (window as unknown as { __unsafeMarkdown?: boolean })
            .__unsafeMarkdown,
      ),
    ).toBeUndefined();

    await page.getByRole("button", { name: "集合节点历史" }).click();
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toHaveCount(0);
    await expect(page.locator(".session-context strong")).toContainText(
      secondNode.title,
    );
    await page.getByRole("button", { name: "函数节点历史" }).click();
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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();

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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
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

test("创建节点练习 binds the practice to the node the user is learning", async ({
  page,
  request,
}) => {
  const { project, space, version } = await createLearningProject(request);
  const node = version.nodes[0];
  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();

    // The node panel starts empty and offers the node-bound creation path.
    const nodePanel = page.locator(".node-practice");
    await expect(nodePanel).toBeVisible();
    await expect(
      nodePanel.getByText("当前节点还没有关联练习。"),
    ).toBeVisible();
    await nodePanel.getByRole("button", { name: "创建节点练习" }).click();

    await expect(
      page.getByRole("heading", { name: "创建能力练习" }),
    ).toBeVisible();
    await page.getByLabel("练习名称").fill("节点内函数小练习");
    await page.getByLabel("练习目标").fill("实现一个带返回值的函数");
    await page.getByRole("button", { name: "保存练习", exact: true }).click();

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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const reopenedCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await reopenedCard.getByRole("button", { name: "进入节点学习" }).click();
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
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();

    const composer = page.getByLabel("给当前导师留言");
    const question = "返回值为什么会影响调用方的下一步？";
    await composer.fill(question);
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
    const sessionId = sessions[0].id;
    const draftUrl =
      `/api/v1/sessions/${sessionId}/drafts/message_composer/default`;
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
    await page.getByRole("button", { name: "返回能力地图" }).click();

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

    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();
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
      assistantMessage.locator(".domain-message-body strong"),
    ).toContainText("关键点");
    await expect(assistantMessage.locator("li")).toHaveCount(2);
    await expect(assistantMessage.locator("code")).toContainText("x + y");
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

  try {
    await openApp(page, project.id);
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const nodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await nodeCard.getByRole("button", { name: "进入节点学习" }).click();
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

    const createdAttempt = await request.post(
      `/api/v1/practices/${practice.id}/attempts`,
      {
        data: {
          submission: { language: "python", code: "def add(a, b): return a+b" },
          session_id: sessions[0].id,
        },
      },
    );
    expect(createdAttempt.status()).toBe(201);
    const attempt = (await createdAttempt.json()) as {
      attempt: { run_id: string };
    };

    await page.reload();
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const reopenedNodeCard = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await reopenedNodeCard
      .getByRole("button", { name: "进入节点学习" })
      .click();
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
          `/api/v1/sessions/${sessions[0].id}/drafts/practice_code/${practice.id}`,
        );
        return ((await response.json()) as { content: string }).content;
      })
      .toBe(editedCode);

    await page.reload();
    await page.getByRole("button", { name: "能力地图", exact: true }).click();
    const reopenedAgain = page
      .locator(".capability-node")
      .filter({ hasText: node.title });
    await reopenedAgain.getByRole("button", { name: "进入节点学习" }).click();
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
