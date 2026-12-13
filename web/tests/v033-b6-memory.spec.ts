import {expect, test, type Page} from "@playwright/test";

const session = {id: "session", project_id: "project", space_id: "space", status: "active", lifecycle_state: "active", title: "来源讨论",
  revision: 7, current_focus: {kind: "material", material_id: "material"}, learning_activity_id: "activity", legal_actions: ["send", "continue_existing"]};
const source = {id: "source", session_id: "session", role: "user", content: "请记住：讲解先给例子，再解释概念。", created_at: "2026-11-03T00:00:00Z"};
async function discussion(page: Page) {
  await page.route("**/learning-activities/**", route => route.fulfill({json: {activity: {id: "activity", canonical_target: {kind: "material", material_id: "material"}},
    session, current_session_id: session.id, revision: 2, history: [session], legal_actions: ["reuse_or_start", "new_round", "send"]}}));
  await page.route("**/api/v1/sessions/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("reference-context")) return route.fulfill({json: {session_id: session.id, policy_revision: 0, references_revision: 0, composer_revision: 0,
      plan_token: "plan", requires_confirmation: false, included: [], proposed_omissions: [], unavailable: [], suppressed: [], budget: {max_references: 8, max_quote_chars: 16384}}});
    if (path.endsWith("/messages")) return route.fulfill({json: [source, {...source, id: "closed", role: "assistant", content: "来源已失效的回答", future_context: {available: false}}]});
    if (path.includes("/drafts/")) return route.fulfill({json: {session_id: session.id, content: "", revision: 0, references: [], references_revision: 0}});
    return route.fulfill({json: {session, focus: session.current_focus, drafts: [], runs: [], evidence: []}});
  });
}

test("B6 消息记忆先预览选范围，未知结果重放同请求且不创建聊天", async ({page}) => {
  await discussion(page); const writes: {path: string; body: Record<string, unknown>}[] = [];
  page.on("request", request => {if (request.method() === "POST") writes.push({path: new URL(request.url()).pathname, body: request.postDataJSON()});});
  let calls = 0;
  await page.route("**/memory-confirmations", async route => {
    calls++;
    if (calls === 1) {await route.abort("failed"); return;}
    await route.fulfill({status: 201, json: {id: "memory", revision: 1, layer: "project", context_space_id: "space", content: route.request().postDataJSON().content, status: "confirmed", source_refs: []}});
  });
  await page.goto("/tests/v033-b6-memory-harness.html");
  const message = page.locator('[data-message-id="source"]');
  await message.getByRole("button", {name: "记住这段内容"}).click();
  const form = message.getByRole("form", {name: "确认记忆"});
  await expect(form.getByLabel("记忆范围")).toHaveValue("topic");
  await form.getByLabel("记忆内容").fill("讲解先给例子，再解释概念。");
  expect(writes).toEqual([]);
  await form.getByRole("button", {name: "确认保存记忆", exact: true}).click();
  await expect(form.getByRole("button", {name: "确认原记忆提交"})).toBeEnabled();
  await expect(form.getByLabel("记忆内容")).toHaveValue("讲解先给例子，再解释概念。");
  await form.getByRole("button", {name: "确认原记忆提交"}).click();
  await expect(message.getByRole("status")).toContainText("已保存");
  await expect(message.getByRole("status")).toContainText("已保存到本主题");
  expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0]);
  expect(writes[0].body).toMatchObject({source_message_id: "source", scope: "topic", expected_session_revision: 7});
  expect(writes[0].body.request_id).toBeTruthy();
  await expect(page.locator('[data-message-id="closed"]').getByRole("button", {name: "记住这段内容"})).toHaveCount(0);
});

test("B6 改写须显式声明独立记录，个人范围和CAS冲突保留输入", async ({page}) => {
  await discussion(page); const bodies: Record<string, unknown>[] = [];
  await page.route("**/memory-confirmations", route => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({status: 409, json: {error: {code: "VERSION_CONFLICT", message: "讨论版本已变化"}}});
  });
  await page.goto("/tests/v033-b6-memory-harness.html");
  const message = page.locator('[data-message-id="source"]');
  await message.getByRole("button", {name: "记住这段内容"}).click();
  const form = message.getByRole("form", {name: "确认记忆"});
  await form.getByLabel("记忆内容").fill("我希望以后优先使用中文例子。");
  await form.getByRole("button", {name: "确认保存记忆", exact: true}).click();
  await expect(form.getByRole("alert")).toContainText("独立记录"); expect(bodies).toEqual([]);
  await form.getByLabel("记录依据").selectOption("independent");
  await form.getByLabel("记忆范围").selectOption("personal");
  await form.getByRole("button", {name: "确认保存记忆", exact: true}).click();
  await expect(form.getByRole("alert")).toContainText("讨论版本已变化");
  await expect(form.getByLabel("记忆内容")).toHaveValue("我希望以后优先使用中文例子。");
  expect(bodies[0]).toMatchObject({scope: "personal", source_message_id: null, expected_session_revision: 7});
});

