import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { expectInFrame, openApp } from "./helpers";

const driveModel = promisify(execFile);

async function completeGeneration(runId: string, mode: "initial" | "revision" | "invalid") {
  const launcher = resolve("../backend/.venv/Scripts/python.exe");
  const base = process.env.PLAYWRIGHT_BASE_PYTHON;
  await driveModel(base || launcher, ["-B", resolve("tests/f2_model_fixture.py"),
    "--data-dir", process.env.PLAYWRIGHT_TEST_DATA_DIR!, "--run-id", runId, "--planner", mode], {
    cwd: resolve("../backend"), encoding: "utf8", timeout: 30_000,
    env: { ...process.env, ...(base ? { __PYVENV_LAUNCHER__: launcher } : {}) },
  });
}

function waitForGeneration(page: Page, path: string) {
  return page.waitForResponse(response => new URL(response.url()).pathname === `${path}/generate`
    && response.request().method() === "POST");
}

async function readQueuedRun(response: Awaited<ReturnType<typeof waitForGeneration>>) {
  expect(response.status()).toBe(201);
  expect(response.request().postDataJSON()).toMatchObject({ record_in_discussion: true });
  const run = await response.json() as { id: string; session_id: string; status: string; kind: string };
  expect(run).toMatchObject({ status: "queued", kind: "graph_generate" });
  return run;
}

async function openBlankPlanner(page: Page, request: APIRequestContext) {
  const created = await request.post("/api/v1/projects", {
    data: { title: `AI 路线共创 ${crypto.randomUUID()}` },
  });
  expect(created.ok()).toBeTruthy();
  const { id } = await created.json() as { id: string };
  const overview = await request.get(`/api/v1/projects/${id}/overview`);
  expect(overview.ok()).toBeTruthy();
  const { graphs } = await overview.json() as { graphs: { id: string }[] };
  const path = `/api/v1/graphs/${graphs[0].id}/planning`;
  await openApp(page, id);
  await page.getByRole("button", { name: "路线共创", exact: true }).click();
  return { path, planner: page.getByRole("region", { name: "路线共创", exact: true }) };
}

test("空白路线共创打开和刷新均不写库，发送前即可选择快捷需求或输入需求", async ({ page, request }) => {
  const writes: string[] = [];
  page.on("request", outgoing => {
    if (outgoing.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(outgoing.method())) {
      writes.push(outgoing.url());
    }
  });
  const { path, planner } = await openBlankPlanner(page, request);
  await page.reload();

  await expect(planner.getByRole("textbox", { name: "路线讨论输入", exact: true })).toBeEnabled();
  for (const name of ["零基础系统入门", "期末考试速通", "面向实战与项目应用", "结合已有基础查漏补缺"]) {
    await expect(planner.getByRole("button", { name, exact: true })).toBeEnabled();
  }
  await expect(planner.getByRole("button", { name: "或从空白手动创建", exact: true })).toBeVisible();
  await expect(planner.getByLabel("候选目标", { exact: true })).toHaveCount(0);
  const composer = planner.getByRole("textbox", { name: "路线讨论输入", exact: true });
  const initialHeight = (await composer.boundingBox())!.height;
  await composer.fill(Array(20).fill("补充路线需求").join("\n"));
  await expect.poll(async () => (await composer.boundingBox())!.height).toBe(160);
  await composer.fill("保留未发送需求");
  await expect.poll(async () => (await composer.boundingBox())!.height).toBe(initialHeight);
  await composer.press("End");
  await composer.press("Shift+Enter");
  await expect(composer).toHaveValue("保留未发送需求\n");
  await composer.dispatchEvent("keydown", {key: "Enter", bubbles: true, isComposing: true});
  await composer.dispatchEvent("keydown", {key: "Enter", keyCode: 229, bubbles: true});
  await page.reload();
  await expect(composer).toHaveValue("保留未发送需求\n");
  const state = await request.get(path);
  expect(state.ok()).toBeTruthy();
  expect((await state.json()).workspace).toBeNull();
  expect(writes).toEqual([]);
});

