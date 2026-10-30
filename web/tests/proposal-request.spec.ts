import { expect, test, type Page } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";
import { fileURLToPath } from "node:url";

test("empty proposal materials explain their source and open existing import without discarding the goal", async ({page}) => {
  const {api,project} = await workProject(page);
  try {
    await expect(page.getByText("当前项目尚未导入材料。材料是本地项目的代码快照，目标、会话和方案不会自动列为材料。", {exact:true})).toBeVisible();
    await page.getByLabel("AI 方案目标", {exact:true}).fill("导入后继续这个目标");
    await page.getByRole("button", {name:"导入项目材料",exact:true}).click();
    await expect(page.getByRole("heading", {name:"导入本地项目快照",exact:true})).toBeVisible();
    const source = fileURLToPath(new URL("./fixtures/reading-project/", import.meta.url));
    await page.getByLabel("本地项目目录", {exact:true}).fill(source);
    await page.getByRole("button", {name:"导入快照",exact:true}).click();
    await expect(page.getByRole("status").filter({hasText:"快照已导入"})).toBeVisible();
    const tools = page.locator(".workspace-tools-menu");
    if (await tools.getAttribute("open") === null) await tools.locator("summary").click();
    await page.getByRole("button", {name:"Proposal 与 Task",exact:true}).click();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("导入后继续这个目标");
    await expect(page.getByLabel("AI 方案关联材料").locator("option")).toHaveCount(2);
    await expect(page.getByRole("button", {name:"导入项目材料",exact:true})).toHaveCount(0);
    const overview = await (await api.get(`/api/v1/projects/${project.id}/overview`)).json();
    expect(overview.materials).toHaveLength(1);
    expect(overview.runs).toHaveLength(0);
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

async function enterWork(page: Page) {
  // The Work Space deep link already selects the Proposal tab. Wait for its
  // data-bound form instead of clicking the removed legacy project tab.
  await page.getByLabel("AI 方案目标", {exact:true}).waitFor({state:"visible"});
}

async function workProject(page: Page) {
  const api = await controlledApi();
  const response = await api.post("/api/v1/projects", { data: { title: "方案目标草稿", goal: "从需求起草方案" } });
  expect(response.ok()).toBeTruthy();
  const project = await response.json() as { id: string };
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as {id:string; capabilities:string[]}[];
  const work = spaces.find(item => item.capabilities.includes("work"))!;
  await openApp(page, project.id);
  const route = new URLSearchParams({view: "work", project: project.id, space: work.id, tab: "work"});
  await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
  await enterWork(page);
  return { api, project, work };
}

test("a zero-material project can queue a proposal without opening details", async ({page}) => {
  const {api,project} = await workProject(page);
  try {
    await page.getByLabel("AI 方案目标", {exact:true}).fill("解释任务目标并提出验收步骤");
    const button = page.getByRole("button", {name:"生成 AI 方案草稿",exact:true});
    await expect(button).toBeEnabled();
    const created = page.waitForResponse(r => r.request().method()==="POST" && r.url().endsWith("/proposals/generate"));
    await button.click();
    const response = await created;
    expect(response.status()).toBe(201);
    expect(response.request().postDataJSON().material_id).toBeNull();
    await expect(page.getByRole("dialog", {name:"运行详情"})).toHaveCount(0);
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("解释任务目标并提出验收步骤");
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

test("saving a goal persists in a Work Session and survives reload without model calls", async ({page}) => {
  const {api,project,work} = await workProject(page);
  let generations = 0;
  page.on("request", r => {if(r.method()==="POST" && r.url().endsWith("/proposals/generate")) generations++;});
  try {
    await page.getByLabel("AI 方案目标", {exact:true}).fill("保存这个完整的方案目标");
    await expect(page.getByRole("button", {name:"保存到新工作会话",exact:true})).toBeVisible();
    await page.getByRole("button", {name:"保存到新工作会话",exact:true}).click();
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    const sessions = await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json() as {id:string}[];
    expect(sessions).toHaveLength(1);
    const draft = await (await api.get(`/api/v1/sessions/${sessions[0].id}/drafts/message_composer/proposal_request`)).json();
    expect(draft.content).toBe("保存这个完整的方案目标");
    await page.reload();
    await enterWork(page);
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("保存这个完整的方案目标");
    await page.getByLabel("AI 方案目标", {exact:true}).fill("保存后修改的目标");
    await page.getByRole("button", {name:"保存目标草稿",exact:true}).click();
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    expect(await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json()).toHaveLength(1);
    expect(generations).toBe(0);
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

test("manual Proposal draft does not require a material", async ({page}) => {
  const {api,project} = await workProject(page);
  try {
    await page.getByLabel("方案标题", {exact:true}).fill("手工方案");
    await page.getByLabel("目标", {exact:true}).fill("明确问题");
    await page.getByLabel("验收标准", {exact:true}).fill("给出三个步骤");
    await expect(page.getByRole("button", {name:"保存 Proposal 草稿",exact:true})).toBeEnabled();
    await page.getByRole("button", {name:"保存 Proposal 草稿",exact:true}).click();
    const overview = await (await api.get(`/api/v1/projects/${project.id}/overview`)).json();
    expect(overview.proposals).toHaveLength(1);
    expect(overview.proposals[0].material_id).toBeNull();
    expect(overview.tasks).toHaveLength(0);
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

test("a stale draft preference cannot restore a goal from another project or claim it saved", async ({page}) => {
  const {api,project,work} = await workProject(page);
  const created = await api.post("/api/v1/projects", {data:{title:"其他项目的目标"}});
  const other = await created.json() as {id:string};
  try {
    const spaces = await (await api.get(`/api/v1/projects/${other.id}/spaces`)).json() as {id:string;capabilities:string[]}[];
    const otherSpace = spaces.find(item=>item.capabilities.includes("work"))!;
    const session = await (await api.post(`/api/v1/spaces/${otherSpace.id}/sessions`, {data:{title:"其他会话"}})).json();
    const ownerId = session.session.id as string;
    expect((await api.put(`/api/v1/sessions/${ownerId}/drafts/message_composer/proposal_request`, {
      data:{content:"不应出现在当前项目的目标",expected_revision:0},
    })).ok()).toBeTruthy();
    let draftReads = 0;
    page.on("request", request => {if(request.url().includes(`/sessions/${ownerId}/drafts/`))draftReads++;});
    await page.evaluate(({key,id})=>localStorage.setItem(key,id), {key:`learning-os-proposal-session:${project.id}:${work.id}`,id:ownerId});
    await page.reload();
    await enterWork(page);
    await expect(page.getByRole("alert").filter({hasText:"不属于当前工作空间"})).toBeVisible();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("");
    expect(draftReads).toBe(0);
    await expect(page.getByText("目标草稿已保存", {exact:true})).toHaveCount(0);
  } finally {
    await api.delete(`/api/v1/projects/${other.id}`);await api.delete(`/api/v1/projects/${project.id}`);await api.dispose();
  }
});

test("draft PUT failure preserves input and retry reuses the explicitly created session", async ({page}) => {
  const {api,project,work} = await workProject(page);
  try {
    await page.route("**/drafts/message_composer/proposal_request", route => route.request().method()==="PUT"
      ? route.fulfill({status:503,json:{error:{code:"SAVE_UNAVAILABLE",message:"保存暂时不可用"}}}) : route.continue());
    await page.getByLabel("AI 方案目标", {exact:true}).fill("失败后必须保留的目标");
    await page.getByRole("button", {name:"保存到新工作会话",exact:true}).click();
    await expect(page.getByRole("alert").filter({hasText:"保存失败"})).toBeVisible();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("失败后必须保留的目标");
    expect(await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json()).toHaveLength(1);
    await page.unroute("**/drafts/message_composer/proposal_request");
    await page.getByRole("button", {name:"保存目标草稿",exact:true}).click();
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    expect(await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json()).toHaveLength(1);
  } finally {await api.delete(`/api/v1/projects/${project.id}`);await api.dispose();}
});

test("goal draft CAS conflict preserves input and requires an explicit reload", async ({page}) => {
  const {api,project,work} = await workProject(page);
  try {
    await page.getByLabel("AI 方案目标", {exact:true}).fill("最初的目标");
    await page.getByRole("button", {name:"保存到新工作会话",exact:true}).click();
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    const sessions = await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json() as {id:string}[];
    const path = `/api/v1/sessions/${sessions[0].id}/drafts/message_composer/proposal_request`;
    const before = await (await api.get(path)).json();
    expect((await api.put(path, {data:{content:"其他窗口的新目标",expected_revision:before.revision}})).ok()).toBeTruthy();
    await page.getByLabel("AI 方案目标", {exact:true}).fill("当前窗口尚未保存的目标");
    await page.getByRole("button", {name:"保存目标草稿",exact:true}).click();
    await expect(page.getByRole("alert").filter({hasText:"保存失败"})).toBeVisible();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("当前窗口尚未保存的目标");
    expect((await (await api.get(path)).json()).content).toBe("其他窗口的新目标");
    page.once("dialog", dialog=>dialog.accept());
    await page.getByRole("button", {name:"重新读取已保存目标",exact:true}).click();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("其他窗口的新目标");
  } finally {await api.delete(`/api/v1/projects/${project.id}`);await api.dispose();}
});

test("a delayed goal save response never replaces text typed after the request", async ({page}) => {
  const {api,project,work} = await workProject(page);
  let release!:()=>void;
  const held = new Promise<void>(done=>{release=done;});
  let started!:()=>void;
  const incoming = new Promise<void>(done=>{started=done;});
  let delayed = false;
  try {
    await page.getByLabel("AI 方案目标", {exact:true}).fill("初始保存");
    await page.getByRole("button", {name:"保存到新工作会话",exact:true}).click();
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    await page.route("**/drafts/message_composer/proposal_request", async route => {
      if (route.request().method()!=="PUT" || delayed) {await route.continue();return;}
      delayed = true;
      const response = await route.fetch();
      started();
      await held;
      await route.fulfill({response});
    });
    await page.getByLabel("AI 方案目标", {exact:true}).fill("请求发出时的目标");
    await incoming;
    await page.getByLabel("AI 方案目标", {exact:true}).fill("请求之后输入的新目标");
    release();
    await expect(page.getByLabel("AI 方案目标", {exact:true})).toHaveValue("请求之后输入的新目标");
    await expect(page.getByText("目标草稿已保存", {exact:true})).toBeVisible();
    const sessions=await (await api.get(`/api/v1/spaces/${work.id}/sessions`)).json() as {id:string}[];
    const draft=await (await api.get(`/api/v1/sessions/${sessions[0].id}/drafts/message_composer/proposal_request`)).json();
    expect(draft.content).toBe("请求之后输入的新目标");
  } finally {release();await api.delete(`/api/v1/projects/${project.id}`);await api.dispose();}
});
