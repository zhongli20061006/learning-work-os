import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

async function prepare(request: APIRequestContext, page: Page) {
  const created = await request.post("/api/v1/projects", {
    data: {
      title: `UX 节点验收 ${Date.now()}`,
      goal: "通过函数与集合练习理解 Python",
    },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const result = await request.post(`/api/v1/projects/${project.id}/roadmaps`, {
    data: {
      title: "Python 能力练习",
      nodes: [
        {
          id: "functions",
          title: "函数与边界",
          description: "理解输入、输出与 **函数抽象**。",
        },
        {
          id: "collections",
          title: "列表与字典",
          description: "组织数据，观察不同数据结构的行为。",
        },
      ],
    },
  });
  expect(result.ok()).toBeTruthy();
  const roadmap = (await result.json()) as { id: string };
  expect(
    (
      await request.post(`/api/v1/roadmaps/${roadmap.id}/decision`, {
        data: { decision: "confirm" },
      })
    ).ok(),
  ).toBeTruthy();
  await page.addInitScript(
    (id) => localStorage.setItem("learning-os-project", id),
    project.id,
  );
  return { project, roadmap };
}

test("breadcrumb and node practice return to their parent without switching spaces", async ({
  page,
  request,
}) => {
  const { project } = await prepare(request, page);
  try {
    await request.post(`/api/v1/projects/${project.id}/learning-states`, {
      data: {
        node_id: "functions",
        status: "completed",
        notes: "能写函数，边界情况还需要练习",
      },
    });
    const exercise = await request.post(
      `/api/v1/projects/${project.id}/exercises`,
      {
        data: {
          title: "函数边界小练习",
          instructions: "实现 add(a,b)",
          starter_code: "def add(a,b):\n    pass",
          solution: "def add(a,b):\n    return a+b",
          test_code: "assert add(0, 0) == 0",
          node_id: "functions",
        },
      },
    );
    expect(exercise.ok()).toBeTruthy();
    await page.goto("/");
    await page.getByRole("button", { name: "路线", exact: true }).click();
    await page.getByRole("button", { name: "进入节点学习" }).first().click();
    const crumbs = page.getByRole("navigation", { name: "面包屑" });
    await expect(crumbs).toContainText("Learning");
    await expect(crumbs).toContainText("学习路线");
    await expect(crumbs).toContainText("函数与边界");
    await expect(
      page.getByRole("heading", { name: "AI 导师", exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("函数与边界的学习状态")).toHaveValue(
      "completed",
    );
    await expect(page.getByLabel("函数与边界的学习笔记")).toHaveValue(
      "能写函数，边界情况还需要练习",
    );
    await page
      .getByRole("button", { name: "函数边界小练习", exact: false })
      .click();
    await expect(crumbs).toContainText("函数边界小练习");
    await expect(page.getByLabel("Python 代码")).toBeVisible();
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "AI 导师", exact: true }),
    ).toBeVisible();
    await crumbs
      .getByRole("button", { name: "返回学习路线", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "路线草稿", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "让理解逐步发生", exact: true }),
    ).toBeVisible();
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("node tutor renders Markdown and math, resumes events, and keeps node histories separate", async ({
  page,
  request,
}) => {
  const { project, roadmap } = await prepare(request, page);
  const answer =
    "## 当前例子\n\n理解 **输入与输出**。\n\n- 参数是输入\n- 返回值是输出\n\n```python\ndef add(a, b):\n    return a + b\n```\n\n| 项目 | 含义 |\n| --- | --- |\n| 参数 | 输入 |\n\n行内公式 $x^2$。\n\n$$\nf(x)=x+1\n$$\n\n<script>window.__unsafeMarkdown=true</script>\n\n[不安全链接](javascript:alert(1))\n\n![远程图片](https://example.invalid/tracker.png)";
  const partial = "## 当前例子\n\n";
  let conversationId = "";
  let status = "running";
  let eventConnections = 0;
  let resumedAfter = "";
  let sent = false;
  const fakeRunId = "ux-local-model-fixture";
  const run = () => ({
    id: fakeRunId,
    kind: "chat",
    status,
    project_id: project.id,
    input_data: { conversation_id: conversationId },
    result: {},
    permission_level: 0,
    cancel_requested: false,
  });
  await page.route(
    `**/api/v1/projects/${project.id}/conversations`,
    async (route) => {
      const data = route.request().postDataJSON() as { context: unknown };
      expect(data.context).toEqual({
        kind: "learning_node",
        roadmap_id: roadmap.id,
        node_id: "functions",
      });
      await route.continue();
    },
  );
  await page.route("**/api/v1/conversations/*/messages", async (route) => {
    conversationId = route
      .request()
      .url()
      .match(/conversations\/([^/]+)\/messages/)![1];
    const user = {
      id: "ux-user",
      conversation_id: conversationId,
      role: "user",
      content: "?",
      run_id: fakeRunId,
    };
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ content: "?" });
      sent = true;
      await route.fulfill({ json: { message: user, run: run() } });
    } else {
      await route.fulfill({
        json: !sent
          ? []
          : status === "succeeded"
            ? [
                user,
                {
                  id: "ux-answer",
                  conversation_id: conversationId,
                  role: "assistant",
                  content: answer,
                  run_id: fakeRunId,
                },
              ]
            : [user],
      });
    }
  });
  await page.route(`**/api/v1/runs/${fakeRunId}`, (route) =>
    route.fulfill({ json: run() }),
  );
  await page.route(`**/api/v1/runs/${fakeRunId}/events?*`, async (route) => {
    eventConnections += 1;
    const frame = (seq: number, type: string, payload: object) =>
      `id: ${seq}\ndata: ${JSON.stringify({ seq, run_id: fakeRunId, type, payload })}\n\n`;
    const first = frame(1, "text_delta", { text: partial });
    if (eventConnections === 1)
      await route.fulfill({ contentType: "text/event-stream", body: first });
    else {
      resumedAfter =
        new URL(route.request().url()).searchParams.get("after") || "";
      status = "succeeded";
      await route.fulfill({
        contentType: "text/event-stream",
        body:
          first +
          frame(2, "text_delta", { text: answer.slice(partial.length) }) +
          frame(3, "succeeded", {}),
      });
    }
  });
  try {
    await page.goto("/");
    await page.getByRole("button", { name: "路线", exact: true }).click();
    await page.getByRole("button", { name: "进入节点学习" }).first().click();
    await page.getByLabel("对话消息").fill("?");
    await page.getByRole("button", { name: "发送消息", exact: true }).click();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "重新连接", exact: true }).click();
    await expect.poll(() => resumedAfter).toBe("1");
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
      page.getByRole("button", { name: "重新连接", exact: true }),
    ).toHaveCount(0);
    await expect(page.locator(".message-assistant img")).toHaveCount(0);
    await expect(
      page.locator('.message-assistant a[href^="javascript:"]'),
    ).toHaveCount(0);
    expect(
      await page.evaluate(
        () =>
          (window as unknown as { __unsafeMarkdown?: boolean })
            .__unsafeMarkdown,
      ),
    ).toBeUndefined();
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toHaveCount(1);
    const alignment = await page
      .locator(".message-user .message-body")
      .evaluate((el) => ({
        right: el.getBoundingClientRect().right,
        parentRight: el.closest(".messages")!.getBoundingClientRect().right,
        parentLeft: el.closest(".messages")!.getBoundingClientRect().left,
        left: el.getBoundingClientRect().left,
      }));
    expect(alignment.right - alignment.left).toBeLessThan(
      alignment.parentRight - alignment.parentLeft,
    );
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await page.getByRole("button", { name: "进入节点学习" }).nth(1).click();
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByText("当前节点：列表与字典", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await page.getByRole("button", { name: "进入节点学习" }).first().click();
    await expect(
      page.getByRole("heading", { name: "当前例子", exact: true }),
    ).toBeVisible();
    await page.evaluate(() => {
      window.scrollTo(0, 0);
      const messages = document.querySelector(".messages");
      if (messages) messages.scrollTop = 0;
    });
    await page.screenshot({
      path: "artifacts/v03-node-workspace.png",
      fullPage: true,
    });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.evaluate(() => {
      window.scrollTo(0, 0);
      const messages = document.querySelector(".messages");
      if (messages) messages.scrollTop = 0;
    });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(overflow).toBe(false);
    const tutorTop = await page.locator(".conversation-panel").evaluate((el) => el.getBoundingClientRect().top);
    const notesTop = await page.locator(".node-progress").evaluate((el) => el.getBoundingClientRect().top);
    expect(tutorTop).toBeLessThan(notesTop);
    await page.screenshot({
      path: "artifacts/v03-node-mobile.png",
      fullPage: true,
    });
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});