test("B6 原记忆管理写操作携带CAS，编辑冲突保留正文并只读显示安全审计", async ({page}) => {
  const writes: {method: string; path: string; body: Record<string, unknown> | null; query: Record<string, string>}[] = [];
  await page.route("**/fixture/overview", route => route.fulfill({status: 404}));
  await page.route("**/api/v1/**", route => {
    const request = route.request(), url = new URL(request.url());
    if (url.pathname.endsWith("/audit")) return route.fulfill({json: {items: [{id: "audit", action: "modify", from_revision: 3, to_revision: 4,
      created_at: "2026-11-03T00:00:00Z", source_refs: [], content: "禁止展示的审计正文", prompt: "禁止展示的Prompt"}], next_cursor: null}});
    writes.push({method: request.method(), path: url.pathname, body: request.postData() ? request.postDataJSON() : null, query: Object.fromEntries(url.searchParams)});
    if (request.method() === "PATCH") return route.fulfill({status: 409, json: {error: {code: "VERSION_CONFLICT", message: "记忆版本冲突"}}});
    if (request.method() === "DELETE") return route.fulfill({status: 204});
    return route.fulfill({json: {id: "candidate", revision: 4, status: "confirmed"}});
  });
  await page.goto("/tests/v033-b6-memory-harness.html?manage=1");
  await page.getByRole("button", {name: "确认记忆", exact: true}).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body).toMatchObject({decision: "confirm", expected_revision: 3}); expect(writes[0].body?.request_id).toBeTruthy();
  await page.getByRole("button", {name: "编辑记忆"}).click();
  await page.getByLabel("记忆内容", {exact: true}).fill("冲突后保留的修改");
  await page.getByRole("button", {name: "保存记忆", exact: true}).click();
  await expect(page.getByRole("alert")).toContainText("记忆版本冲突");
  await expect(page.getByLabel("记忆内容", {exact: true})).toHaveValue("冲突后保留的修改");
  expect(writes[1].body).toMatchObject({content: "冲突后保留的修改", expected_revision: 4}); expect(writes[1].body?.request_id).toBeTruthy();
  await page.getByRole("button", {name: "关闭"}).click();
  await page.getByRole("button", {name: "查看记忆审计"}).click();
  await expect(page.getByText("3 → 4", {exact: false})).toBeVisible();
  await expect(page.getByText("禁止展示的审计正文", {exact: false})).toHaveCount(0);
  await expect(page.getByText("禁止展示的Prompt", {exact: false})).toHaveCount(0);
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name: "删除记忆"}).click();
  await expect.poll(() => writes.length).toBe(3);
  expect(writes[2].query.expected_revision).toBe("4"); expect(writes[2].query.request_id).toBeTruthy();
});

test("4.3 记忆标明范围和来源，失效来源禁改，删除需要确认并携带修订号", async ({page, request}) => {
  const response = await request.post("/api/v1/projects", {data:{title:"记忆范围", goal:"核对学习记忆"}});
  expect(response.status()).toBe(201);
  const project = (await response.json()).id;
  try {
    const spaces = await (await request.get(`/api/v1/projects/${project}/spaces`)).json();
    const space = spaces.find((s:{capabilities:string[]}) => s.capabilities.includes("learning")).id;
    const entries = [
      {id:"local",layer:"project",context_space_id:space,source:"message",content:"从例子开始"},
      {id:"other",layer:"project",context_space_id:"other",source:"message",content:"不同主题"},
      {id:"shared",layer:"project",source:"user",content:"使用简体中文"},
      {id:"private",layer:"personal",source:"旧笔记",content:"个人偏好",source_available:false},
    ];
    await page.route(`**/projects/${project}/overview`, async route => {
      const result = await route.fetch();
      await route.fulfill({json:{...await result.json(),memory_entries:entries.map(item => ({revision:7,...item}))}});
    });
    const deletes: URL[] = [];
    await page.route("**/api/v1/memory/**", route => {
      if (route.request().method() !== "DELETE") return route.continue();
      deletes.push(new URL(route.request().url()));
      entries.splice(entries.findIndex(item => item.id === "private"), 1);
      return route.fulfill({status:204});
    });
    const capability = process.env.PLAYWRIGHT_CONTROL_CAPABILITY!;
    await page.goto(`/?view=learning&project=${project}&space=${space}&tab=memory#access=${encodeURIComponent(capability)}`);
    const panel = page.locator(".learning-memory");
    await expect(panel).toContainText("确认、修改或删除记忆，查看每条记忆的来源和使用范围。");
    await expect(panel).not.toContainText(/独立作用域|真实来源/);
    const rows = panel.locator(".memory-row");
    await expect(rows).toHaveCount(3);
    for (const [scope,source,value] of [["本主题","讨论消息","从例子开始"],["项目","手动添加","使用简体中文"],["个人","旧笔记","个人偏好"]]) {
      const row = rows.filter({hasText:source});
      await expect(row.getByText(scope,{exact:true})).toBeVisible();
      await expect(row.getByLabel("记忆内容")).toHaveValue(value);
    }
    const stale = rows.filter({hasText:"来源已不可用"});
    await expect(stale.getByLabel("记忆内容")).toBeDisabled();
    await expect(stale.getByRole("button",{name:"保存修改"})).toBeDisabled();
    const remove = stale.getByRole("button",{name:"删除",exact:true});
    let prompt = "";
    page.once("dialog", dialog => { prompt = dialog.message(); void dialog.dismiss(); });
    await remove.click();
    expect(prompt).toContain("其内容及历史会被清除");
    expect(deletes).toHaveLength(0);
    page.once("dialog", dialog => void dialog.accept());
    await remove.click();
    await expect(rows).toHaveCount(2);
    expect(deletes).toHaveLength(1);
    expect(deletes[0].pathname).toBe("/api/v1/memory/private");
    expect(deletes[0].searchParams.get("expected_revision")).toBe("7");
    expect(deletes[0].searchParams.get("request_id")).toBeTruthy();
  } finally {
    await request.delete("/api/v1/projects/" + project);
  }
});
