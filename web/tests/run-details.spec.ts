import { expect, test, type Page } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

async function openTrackedRun(page: Page, oldest = false) {
  const tray = page.getByLabel("运行入口", {exact: true});
  const menu = tray.locator(":scope > details");
  if (await menu.getAttribute("open") === null) await menu.locator("summary").click();
  const records = menu.locator(".run-tray-list > button");
  await (oldest ? records.last() : records.first()).click();
}


async function practiceFixture(page: Page, eventBody = "") {
  const api = await controlledApi();
  const created = await api.post("/api/v1/projects", {
    data: { title: "R1 运行详情验证", goal: "后台跟踪与手动详情" },
  });
  expect(created.ok()).toBeTruthy();
  const project = (await created.json()) as { id: string };
  const spaces = (await (
    await api.get(`/api/v1/projects/${project.id}/spaces`)
  ).json()) as { id: string; capabilities: string[] }[];
  const space = spaces.find((item) => item.capabilities.includes("learning"))!;
  const practiceResponse = await api.post(`/api/v1/spaces/${space.id}/practices`, {
    data: {
      type: "coding",
      title: "详情默认关闭",
      instructions: "检查加法",
      coding_config: {
        language: "python",
        starter_code: "def add(a,b): return a+b",
        solution: "def add(a,b): return a+b",
        test_code: "import unittest\n",
      },
    },
  });
  expect(practiceResponse.ok()).toBeTruthy();
  const practice = await practiceResponse.json() as { id: string };
  await page.route("**/api/v1/runtime/status", (route) =>
    route.fulfill({
      json: {
        sandbox_ready: true,
        execution_enabled: true,
        network_execution_enabled: false,
      },
    }),
  );
  const runs: Record<
    string,
    { status: string; kind: string; result: Record<string, unknown>; error?: string }
  > = {};
  const reads: Record<string, number> = {};
  let eventReads = 0;
  let abortedEvents = 0;
  page.on("requestfailed", (request) => {
    if (
      request.url().includes("/runs/r1-detail-run-") &&
      request.url().includes("/events") &&
      request.failure()?.errorText.includes("ERR_ABORTED")
    )
      abortedEvents++;
  });
  let submitted = 0;
  let nextStatus = "running";
  let nextError: string | undefined;
  let repeatRunId = "";
  let nextAcknowledgement: Promise<void> | undefined;
  await page.route("**/api/v1/practices/*/attempts", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const id = repeatRunId || `r1-detail-run-${submitted + 1}`;
    submitted++;
    if (!runs[id])
      runs[id] = { status: nextStatus, kind: "exercise", result: {}, error: nextError };
    if (nextAcknowledgement) await nextAcknowledgement;
    return route.fulfill({
      status: 201,
      json: {
        attempt: { id: `attempt-${submitted}`, status: "running" },
        run: record(id),
      },
    });
  });
  function record(id: string) {
    return {
      id,
      project_id: project.id,
      ...runs[id],
      input_data: {},
      permission_level: 0,
      cancel_requested: false,
      approvals: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
  }
  await page.route("**/api/v1/runs/r1-detail-run-*", (route) => {
    const id = route.request().url().split("/").pop()!;
    reads[id] = (reads[id] || 0) + 1;
    return route.fulfill({ json: record(id) });
  });
  await page.route("**/api/v1/runs/r1-detail-run-*/artifacts", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/v1/runs/r1-detail-run-*/events**", (route) => {
    eventReads++;
    return route.fulfill({ contentType: "text/event-stream", body: eventBody });
  });
  await openApp(page, project.id);
  const route = new URLSearchParams({
    view: "learning", project: project.id, space: space.id,
    tab: "practice", practice: practice.id,
  });
  await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
  return {
    runs,
    submissions: () => submitted,
    repeatNext: (id: string, acknowledgement: Promise<void>) => {
      repeatRunId = id;
      nextAcknowledgement = acknowledgement;
    },
    nextStatus: (status: string) => {
      nextStatus = status;
    },
    nextError: (error: string) => { nextError = error; },
    eventReads: () => eventReads,
    abortedEvents: () => abortedEvents,
    start: async () => {
      const previous = submitted;
      await page.getByRole("button", { name: "运行测试", exact: true }).click();
      await expect.poll(() => submitted).toBeGreaterThan(previous);
      await expect
        .poll(() => reads[`r1-detail-run-${submitted}`] || 0)
        .toBeGreaterThan(0);
      return `r1-detail-run-${submitted}`;
    },
    cleanup: async () => {
      await api.delete(`/api/v1/projects/${project.id}`);
      await api.dispose();
    },
  };
}

