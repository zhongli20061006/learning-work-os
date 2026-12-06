import {expect, test, type Page} from "@playwright/test";

const baseSession = {project_id: "project", space_id: "space", created_at: "2026-11-01T00:00:00Z", updated_at: "2026-11-01T00:00:00Z",
  revision: 4, lifecycle_state: "active", current_focus: {kind: "space"}, learning_activity_id: "activity"};
const current = {...baseSession, id: "current", title: "当前轮", status: "active", legal_actions: ["send", "continue_existing"]};
const old = {...baseSession, id: "old", title: "历史轮", status: "paused", legal_actions: ["continue_existing"]};
const initialDraft = {session_id: "current", kind: "message_composer", target_id: "default", content: "已保存的问题", revision: 1, references: [], references_revision: 0};
const preview = {policy_revision: 0, references_revision: 0, composer_revision: 1, plan_token: "plan", requires_confirmation: false,
  included: [], proposed_omissions: [], unavailable: [], suppressed: [], budget: {max_references: 8, max_quote_chars: 16384, quote_chars: 0, total_count: 0}};

async function activityFixture(page: Page, options: {rejectSave?: boolean; failDetail?: () => boolean; post?: (route: import("@playwright/test").Route) => Promise<void>} = {}) {
  await page.route("**/learning-activities/**", route => route.fulfill({json: {
    activity: {id: "activity", canonical_target: {kind: "material", material_id: "material"}}, session: current,
    current_session_id: current.id, revision: 2, history: [current, old], legal_actions: ["reuse_or_start", "send", "new_round", "continue_existing"],
  }}));
  await page.route("**/api/v1/sessions/**", route => {
    const path = new URL(route.request().url()).pathname;
    const id = path.split("/")[4];
    if (path.endsWith("reference-context")) return route.fulfill({json: {...preview, session_id: id}});
    if (path.includes("/drafts/")) {
      if (route.request().method() === "PUT" && options.rejectSave)
        return route.fulfill({status: 409, json: {error: {code: "VERSION_CONFLICT", message: "合成草稿保存冲突"}}});
      return route.fulfill({json: {...initialDraft, session_id: id, content: id === "current" ? initialDraft.content : ""}});
    }
    if (path.endsWith("/messages")) return route.request().method() === "POST" && options.post ? options.post(route) : route.fulfill({json: []});
    if (options.failDetail?.()) return route.fulfill({status: 503, json: {error: {code: "UNAVAILABLE", message: "合成提交后刷新失败"}}});
    return route.fulfill({json: {session: id === "old" ? old : current, focus: {kind: "space"}, drafts: [], runs: [], evidence: []}});
  });
}

test("B5 活动草稿保存失败后站内离开必须确认，拒绝保留原输入", async ({page}) => {
  await activityFixture(page, {rejectSave: true});
  await page.goto("/tests/v033-b5-activity-harness.html?guard=1");
  const composer = page.getByRole("textbox", {name: "给当前导师留言"});
  await expect(composer).toBeEnabled(); await composer.fill("不能丢失的未保存问题");
  await expect(page.getByRole("alert")).toContainText("合成草稿保存冲突");
  const decisions: string[] = [];
  page.on("dialog", async dialog => {decisions.push(dialog.message()); await dialog.dismiss();});
  await page.getByRole("button", {name: "切换活动页面"}).click();
  await expect(composer).toHaveValue("不能丢失的未保存问题");
  expect(decisions).toHaveLength(1);
  await page.getByLabel("查看活动讨论历史").selectOption("old");
  await expect(composer).toBeDisabled();
  await page.getByRole("button", {name: "切换活动页面"}).click();
  await expect(page.getByLabel("查看活动讨论历史")).toHaveValue("old");
  expect(decisions).toHaveLength(2);
  await page.getByLabel("查看活动讨论历史").selectOption("current");
  await expect(composer).toHaveValue("不能丢失的未保存问题");
  page.removeAllListeners("dialog"); page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name: "切换活动页面"}).click();
  await expect(page.getByText("已离开活动页面", {exact: true})).toBeVisible();
});

test("B5 发送中及结果不确定时禁止切轮，原请求确认后恢复历史切换", async ({page}) => {
  let release: () => void = () => {};
  const held = new Promise<void>(resolve => {release = resolve;});
  const posts: unknown[] = [];
  let failDetail = false;
  await activityFixture(page, {failDetail: () => failDetail, post: async route => {
    posts.push(route.request().postDataJSON());
    if (posts.length === 1) {await held; await route.abort("failed"); return;}
    failDetail = true;
    await route.fulfill({json: {message: {id: "message", role: "user", content: initialDraft.content, created_at: baseSession.created_at},
      run: {id: "run", status: "queued"}, draft_state: {...initialDraft, content: "", revision: 2}}});
  }});
  await page.goto("/tests/v033-b5-activity-harness.html?guard=1");
  const composer = page.getByRole("textbox", {name: "给当前导师留言"});
  const history = page.getByLabel("查看活动讨论历史");
  await expect(composer).toHaveValue(initialDraft.content);
  await page.getByRole("button", {name: "发送", exact: true}).click();
  await expect.poll(() => posts.length).toBe(1);
  await expect(history).toBeDisabled();
  await expect(page.getByRole("button", {name: "开启新一轮"})).toBeDisabled();
  await page.getByRole("button", {name: "切换活动页面"}).click();
  await expect(composer).toBeVisible();
  release();
  await expect(page.getByRole("button", {name: "确认原消息提交"})).toBeEnabled();
  await expect(history).toBeDisabled();
  await page.getByRole("button", {name: "确认原消息提交"}).click();
  await expect.poll(() => posts.length).toBe(2);
  expect(posts[1]).toEqual(posts[0]);
  await expect(history).toBeEnabled();
  await expect(page.getByRole("alert")).toContainText("消息已提交");
  await expect(page.getByRole("button", {name: "确认原消息提交"})).toHaveCount(0);
  failDetail = false;
  await history.selectOption("old"); await expect(composer).toBeDisabled();
  await history.selectOption("current"); await expect(composer).toBeEnabled();
  await expect(page.getByRole("button", {name: "发送中…"})).toHaveCount(0);
});

