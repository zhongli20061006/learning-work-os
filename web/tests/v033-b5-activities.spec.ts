import {expect, test} from "@playwright/test";
const baseSession = {project_id: "project", space_id: "space", created_at: "2026-11-01T00:00:00Z", updated_at: "2026-11-01T00:00:00Z", revision: 4, lifecycle_state: "active", current_focus: {kind: "space"}, learning_activity_id: "activity"};
const current = {...baseSession, id: "current", title: "当前轮", status: "active", legal_actions: ["select_existing", "reuse_or_start", "new_round", "continue_existing", "send"]};
const paused = {...baseSession, id: "paused", title: "旧轮", status: "paused", legal_actions: ["select_existing", "reuse_or_start", "new_round", "continue_existing"]};
const completed = {...baseSession, id: "completed", title: "完成轮", status: "completed", legal_actions: ["select_existing", "reuse_or_start", "new_round"]};
const preview = {session_id: "current", policy_revision: 0, references_revision: 0, composer_revision: 0, plan_token: "plan", requires_confirmation: false, included: [], proposed_omissions: [], unavailable: [], suppressed: [], budget: {max_references: 8, max_quote_chars: 16384, quote_chars: 0, total_count: 0}};
async function mockSession(page: import("@playwright/test").Page) {
  await page.route("**/api/v1/sessions/**", route => {
    const url = new URL(route.request().url()); const id = url.pathname.split("/")[4];
    const session = [current, paused, completed].find(item => item.id === id) || current;
    const body = url.pathname.endsWith("reference-context") ? {...preview, session_id: id}
      : url.pathname.endsWith("/messages") ? [] : url.pathname.includes("/drafts/")
      ? {session_id: id, content: "", revision: 0, references: [], references_revision: 0}
      : {session, focus: {kind: "space"}, drafts: [], runs: [], evidence: []};
    return route.fulfill({json: body});
  });
}
async function mockCurrentDiscussion(page: import("@playwright/test").Page) {
  await mockSession(page);
  await page.route("**/learning-activities/**", route => route.fulfill({json: {
    activity: {id: "activity", canonical_target: {kind: "material", material_id: "material"}},
    session: current, current_session_id: current.id, revision: 2, history: [current], legal_actions: ["send"],
  }}));
}

test("B5 慢速消息读取跨过轮询周期仍能显示", async ({page}) => {
  await mockCurrentDiscussion(page);
  await page.route("**/sessions/current/messages", async route => {
    await new Promise(resolve => setTimeout(resolve, 2450));
    await route.fulfill({json: [{id: "slow", role: "assistant", content: "迟到的回复", created_at: current.created_at}]});
  });
  await page.goto("/tests/v033-b5-activity-harness.html");
  await expect(page.locator('[data-message-id="slow"]')).toContainText("迟到的回复");
  await expect(page.getByRole("textbox", {name: "给当前导师留言"})).toBeEnabled();
});

test("B5 首次草稿读取失败后自动恢复版本并可保存", async ({page}) => {
  await mockCurrentDiscussion(page);
  let reads = 0;
  const draft = {session_id: current.id, content: "未发送草稿", revision: 3, references: [], references_revision: 0};
  await page.route("**/sessions/current/drafts/message_composer/default", route => {
    if (route.request().method() !== "GET") return route.fulfill({json: {...draft, content: "新输入", revision: 4}});
    if (++reads === 1) return route.fulfill({status: 503, json: {error: {code: "TEMPORARY", message: "暂时不可用"}}});
    return route.fulfill({json: draft});
  });
  await page.goto("/tests/v033-b5-activity-harness.html");
  const composer = page.getByRole("textbox", {name: "给当前导师留言"});
  await expect(page.getByRole("button", {name: "重新读取讨论"})).toBeVisible();
  await expect(composer).toBeDisabled();
  await expect(composer).toHaveValue(draft.content);
  const write = page.waitForRequest(r => r.url().endsWith("/drafts/message_composer/default") && r.method() !== "GET");
  await composer.fill("新输入");
  expect((await write).postDataJSON()).toMatchObject({content: "新输入", expected_revision: 3});
});

