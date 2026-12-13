import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { controlledApi } from "./helpers";

async function fixture() {
  const api = await controlledApi();
  const project = await (await api.post("/api/v1/projects", { data: { title: `V4 交互练习 ${Date.now()}`, goal: "合成操作" } })).json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
  const space = spaces.find((item: { capabilities: string[] }) => item.capabilities.includes("learning"));
  const created = await api.post(`/api/v1/spaces/${space.id}/practices`, { data: {
    type: "quiz", title: "预测、排错与修改", instructions: "合成练习，不执行代码", interaction_config: { schema_version: 1,
      definition: { steps: [
        { id: "predict", kind: "choice_prediction", prompt: "预测返回值", choices: [{ id: "a", label: "返回5" }, { id: "b", label: "返回6" }] },
        { id: "lab", kind: "step_lab", prompt: "检查程序组成", choices: [{ id: "entry", label: "找到入口" }, { id: "return", label: "找到返回语句" }] },
        { id: "edit", kind: "code_task", prompt: "改为返回6", file_ids: ["main", "notes"] },
      ], files: [{ id: "main", path: "hello.cpp", language: "cpp", starter_text: "int main(){return 5;}" }, { id: "notes", path: "notes.txt", language: "plaintext", starter_text: "记录改动原因" }] },
      grading: { predict: { answer: "a" }, lab: { answer: ["entry", "return"] }, edit: { required_fragments: ["return 6"] } },
    },
  } });
  expect(created.status()).toBe(201);
  const practice = await created.json();
  return { api, project, space, practice, url: `/?${new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "practice", practice: practice.id })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}` };
}

test("V4 real choices, step operations and code edits save and restore without execution or mastery writes", async ({ page }, testInfo) => {
  const f = await fixture();
  try {
    const writes: string[] = [];
    page.on("request", request => { if (request.method() !== "GET" && /execution|mastery|attempts|\/assist/.test(request.url())) writes.push(request.url()); });
    await page.goto(f.url);
    const workspace = page.getByTestId("practice-workspace");
    await expect(workspace.getByRole("radio", { name: "返回5", exact: true })).toBeVisible();
    await workspace.getByRole("radio", { name: "返回5", exact: true }).check();
    await workspace.getByRole("button", { name: "检查当前步骤", exact: true }).click();
    await expect(workspace.getByRole("region", { name: "步骤检查记录" })).toContainText("已满足");
    await workspace.getByRole("button", { name: "步骤 2：分步操作", exact: true }).click();
    await workspace.getByRole("checkbox", { name: "找到入口", exact: true }).check();
    await workspace.getByRole("checkbox", { name: "找到返回语句", exact: true }).check();
    await workspace.getByRole("button", { name: "检查当前步骤", exact: true }).click();
    await expect(workspace.getByRole("region", { name: "步骤检查记录" }).locator("article")).toHaveCount(2);
    await workspace.getByRole("button", { name: "步骤 3：代码修改", exact: true }).click();
    const editor = workspace.getByRole("textbox", { name: "hello.cpp", exact: true });
    await editor.fill("int main(){return 6;}");
    await workspace.getByRole("button", { name: "notes.txt", exact: true }).click();
    await workspace.getByRole("textbox", { name: "notes.txt", exact: true }).fill("将5改为6");
    await workspace.getByRole("button", { name: "hello.cpp", exact: true }).click();
    await expect(editor).toHaveText("int main(){return 6;}");
    await workspace.getByRole("button", { name: "步骤 1：预测选择", exact: true }).click();
    await workspace.getByRole("button", { name: "步骤 3：代码修改", exact: true }).click();
    await page.evaluate(() => {document.documentElement.dataset.theme = "tech-dark";});
    await expect(workspace.locator(".cm-editor")).toHaveCSS("background-color", "rgb(16, 23, 32)");
    await workspace.locator(".practice-code-editor").screenshot({path: testInfo.outputPath("editor.png")});
    await workspace.getByRole("button", { name: "撤销编辑", exact: true }).click();
    await expect(editor).toHaveText("int main(){return 5;}");
    await workspace.getByRole("button", { name: "重做编辑", exact: true }).click();
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    await page.reload();
    await expect(editor).toHaveText("int main(){return 6;}");
    await workspace.getByRole("button", { name: "检查当前步骤", exact: true }).click();
    await expect(workspace.getByRole("region", { name: "步骤检查记录" }).locator("article")).toHaveCount(3);
    expect(writes).toEqual([]);
    await page.screenshot({path: testInfo.outputPath("practice-workspace.png"), fullPage: true});
  } finally { await f.api.delete(`/api/v1/projects/${f.project.id}`); await f.api.dispose(); }
});

