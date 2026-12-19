import { expect, test, type Page } from "@playwright/test";
import { controlledApi, expectInFrame, openApp } from "./helpers";

test.setTimeout(45000);

test("R2 a late main selection cannot steal an auxiliary Session or discard its new draft", async ({page}) => {
  const f = await fixture(page);
  let release!: () => void;
  const held = new Promise<void>(done => {release = done;});
  let started!: () => void;
  const incoming = new Promise<void>(done => {started = done;});
  let delayed = false;
  try {
    const aux = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    await expect(page.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();
    await page.route(`**/sessions/${f.auxiliary.id}/messages`, async route => {
      if (route.request().method() !== "GET" || delayed) {await route.continue(); return;}
      delayed = true;
      const response = await route.fetch(); started(); await held; await route.fulfill({response});
    });
    await page.getByRole("button", {name: "打开主会话 技术辅助历史", exact: true}).click();
    await incoming;
    await aux.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await aux.getByLabel("辅助讨论消息", {exact: true}).fill("辅助区刚输入的文本必须保留");
    release();
    await expect(page.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toBeEnabled();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("辅助区刚输入的文本必须保留");
    await expect(page.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toHaveAttribute("aria-current", "true");
  } finally {release(); await f.cleanup();}
});

test("R2 narrow history selection returns to the selected primary conversation", async ({page}, testInfo) => {
  const f = await fixture(page);
  try {
    await page.setViewportSize({width: 760, height: 850});
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();
    await page.setViewportSize({width: 390, height: 844});
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({path: testInfo.outputPath("isolated-mobile.png"), fullPage: true});
  } finally {await f.cleanup();}
});

test("R2 a stale primary poll cannot put a sent draft back into the composer", async ({page}) => {
  const f = await fixture(page);
  let release!: () => void;
  const held = new Promise<void>(done => {release = done;});
  let started!: () => void;
  const incoming = new Promise<void>(done => {started = done;});
  let delayed = false;
  try {
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const editor = primary.getByLabel("和 Work Agent 讨论", {exact: true});
    await editor.fill("只发送一次的主会话消息");
    await expect.poll(async () => (await (await f.api.get(`/api/v1/sessions/${f.main.id}/drafts/message_composer/default`)).json()).content).toBe("只发送一次的主会话消息");
    await expect(primary.getByRole("button", {name: "发送", exact: true})).toBeEnabled();
    await page.route(`**/sessions/${f.main.id}/drafts/message_composer/default`, async route => {
      if (route.request().method() !== "GET" || delayed) {await route.continue(); return;}
      delayed = true;
      const response = await route.fetch();
      started(); await held; await route.fulfill({response});
    });
    await incoming;
    await primary.getByRole("button", {name: "发送", exact: true}).click();
    await expect(editor).toHaveValue("");
    const delivered = page.waitForResponse(r => r.request().method() === "GET" && r.url().endsWith(`/sessions/${f.main.id}/drafts/message_composer/default`));
    release();
    await delivered;
    await page.waitForTimeout(80);
    expect(await editor.inputValue()).toBe("");
    expect((await (await f.api.get(`/api/v1/sessions/${f.main.id}/messages`)).json()).length).toBe(1);
  } finally {release(); await f.cleanup();}
});

test("R2 auxiliary CAS conflicts retain local text, stop retries and require confirmed rereading", async ({page}) => {
  const f = await fixture(page);
  try {
    const aux = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    await aux.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toBeEnabled();
    const path = `/api/v1/sessions/${f.auxiliary.id}/drafts/message_composer/default`;
    const saved = await (await f.api.get(path)).json();
    expect((await f.api.put(path, {data: {content: "另一窗口已保存", expected_revision: saved.revision}})).ok()).toBeTruthy();
    let writes = 0;
    page.on("request", r => {if (r.method() === "PUT" && r.url().endsWith(path)) writes++;});
    await aux.getByLabel("辅助讨论消息", {exact: true}).fill("当前窗口未保存");
    await expect(aux.getByRole("alert")).toBeVisible();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("当前窗口未保存");
    await page.waitForTimeout(1500);
    expect(writes).toBe(1);
    page.once("dialog", d => d.dismiss());
    await aux.getByRole("button", {name: "重新读取辅助会话", exact: true}).click();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("当前窗口未保存");
    page.once("dialog", d => d.accept());
    await aux.getByRole("button", {name: "重新读取辅助会话", exact: true}).click();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("另一窗口已保存");
    await expect(page.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toHaveAttribute("aria-current", "true");
  } finally {await f.cleanup();}
});

test("R2 late auxiliary saves preserve newer typing and guard project navigation", async ({page}) => {
  const f = await fixture(page);
  let release!: () => void;
  const held = new Promise<void>(done => {release = done;});
  let started!: () => void;
  const incoming = new Promise<void>(done => {started = done;});
  let delayed = false;
  try {
    const aux = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await aux.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await page.route(`**/sessions/${f.auxiliary.id}/drafts/message_composer/default`, async route => {
      if (route.request().method() !== "PUT" || delayed) {await route.continue(); return;}
      delayed = true;
      const response = await route.fetch(); started(); await held; await route.fulfill({response});
    });
    await aux.getByLabel("辅助讨论消息", {exact: true}).fill("请求中的文本");
    await incoming;
    await aux.getByLabel("辅助讨论消息", {exact: true}).fill("等待时继续输入的新文本");
    await page.getByRole("button", {name: "Learning", exact: true}).click();
    await expect(aux).toBeVisible();
    release();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("等待时继续输入的新文本");
    await expect(aux.getByText("辅助草稿已保存", {exact: true})).toBeVisible();
    const draft = await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}/drafts/message_composer/default`)).json();
    expect(draft.content).toBe("等待时继续输入的新文本");
  } finally {release(); await f.cleanup();}
});

test("R2 auxiliary restore rejects foreign ownership before reading its messages or draft", async ({page}) => {
  const f = await fixture(page);
  const other = await (await f.api.post("/api/v1/projects", {data: {title: "另一个项目", goal: "隔离"}})).json();
  try {
    const spaces = await (await f.api.get(`/api/v1/projects/${other.id}/spaces`)).json();
    const space = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("work"));
    const foreign = await (await f.api.post(`/api/v1/spaces/${space.id}/sessions`, {data: {title: "外部历史"}})).json();
    await page.evaluate(({key, id}) => localStorage.setItem(key, id), {key: `learning-os-work-discussion:${f.project.id}:${f.work.id}`, id: foreign.session.id});
    const bodyReads: string[] = [];
    page.on("request", r => {if (r.url().includes(`/sessions/${foreign.session.id}/`)) bodyReads.push(r.url());});
    await page.reload(); await enterWork(page);
    const aux = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await expect(aux.getByRole("alert")).toContainText("不属于当前项目和 Space");
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toBeDisabled();
    expect(bodyReads).toEqual([]);
  } finally {await f.api.delete(`/api/v1/projects/${other.id}`); await f.cleanup();}
});

test("R2 paused auxiliary history only resumes explicitly and completed history stays read only", async ({page}) => {
  const f = await fixture(page);
  try {
    let detail = await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}`)).json();
    expect((await f.api.patch(`/api/v1/sessions/${f.auxiliary.id}`, {data: {status: "paused", expected_revision: detail.session.revision}})).ok()).toBeTruthy();
    const aux = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await aux.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toBeDisabled();
    detail = await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}`)).json();
    expect(detail.session.status).toBe("paused");
    await aux.getByRole("button", {name: "恢复辅助会话", exact: true}).click();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toBeEnabled();
    detail = await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}`)).json();
    expect((await f.api.patch(`/api/v1/sessions/${f.auxiliary.id}`, {data: {status: "completed", expected_revision: detail.session.revision}})).ok()).toBeTruthy();
    await expect(aux.getByLabel("辅助讨论消息", {exact: true})).toBeDisabled();
    await expect(aux.getByRole("button", {name: "恢复辅助会话", exact: true})).toHaveCount(0);
  } finally {await f.cleanup();}
});