test("failed run explains timeout without opening details or resubmitting", async ({page}) => {
  const fixture = await practiceFixture(page);
  const message = "模型调用超过 180 秒总时限，已停止等待；用量尚未确认，保留额度预留。";
  try {
    fixture.nextStatus("failed");
    fixture.nextError(message);
    await fixture.start();
    await expect(page.locator(".run-status-summary")).toContainText(message);
    await expect(page.getByRole("dialog", {name:"运行详情"})).toHaveCount(0);
    expect(fixture.submissions()).toBe(1);
  } finally { await fixture.cleanup(); }
});

test("Python submission stays in editor and details open only on request", async ({
  page,
}) => {
  const fixture = await practiceFixture(page);
  try {
    await fixture.start();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await expect(page.getByLabel("Python 代码", { exact: true })).toBeVisible();
    await openTrackedRun(page);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "取消运行", exact: true }),
    ).toBeVisible();
  } finally {
    await fixture.cleanup();
  }
});

test("many active runs keep one event stream and bounded monitoring reads", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const metrics = { activeStreams: 0, maxStreams: 0, reads: 0, maxReads: 0 };
    Object.assign(window, { monitorMetrics: metrics });
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url =
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.href
            : input.url;
      if (!url.includes("/runs/r1-detail-run-"))
        return fetchOriginal(input, init);
      if (url.includes("/events")) {
        metrics.activeStreams++;
        metrics.maxStreams = Math.max(
          metrics.maxStreams,
          metrics.activeStreams,
        );
        const stream = new ReadableStream({
          start(controller) {
            let released = false;
            const release = () => {
              if (released) return;
              released = true;
              metrics.activeStreams--;
              controller.error(new DOMException("aborted", "AbortError"));
            };
            init?.signal?.addEventListener("abort", release, { once: true });
            if (init?.signal?.aborted) release();
          },
        });
        return new Response(stream, {
          headers: { "Content-Type": "text/event-stream" },
        });
      }
      metrics.reads++;
      metrics.maxReads = Math.max(metrics.maxReads, metrics.reads);
      try {
        const response = await fetchOriginal(input, init);
        await new Promise((resolve) => setTimeout(resolve, 100));
        return response;
      } finally {
        metrics.reads--;
      }
    };
  });
  const fixture = await practiceFixture(page);
  try {
    for (let index = 0; index < 7; index++) await fixture.start();
    await expect(page.locator(".run-status-summary")).toHaveCount(7);
    const metrics = await page.evaluate(
      () =>
        (
          window as unknown as {
            monitorMetrics: { maxStreams: number; maxReads: number };
          }
        ).monitorMetrics,
    );
    expect(metrics.maxStreams).toBeLessThanOrEqual(1);
    expect(metrics.maxReads).toBeLessThanOrEqual(2);
    await openTrackedRun(page, true);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
  } finally {
    await fixture.cleanup();
  }
});

test("completed status instances have a bound while review entries remain accessible", async ({
  page,
}) => {
  test.setTimeout(60000);
  const fixture = await practiceFixture(page);
  try {
    fixture.nextStatus("awaiting_review");
    const reviewId = await fixture.start();
    fixture.nextStatus("awaiting_approval");
    await fixture.start();
    fixture.nextStatus("succeeded");
    for (let index = 0; index < 10; index++) await fixture.start();
    await expect(page.locator(".run-status-summary")).toHaveCount(10);
    const tray = page.getByLabel("运行入口", {exact: true});
    const menu = tray.locator(":scope > details");
    await menu.locator("summary").click();
    const review = menu.locator(".run-tray-list > button").filter({hasText: "等待验收"});
    await expect(review).toHaveCount(1);
    await expect(menu.locator(".run-tray-list > button").filter({hasText: "等待审批"})).toHaveCount(1);
    await expect(menu.locator("summary")).toContainText("审批 1 · 审阅 1");
    await review.click();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toContainText(
      reviewId.slice(0, 8),
    );
  } finally {
    await fixture.cleanup();
  }
});

