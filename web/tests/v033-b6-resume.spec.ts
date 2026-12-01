import {expect, test, type Page} from "@playwright/test";
import type {ResumeWrite} from "../src/learning/resumeApi";
const id = (n: number) => "00000000-0000-4000-8000-" + String(n).padStart(12, "0");

async function fixture(page: Page) {
  const writes: string[] = [];
  const reads: string[] = [];
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() !== "GET") writes.push(path);
    reads.push(path);
    let json: unknown;
    const target = {kind: "practice", practice_id: id(8)};
    const node = {kind: "node", graph_version_id: id(3), node_id: id(4), node_revision_id: id(5)};
    const session = (n: number, practice = false) => ({id: id(n), project_id: id(1), space_id: id(2),
      learning_activity_id: practice ? "practice-activity" : "node-activity", title: practice ? "原练习讨论" : "原节点导师",
      status: "paused", revision: 4, lifecycle_state: "active", legal_actions: ["continue_existing"],
      current_focus: practice ? target : node, created_at: "2026-11-05T00:00:00Z"});
    if (path.endsWith("learning-resume")) json = {revision: 4, target, node_target: node, sessions: {
      node: {id: id(6), revision: 4}, practice: {id: id(7), revision: 4}},
      locator: {kind: "practice", workspace_revision: 0, step_id: "edit", file_id: "main"}, available: true, title: "原练习位置"};
    else if (path.includes("learning-activities/current")) {
      const isPractice = JSON.parse(new URL(request.url()).searchParams.get("target")!).kind === "practice";
      const old = session(isPractice ? 7 : 6, isPractice);
      const current = {...old, id: id(isPractice ? 17 : 16), title: "其他当前轮", status: "active"};
      json = {activity: {id: old.learning_activity_id, canonical_target: isPractice ? target : node}, session: current,
        history: [current, old], current_session_id: current.id, revision: 2, legal_actions: ["reuse_or_start", "new_round", "send"]};
    } else if (path.endsWith("/reference-context")) json = {policy_revision: 0, references_revision: 0, composer_revision: 1,
      plan_token: "plan", included: [], proposed_omissions: [], unavailable: [], suppressed: [], requires_confirmation: false,
      budget: {max_references: 8, max_quote_chars: 16384, quote_chars: 0, total_count: 0}};
    else if (path.includes("/drafts/")) json = {content: path.includes(id(7)) ? "原练习问题草稿" : "原节点问题草稿",
      revision: 1, references: [], references_revision: 0};
    else if (path.endsWith("/messages") || path.endsWith("/attempts")) json = [];
    else if (path.endsWith("/interaction")) json = {schema_version: 1, definition: {
      steps: [{id: "edit", kind: "code_task", prompt: "原练习步骤", file_ids: ["main"], choices: []}],
      files: [{id: "main", path: "main.cpp", language: "cpp", starter_text: "int main(){return 5;}"}]}, checks: [], proposals: []};
    else if (path.endsWith("/workspace")) json = {revision: 0, state: {active_step_id: "edit", responses: {}, files: {main: "int main(){return 5;}"}}};
    else if (path.includes("/sessions/")) {
      const n = path.endsWith(id(7)) ? 7 : 6; const old = session(n, n === 7);
      json = {session: old, focus: old.current_focus, drafts: [], runs: [], evidence: []};
    } else throw new Error("Unexpected fixture path " + path);
    await route.fulfill({json});
  });
  return {writes, reads};
}
test("恢复两条原讨论及草稿只读，续学地址保留各自身份", async ({page}) => {
  const state = await fixture(page);
  await page.goto("/tests/v033-b6-resume-harness.html");
  const node = page.getByRole("region", {name: "节点导师恢复"});
  const practice = page.getByRole("region", {name: "练习讨论恢复"});
  await expect(node.getByLabel("查看活动讨论历史")).toHaveValue(id(6));
  await expect(practice.getByLabel("查看活动讨论历史")).toHaveValue(id(7));
  await expect(node.getByRole("textbox", {name: "给当前导师留言"})).toHaveValue("原节点问题草稿");
  await expect(practice.getByRole("textbox", {name: "练习问题"})).toHaveValue("原练习问题草稿");
  await expect(node.getByRole("textbox", {name: "给当前导师留言"})).toBeDisabled();
  await page.getByRole("button", {name: "打开上次学习位置"}).click();
  await expect(page.getByLabel("续学恢复地址")).toContainText("practiceSession=" + id(7));
  await expect(page.getByLabel("续学恢复地址")).toContainText("session=" + id(6));
  await expect(page.getByLabel("地址错误")).toHaveText("");
  expect(state.writes).toEqual([]);
});
test("指定练习讨论失效时给出原因，不选择另一当前轮", async ({page}) => {
  const state = await fixture(page);
  await page.goto("/tests/v033-b6-resume-harness.html?missing=1");
  const practice = page.getByRole("region", {name: "练习讨论恢复"});
  await expect(practice.getByRole("alert")).toContainText("指定讨论不属于此活动");
  await expect(practice.getByRole("textbox", {name: "练习问题"})).not.toBeEditable();
  expect(state.reads.some(path => path.includes(id(17)))).toBe(false);
  expect(state.writes).toEqual([]);
});