async function enterWork(page: Page) {
  await page.getByRole("button", {name: "Work", exact: true}).click();
  await page.getByRole("navigation", {name: "项目 Space"}).getByRole("button", {name: "工作 Work"}).click();
}

async function fixture(page: Page, legacyDiscussion?: boolean) {
  await page.setViewportSize({width: 1440, height: 900});
  await page.goto("/");
  await page.evaluate(() => {
    localStorage.removeItem("learning-os-ui-preferences-v1");
    localStorage.removeItem("learning-os-work-discussion-open");
  });
  if (legacyDiscussion !== undefined) {
    await page.evaluate(value => localStorage.setItem("learning-os-work-discussion-open", String(value)), legacyDiscussion);
  }
  await page.reload();
  const api = await controlledApi();
  const project = await (await api.post("/api/v1/projects", {data: {title: "R2 三栏工作", goal: "主工作与辅助讨论分别保留"}})).json() as {id: string};
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as {id: string; capabilities: string[]}[];
  const work = spaces.find(s => s.capabilities.includes("work"))!;
  const create = async (title: string) => {
    const response = await api.post(`/api/v1/spaces/${work.id}/sessions`, {data: {title}});
    expect(response.ok()).toBeTruthy();
    return (await response.json()).session as {id: string; title: string};
  };
  const main = await create("主工作历史");
  const auxiliary = await create("技术辅助历史");
  await openApp(page, project.id);
  await enterWork(page);
  return {api, project, work, main, auxiliary, cleanup: async () => {
    const overview = await (await api.get(`/api/v1/projects/${project.id}/overview`)).json();
    for (const run of overview.runs) if (["queued", "running", "awaiting_approval"].includes(run.status))
      await api.post(`/api/v1/runs/${run.id}/cancel`);
    await api.delete(`/api/v1/projects/${project.id}`);
    await api.dispose();
  }};
}