test("switching to a delayed or failed project never edits the previous project's goal", async ({
  page,
}) => {
  const api = await controlledApi();
  const projects: { id: string }[] = [];
  let release: (() => void) | undefined;
  try {
    for (const title of ["切换保护 A", "切换保护 B"]) {
      const response = await api.post("/api/v1/projects", {
        data: { title, goal: title },
      });
      expect(response.ok()).toBeTruthy();
      projects.push((await response.json()) as { id: string });
    }
    await openApp(page, projects[0].id);
    await page.getByRole("button", { name: "Work", exact: true }).click();
    await page
      .getByRole("navigation", { name: "项目 Space" })
      .getByRole("button", { name: "工作 Work" })
      .click();
    await page.getByText(/^工作区工具 ·/).click();
    await page.getByRole("button", {name: "Proposal 与 Task", exact: true}).click();
    await expect(page.getByLabel("AI 方案目标", { exact: true })).toBeVisible();
    const wait = new Promise<void>((resolve) => {
      release = resolve;
    });
    await page.route(
      `**/api/v1/projects/${projects[1].id}/overview`,
      async (route) => {
        await wait;
        await route.fulfill({
          status: 503,
          json: {
            error: { code: "OVERVIEW_FAILED", message: "项目 B 暂时无法读取" },
          },
        });
      },
    );
    await page
      .getByLabel("选择项目", { exact: true })
      .selectOption(projects[1].id);
    await expect(page.getByLabel("选择项目", { exact: true })).toHaveValue(
      projects[1].id,
    );
    await expect(page.getByLabel("AI 方案目标", { exact: true })).toHaveCount(
      0,
    );
    await expect(
      page.getByRole("button", { name: "保存到新工作会话", exact: true }),
    ).toHaveCount(0);
    release!();
    await expect(page.getByRole("alert")).toContainText("项目 B 暂时无法读取");
    await expect(page.getByLabel("AI 方案目标", { exact: true })).toHaveCount(
      0,
    );
  } finally {
    release?.();
    for (const project of projects)
      await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("closing details preserves background updates and terminal workspace refresh", async ({
  page,
}) => {
  const fixture = await practiceFixture(page);
  try {
    let refreshes = 0;
    page.on("request", (request) => {
      if (/\/projects\/[^/]+\/overview$/.test(request.url())) refreshes++;
    });
    const id = await fixture.start();
    await openTrackedRun(page);
    await page
      .getByRole("button", { name: "关闭运行详情", exact: true })
      .click();
    const before = refreshes;
    fixture.runs[id].status = "succeeded";
    fixture.runs[id].result = { passed: true };
    await expect(page.locator(".run-status-summary")).toContainText("已完成");
    await expect.poll(() => refreshes).toBeGreaterThan(before);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
  } finally {
    await fixture.cleanup();
  }
});

test("review consent cannot carry into a later run", async ({ page }) => {
  const fixture = await practiceFixture(page);
  try {
    const first = await fixture.start();
    fixture.runs[first].kind = "coding";
    fixture.runs[first].status = "awaiting_review";
    await openTrackedRun(page);
    await page.getByLabel("我已检查差异与验收标准").check();
    await expect(
      page.getByRole("button", { name: "验收并应用成果", exact: true }),
    ).toBeEnabled();
    await page
      .getByRole("button", { name: "关闭运行详情", exact: true })
      .click();
    const second = await fixture.start();
    expect(second).not.toBe(first);
    fixture.runs[second].kind = "coding";
    fixture.runs[second].status = "awaiting_review";
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await openTrackedRun(page);
    await expect(page.getByLabel("我已检查差异与验收标准")).not.toBeChecked();
    await expect(
      page.getByRole("button", { name: "验收并应用成果", exact: true }),
    ).toBeDisabled();
  } finally {
    await fixture.cleanup();
  }
});

test("events are tracked while details are closed and retained after reopening", async ({
  page,
}) => {
  const body = `data: ${JSON.stringify({ seq: 1, type: "codex.output", payload: { text: "后台事件输出可手动查看" }, created_at: new Date().toISOString() })}\n\n`;
  const fixture = await practiceFixture(page, body + body);
  try {
    await fixture.start();
    // React StrictMode deliberately sets up, aborts and remounts effects in
    // development. Count the surviving subscription, then ensure opening the
    // dialog creates no extra event connection.
    await expect
      .poll(() => fixture.eventReads() - fixture.abortedEvents())
      .toBe(1);
    const subscriptions = fixture.eventReads();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toHaveCount(0);
    await openTrackedRun(page);
    await expect(page.locator(".run-output")).toHaveText(
      "后台事件输出可手动查看",
    );
    await page
      .getByRole("button", { name: "关闭运行详情", exact: true })
      .click();
    await openTrackedRun(page);
    await expect(page.locator(".run-output")).toHaveText(
      "后台事件输出可手动查看",
    );
    expect(fixture.eventReads()).toBe(subscriptions);
  } finally {
    await fixture.cleanup();
  }
});

test("large persisted event streams keep a bounded recent display", async ({
  page,
}) => {
  const body = Array.from(
    { length: 500 },
    (_, index) =>
      `data: ${JSON.stringify({
        seq: index + 1,
        type: "codex.output",
        payload: { text: `recent-${index + 1}:` + "x".repeat(1400) },
        created_at: new Date().toISOString(),
      })}\n\n`,
  ).join("");
  const fixture = await practiceFixture(page, body);
  try {
    await fixture.start();
    await openTrackedRun(page);
    await expect(page.locator(".run-output")).toContainText("recent-500:");
    expect(await page.locator(".event-log li").count()).toBeLessThanOrEqual(
      256,
    );
    const bytes = await page
      .locator(".run-output")
      .evaluate(
        (node) => new TextEncoder().encode(node.textContent || "").byteLength,
      );
    expect(bytes).toBeLessThanOrEqual(256 * 1024);
    await expect(
      page.getByText("当前显示最近的运行事件；完整记录仍保存在本机。", {
        exact: true,
      }),
    ).toBeVisible();
  } finally {
    await fixture.cleanup();
  }
});

test("a stalled shared snapshot times out without hiding or replaying an acknowledged run", async ({
  page,
}) => {
  test.setTimeout(30000);
  await page.addInitScript(() => {
    const state = { stalled: false, snapshots: 0, aborted: 0 };
    Object.assign(window, { snapshotStall: state });
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const url =
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.href
            : input.url;
      if (
        !state.stalled ||
        !url.endsWith("/api/v1/projects") ||
        (init?.method || "GET") !== "GET"
      )
        return fetchOriginal(input, init);
      state.snapshots++;
      return new Promise<Response>((_, reject) => {
        const abort = () => {
          state.aborted++;
          reject(
            init?.signal?.reason || new DOMException("aborted", "AbortError"),
          );
        };
        if (init?.signal?.aborted) abort();
        else init?.signal?.addEventListener("abort", abort, { once: true });
      });
    };
  });
  const fixture = await practiceFixture(page);
  try {
    await page.evaluate(() => {
      (
        window as unknown as { snapshotStall: { stalled: boolean } }
      ).snapshotStall.stalled = true;
    });
    await page.getByRole("button", { name: "刷新", exact: true }).click();
    await page.getByRole("button", { name: "运行测试", exact: true }).click();
    await expect.poll(fixture.submissions).toBe(1);
    await expect(page.locator(".run-status-summary")).toHaveCount(1, {
      timeout: 14000,
    });
    await expect(page.getByRole("alert")).toContainText(
      "操作已提交，读取最新状态失败",
      { timeout: 14000 },
    );
    expect(fixture.submissions()).toBe(1);
    const state = await page.evaluate(
      () =>
        (
          window as unknown as {
            snapshotStall: { snapshots: number; aborted: number };
          }
        ).snapshotStall,
    );
    expect(state.snapshots).toBe(1);
    expect(state.aborted).toBe(1);
    await expect(
      page.getByRole("button", { name: "退出 Learning OS", exact: true }),
    ).toBeEnabled();
    const exitCheck = page.waitForResponse((response) => response.request().method() === "GET" && response.url().endsWith("/runtime/lifecycle"));
    await page.getByRole("button", { name: "退出 Learning OS", exact: true }).click();
    await exitCheck;
    await expect(page.locator(".sidebar-footer").getByRole("alert")).toContainText("请从桌面启动脚本启动");
    await expect(page.getByText("操作仍在进行，请等待完成后再退出。", { exact: true })).toHaveCount(0);
    await page.evaluate(() => {
      (
        window as unknown as { snapshotStall: { stalled: boolean } }
      ).snapshotStall.stalled = false;
    });
    await page.getByRole("button", { name: "刷新", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "刷新", exact: true }),
    ).toBeEnabled();
    expect(fixture.submissions()).toBe(1);
  } finally {
    await fixture.cleanup();
  }
});

test("a repeated acknowledgement of the same run preserves manually opened details", async ({
  page,
}) => {
  const fixture = await practiceFixture(page);
  let release: (() => void) | undefined;
  try {
    const id = await fixture.start();
    const acknowledgement = new Promise<void>((resolve) => {
      release = resolve;
    });
    fixture.repeatNext(id, acknowledgement);
    await page.getByRole("button", { name: "运行测试", exact: true }).click();
    await expect.poll(fixture.submissions).toBe(2);
    await openTrackedRun(page);
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    const confirmed = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        response.url().includes("/attempts"),
    );
    release!();
    await confirmed;
    await expect(
      page.getByRole("button", { name: "运行测试", exact: true }),
    ).toBeEnabled();
    await expect(page.getByRole("dialog", { name: "运行详情" })).toBeVisible();
    await expect(page.locator(".run-status-summary")).toHaveCount(1);
  } finally {
    release?.();
    await fixture.cleanup();
  }
});