test("B5 四种准确目标挂载只有GET，不自动建立讨论", async ({page}) => {
  const writes: unknown[] = []; const reads: unknown[] = [];
  await page.route("**/learning-activities/**", route => {
    if (route.request().method() !== "GET") writes.push(route.request().postDataJSON());
    reads.push(JSON.parse(new URL(route.request().url()).searchParams.get("target") || "null"));
    return route.fulfill({json: {activity: null, session: null, current_session_id: null, revision: 0, history: [], legal_actions: ["reuse_or_start"]}});
  });
  for (const target of [{kind: "node", graph_version_id: "graph-v", node_id: "node", node_revision_id: "node-r"}, {kind: "practice", practice_id: "practice"}, {kind: "material", material_id: "material"}, {kind: "exploration", title: "明确探索"}]) {
    await page.goto(`/tests/v033-b5-activity-harness.html?target=${encodeURIComponent(JSON.stringify(target))}`);
    await expect(page.getByRole("button", {name: "开始讨论", exact: true})).toBeEnabled();
    expect(reads.at(-1)).toEqual(target);
  }
  expect(writes).toEqual([]);
});
test("B5 查看历史只读，继续暂停旧轮仅一次原子活动POST且completed不可继续", async ({page}) => {
  await mockSession(page); const writes: Record<string, unknown>[] = [];
  let selected = current;
  await page.route("**/learning-activities/**", route => {
    if (route.request().method() === "POST") {const body = route.request().postDataJSON(); writes.push(body); selected = {...paused, status: "active", revision: 5};}
    return route.fulfill({json: {activity: {id: "activity", canonical_target: {kind: "material", material_id: "material"}}, session: selected, current_session_id: selected.id, revision: writes.length ? 3 : 2, history: [current, paused, completed], legal_actions: ["reuse_or_start", "send", "new_round", "continue_existing"]}});
  });
  await page.goto("/tests/v033-b5-activity-harness.html");
  const history = page.getByLabel("查看活动讨论历史");
  const composer = page.getByRole("textbox", {name: "给当前导师留言"});
  await expect(composer).toBeEnabled(); await composer.fill("尚未自动保存的原轮问题");
  await history.selectOption("paused"); await history.selectOption("current");
  await expect(composer).toHaveValue("尚未自动保存的原轮问题");
  await history.selectOption("completed");
  await expect(page.getByRole("button", {name: "继续此讨论"})).toHaveCount(0);
  await expect(page.getByRole("textbox", {name: "给当前导师留言"})).toBeDisabled();
  await history.selectOption("paused");
  expect(writes).toEqual([]);
  await page.getByRole("button", {name: "继续此讨论"}).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toMatchObject({mode: "continue_existing", session_id: "paused", expected_activity_revision: 2, expected_session_revision: 4});
  expect(writes[0].request_id).toBeTruthy();
});
test("B5-O Office三格式快捷保留准确不可变定位", async ({page}) => {
  for (const [kind, expected] of [["docx", {kind: "docx_block", block_id: 3}], ["pptx", {kind: "pptx_shape", slide: 2, shape_id: 4}], ["xlsx", {kind: "xlsx_range", sheet: "原工作表", range: "B2"}]]) {
    await page.goto(`/tests/v033-b5-activity-harness.html?office=${kind}`);
    if (kind === "docx") await page.locator('[data-block-id="3"] [data-source-text]').first().evaluate(element => {
      const range=document.createRange(); range.selectNodeContents(element);
      const selection=window.getSelection()!;selection.removeAllRanges();selection.addRange(range);
      document.dispatchEvent(new Event("selectionchange"));
    });
    await page.getByRole("button", {name: "询问导师"}).click();
    await expect(page.locator("output")).toContainText("original-result");
    expect(JSON.parse(await page.locator("output").innerText())).toMatchObject({material_id: "material", parse_result_id: "original-result", source_sha256: "a".repeat(64), locator: expected});
  }
});

test("B5 Practice问题刷新恢复，仅单assist携带准确版本，迟到ACK保留新输入", async ({page}) => {
  const calls: Record<string, unknown>[] = []; const chats: unknown[] = [];
  let draft = {session_id: "current", kind: "message_composer", target_id: "default", content: "", revision: 0, references: [], references_revision: 0};
  let session = {...current, current_focus: {kind: "practice", practice_id: "practice"}};
  let ack: (() => void) | undefined;
  const ackReady = new Promise<void>(resolve => {ack = resolve;});
  await page.route("**/learning-activities/**", route => route.fulfill({json: {
    activity: {id: "activity", canonical_target: {kind: "practice", practice_id: "practice"}}, session,
    current_session_id: "current", revision: 2, history: [session], legal_actions: ["reuse_or_start", "send", "new_round"],
  }}));
  await page.route("**/api/v1/sessions/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("reference-context")) return route.fulfill({json: {...preview, plan_token: `plan-${draft.revision}`, composer_revision: draft.revision}});
    if (path.includes("/drafts/")) {
      if (route.request().method() === "PUT") draft = {...draft, content: route.request().postDataJSON().content, revision: draft.revision + 1};
      return route.fulfill({json: draft});
    }
    if (path.endsWith("/messages")) {
      if (route.request().method() === "POST") chats.push(route.request().postDataJSON());
      return route.fulfill({json: []});
    }
    return route.fulfill({json: {session, focus: session.current_focus, drafts: [], runs: [], evidence: []}});
  });
  await page.route("**/api/v1/practices/practice/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/interaction")) return route.fulfill({json: {schema_version: 1, definition: {
      steps: [{id: "edit", kind: "code_task", prompt: "解释当前文件", file_ids: ["main"], choices: []}],
      files: [{id: "main", path: "hello.cpp", language: "cpp", starter_text: "int main(){return 5;}"}],
    }, checks: [], proposals: []}});
    if (path.endsWith("/workspace")) return route.fulfill({json: {revision: 0, state: {active_step_id: "edit", responses: {}, files: {main: "int main(){return 5;}"}}}});
    if (path.endsWith("/assist")) {
      calls.push(route.request().postDataJSON()); await ackReady;
      draft = {...draft, content: "", revision: draft.revision + 1}; session = {...session, revision: 5};
      return route.fulfill({json: {id: "practice-run", status: "queued", kind: "practice_assist", session_id: "current", result: {},
        session_revision: 5, activity_revision: 2, draft_cleared: true, draft_state: draft}});
    }
    return route.fulfill({json: []});
  });
  await page.route("**/api/v1/runs/practice-run**", route => route.fulfill({json: {id: "practice-run", status: "succeeded", kind: "practice_assist", result: {message: "公开提示"}}}));
  await page.goto("/tests/v033-b5-activity-harness.html?practice=1");
  const question = page.getByRole("textbox", {name: "练习问题"});
  await expect(question).toBeEditable(); await question.fill("请解释当前保存的代码");
  await expect.poll(() => draft.content).toBe("请解释当前保存的代码");
  await page.reload(); await expect(question).toHaveValue("请解释当前保存的代码");
  await page.getByRole("button", {name: "给我提示", exact: true}).click();
  await expect.poll(() => calls.length).toBe(1);
  expect(calls[0]).toMatchObject({session_id: "current", expected_session_revision: 4, expected_activity_revision: 2,
    expected_revision: 0, expected_draft_revision: 1, question: "请解释当前保存的代码"});
  expect(chats).toEqual([]);
  await question.fill("发送期间的新问题"); ack!();
  await expect(question).toHaveValue("发送期间的新问题");
  await expect.poll(() => draft.content).toBe("发送期间的新问题");
});

