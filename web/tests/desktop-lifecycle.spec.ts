import { expect, test, type Page } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

async function lifecycle(page: Page, pending = 0) {
  let shutdowns = 0;
  let accepted = false;
  await page.route("**/api/v1/runtime/lifecycle", (route) =>
    route.fulfill({
      json: { managed: true, closing: false, pending_runs: pending },
    }),
  );
  await page.route("**/api/v1/runtime/shutdown", (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({});
    accepted = true;
    shutdowns++;
    return route.fulfill({ status: 202, json: { status: "stopping" } });
  });
  await page.route("**/api/v1/health", (route) =>
    accepted
      ? route.abort("connectionrefused")
      : route.fulfill({ json: { status: "ok" } }),
  );
  return () => shutdowns;
}

test("idle exit sends authenticated shutdown and unmounts workspace", async ({
  page,
}) => {
  const count = await lifecycle(page);
  await openApp(page);
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toBeVisible();
  expect(count()).toBe(1);
  await expect(page.getByRole("navigation", { name: "主导航" })).toHaveCount(0);
});

test("pending tasks require confirmation; declining keeps the program open", async ({
  page,
}) => {
  const count = await lifecycle(page, 2);
  await openApp(page);
  const declined = new Promise<void>((resolve) =>
    page.once("dialog", async (dialog) => {
      expect(dialog.message()).toContain("2");
      await dialog.dismiss();
      resolve();
    }),
  );
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await declined;
  await expect(
    page.getByRole("button", { name: "退出 Learning OS", exact: true }),
  ).toBeEnabled();
  expect(count()).toBe(0);
  page.once("dialog", (dialog) => dialog.accept());
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toBeVisible();
  expect(count()).toBe(1);
});

test("shutdown rejection preserves workspace and offers retry without claiming success", async ({
  page,
}) => {
  const count = await lifecycle(page);
  const rejected = (route: import("@playwright/test").Route) =>
    route.fulfill({
      status: 409,
      json: {
        error: {
          code: "LAUNCHER_REQUIRED",
          message: "请从桌面启动脚本启动 Learning OS。",
        },
      },
    });
  await page.route("**/api/v1/runtime/shutdown", rejected);
  await openApp(page);
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "请从桌面启动脚本启动 Learning OS",
  );
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toHaveCount(0);
  expect(count()).toBe(0);
  await page.unroute("**/api/v1/runtime/shutdown", rejected);
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toBeVisible();
  expect(count()).toBe(1);
});

test("accepted shutdown remains stopping while health is still reachable", async ({
  page,
}) => {
  await lifecycle(page);
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({ json: { status: "ok" } }),
  );
  await openApp(page);
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(
    page.getByText("正在退出 Learning OS…", { exact: true }),
  ).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toHaveCount(0);
});

test("exit waits for a delayed connection refusal without restarting the request too early", async ({ page }) => {
  await lifecycle(page);
  await page.route("**/api/v1/health", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 3000));
    await route.abort("connectionrefused").catch(() => undefined);
  });
  await openApp(page);
  await page.getByRole("button", { name: "退出 Learning OS", exact: true }).click();
  await expect(page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true })).toBeVisible({ timeout: 10000 });
});

test("losing the shutdown response cannot claim successful exit", async ({
  page,
}) => {
  await lifecycle(page);
  await page.route("**/api/v1/runtime/shutdown", (route) =>
    route.abort("connectionrefused"),
  );
  await openApp(page);
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("退出失败");
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  await expect(
    page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true }),
  ).toHaveCount(0);
});

test("a health request timeout alone cannot claim that the service has stopped", async ({ page }) => {
  await lifecycle(page);
  await page.route("**/api/v1/health", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 9000));
    await route.fulfill({ json: { status: "ok" } }).catch(() => undefined);
  });
  await openApp(page);
  await page.getByRole("button", { name: "退出 Learning OS", exact: true }).click();
  await page.waitForTimeout(8500);
  await expect(page.getByText("正在退出 Learning OS…", { exact: true })).toBeVisible();
  await expect(page.getByText("Learning OS 已退出，可关闭此页面。", { exact: true })).toHaveCount(0);
});

test("independent Learning dirty guard preserves editor when exit is declined", async ({
  page,
}) => {
  const count = await lifecycle(page);
  await openApp(page);
  await page.getByRole("button", { name: "新建学习", exact: true }).click();
  await page.getByLabel("学习名称").fill("需要保留的学习草稿");
  page.once("dialog", (dialog) => dialog.dismiss());
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .click();
  await expect(page.getByLabel("学习名称")).toHaveValue("需要保留的学习草稿");
  expect(count()).toBe(0);
});

