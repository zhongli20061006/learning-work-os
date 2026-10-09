import { test, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";

test("workspace exposes Chinese navigation and independent Learning / Work views", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Learning OS" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "项目", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Work", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "从方案到成果" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Learning", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "让理解逐步发生" }),
  ).toBeVisible();
});

test("project, roadmap and confirmed memory persist through the actual API", async ({
  page,
  request,
}) => {
  const title = `浏览器集成项目 ${Date.now()}`;
  await page.goto("/");
  await page
    .getByRole("button", { name: "新建项目", exact: true })
    .first()
    .click();
  await page.getByLabel("项目名称").fill(title);
  await page
    .getByLabel("学习或工作目标")
    .fill("掌握 Python 数据处理并交付可复用脚本");
  await page.getByRole("button", { name: "创建项目", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "路线", exact: true }).click();
  await page.getByRole("button", { name: "编辑起步路线", exact: true }).click();
  await page.getByLabel("路线标题").fill("Python 数据练习路线");
  await page.getByRole("button", { name: "保存路线草稿", exact: true }).click();
  await expect(
    page.getByText("Python 数据练习路线", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "确认路线", exact: true }).click();
  await expect(page.getByText("已确认", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "记忆", exact: true }).click();
  await page.getByLabel("候选记忆内容").fill("讲解时先展示具体 Python 示例");
  await page.getByRole("button", { name: "提交候选", exact: true }).click();
  await page.getByRole("button", { name: "确认记忆", exact: true }).click();
  await expect(
    page.getByText("讲解时先展示具体 Python 示例", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "记忆", exact: true }).click();
  await expect(
    page.getByText("讲解时先展示具体 Python 示例", { exact: true }),
  ).toBeVisible();
  const projects = (await (await request.get("/api/v1/projects")).json()) as {
    id: string;
    title: string;
  }[];
  const project = projects.find((p) => p.title === title);
  expect(project).toBeTruthy();
  if (project) await request.delete(`/api/v1/projects/${project.id}`);
});

test("settings preserve key masking and show actual budget fields", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "设置与用量", exact: true }).click();
  await expect(page.getByLabel("DeepSeek API Key")).toHaveAttribute(
    "type",
    "password",
  );
  await expect(page.getByLabel("单次 Token 上限")).toBeVisible();
  await expect(page.getByLabel("价格生效日期")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "本机执行环境" }),
  ).toBeVisible();
});

