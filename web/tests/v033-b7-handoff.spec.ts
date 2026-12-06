import {expect, test, type Page} from "@playwright/test";

const target = {kind: "node", graph_version_id: "new-version", node_id: "node", node_revision_id: "new-revision"};
const oldTarget = {...target, graph_version_id: "old-version", node_revision_id: "old-revision"};
const history = {id: "original-discussion", title: "算法基础讨论", status: "active", revision: 3};
const message = {ref: {kind: "message", id: "message-1"}, label: "消息 1", source_id: "message:message-1", text: "已独立练习二分查找。"};
const note = {ref: {kind: "note", id: "note-1"}, label: "区间边界笔记", source_id: "note:note-1", text: "左闭右开区间的循环条件。"};
const file = {ref: {kind: "file", id: "practice-1", file_id: "public-file"}, label: "search.py", source_id: "file:practice-1:public-file", text: "def search(): ..."};

async function fixture(page: Page, historical = false) {
  const generations: unknown[] = [], adoptions: unknown[] = [], previews: unknown[] = [], transfers: unknown[] = [];
  let selectedSession: Record<string, unknown> | null = historical ? {...history, revision: 4, lifecycle_state: "active",
    learning_activity_id: "new-activity", current_focus: target, prior_activity_targets: [oldTarget], legal_actions: []} : null;
  function activity() {
    if (historical) return {activity: {id: "old-activity", kind: "node", canonical_target: oldTarget}, session: null,
      current_session_id: null, revision: 2, history: [selectedSession], legal_actions: ["new_round"]};
    return {activity: selectedSession ? {id: "new-activity", kind: "node", canonical_target: target} : null,
      session: selectedSession, current_session_id: selectedSession?.id || null, revision: selectedSession ? 1 : 0,
      history: selectedSession ? [selectedSession] : [], legal_actions: selectedSession ? ["send", "new_round"] : ["new_round"]};
  }
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    let body: unknown;
    if (path.endsWith("/learning-activities/current")) body = activity();
    else if (path.endsWith("/learning-handoffs/sources")) body = {sessions: [history], target_title: "递归",
      sources: url.searchParams.get("source_session_id") ? [message, note, file].map(({ref, label}) => ({ref, label})) : [],
      handoffs: generations.length > 1 && adoptions.length === 0 ? [{id: "transfer-summary-run", status: "succeeded",
        created_at: "2026-11-27T07:00:00Z"}] : []};
    else if (path.endsWith("/learning-handoffs/preview")) {
      const selection = request.postDataJSON();
      previews.push(selection);
      body = {preview_token: "verified-preview", old_goal: "算法基础", new_goal: "学习递归",
        sources: [message, note, file].filter(item => selection.sources.some(({id, file_id}: {id: string; file_id?: string}) =>
          id === item.ref.id && (!('file_id' in item.ref) || file_id === item.ref.file_id)))};
    } else if (path.endsWith("/learning-handoffs")) {
      generations.push(request.postDataJSON());
      if (generations.length === 1) return route.abort("connectionreset");
      body = {id: "transfer-summary-run", status: "queued"};
    } else if (path.endsWith("/learning-handoffs/transfer-summary-run")) body = {id: "transfer-summary-run", status: "succeeded",
      old_goal: "算法基础", new_goal: "学习递归", sources: [message, note],
      sections: {observed_actions: [{text: "练习过区间查找", source_refs: [message.source_id]}],
        supported_findings: [], unresolved_questions: [], relevant_foundations: [], suggested_first_check: []}};
    else if (path.endsWith("/learning-activities/sessions")) {
      adoptions.push(request.postDataJSON());
      selectedSession = {id: "new-discussion", title: "递归新讨论", status: "active", revision: 1, lifecycle_state: "active",
        learning_activity_id: "new-activity", current_focus: target};
      body = activity();
    } else if (path.endsWith("/learning-activities/transfer") && request.method() === "GET") {
      body = {target_revision: 0, discussions: [{session_id: history.id, title: history.title,
        revision: history.revision, status: history.status, source_activity_revision: 4, source_version: 2,
        source_target: oldTarget}]};
    } else if (path.endsWith("/learning-activities/transfer")) {
      transfers.push(request.postDataJSON());
      if (transfers.length === 1) return route.fulfill({status: 409, json: {error: {code: "ACTIVITY_CONFLICT", message: "旧讨论已在另一个窗口更新。"}}});
      selectedSession = {...history, revision: history.revision + 1, lifecycle_state: "active",
        learning_activity_id: "new-activity", current_focus: target};
      body = activity();
    } else if (/\/sessions\/[^/]+$/.test(path)) body = {session: selectedSession, drafts: [], runs: [], evidence: []};
    else if (path.endsWith("/messages")) body = historical ? [
      {id: "old-version-message", role: "user", content: "原版本保留的消息", context_snapshot: {focus: oldTarget}},
      {id: "new-version-message", role: "user", content: "新版继续后的消息", context_snapshot: {focus: target}},
    ] : [];
    else if (path.includes("/drafts/")) body = {content: "", revision: 0, references: []};
    else if (path.endsWith("/reference-context")) return route.fulfill({status: 409, json: {error: {message: "当前没有选择引用。"}}});
    else throw Error("Unexpected request " + path);
    await route.fulfill({json: body});
  });
  await page.goto("/tests/v033-b7-handoff-harness.html" + (historical ? "?historical" : ""));
  return {adoptions, generations, previews, transfers};
}