test("R2 renders navigation history, primary workspace and independent discussion as three actual columns", async ({page}, testInfo) => {
  const f = await fixture(page);
  try {
    const history = page.getByRole("navigation", {name: "Work 会话历史"});
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const discussion = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await expect(history.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toBeVisible();
    await expect(primary).toBeVisible();
    await expect(discussion).toBeVisible();
    const left = (await history.boundingBox())!;
    const middle = (await primary.boundingBox())!;
    const right = (await discussion.boundingBox())!;
    expect(left.x + left.width).toBeLessThanOrEqual(middle.x + 2);
    expect(middle.x + middle.width).toBeLessThanOrEqual(right.x + 2);
    expect(middle.width).toBeGreaterThan(450);
    expect(right.width).toBeGreaterThan(260);
    await history.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const editor = primary.getByLabel("和 Work Agent 讨论", {exact: true});
    await expect(editor).toBeVisible();
    const composer = (await primary.locator(".composer-form").boundingBox())!;
    expect(composer.y + composer.height).toBeLessThanOrEqual(900);
    expect(composer.y + composer.height).toBeGreaterThanOrEqual(middle.y + middle.height - 24);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect((await (await f.api.get(`/api/v1/projects/${f.project.id}/overview`)).json()).runs).toHaveLength(0);
    await discussion.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await expect(discussion.getByLabel("辅助讨论消息", {exact: true})).toBeEnabled();
    await page.screenshot({path: testInfo.outputPath("isolated-desktop.png"), fullPage: true});
  } finally {await f.cleanup();}
});

test("R2 auxiliary messages and drafts stay in a different Session without replacing the main workspace", async ({page}) => {
  const f = await fixture(page);
  try {
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    const history = page.getByRole("navigation", {name: "Work 会话历史"});
    await history.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    await auxiliary.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await primary.getByLabel("和 Work Agent 讨论", {exact: true}).fill("主工作区的独立草稿");
    await auxiliary.getByLabel("辅助讨论消息", {exact: true}).fill("只发送到辅助会话的问题");
    await auxiliary.getByRole("button", {name: "发送辅助消息", exact: true}).click();
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("");
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toHaveValue("主工作区的独立草稿");
    await expect(history.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toHaveAttribute("aria-current", "true");
    expect(await (await f.api.get(`/api/v1/sessions/${f.main.id}/messages`)).json()).toHaveLength(0);
    const auxMessages = await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}/messages`)).json();
    expect(auxMessages.map((m: {content: string}) => m.content)).toEqual(["只发送到辅助会话的问题"]);
    await expect(page.getByRole("dialog", {name: "运行详情"})).toHaveCount(0);
    await auxiliary.getByLabel("辅助讨论消息", {exact: true}).fill("辅助会话刷新后恢复的草稿");
    await expect(auxiliary.getByText("辅助草稿已保存", {exact: true})).toBeVisible();
    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();
    await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("辅助会话刷新后恢复的草稿");
    await page.reload();
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toHaveValue("主工作区的独立草稿");
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("辅助会话刷新后恢复的草稿");
    expect(await (await f.api.get(`/api/v1/spaces/${f.work.id}/sessions`)).json()).toHaveLength(2);
  } finally {await f.cleanup();}
});

test("R2 explicitly creates auxiliary Sessions and keeps the primary Session when the panel is reopened", async ({page}) => {
  const f = await fixture(page);
  try {
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    const response = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(`/spaces/${f.work.id}/sessions`));
    await auxiliary.getByRole("button", {name: "新建辅助讨论", exact: true}).click();
    const created = (await (await response).json()).session;
    expect(created.id).not.toBe(f.main.id);
    expect(created.space_id).toBe(f.work.id);
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toBeEnabled();
    await expect(auxiliary.getByLabel("辅助讨论会话")).toHaveValue(created.id);
    await expect(page.getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toHaveAttribute("aria-current", "true");
    await expect(page.getByRole("button", {name: `打开主会话 ${created.title}`, exact: true})).toBeDisabled();
    expect((await (await f.api.get(`/api/v1/projects/${f.project.id}/overview`)).json()).runs).toHaveLength(0);
  } finally {await f.cleanup();}
});

test("R2 narrow screens can return from auxiliary discussion without losing the main draft or overflowing", async ({page}) => {
  const f = await fixture(page);
  try {
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await primary.getByLabel("和 Work Agent 讨论", {exact: true}).fill("窄屏仍保留主工作");
    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();
    await page.setViewportSize({width: 760, height: 850});
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();
    await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
    await expect(auxiliary).toBeVisible();
    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toHaveValue("窄屏仍保留主工作");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  } finally {await f.cleanup();}
});

test("U3 desktop navigation collapses to a labeled icon rail and restores its saved width", async ({page}) => {
  const f = await fixture(page);
  try {
    const sidebar = page.locator(".sidebar");
    const nav = page.getByRole("navigation", {name: "主导航", exact: true});
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const expandedWidth = (await sidebar.boundingBox())!.width;
    const expandedContentWidth = (await primary.boundingBox())!.width;

    const collapse = page.getByRole("button", {name: "收起主导航", exact: true});
    await expect(collapse).toBeVisible();
    await expect(collapse).toHaveAttribute("aria-expanded", "true");
    await collapse.focus();
    await page.keyboard.press("Enter");
    const expand = page.getByRole("button", {name: "展开主导航", exact: true});
    await expect(expand).toBeFocused();
    await expect(expand).toHaveAttribute("aria-expanded", "false");
    await expect(nav.getByRole("button", {name: "Learning", exact: true})).toBeVisible();
    await expect(nav.getByRole("button", {name: "Work", exact: true})).toHaveAttribute("title", "Work");
    const collapsedWidth = (await sidebar.boundingBox())!.width;
    const collapsedContentWidth = (await primary.boundingBox())!.width;
    expect(collapsedWidth).toBeLessThan(100);
    expect(expandedWidth - collapsedWidth).toBeGreaterThan(100);
    expect(collapsedContentWidth).toBeGreaterThan(expandedContentWidth + 100);

    await page.keyboard.press("Enter");
    await expect(collapse).toBeFocused();
    await expect.poll(async () => (await sidebar.boundingBox())!.width).toBeGreaterThan(expandedWidth - 2);
    await expect.poll(async () => (await primary.boundingBox())!.width).toBeGreaterThan(expandedContentWidth - 2);
    await page.keyboard.press("Enter");
    await expect(expand).toBeFocused();

    await page.reload();
    await expect(page.locator(".app-shell")).toHaveClass(/sidebar-collapsed/);
    await expect(page.getByRole("button", {name: "展开主导航", exact: true})).toBeVisible();
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();

    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    const closeDiscussion = auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true});
    await closeDiscussion.click();
    await expect(primary).toBeVisible();

    for (const width of [640, 760, 1050, 1440]) {
      await page.setViewportSize({width, height: 520});
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await expect(primary).toBeVisible();
      await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
      await expect(auxiliary).toBeVisible();
      if (width <= 1050) await expect(primary).toBeHidden();
      else await expect(primary).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await closeDiscussion.click();
      await expect(primary).toBeVisible();
    }
    await page.setViewportSize({width: 640, height: 520});
    await page.getByRole("button", {name: "切换导航菜单", exact: true}).click();
    await expect(nav.getByRole("button", {name: "Learning", exact: true})).toBeVisible();
    await expect(page.getByRole("navigation", {name: "Work 会话历史"}).getByRole("button", {name: "打开主会话 主工作历史", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "关闭导航菜单", exact: true}).click();

    // A 720x450 CSS viewport is the visible area of a 1440x900 display at 200% zoom.
    await page.setViewportSize({width: 720, height: 450});
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    const composer = await primary.locator(".composer-form").boundingBox();
    expect(composer).not.toBeNull();
    expect(composer!.y + composer!.height).toBeLessThanOrEqual(450);
  } finally {await f.cleanup();}
});

test("U3 reads the legacy discussion preference and persists its replacement", async ({page}) => {
  const f = await fixture(page, false);
  try {
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await expect(auxiliary).toBeHidden();
    const stored = await page.evaluate(() => ({
      current: JSON.parse(localStorage.getItem("learning-os-ui-preferences-v1") || "{}"),
      legacy: localStorage.getItem("learning-os-work-discussion-open"),
    }));
    expect(stored.current.workDiscussionOpen).toBe(false);
    expect(stored.legacy).toBe("false");

    await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
    await expect(auxiliary).toBeVisible();
    await page.reload();
    await expect(auxiliary).toBeVisible();
    const current = await page.evaluate(() => JSON.parse(localStorage.getItem("learning-os-ui-preferences-v1") || "{}"));
    expect(current.workDiscussionOpen).toBe(true);
  } finally {await f.cleanup();}
});

test("U3 exit still asks before abandoning both main and auxiliary drafts", async ({page}) => {
  const start = Date.now();
  await page.clock.install({time: start});
  const f = await fixture(page);
  try {
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await auxiliary.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toBeEnabled();
    // Both drafts must still be unsaved when we try to exit, even on a slow CI host.
    await page.clock.pauseAt(start + 60_000);
    await primary.getByLabel("和 Work Agent 讨论", {exact: true}).fill("退出前主工作草稿");
    await auxiliary.getByLabel("辅助讨论消息", {exact: true}).fill("退出前辅助草稿");

    const prompts: string[] = [];
    let shutdownCalls = 0;
    page.on("dialog", async dialog => {
      prompts.push(dialog.message());
      if (prompts.length === 1) await dialog.accept();
      else await dialog.dismiss();
    });
    await page.route("**/api/v1/runtime/shutdown", async route => {
      if (route.request().method() === "POST") shutdownCalls++;
      await route.continue();
    });

    await page.getByRole("button", {name: "退出 Learning OS", exact: true}).click();
    await expect.poll(() => prompts.length).toBe(2);
    expect(prompts[0]).toContain("未保存的草稿");
    expect(prompts[1]).toContain("辅助讨论草稿尚未保存");
    expect(shutdownCalls).toBe(0);
  } finally {await f.cleanup();}
});

test("U3 auxiliary close and restore keeps its Session, draft and message read position", async ({page}) => {
  const f = await fixture(page);
  try {
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    let messageReads = 0;
    await page.route(`**/sessions/${f.auxiliary.id}/messages`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      messageReads++;
      const response = await route.fetch();
      const messages = Array.from({length: 24}, (_, index) => ({
        id: `u3-${index}`,
        role: index % 2 ? "assistant" : "user",
        content: `辅助讨论历史第 ${index + 1} 条。${"保持读位的长消息。".repeat(12)}`,
        created_at: new Date(Date.now() - index * 1000).toISOString(),
      }));
      await route.fulfill({response, json: messages});
    });

    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    await auxiliary.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    const messages = auxiliary.locator(".work-discussion-messages");
    await expect(messages.locator(".domain-message")).toHaveCount(24);
    const readPosition = await messages.evaluate(element => {
      element.scrollTop = element.scrollHeight - element.clientHeight - 70;
      return element.scrollTop;
    });
    expect(readPosition).toBeGreaterThan(0);
    await auxiliary.getByLabel("辅助讨论消息", {exact: true}).fill("收起时仍保留的辅助草稿");
    await expect(auxiliary.getByText("辅助草稿已保存", {exact: true})).toBeVisible();

    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();
    await expect(auxiliary).toBeHidden();
    await expect(primary.getByLabel("和 Work Agent 讨论", {exact: true})).toBeVisible();
    await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
    await expect(auxiliary).toBeVisible();
    await expect(auxiliary.getByLabel("辅助讨论会话")).toHaveValue(f.auxiliary.id);
    await expect(auxiliary.getByLabel("辅助讨论消息", {exact: true})).toHaveValue("收起时仍保留的辅助草稿");
    await expect.poll(() => messages.evaluate(element => element.scrollTop)).toBeGreaterThan(readPosition - 2);
    expect(messageReads).toBe(1);

    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();
    await page.reload();
    await expect(auxiliary).toBeHidden();
    await expect(primary.getByRole("button", {name: "切换辅助讨论", exact: true})).toHaveAttribute("aria-expanded", "false");
  } finally {await f.cleanup();}
});

test("U4 chat state follows persisted generation evidence, stops, and retries as a new turn", async ({page}) => {
  const f = await fixture(page);
  let sendCount = 0;
  let runStatus = "queued";
  let generationStarted = false;
  let cancelCalls = 0;
  const submitted: Array<{content: string; request_id: string}> = [];
  const messages: Array<Record<string, unknown>> = [];
  const run = (index: number) => ({
    id: `u4-chat-${index}`, project_id: f.project.id, session_id: f.main.id,
    kind: "chat", status: runStatus, result: {}, input_data: {},
    permission_level: 0, cancel_requested: runStatus === "cancelled",
    progress: {generation_started: generationStarted},
  });
  try {
    await page.route(`**/sessions/${f.main.id}`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      const detail = await response.json();
      detail.runs = sendCount ? [run(sendCount)] : [];
      await route.fulfill({response, json: detail});
    });
    await page.route(`**/sessions/${f.main.id}/messages`, async route => {
      if (route.request().method() === "GET") {
        const response = await route.fetch();
        await route.fulfill({response, json: messages});
        return;
      }
      const request = route.request().postDataJSON() as {content: string; request_id: string};
      submitted.push(request);
      sendCount++;
      runStatus = "queued";
      generationStarted = false;
      const message = {
        id: `u4-message-${sendCount}`, session_id: f.main.id, seq: sendCount,
        role: "user", content: request.content, request_id: request.request_id,
        run_id: `u4-chat-${sendCount}`, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
      };
      messages.push(message);
      await route.fulfill({status: 201, contentType: "application/json", body: JSON.stringify({
        message, run: run(sendCount), draft_cleared: false,
        draft_state: {session_id: f.main.id, kind: "message_composer", target_id: "default", content: "", revision: 1},
      })});
    });
    await page.route(/\/api\/v1\/runs\/u4-chat-\d+(?:\/(?:cancel|events))?$/, async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith("/cancel")) {
        cancelCalls++;
        runStatus = "cancelled";
        return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(run(sendCount))});
      }
      if (path.endsWith("/events")) return route.fulfill({status: 200, contentType: "text/event-stream", body: ""});
      if (route.request().method() === "GET")
        return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(run(sendCount))});
      return route.continue();
    });

    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    await primary.getByLabel("和 Work Agent 讨论", {exact: true}).fill("请解释这个状态变化");
    await primary.getByRole("button", {name: "发送", exact: true}).click();
    const state = primary.getByLabel("AI 回复状态", {exact: true});
    await expect(state).toContainText("已排队，等待 AI 回复");

    runStatus = "running";
    await expect(state).toContainText("正在等待回复", {timeout: 5000});
    generationStarted = true;
    await expect(state).toContainText("正在生成", {timeout: 5000});
    await state.getByRole("button", {name: "停止生成", exact: true}).click();
    await expect.poll(() => cancelCalls).toBe(1);
    await expect(state).toContainText("已停止", {timeout: 5000});

    await state.getByRole("button", {name: "重新发送此问题（新请求）", exact: true}).click();
    await expect.poll(() => sendCount).toBe(2);
    expect(submitted.map(item => item.content)).toEqual(["请解释这个状态变化", "请解释这个状态变化"]);
    expect(submitted[0].request_id).not.toBe(submitted[1].request_id);
  } finally {await f.cleanup();}
});

test("U4 auxiliary discussion only reports generation after a persisted text delta", async ({page}) => {
  const f = await fixture(page);
  let generationStarted = false;
  const run = {
    id: "u4-aux-chat", project_id: f.project.id, session_id: f.auxiliary.id,
    kind: "chat", status: "running", result: {}, input_data: {},
    permission_level: 0, cancel_requested: false,
    progress: {generation_started: false},
  };
  const userMessage = {
    id: "u4-aux-message", session_id: f.auxiliary.id, seq: 1, role: "user",
    content: "辅助区状态问题", run_id: run.id, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
  };
  try {
    await page.route(`**/sessions/${f.auxiliary.id}`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      const detail = await response.json();
      detail.runs = [{...run, progress: {generation_started: generationStarted}}];
      await route.fulfill({response, json: detail});
    });
    await page.route(`**/sessions/${f.auxiliary.id}/messages`, async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      await route.fulfill({response, json: [userMessage]});
    });
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await auxiliary.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    const state = auxiliary.getByLabel("AI 回复状态", {exact: true});
    await expect(state).toContainText("正在等待回复");
    await expect(state).not.toContainText("思考中");
    await expect(state).not.toContainText("正在执行工具");
    generationStarted = true;
    await expect(state).toContainText("正在生成", {timeout: 5000});
  } finally {await f.cleanup();}
});

test("U3 collapsing both sidebars leaves concurrent main and auxiliary sends active exactly once", async ({page}) => {
  const f = await fixture(page);
  let releaseMain!: () => void;
  let releaseAuxiliary!: () => void;
  const mainGate = new Promise<void>(done => {releaseMain = done;});
  const auxiliaryGate = new Promise<void>(done => {releaseAuxiliary = done;});
  let mainStarted!: () => void;
  let auxiliaryStarted!: () => void;
  const mainRequest = new Promise<void>(done => {mainStarted = done;});
  const auxiliaryRequest = new Promise<void>(done => {auxiliaryStarted = done;});
  const counts = new Map<string, number>();
  try {
    for (const [sessionId, started, gate] of [
      [f.main.id, mainStarted, mainGate],
      [f.auxiliary.id, auxiliaryStarted, auxiliaryGate],
    ] as const) {
      await page.route(`**/sessions/${sessionId}/messages`, async route => {
        if (route.request().method() !== "POST") return route.continue();
        counts.set(sessionId, (counts.get(sessionId) || 0) + 1);
        started();
        await gate;
        await route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({detail: "U3 隔离请求测试"}),
        });
      });
    }

    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const mainEditor = primary.getByLabel("和 Work Agent 讨论", {exact: true});
    await mainEditor.fill("主请求保持在飞行中");
    await expect.poll(async () => (await (await f.api.get(`/api/v1/sessions/${f.main.id}/drafts/message_composer/default`)).json()).content).toBe("主请求保持在飞行中");
    await primary.getByRole("button", {name: "发送", exact: true}).click();
    await mainRequest;
    const auxiliary = page.getByRole("complementary", {name: "辅助讨论", exact: true});
    await auxiliary.getByLabel("辅助讨论会话").selectOption(f.auxiliary.id);
    const auxiliaryEditor = auxiliary.getByLabel("辅助讨论消息", {exact: true});
    await auxiliaryEditor.fill("辅助请求保持在飞行中");
    await expect.poll(async () => (await (await f.api.get(`/api/v1/sessions/${f.auxiliary.id}/drafts/message_composer/default`)).json()).content).toBe("辅助请求保持在飞行中");
    await auxiliary.getByRole("button", {name: "发送辅助消息", exact: true}).click();
    await auxiliaryRequest;
    await page.getByRole("button", {name: "收起主导航", exact: true}).click();
    await auxiliary.getByRole("button", {name: "收起辅助讨论", exact: true}).click();

    releaseMain();
    releaseAuxiliary();
    await expect(primary.getByRole("button", {name: "切换辅助讨论", exact: true})).toBeVisible();
    await expect(mainEditor).toHaveValue("主请求保持在飞行中");
    await primary.getByRole("button", {name: "切换辅助讨论", exact: true}).click();
    await expect(auxiliary).toBeVisible();
    await expect(auxiliaryEditor).toHaveValue("辅助请求保持在飞行中");
    await expect(auxiliary.getByLabel("辅助讨论会话")).toHaveValue(f.auxiliary.id);
    expect(counts.get(f.main.id)).toBe(1);
    expect(counts.get(f.auxiliary.id)).toBe(1);
    expect((await (await f.api.get(`/api/v1/projects/${f.project.id}/overview`)).json()).runs).toHaveLength(0);
  } finally {
    releaseMain();
    releaseAuxiliary();
    await f.cleanup();
  }
});

test("慢速轮询 · Work 主会话能收到另一客户端的暂停", async ({page}) => {
  const f = await fixture(page);
  try {
    const path = `/api/v1/sessions/${f.main.id}`;
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const editor = page.getByRole("region", {name: "主工作区", exact: true}).getByLabel("和 Work Agent 讨论", {exact: true});
    await expect(editor).toBeEnabled();
    await page.route("**" + path + "/messages", async route => {
      const response = await route.fetch();
      await new Promise(resolve => setTimeout(resolve, 2450));
      await route.fulfill({response});
    });
    const detail = await (await f.api.get(path)).json();
    expect((await f.api.patch(path, {data: {status: "paused", expected_revision: detail.session.revision}})).ok()).toBeTruthy();
    await expect(editor).toBeDisabled({timeout: 8500});
  } finally {
    await f.cleanup();
  }
});

test("暂停历史 · Work 主会话仅在点击恢复后继续", async ({page}) => {
  const f = await fixture(page);
  try {
    const path = `/api/v1/sessions/${f.main.id}`;
    const detail = await (await f.api.get(path)).json();
    expect((await f.api.patch(path, {data: {
      status: "paused", expected_revision: detail.session.revision,
    }})).ok()).toBeTruthy();
    const resumes: string[] = [];
    page.on("request", req => {
      if (req.method() === "POST" && new URL(req.url()).pathname === path + "/resume") resumes.push(req.url());
    });
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    const primary = page.getByRole("region", {name: "主工作区", exact: true});
    const input = primary.getByLabel("和 Work Agent 讨论", {exact: true});
    await expect(input).toBeVisible();
    expect(resumes).toHaveLength(0);
    await expect(input).toBeDisabled();
    expect((await (await f.api.get(path)).json()).session.status).toBe("paused");
    await primary.getByRole("button", {name: "恢复", exact: true}).click();
    await expect(input).toBeEnabled();
    expect(resumes).toHaveLength(1);
    expect((await (await f.api.get(path)).json()).session.status).toBe("active");
  } finally {await f.cleanup();}
});

test("2.4 Work 历史读取失败保留抽屉，重试成功收起，切空间也收起", async ({page}) => {
  const f = await fixture(page);
  try {
    await page.setViewportSize({width: 390, height: 844});
    const toggle = page.locator(".mobile-toggle");
    await toggle.click();
    const history = page.getByRole("button", {name: "打开主会话 主工作历史", exact: true});
    await page.route("**/sessions/" + f.main.id, route => route.fulfill({status: 404, json: {detail: "读取失败"}}), {times: 1});
    const failed = page.waitForResponse(r => r.url().endsWith("/sessions/" + f.main.id) && r.status() === 404);
    await history.click();
    await failed;
    await expect(history).toBeEnabled();
    await expect(history).toBeFocused();
    await history.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator("#main-content")).toBeFocused();
    await toggle.click();
    await page.getByRole("navigation", {name: "项目 Space"}).getByRole("button").first().click();
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator("#main-content")).toBeFocused();
  } finally {await f.cleanup();}
});

test("typing draft and switching off session tab stop redundant session polling", async ({page}) => {
  const f = await fixture(page);
  let mainMessageGets = 0;
  try {
    const initialMessages = page.waitForResponse(
      r => r.request().method() === "GET" && r.url().endsWith(`/sessions/${f.main.id}/messages`),
    );
    await page.getByRole("button", {name: "打开主会话 主工作历史", exact: true}).click();
    await initialMessages;
    const editor = page.getByLabel("和 Work Agent 讨论", {exact: true});
    await expect(editor).toBeVisible();
    await page.waitForTimeout(150);
    page.on("request", req => {
      if (req.method() === "GET" && req.url().endsWith(`/sessions/${f.main.id}/messages`)) mainMessageGets++;
    });
    const beforeTyping = mainMessageGets;
    const draftSaved = page.waitForResponse(
      r => r.request().method() === "PUT" && r.url().endsWith(`/sessions/${f.main.id}/drafts/message_composer/default`),
    );
    await editor.fill("草稿变更不触发轮询重启");
    await draftSaved;
    await page.waitForTimeout(100);
    expect(mainMessageGets).toBe(beforeTyping);
    await page.locator(".workspace-tools-menu > summary").click();
    await page.getByRole("button", {name: "Proposal 与 Task", exact: true}).click();
    await expect(editor).toBeHidden();
    const afterLeave = mainMessageGets;
    await page.waitForTimeout(2200);
    expect(mainMessageGets).toBe(afterLeave);
  } finally {await f.cleanup();}
});

for (const [width, height, count] of [[1366,768,30], [1024,768,30], [390,844,30], [390,844,1], [390,844,0]]) {
  test(`4.1 Work 首屏 ${width} 宽，${count} 个项目时独立新建和重开任务`, async ({page}, testInfo) => {
    await page.setViewportSize({width,height});
    const projects = Array.from({length:count}, (_, i) => ({
      id: crypto.randomUUID(), title: `项目${i+1} · ` + (i === 0 ? "LongTitle".repeat(11) : "工作计划"), goal: "分阶段交付",
    }));
    await page.route("**/api/v1/projects", route => route.fulfill({json:projects}));
    await page.route("**/projects/*/overview", route => route.fulfill({json:{
      project: projects.find(p => route.request().url().includes(p.id)), spaces:[],
    }}));
    const item = {id:crypto.randomUUID(), title:"历史任务", instructions:"原说明", acceptance_criteria:"验收", status:"planned", revision:1};
    await page.route("**/api/v1/work-items", route => route.fulfill({json:[item]}));
    await page.route("**/work-items/" + item.id, route => route.request().method() === "PATCH"
      ? route.fulfill({status:409, json:{detail:"冲突"}}) : route.fulfill({json:item}));
    const visit = async (suffix = "") => page.goto(`/?view=work${suffix}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
    await visit();
    const create = page.getByRole("button",{name:"新建任务",exact:true});
    await expect(create).toBeEnabled();
    const enter = page.getByRole("button", {name:"进入 Work Space",exact:true});
    if (count) await expect(enter).toBeEnabled();
    else await expect(page.getByRole("heading",{name:"还没有工作项目"})).toBeVisible();
    await expectInFrame(page, create);
    await page.screenshot({path:testInfo.outputPath("work-home.png")});
    if (count === 30) {
      const list = page.getByRole("region",{name:"工作项目列表"});
      await expect(list.getByRole("button")).toHaveCount(count);
      await list.getByRole("button").last().click();
      await expect(list.getByRole("button").last()).toHaveAttribute("aria-pressed","true");
      await expectInFrame(page, list.getByRole("button").last(), ".work-project-list");
      await expectInFrame(page, create);
    }
    await page.getByText("独立任务历史",{exact:true}).click();
    await create.click();
    const name = page.getByLabel("任务名称");
    await expect(name).toBeFocused();
    await expectInFrame(page, name);
    await name.fill("独立草稿");
    await page.getByRole("button",{name:"返回任务列表"}).click();
    await expect(name).toHaveValue("独立草稿");
    page.once("dialog", dialog => dialog.accept());
    await page.getByRole("button",{name:"返回任务列表"}).click();
    await expect(create).toBeVisible();
    await visit("&item=" + item.id);
    await expect(name).toHaveValue(item.title);
    await expectInFrame(page, name);
    await name.fill("冲突后保留");
    await page.getByRole("button",{name:"保存任务",exact:true}).click();
    await expect(page.getByText(/保存版本已过期/)).toBeVisible();
    await expect(name).toHaveValue("冲突后保留");
  });
}