test("new project form cannot be silently discarded on exit", async ({
  page,
}) => {
  const count = await lifecycle(page);
  await openApp(page);
  await page
    .getByRole("button", { name: "新建项目", exact: true })
    .first()
    .click();
  await page.getByLabel("项目名称").fill("尚未保存的项目");
  page.once("dialog", (dialog) => dialog.dismiss());
  // Exercise the app guard while the modal is mounted; normal pointer events
  // on the sidebar are blocked by the modal overlay.
  await page
    .getByRole("button", { name: "退出 Learning OS", exact: true })
    .evaluate((button: HTMLButtonElement) => button.click());
  expect(count()).toBe(0);
  await expect(page.getByLabel("项目名称")).toHaveValue("尚未保存的项目");
});

test("practice editor unsaved draft confirmation can cancel exit", async ({
  page,
}) => {
  const api = await controlledApi();
  const response = await api.post("/api/v1/projects", {
    data: { title: "退出草稿验证", goal: "草稿保留" },
  });
  expect(response.ok()).toBeTruthy();
  const project = (await response.json()) as { id: string };
  try {
    const spaces = (await (
      await api.get(`/api/v1/projects/${project.id}/spaces`)
    ).json()) as { id: string; capabilities: string[] }[];
    const space = spaces.find((item) =>
      item.capabilities.includes("learning"),
    )!;
    const created = await api.post(`/api/v1/spaces/${space.id}/practices`, {
      data: {
        type: "coding",
        title: "草稿练习",
        instructions: "保留编辑",
        coding_config: {
          language: "python",
          starter_code: "def add(a, b):\n    pass\n",
          solution: "def add(a,b): return a+b",
          test_code: "import unittest\n",
        },
      },
    });
    expect(created.ok()).toBeTruthy();
    const practice = await created.json() as { id: string };
    const count = await lifecycle(page);
    await openApp(page, project.id);
    const practiceRoute = new URLSearchParams({
      view: "learning", project: project.id, space: space.id,
      tab: "practice", practice: practice.id,
    });
    await page.goto(`/?${practiceRoute}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await page
      .getByLabel("Python 代码", { exact: true })
      .fill("def add(a, b): return a + b");
    page.once("dialog", async (dialog) => {
      expect(dialog.message()).toContain("未保存");
      await dialog.dismiss();
    });
    await page
      .getByRole("button", { name: "退出 Learning OS", exact: true })
      .click();
    expect(count()).toBe(0);
    await expect(page.getByLabel("Python 代码", { exact: true })).toHaveValue(
      "def add(a, b): return a + b",
    );
  } finally {
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});

test("older autosave response cannot discard newer composer edits on exit", async ({ page }) => {
  const api = await controlledApi();
  const response = await api.post("/api/v1/projects", { data: { title: "退出防抖验证", goal: "保留新草稿" } });
  expect(response.ok()).toBeTruthy();
  const project = await response.json() as { id: string };
  let releaseSave: (() => void) | undefined;
  const release = new Promise<void>((resolve) => { releaseSave = resolve; });
  let saveStarted: (() => void) | undefined;
  const started = new Promise<void>((resolve) => { saveStarted = resolve; });
  try {
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
      id: string; capabilities: string[];
    }[];
    const learningSpace = spaces.find(space => space.capabilities.includes("learning"))!;
    const createdSession = await (await api.post(`/api/v1/spaces/${learningSpace.id}/sessions`, {
      data: { title: "退出防抖验证" },
    })).json() as { session: { id: string } };
    const count = await lifecycle(page);
    await openApp(page, project.id);
    const sessionRoute = new URLSearchParams({
      view: "learning", project: project.id, space: learningSpace.id,
      tab: "session", session: createdSession.session.id,
    });
    await page.goto(`/?${sessionRoute}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    const composer = page.getByLabel("给当前导师留言", { exact: true });
    await expect(composer).toBeVisible();
    await page.route("**/api/v1/sessions/*/drafts/message_composer/default", async (route) => {
      if (route.request().method() !== "PUT") return route.continue();
      const saved = await route.fetch();
      saveStarted!();
      await release;
      await route.fulfill({ response: saved });
    });
    await composer.fill("第一个正在保存的版本");
    await started;
    await composer.fill("保存期间继续输入的新版本");
    const acknowledged = page.waitForResponse((response) =>
      response.request().method() === "PUT" && response.url().includes("/drafts/message_composer/default"));
    releaseSave!();
    await acknowledged;
    await expect(composer).toHaveValue("保存期间继续输入的新版本");
    page.once("dialog", (dialog) => dialog.dismiss());
    await page.getByRole("button", { name: "退出 Learning OS", exact: true }).click();
    await expect(composer).toHaveValue("保存期间继续输入的新版本");
    expect(count()).toBe(0);
  } finally {
    releaseSave?.();
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }
});