test("逐项选择并预览交接来源，响应未知只确认原生成请求，纠正小结后显式开启新讨论", async ({page}) => {
  const requests = await fixture(page);
  await page.getByRole("button", {name: "更多讨论操作", exact: true}).click();
  await page.getByRole("button", {name: "带着已有进度继续", exact: true}).click();
  await page.getByRole("combobox", {name: "原讨论", exact: true}).selectOption(history.id);
  await expect(page.getByRole("checkbox", {name: message.label, exact: true})).toBeChecked();
  await expect(page.getByRole("checkbox", {name: note.label, exact: true})).not.toBeChecked();
  await expect(page.getByRole("checkbox", {name: file.label, exact: true})).not.toBeChecked();
  await page.getByRole("checkbox", {name: note.label, exact: true}).check();
  await page.getByRole("button", {name: "预览交接来源", exact: true}).click();
  await expect(page.getByText(note.text)).toBeVisible();
  await expect(page.getByText(file.text)).toHaveCount(0);
  expect(requests.previews[0]).toMatchObject({target, source_session_id: history.id, expected_source_revision: 3,
    sources: [message.ref, note.ref]});
  expect(requests.generations).toEqual([]);
  expect(requests.adoptions).toEqual([]);
  await page.getByRole("button", {name: "发送所选内容并生成小结", exact: true}).click();
  await page.getByRole("button", {name: "确认原生成请求", exact: true}).click();
  await expect(page.getByRole("textbox", {name: "已做内容 1", exact: true})).toHaveValue("练习过区间查找");
  expect(requests.generations).toHaveLength(2);
  expect(requests.generations[1]).toEqual(requests.generations[0]);
  expect(requests.adoptions).toEqual([]);
  await page.reload();
  await page.getByRole("button", {name: "更多讨论操作", exact: true}).click();
  await page.getByRole("button", {name: "带着已有进度继续", exact: true}).click();
  await page.getByRole("combobox", {name: "已有交接小结", exact: true}).selectOption("transfer-summary-run");
  await expect(page.getByRole("textbox", {name: "已做内容 1", exact: true})).toHaveValue("练习过区间查找");
  expect(requests.generations).toHaveLength(2);
  await page.getByRole("textbox", {name: "已做内容 1", exact: true}).fill("只练习过查找，还未检验边界。 ");
  await page.getByRole("button", {name: "采用小结并开启新讨论", exact: true}).click();
  await expect(page.getByText("递归新讨论 · 进行中 · 当前", {exact: true})).toBeAttached();
  expect(requests.adoptions).toHaveLength(1);
  expect(requests.adoptions[0]).toMatchObject({target, mode: "new_round", expected_activity_revision: 0,
    handoff: {run_id: "transfer-summary-run", sections: {observed_actions: [
      {text: "只练习过查找，还未检验边界。", source_refs: [message.source_id]},
    ]}}});
});

test("跨版继续需显式选中原讨论，冲突时保留原页面", async ({page}) => {
  const requests = await fixture(page);
  await page.getByRole("button", {name: "更多讨论操作", exact: true}).click();
  await page.getByRole("button", {name: "继续旧路线讨论", exact: true}).click();
  expect(requests.transfers).toEqual([]);
  await page.getByRole("combobox", {name: "同一能力的旧讨论", exact: true}).selectOption(history.id);
  await page.getByRole("button", {name: "在新版继续此讨论", exact: true}).click();
  await expect(page.getByRole("alert").filter({hasText: "旧讨论已在另一个窗口更新。"})).toBeVisible();
  await expect(page.getByText("算法基础讨论 · 进行中 · 当前", {exact: true})).toHaveCount(0);
  expect(requests.transfers).toHaveLength(1);
  expect(requests.transfers[0]).toMatchObject({target, source_session_id: history.id,
    expected_session_revision: 3, expected_source_activity_revision: 4, expected_activity_revision: 0});
  expect(requests.generations).toEqual([]);
  expect(requests.adoptions).toEqual([]);
  await page.getByRole("button", {name: "重新读取旧讨论", exact: true}).click();
  await page.getByRole("combobox", {name: "同一能力的旧讨论", exact: true}).selectOption(history.id);
  await page.getByRole("button", {name: "在新版继续此讨论", exact: true}).click();
  await expect(page.getByRole("status").filter({hasText: "已在新版继续原讨论"})).toBeVisible();
  await expect(page.getByRole("textbox", {name: "给当前导师留言"})).toBeEnabled();
  expect(requests.transfers).toHaveLength(2);
});

test("旧版入口只读显示留在该版本的消息", async ({page}) => {
  const requests = await fixture(page, true);
  await expect(page.getByText("原版本保留的消息", {exact: true})).toBeVisible();
  await expect(page.getByText("新版继续后的消息", {exact: true})).toHaveCount(0);
  await expect(page.getByRole("textbox", {name: "给当前导师留言"})).toBeDisabled();
  await page.getByRole("button", {name: "更多讨论操作", exact: true}).click();
  await expect(page.getByRole("button", {name: "继续此讨论", exact: true})).toBeDisabled();
  expect(requests.transfers).toEqual([]);
});