test("B5 指定旧轮首次打开不向父级抢选当前轮，手动切换仍同步", async ({page}) => {
  await page.clock.install();
  await activityFixture(page);
  await page.goto("/tests/v033-b5-activity-harness.html?selected=old");
  const history = page.getByLabel("查看活动讨论历史");
  await expect(history).toHaveValue("old");
  // Let the fixture's delayed parent navigation acknowledgement finish.
  await page.clock.runFor(100);
  await expect(page.getByLabel("父级会话切换")).toHaveText("");
  await expect(history).toHaveValue("old");
  await history.selectOption("current");
  await expect(page.getByLabel("父级会话切换")).toHaveText("current");
  await expect(history).toHaveValue("current");
});

test("B5 当前轮已关闭时不能复用，但可新开或继续可读历史", async ({page}) => {
  await activityFixture(page);
  await page.route("**/learning-activities/**", route => route.fulfill({json: {
    activity: {id: "activity", canonical_target: {kind: "material", material_id: "material"}}, session: null,
    current_session_id: current.id, revision: 3, history: [old], legal_actions: ["select_existing", "new_round"],
  }}));
  await page.goto("/tests/v033-b5-activity-harness.html");
  await expect(page.getByRole("button", {name: "打开当前讨论"})).toBeDisabled();
  await expect(page.getByRole("button", {name: "开启新一轮"})).toBeEnabled();
  await page.getByLabel("查看活动讨论历史").selectOption("old");
  await expect(page.getByRole("button", {name: "继续此讨论"})).toBeEnabled();
});

test("节点导师单行顶栏、胶囊输入与 IME，引用变化后可同步重发", async ({page}) => {
  const posts: Array<Record<string, unknown>> = [];
  await activityFixture(page, {post: async route => {
    posts.push(route.request().postDataJSON());
    if (posts.length === 1) return route.fulfill({status: 409, json: {
      error: {code: "REFERENCE_SET_CHANGED", message: "The reference set changed; review the current plan."},
    }});
    await route.fulfill({status: 201, json: {
      message: {id: "news", session_id: "current", role: "user", content: posts[1].content, run_id: "run", created_at: baseSession.created_at},
      run: {id: "run", kind: "chat", status: "queued"}, draft_state: {...initialDraft, content: "", revision: 2},
    }});
  }});
  const target = encodeURIComponent(JSON.stringify({kind: "node", graph_version_id: "version", node_id: "node", node_revision_id: "revision"}));
  await page.goto(`/tests/v033-b5-activity-harness.html?target=${target}`);
  const select = page.getByLabel("查看活动讨论历史");
  const more = page.getByRole("button", {name: "更多讨论操作"});
  const add = page.getByRole("button", {name: "开启新一轮"});
  const composer = page.getByRole("textbox", {name: "给当前导师留言"});
  await expect(composer).toBeEditable();
  const bar = (await page.locator(".activity-discussion-header").boundingBox())!;
  expect(bar.height).toBeGreaterThanOrEqual(44);
  expect(bar.height).toBeLessThanOrEqual(48);
  for (const control of [select, add, more]) {
    const box = (await control.boundingBox())!;
    expect(box.y).toBeGreaterThanOrEqual(bar.y);
    expect(box.y + box.height).toBeLessThanOrEqual(bar.y + bar.height);
  }
  await more.click();
  await expect(page.getByRole("button", {name: "打开当前讨论"})).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await more.click();
  await composer.click();
  await expect(more).toHaveAttribute("aria-expanded", "false");

  const initialHeight = (await composer.boundingBox())!.height;
  await composer.fill(Array(20).fill("长问题").join("\n"));
  await expect.poll(async () => (await composer.boundingBox())!.height).toBe(160);
  expect(await composer.evaluate(input => input.scrollHeight > input.clientHeight)).toBe(true);
  await composer.fill("带尾部空格的提问  ");
  await expect.poll(async () => (await composer.boundingBox())!.height).toBe(initialHeight);
  await composer.press("End");
  await composer.press("Shift+Enter");
  await expect(composer).toHaveValue("带尾部空格的提问  \n");
  for (const init of [{key: "Enter", isComposing: true}, {key: "Enter", keyCode: 229}]) {
    await composer.dispatchEvent("keydown", {bubbles: true, cancelable: true, ...init});
  }
  expect(posts).toHaveLength(0);
  await composer.press("Enter");
  await expect(page.getByRole("alert")).toContainText("本轮资料引用已更新");
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0]).toMatchObject({content: "带尾部空格的提问", reference_policy_revision: 0});
  expect(posts[0]).not.toHaveProperty("reference_plan_token");
  expect(posts[0]).not.toHaveProperty("selected_reference_keys");
  await page.getByRole("button", {name: "同步最新引用并重发"}).click();
  await expect.poll(() => posts.length).toBe(2);
  expect(posts[1].request_id).not.toBe(posts[0].request_id);
  await expect(composer).toHaveValue("");
  await expect(page.locator("[data-message-id='news']")).toContainText("带尾部空格的提问");
});