test("从快捷需求生成初稿，后续对话基于手工微调生成差异并可确认启用", async ({ page, request }) => {
  test.setTimeout(45_000);
  const { path, planner } = await openBlankPlanner(page, request);
  const discussion = planner.getByRole("region", { name: "路线讨论", exact: true });
  const preview = planner.getByRole("region", { name: "候选路线编辑", exact: true });
  const composer = discussion.getByRole("textbox", { name: "路线讨论输入", exact: true });
  const cards = preview.locator("article.planner-node-card");

  let receivedStart = () => {};
  let releaseStart = () => {};
  const starting = new Promise<void>(resolve => {receivedStart = resolve;});
  const heldStart = new Promise<void>(resolve => {releaseStart = resolve;});
  await page.route(url => url.pathname === path, async route => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    receivedStart();
    await heldStart;
    return route.fulfill({response});
  });
  const firstGeneration = waitForGeneration(page, path);
  await discussion.getByRole("button", { name: "零基础系统入门", exact: true }).click();
  await starting;
  try {await composer.fill("首轮请求期间继续写下一条");} finally {releaseStart();}
  const firstRun = await readQueuedRun(await firstGeneration);
  await expect(discussion.locator("article.message.user")).toContainText("零基础系统入门");
  await expect(composer).toHaveValue("首轮请求期间继续写下一条");
  await completeGeneration(firstRun.id, "initial");

  const goal = preview.getByLabel("候选目标", { exact: true });
  await expect(goal).toHaveValue("能够用 Python 编写小型命令行程序");
  await expect(discussion.locator("article.message.assistant")).toContainText("能够用 Python 编写小型命令行程序");
  await expect(cards).toHaveCount(2);
  const expressionCard = cards.filter({ has: page.getByText("变量与表达式", { exact: true }) });
  await expect(expressionCard).toContainText("解释变量和基本运算");
  await expect(expressionCard).toContainText("算术运算");
  const theoryCard = cards.filter({ has: page.getByText("控制流理论", { exact: true }) });
  await expect(theoryCard).toContainText(/前置.*变量与表达式/);

  const original = await (await request.get(path)).json();
  expect(original.active_version).toBeNull();
  await goal.fill("能够用 Python 自动整理本地文件");
  const feedback = "删掉控制流理论，增加文件整理实战，并强化表达式练习。";
  await page.route(url => url.pathname === `${path}/generate`, async route => {
    const response = await route.fetch();
    if (response.status() === 201) await completeGeneration((await response.json()).id, "revision");
    await route.fulfill({response});
  }, {times: 1});
  const manualSave = page.waitForResponse(response => new URL(response.url()).pathname === `${path}/candidates`
    && response.request().method() === "POST");
  const nextGeneration = waitForGeneration(page, path);
  await composer.fill(feedback);
  await composer.press("Enter");
  const saved = await manualSave;
  expect(saved.status()).toBe(201);
  const manual = await saved.json();
  expect(manual.candidate.id).not.toBe(original.candidate.id);
  const queued = await nextGeneration;
  expect(queued.request().postDataJSON()).toMatchObject({
    candidate_version_id: manual.candidate.id, feedback,
  });
  const nextRun = await readQueuedRun(queued);
  expect(nextRun.session_id).toBe(firstRun.session_id);

  await expect(discussion.locator("article.message.user").filter({ hasText: feedback })).toBeVisible();
  await expect(discussion.locator("article.message.assistant").last()).toContainText("能够用 Python 自动整理本地文件");
  await expect(preview.getByLabel("路线变更统计")).toHaveText("新增 1 · 修改 1 · 移除 1");
  const edited = cards.filter({ has: page.getByText("变量与表达式实练", { exact: true }) });
  await expect(edited).toContainText("已修改");
  const added = cards.filter({ has: page.getByText("文件整理实战", { exact: true }) });
  await expect(added).toContainText("新增");
  await expect(added).toContainText(/前置.*变量与表达式实练/);
  await expect(theoryCard).toHaveCount(0);
  await expect(preview.getByText("控制流理论", { exact: false }).first()).toBeVisible();

  const updated = await (await request.get(path)).json();
  expect(updated.candidate.id).not.toBe(manual.candidate.id);
  await expect(preview.getByLabel("路线版本预览", { exact: true })).toHaveValue(updated.candidate.id);
  page.once("dialog", dialog => dialog.accept());
  await preview.getByRole("button", { name: "确认启用此路线", exact: true }).click();
  await expect.poll(async () => (await (await request.get(path)).json()).active_version?.id)
    .toBe(updated.candidate.id);
});