test("V4 a delayed save acknowledgement and a remote CAS conflict preserve the user's later file text", async ({ page }) => {
  const f = await fixture();
  let release = () => {};
  try {
    await page.goto(f.url);
    const workspace = page.getByTestId("practice-workspace");
    await workspace.getByRole("button", { name: "步骤 3：代码修改", exact: true }).click();
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    let held!: () => void;
    const started = new Promise<void>(resolve => { held = resolve; });
    const gate = new Promise<void>(resolve => { release = resolve; });
    let once = false;
    await page.route(`**/api/v1/practices/${f.practice.id}/workspace`, async route => {
      if (route.request().method() !== "PUT" || once) { await route.continue(); return; }
      once = true;
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      held(); await gate; await route.fulfill({ response });
    });
    const editor = workspace.getByRole("textbox", { name: "hello.cpp", exact: true });
    await editor.fill("int main(){return 6;}"); await started;
    await editor.fill("int main(){return 7;}"); release();
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    await expect(editor).toHaveText("int main(){return 7;}");
    const server = await (await f.api.get(`/api/v1/practices/${f.practice.id}/workspace`)).json();
    server.state.files.main = "int main(){return 8;}";
    expect((await f.api.put(`/api/v1/practices/${f.practice.id}/workspace`, { data: { expected_revision: server.revision, state: server.state } })).ok()).toBeTruthy();
    await editor.fill("int main(){return 9;}");
    await expect(workspace.getByRole("alert")).toContainText("冲突");
    await expect(editor).toHaveText("int main(){return 9;}");
    await workspace.getByRole("button", { name: "读取最新副本对照", exact: true }).click();
    await expect(workspace.getByRole("region", { name: "服务器副本对照" })).toContainText("return 8");
    await expect(editor).toHaveText("int main(){return 9;}");
  } finally { release(); await f.api.delete(`/api/v1/projects/${f.project.id}`); await f.api.dispose(); }
});