for (const outcome of ["saved", "unknown", "space-changed"] as const) {
  test(`延期的续学保存有序处理后续明确位置 (${outcome})`, async ({page}) => {
    const writes: {spaceId: string; body: ResumeWrite}[] = [];
    const revisions = new Map<string, number>();
    let releaseFirst!: () => void;
    const firstResponse = new Promise<void>(resolve => {releaseFirst = resolve;});
    await page.route("**/api/v1/spaces/*/learning-resume", async route => {
      const request = route.request();
      const spaceId = new URL(request.url()).pathname.split("/").at(-2)!;
      const revision = revisions.get(spaceId) ?? 0;
      if (request.method() === "GET") return route.fulfill({json: {revision}});
      const body = request.postDataJSON() as ResumeWrite;
      const replayed = writes.some(write => write.spaceId === spaceId && write.body.request_id === body.request_id);
      writes.push({spaceId, body});
      if (!replayed) {
        expect(body.expected_revision).toBe(revision);
        revisions.set(spaceId, revision + 1);
      }
      if (writes.length === 1) {
        await firstResponse;
        if (outcome === "unknown") return route.abort("connectionreset");
      }
      return route.fulfill({json: {revision: revisions.get(spaceId), replayed}});
    });
    await page.goto("/tests/v033-b6-resume-harness.html?writer");
    const read = (number: number) => page.getByRole("button", {name: `阅读第 ${number} 页`}).click();
    try {
      await read(1);
      await expect.poll(() => writes.length).toBe(1);
      await read(2);
      await read(3);
      if (outcome === "space-changed") {
        await page.getByRole("button", {name: "切换阅读空间"}).click();
        await expect(page.getByLabel("当前阅读空间")).toHaveText("12");
        await read(4);
        await expect.poll(() => writes.map(write => write.spaceId)).toEqual([id(2), id(12)]);
      } else expect(writes).toHaveLength(1);
    } finally {releaseFirst();}
    if (outcome === "unknown") {
      const confirm = page.getByRole("button", {name: "确认原续学位置"});
      await expect(confirm).toBeVisible();
      expect(writes).toHaveLength(1);
      await confirm.click();
      await expect.poll(() => writes.map(write => write.body.locator?.page)).toEqual([1, 1, 3]);
      expect(writes[1].body).toEqual(writes[0].body);
      expect(writes[2].body.request_id).not.toBe(writes[0].body.request_id);
    } else if (outcome === "saved") {
      await expect.poll(() => writes.map(write => write.body.locator?.page)).toEqual([1, 3]);
    } else {
      await read(2);
      await expect.poll(() => writes.map(write => [write.spaceId, write.body.locator?.page])).toEqual([
        [id(2), 1], [id(12), 4], [id(12), 2],
      ]);
    }
    expect(writes.at(-1)?.body.expected_revision).toBe(1);
    await expect(page.getByRole("button", {name: "确认原续学位置"})).toHaveCount(0);
  });
}