test("B5 Practice响应丢失后用完整原请求重放，不漂移版本和引用参数", async ({page}) => {
  const calls: Record<string, unknown>[] = [];
  let activityReads = 0;
  let draft = {session_id: "current", content: "原问题", revision: 1, references: [], references_revision: 0};
  let session = {...current, current_focus: {kind: "practice", practice_id: "practice"}};
  await page.route("**/learning-activities/**", route => {
    activityReads++;
    return route.fulfill({json: {activity: {id: "activity", canonical_target: {kind: "practice", practice_id: "practice"}},
      session, current_session_id: "current", revision: 2, history: [session], legal_actions: ["reuse_or_start", "send", "new_round"]}});
  });
  await page.route("**/api/v1/sessions/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("reference-context")) return route.fulfill({json: {...preview, plan_token: `plan-${draft.revision}`, composer_revision: draft.revision}});
    if (path.includes("/drafts/")) return route.fulfill({json: draft});
    if (path.endsWith("/messages")) return route.fulfill({json: []});
    return route.fulfill({json: {session, focus: session.current_focus, drafts: [], runs: [], evidence: []}});
  });
  await page.route("**/api/v1/practices/practice/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/interaction")) return route.fulfill({json: {schema_version: 1, definition: {
      steps: [{id: "edit", kind: "code_task", prompt: "解释文件", file_ids: ["main"], choices: []}],
      files: [{id: "main", path: "hello.cpp", language: "cpp", starter_text: "int main(){return 5;}"}],
    }, checks: [], proposals: []}});
    if (path.endsWith("/workspace")) return route.fulfill({json: {revision: 0, state: {
      active_step_id: "edit", responses: {}, files: {main: "int main(){return 5;}"}}}});
    if (path.endsWith("/assist")) {
      calls.push(route.request().postDataJSON());
      if (calls.length === 1) {
        // The server has committed, but the acknowledgement never reaches the client.
        draft = {...draft, content: "", revision: 2}; session = {...session, revision: 5};
        return route.abort("connectionreset");
      }
      return route.fulfill({json: {id: "same-practice-run", status: "queued", kind: "practice_assist",
        session_id: "current", result: {}, session_revision: 5, activity_revision: 2,
        draft_cleared: true, draft_state: draft}});
    }
    return route.fulfill({json: []});
  });
  await page.route("**/api/v1/runs/same-practice-run**", route => route.fulfill({json: {
    id: "same-practice-run", status: "succeeded", kind: "practice_assist", result: {message: "原运行结果"}}}));
  await page.goto("/tests/v033-b5-activity-harness.html?practice=1");
  const question = page.getByRole("textbox", {name: "练习问题"});
  await expect(question).toHaveValue("原问题");
  await page.getByRole("button", {name: "给我提示", exact: true}).click();
  await expect(page.getByText("请求结果尚未确认；保持原输入重试会复用请求 ID。请先核对运行记录，避免重复费用。", {exact: true})).toBeVisible();
  await expect.poll(() => activityReads).toBeGreaterThan(1);
  await page.getByRole("button", {name: "给我提示", exact: true}).click();
  await expect.poll(() => calls.length).toBe(2);
  expect(calls[1]).toEqual(calls[0]);
  await expect(question).toHaveValue("");
});