test("刷新后可从格式失败恢复，取消排队生成后可继续发送", async ({ page, request }) => {
  const { path, planner } = await openBlankPlanner(page, request);
  const composer = planner.getByRole("textbox", { name: "路线讨论输入", exact: true });
  const send = planner.getByRole("button", { name: "发送", exact: true });
  const firstGeneration = waitForGeneration(page, path);
  await composer.fill("一分钟内理解 Python 文件路径");
  await send.click();
  const first = await readQueuedRun(await firstGeneration);
  await expect(planner.getByRole("button", { name: "取消当前任务", exact: true })).toBeVisible();
  await expect(planner.getByRole("button", { name: "重置状态", exact: true })).toBeVisible();
  await expect(composer).toBeEnabled();
  await expect(send).toBeDisabled();
  await completeGeneration(first.id, "invalid");
  const failed = await (await request.get(`/api/v1/runs/${first.id}`)).json();
  expect(failed).toMatchObject({ status: "failed", error: expect.stringContaining("AI 返回的路线格式有误") });
  await expect(page.getByLabel("运行入口", { exact: true }).locator("summary")).toContainText("失败/中断 1");

  await page.reload();
  await expect(planner.getByText(/AI 返回的路线格式有误/)).toBeVisible();
  await expect(planner.getByRole("button", { name: "重新生成", exact: true })).toBeVisible();
  await expect(composer).toBeEnabled();
  await composer.fill("改为用三个例子说明路径拼接");
  await expect(send).toBeEnabled();
  const secondGeneration = waitForGeneration(page, path);
  await send.click();
  const second = await readQueuedRun(await secondGeneration);
  const cancel = planner.getByRole("button", { name: "取消当前任务", exact: true });
  const retainedInput = "下一轮请解释相对路径";
  await expect(cancel).toBeVisible();
  await composer.fill(retainedInput);
  await expect(send).toBeDisabled();
  await cancel.click();
  await expect.poll(async () => (await (await request.get(`/api/v1/runs/${second.id}`)).json()).status)
    .toBe("cancelled");
  await expect(composer).toHaveValue(retainedInput);
  await expect(send).toBeEnabled();
  const thirdGeneration = waitForGeneration(page, path);
  await send.click();
  const final = await thirdGeneration;
  expect(final.request().postDataJSON()).toMatchObject({ feedback: retainedInput });
  const third = await readQueuedRun(final);
  expect(third.id).not.toBe(second.id);
  await expect(planner.locator("article.message.user").filter({ hasText: retainedInput })).toBeVisible();
  await planner.getByRole("button", { name: "取消当前任务", exact: true }).click();
});

for (const [width, height] of [[1366,768], [1024,768], [390,844]]) {
  test(`共创首屏 ${width} 输入与发送完整可用`, async ({page, request}) => {
    await page.setViewportSize({width, height});
    const {planner} = await openBlankPlanner(page, request);
    const input = planner.locator(".planner-composer textarea");
    await expect(input).toBeEnabled();
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => scrollY)).toBe(0);
    await expectInFrame(page, input, ".planner-discussion");
    await input.fill("长输入自动增长\n".repeat(12));
    await expectInFrame(page, input, ".planner-discussion");
    await expectInFrame(page, planner.locator(".discussion-send"), ".planner-discussion");
    if (width === 390) await planner.getByRole("button", {name: "查看预览"}).click();
    await expect(planner.locator(".planner-candidate")).toBeInViewport();
  });
}