test("V4 AI collaboration selects real editor text, reviews diffs, explicitly rejects and accepts, and restores an interactive review", async ({ page }, testInfo) => {
  test.setTimeout(90_000);
  const f = await fixture();
  const runEvidence: unknown[] = [];
  const pageErrors: string[] = [];
  const forbiddenWrites: string[] = [];
  page.on("pageerror", error => pageErrors.push(error.message));
  page.on("request", request => {
    if (request.method() !== "GET" && /\/runtime\/probe|\/mastery|\/self-report|\/gateway\/responses|\/execute/.test(request.url())) forbiddenWrites.push(request.url());
  });
  const drive = (runId: string) => {
    const launcher = resolve("../backend/.venv/Scripts/python.exe");
    const base = process.env.PLAYWRIGHT_BASE_PYTHON;
    execFileSync(base || launcher, ["-B", resolve("tests/f2_model_fixture.py"), "--data-dir", process.env.PLAYWRIGHT_TEST_DATA_DIR!, "--run-id", runId, "--interactive"], {
      cwd: resolve("../backend"), encoding: "utf8", timeout: 30_000,
      env: {...process.env, ...(base ? {__PYVENV_LAUNCHER__: launcher} : {})},
    });
    runEvidence.push(JSON.parse(readFileSync(resolve(process.env.PLAYWRIGHT_TEST_DATA_DIR!, "control", `interaction-fixture-${runId}.json`), "utf8")));
  };
  try {
    await page.goto(f.url);
    const workspace = page.getByTestId("practice-workspace");
    await workspace.getByRole("complementary", {name: "AI 练习协作", exact: true}).getByRole("button", {name: "开始讨论", exact: true}).click();
    await expect(workspace.getByRole("textbox", {name: "练习问题", exact: true})).toBeEditable();
    await workspace.getByRole("button", { name: "步骤 3：代码修改", exact: true }).click();
    const editor = workspace.getByRole("textbox", { name: "hello.cpp", exact: true });
    await expect(editor).toHaveText("int main(){return 5;}");
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    await editor.focus();
    await editor.press("Control+Home");
    for (let i = 0; i < "int main(){".length; i++) await editor.press("ArrowRight");
    for (let i = 0; i < "return 5".length; i++) await editor.press("Shift+ArrowRight");
    await expect(workspace.getByText("选中片段 · 8 字符", { exact: true })).toBeVisible();
    await workspace.getByRole("textbox", { name: "练习问题", exact: true }).fill("请解释我选中的返回语句");
    const explainResponse = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith(`/practices/${f.practice.id}/assist`));
    await workspace.getByRole("button", { name: "解释这一步", exact: true }).click();
    const explain = await explainResponse;
    expect(explain.status()).toBe(201);
    expect(explain.request().postDataJSON()).toMatchObject({ action: "explain", file_id: "main", selected_text: "return 5", question: "请解释我选中的返回语句" });
    drive((await explain.json()).id);
    await expect(workspace.getByRole("region", {name: "练习持续讨论讨论"})
      .getByText("已结合选中片段解释返回值；仅供学习参考，未执行程序。", { exact: true })).toBeVisible();
    const proposalRegion = workspace.getByRole("region", { name: "代码修改建议", exact: true });
    const requestSuggestion = async () => {
      const received = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith(`/practices/${f.practice.id}/assist`));
      await workspace.getByRole("button", { name: "建议修改", exact: true }).click();
      const result = await received;
      expect(result.status()).toBe(201);
      expect(result.request().postDataJSON()).toMatchObject({ action: "suggest_change", selected_text: "return 5", file_id: "main" });
      drive((await result.json()).id);
      await expect(proposalRegion.getByRole("button", { name: "接受修改", exact: true })).toBeVisible();
    };
    await requestSuggestion();
    const pendingProposal = proposalRegion.locator("article").filter({ has: page.getByRole("button", { name: "接受修改", exact: true }) });
    await expect(pendingProposal.getByRole("heading", { name: "修改前", exact: true })).toBeVisible();
    await expect(pendingProposal.locator("pre").nth(0)).toHaveText("int main(){return 5;}");
    await expect(pendingProposal.locator("pre").nth(1)).toHaveText("int main(){return 6;}");
    await expect(editor).toHaveText("int main(){return 5;}");
    const rejectResponse = page.waitForResponse(response => response.request().method() === "POST" && /\/edit-proposals\/[^/]+\/decision$/.test(response.url()));
    await proposalRegion.getByRole("button", { name: "拒绝建议", exact: true }).click();
    const rejected = await rejectResponse;
    expect(rejected.status()).toBe(200);
    expect(rejected.request().postDataJSON().decision).toBe("reject");
    await expect(proposalRegion.getByText(/已拒绝/)).toBeVisible();
    await expect(editor).toHaveText("int main(){return 5;}");
    await requestSuggestion();
    const acceptResponse = page.waitForResponse(response => response.request().method() === "POST" && /\/edit-proposals\/[^/]+\/decision$/.test(response.url()));
    await proposalRegion.getByRole("button", { name: "接受修改", exact: true }).click();
    const accepted = await acceptResponse;
    expect(accepted.status()).toBe(200);
    expect(accepted.request().postDataJSON().decision).toBe("accept");
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(workspace.locator("span[role=status]")).toContainText("已保存");
    await page.reload();
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(proposalRegion.getByText(/已接受/)).toBeVisible();
    await expect(proposalRegion.getByText(/已拒绝/)).toBeVisible();
    const reviewResponse = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith(`/practices/${f.practice.id}/attempts`));
    await workspace.getByRole("button", { name: "提交 AI 点评", exact: true }).click();
    const reviewed = await reviewResponse;
    expect(reviewed.status()).toBe(201);
    expect(reviewed.request().postDataJSON()).toMatchObject({ mode: "interactive_review", submission: { workspace_revision: (await accepted.json()).revision } });
    drive((await reviewed.json()).run.id);
    const reviewHistory = workspace.getByRole("region", { name: "AI 点评历史", exact: true });
    await expect(reviewHistory.getByText("交互工作区点评已完成：修改目标清楚", { exact: true })).toBeVisible();
    await page.reload();
    await expect(editor).toHaveText("int main(){return 6;}");
    await expect(reviewHistory.getByText("交互工作区点评已完成：修改目标清楚", { exact: true })).toBeVisible();
    const saved = await (await f.api.get(`/api/v1/practices/${f.practice.id}/workspace`)).json();
    expect(saved.state.files.main).toBe("int main(){return 6;}");
    const records = await (await f.api.get(`/api/v1/practices/${f.practice.id}/interaction`)).json();
    expect(records.proposals.map((item: { status: string }) => item.status).sort()).toEqual(["accepted", "rejected"]);
    expect(JSON.stringify(records)).not.toContain('"grading"');
    expect(await (await f.api.get(`/api/v1/practices/${f.practice.id}/attempts`)).json()).toHaveLength(1);
    expect(pageErrors).toEqual([]);
    expect(forbiddenWrites).toEqual([]);
    expect(runEvidence).toHaveLength(4);
    await page.screenshot({path: testInfo.outputPath("ai-review-restored.png"), fullPage: true});
    writeFileSync(testInfo.outputPath("browser-evidence.json"), JSON.stringify({ synthetic_only: true, provider_boundary: "Gateway httpx.MockTransport", runEvidence, proposals: records.proposals.map((item: { id: string; status: string }) => ({ id: item.id, status: item.status })), final_revision: saved.revision, final_file: saved.state.files.main, pageErrors, forbiddenWrites, real_model_calls: 0, sandbox_executions: 0 }, null, 2));
  } finally { await f.api.delete(`/api/v1/projects/${f.project.id}`); await f.api.dispose(); }
});