test("local code citation connects a confirmed proposal to a real task", async ({
  page,
  request,
}) => {
  const title = `代码阅读集成 ${Date.now()}`;
  const created = await request.post("/api/v1/projects", {
    data: { title, goal: "阅读本地项目并建立可验收的改进方案" },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const source = fileURLToPath(
    new URL("./fixtures/reading-project/", import.meta.url),
  );
  try {
    await page.addInitScript(
      (id) => localStorage.setItem("learning-os-project", id),
      project.id,
    );
    await page.goto("/");
    await page.getByRole("button", { name: "项目阅读", exact: true }).click();
    await page.getByLabel("本地项目目录").fill(source);
    await page.getByRole("button", { name: "导入目录", exact: true }).click();
    await expect(
      page.getByText("tools.py", { exact: true }).first(),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "选择第 4 行", exact: true })
      .click();
    await page
      .getByLabel("标注内容")
      .fill("输入字符串后，先按空白分词，再统计数量。");
    await page.getByRole("button", { name: "保存标注", exact: true }).click();
    await expect(
      page.getByText("输入字符串后，先按空白分词，再统计数量。", {
        exact: true,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "tools.py:L4–L4", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "从当前文件生成练习", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await page.getByRole("button", { name: "方案", exact: true }).click();
    await page
      .getByRole("button", { name: "新建方案", exact: true })
      .first()
      .click();
    await page.getByLabel("方案标题").fill("验证分词边界");
    await page.getByLabel("方案目标").fill("检查空字符串和连续空白的行为");
    await page
      .getByLabel("方法", { exact: true })
      .fill("增加针对空字符串与多空格输入的测试");
    await page
      .getByLabel("验收标准", { exact: true })
      .fill("空字符串返回0，两个单词返回2");
    const materials = (await (
      await request.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as { materials: { id: string }[] };
    await page
      .getByLabel("关联材料", { exact: true })
      .selectOption(materials.materials[0].id);
    await page
      .getByRole("button", { name: "保存方案草稿", exact: true })
      .click();
    await page
      .getByRole("button", { name: "确认方案并创建任务", exact: true })
      .click();
    await page.getByRole("button", { name: "任务与运行", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "验证分词边界", exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("验证分词边界的执行权限")).toHaveValue("0");
    const overview = (await (
      await request.get(`/api/v1/projects/${project.id}/overview`)
    ).json()) as {
      project: { stage: string };
      tasks: { acceptance_criteria: string }[];
    };
    expect(overview.project.stage).toBe("learning");
    expect(overview.tasks).toHaveLength(1);
    expect(overview.tasks[0].acceptance_criteria).toBe(
      "空字符串返回0，两个单词返回2",
    );
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("manual Python practice hides solutions and respects actual sandbox readiness", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/v1/projects", {
    data: {
      title: `Python 浏览器验证 ${Date.now()}`,
      goal: "通过真实测试记录检验一个函数",
    },
  });
  const project = (await created.json()) as { id: string };
  let runId = "";
  try {
    await page.addInitScript(
      (id) => localStorage.setItem("learning-os-project", id),
      project.id,
    );
    await page.goto("/");
    await page
      .getByRole("button", { name: "Python 练习", exact: true })
      .click();
    await page
      .getByRole("button", { name: "编辑起步练习", exact: true })
      .first()
      .click();
    await page.getByRole("button", { name: "保存练习", exact: true }).click();
    await expect(page.getByLabel("Python 代码")).toBeVisible();
    await expect(
      page.getByText("已揭示的参考答案", { exact: true }),
    ).toHaveCount(0);
    await page
      .getByRole("button", { name: "查看参考答案", exact: true })
      .click();
    await page
      .getByRole("button", { name: "确认揭示答案", exact: true })
      .click();
    await expect(
      page.getByText("已揭示的参考答案", { exact: true }),
    ).toBeVisible();
    await page
      .getByLabel("Python 代码")
      .fill("def add(a, b):\n    return a + b\n");
    const runtime = (await (
      await request.get("/api/v1/runtime/status")
    ).json()) as { execution_enabled: boolean; sandbox_ready: boolean };
    let submitted: unknown;
    if (runtime.execution_enabled && runtime.sandbox_ready) {
      const responsePromise = page.waitForResponse(
        (response) =>
          response.url().includes("/attempts") &&
          response.request().method() === "POST",
      );
      await page.getByRole("button", { name: "运行测试", exact: true }).click();
      const response = await responsePromise;
      expect(response.ok()).toBeTruthy();
      submitted = await response.json();
    } else {
      await expect(
        page.getByRole("button", { name: "运行测试", exact: true }),
      ).toBeDisabled();
      const overview = (await (
        await request.get(`/api/v1/projects/${project.id}/overview`)
      ).json()) as { exercises: { id: string }[] };
      const response = await request.post(
        `/api/v1/exercises/${overview.exercises[0].id}/attempts`,
        { data: { code: "def add(a, b):\n    return a + b\n" } },
      );
      expect(response.ok()).toBeTruthy();
      submitted = await response.json();
    }
    const attempt = submitted as {
      run: { id: string };
      attempt: { id: string; code: string };
    };
    runId = attempt.run.id;
    if (!runtime.execution_enabled) {
      await expect
        .poll(
          async () =>
            (
              (await (await request.get(`/api/v1/runs/${runId}`)).json()) as {
                status: string;
              }
            ).status,
        )
        .toBe("failed");
      await page.getByRole("button", { name: "刷新", exact: true }).click();
      await page
        .getByRole("button", { name: "运行详情", exact: true })
        .first()
        .click();
    }
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Python 测试", exact: true }),
    ).toBeVisible();
    const run = (await (await request.get(`/api/v1/runs/${runId}`)).json()) as {
      kind: string;
      input_data: { attempt_id: string };
    };
    expect(run.kind).toBe("exercise");
    expect(run.input_data.attempt_id).toBe(attempt.attempt.id);
    expect(attempt.attempt.code).toContain("return a + b");
    if (!runtime.execution_enabled)
      await expect(
        page.getByRole("dialog", { name: "运行详情" }).getByRole("alert"),
      ).toBeVisible();
    await page
      .getByRole("button", { name: "关闭运行详情", exact: true })
      .click();
  } finally {
    if (runId) await request.post(`/api/v1/runs/${runId}/cancel`);
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});

test("desktop and mobile workspaces remain readable without browser errors", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/v1/projects", {
    data: {
      title: "浏览器验证项目 · Python 项目阅读",
      goal: "理解已有代码，积累具体问题，并逐步形成可以验收的改进方案。",
    },
  });
  const project = (await created.json()) as { id: string };
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  try {
    await page.addInitScript(
      (id) => localStorage.setItem("learning-os-project", id),
      project.id,
    );
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "让理解逐步发生" }),
    ).toBeVisible();
    await expect(
      page.getByText("建立第一条路线", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: "artifacts/desktop-workspace.png",
      fullPage: true,
    });
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.locator(".sidebar")).toHaveCSS("visibility", "hidden");
    await expect(
      page.getByRole("heading", { name: "让理解逐步发生" }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: "artifacts/mobile-workspace.png",
      fullPage: true,
    });
    await page.getByRole("button", { name: "切换导航菜单" }).click();
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "从方案到成果" }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBeTruthy();
    expect(errors).toEqual([]);
  } finally {
    await request.delete(`/api/v1/projects/${project.id}`);
  }
});
