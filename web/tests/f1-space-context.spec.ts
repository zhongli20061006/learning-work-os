import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { controlledApi } from "./helpers";

type Space = { id: string; name: string; capabilities: string[] };
type Node = { node_id: string; node_revision_id: string; title: string };
type Version = { id: string; nodes: Node[] };

async function fixture(api: APIRequestContext) {
  const response = await api.post("/api/v1/projects", {
    data: { title: `F1 空间边界 ${Date.now()}`, goal: "验证真实内容归属与导航，不调用模型" },
  });
  expect(response.status()).toBe(201);
  const project = await response.json() as { id: string };
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as Space[];
  return { project, spaces, learning: spaces.find(item => item.capabilities.includes("learning"))!,
    work: spaces.find(item => item.capabilities.includes("work"))! };
}

async function openTarget(page: Page, target: Record<string, string>) {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  if (!token) throw new Error("Playwright browser capability is missing.");
  await page.goto(`/?${new URLSearchParams(target)}#access=${encodeURIComponent(token)}`);
}

function writesOn(page: Page) {
  const writes: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method()))
      writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  return writes;
}

async function session(api: APIRequestContext, space: Space, title: string, focus?: Record<string, string>) {
  const response = await api.post(`/api/v1/spaces/${space.id}/sessions`, { data: { title, focus } });
  expect(response.status()).toBe(201);
  return (await response.json()).session as { id: string; title: string; revision: number };
}

async function proposal(api: APIRequestContext, projectId: string, space: Space, title: string) {
  const response = await api.post(`/api/v1/projects/${projectId}/proposals`, {
    data: { space_id: space.id, title, goal: "明确空间来源", acceptance_criteria: "仅显式选择后跨空间展示" },
  });
  expect(response.status()).toBe(201);
  return await response.json() as { id: string };
}

test("F1 Space proposals and accepted artifacts stay local until the project picker is opened", async ({ page }) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    await proposal(api, f.project.id, f.work, "F1 当前工作方案");
    const other = await proposal(api, f.project.id, f.learning, "F1 学习产生的待转交方案");
    const createArtifact = async (spaceId: string, title: string) => {
      const response = await api.post(`/api/v1/projects/${f.project.id}/artifacts`, {
        data: { title, content: "真实验收成果", origin_space_id: spaceId },
      });
      expect(response.status()).toBe(201);
      return await response.json() as { id: string };
    };
    await createArtifact(f.work.id, "F1 当前空间成果");
    const linkedArtifact = await createArtifact(f.learning.id, "F1 另Space但明确关联成果");
    await createArtifact(f.learning.id, "F1 其他空间未关联成果");
    expect((await api.post(`/api/v1/artifacts/${linkedArtifact.id}/associations`, {
      data: { space_id: f.work.id },
    })).status()).toBe(201);
    expect((await api.post(`/api/v1/artifacts/${linkedArtifact.id}/versions`, {
      data: { content: "真实验收成果 v2", expected_version: 1 },
    })).status()).toBe(201);
    const writes = writesOn(page);
    await openTarget(page, { view: "work", project: f.project.id, space: f.work.id, tab: "work" });
    const delivery = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "方案与交付", exact: true }) });
    await expect(delivery.getByRole("heading", { name: "F1 当前工作方案", exact: true })).toBeVisible();
    await expect(delivery.getByRole("heading", { name: "F1 学习产生的待转交方案", exact: true })).toHaveCount(0);
    const artifacts = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "已验收成果", exact: true }) });
    await expect(artifacts.getByRole("button", { name: "F1 当前空间成果", exact: true })).toBeVisible();
    await expect(artifacts.getByRole("button", { name: "F1 另Space但明确关联成果", exact: true })).toBeVisible();
    await expect(artifacts.locator(".artifact-item").filter({ hasText: "F1 另Space但明确关联成果" })).toContainText(`来源：${f.learning.name}`);
    await expect(artifacts.getByRole("button", { name: /F1 其他空间未关联成果/ })).toHaveCount(0);
    await artifacts.getByRole("button", { name: "F1 另Space但明确关联成果", exact: true }).click();
    await expect(artifacts.locator("pre")).toContainText("v2");
    await delivery.getByRole("button", { name: "从本项目选择", exact: true }).click();
    const crossProposal = delivery.locator("article").filter({ hasText: "F1 学习产生的待转交方案" });
    await expect(crossProposal).toContainText(f.learning.name);
    expect(writes).toEqual([]);
    await crossProposal.getByRole("button", { name: "确认并创建 Task", exact: true }).click();
    await expect.poll(async () => {
      const overview = await (await api.get(`/api/v1/projects/${f.project.id}/overview`)).json();
      return overview.tasks.some((task: { proposal_id: string; space_id: string }) => task.proposal_id === other.id && task.space_id === f.work.id);
    }).toBe(true);
    await page.reload();
    await expect(delivery.getByRole("heading", { name: "F1 学习产生的待转交方案", exact: true })).toBeVisible();
    await expect(artifacts.getByRole("button", { name: /F1 其他空间未关联成果/ })).toHaveCount(0);
    await artifacts.getByRole("button", { name: "从本项目选择", exact: true }).click();
    await expect(artifacts.getByRole("button", { name: /F1 其他空间未关联成果/ })).toBeVisible();
  } finally {
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

test("F1 pending memories follow their Session Space while confirmed project inheritance stays visible", async ({ page }) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const own = await session(api, f.work, "F1 本空间记忆来源");
    const foreign = await session(api, f.learning, "F1 其他空间记忆来源");
    for (const [source, content] of [[own, "F1 本空间待确认记忆"], [foreign, "F1 其他空间待确认记忆"]] as const) {
      expect((await api.post(`/api/v1/projects/${f.project.id}/memory-candidates`, {
        data: { layer: "session", session_id: source.id, content, request_id: crypto.randomUUID() },
      })).status()).toBe(201);
    }
    const inheritedResponse = await api.post(`/api/v1/projects/${f.project.id}/memory-candidates`, {
      data: { layer: "project", content: "F1 已确认的项目继承记忆", request_id: crypto.randomUUID() },
    });
    expect(inheritedResponse.status()).toBe(201);
    const inherited = await inheritedResponse.json() as { id: string; revision: number };
    expect((await api.post(`/api/v1/memory-candidates/${inherited.id}/decision`, {
      data: { decision: "confirm", expected_revision: inherited.revision, request_id: crypto.randomUUID() },
    })).ok()).toBeTruthy();
    const writes = writesOn(page);
    await openTarget(page, { view: "work", project: f.project.id, space: f.work.id, tab: "memory" });
    const pending = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "待确认记忆", exact: true }) });
    await expect(pending.getByText("F1 本空间待确认记忆", { exact: true })).toBeVisible();
    await expect(pending.getByText("F1 其他空间待确认记忆", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("textbox").filter({ hasText: "F1 已确认的项目继承记忆" })).toHaveValue("F1 已确认的项目继承记忆");
    await pending.getByRole("button", { name: "从本项目选择", exact: true }).click();
    await expect(pending.getByText("F1 其他空间待确认记忆", { exact: true })).toBeVisible();
    expect(writes).toEqual([]);
  } finally {
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

test("F1 explicitly associated independent Work items open with their Space as the parent", async ({ page }) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const alternateWork = await api.post(`/api/v1/projects/${f.project.id}/spaces`, {
      data: { name: "另一工作空间", preset: "custom", capabilities: ["work"] },
    });
    expect(alternateWork.status()).toBe(201);
    const alternateWorkSpace = await alternateWork.json() as Space;
    const title = "F1 从工作Space打开的独立任务";
    const created = await api.post("/api/v1/work-items", { data: {
      title, instructions: "不启动执行器", acceptance_criteria: "沿原入口可恢复", status: "planned",
    } });
    expect(created.status()).toBe(201);
    const item = await created.json() as { id: string };
    expect((await api.post(`/api/v1/work-items/${item.id}/associations`, {
      data: { space_id: f.work.id },
    })).status()).toBe(201);

    await openTarget(page, { view: "work", project: f.project.id, space: alternateWorkSpace.id, tab: "work" });
    await expect(page.getByRole("heading", { name: "关联的独立任务", exact: true })).toHaveCount(0);
    await openTarget(page, { view: "work", project: f.project.id, space: f.work.id, tab: "work" });
    const linked = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "关联的独立任务", exact: true }) });
    await expect(linked.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await expect(linked).toContainText(`明确关联到 ${f.work.name}`);
    await linked.getByRole("button", { name: `打开独立任务 ${title}`, exact: true }).click();
    await expect(page.getByLabel("任务名称")).toHaveValue(title);
    await expect(page.getByRole("button", { name: "返回上一级", exact: true })).toContainText("返回项目 Space");
    await page.getByRole("button", { name: "返回上一级", exact: true }).click();
    await expect(page.getByRole("heading", { name: "空间结构", exact: true })).toBeVisible();
    expect(new URL(page.url()).searchParams.get("space")).toBe(f.work.id);
    expect(new URL(page.url()).searchParams.get("project")).toBe(f.project.id);
  } finally {
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

test("F1 local legacy node Session restores its exact version and Tutor without resuming while generic Session stays generic", async ({ page }) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const overview = await (await api.get(`/api/v1/projects/${f.project.id}/overview`)).json();
    const graph = overview.graphs[0] as { id: string; active_version_id: string | null };
    const created = await api.post(`/api/v1/graphs/${graph.id}/versions`, {
      data: { base_version_id: graph.active_version_id, nodes: [{ client_key: "original", node_id: null,
        title: "F1 原版本能力节点", objective: "恢复原节点导师", knowledge_points: ["原版本知识"] }], edges: [] },
    });
    expect(created.status()).toBe(201);
    const original = await created.json() as Version;
    expect((await api.post(`/api/v1/graph-versions/${original.id}/decision`, {
      data: { decision: "confirm", expected_active_version_id: graph.active_version_id },
    })).ok()).toBeTruthy();
    const node = original.nodes[0];
    const focused = await session(api, f.learning, "F1 原版本暂停讨论", { kind: "node", graph_version_id: original.id,
      node_id: node.node_id, node_revision_id: node.node_revision_id });
    const draft = "F1 历史节点未发送的草稿";
    expect((await api.put(`/api/v1/sessions/${focused.id}/drafts/message_composer/default`, {
      data: { content: draft, expected_revision: 0 },
    })).ok()).toBeTruthy();
    expect((await api.patch(`/api/v1/sessions/${focused.id}`, {
      data: { status: "paused", expected_revision: focused.revision },
    })).ok()).toBeTruthy();
    const replacement = await api.post(`/api/v1/graphs/${graph.id}/versions`, {
      data: { base_version_id: original.id, nodes: [{ client_key: "replacement", node_id: null,
        title: "F1 替代版本节点", objective: "不得替代旧版本上下文", knowledge_points: ["新知识"] }], edges: [] },
    });
    expect(replacement.status()).toBe(201);
    const newer = await replacement.json() as Version;
    expect((await api.post(`/api/v1/graph-versions/${newer.id}/decision`, {
      data: { decision: "confirm", expected_active_version_id: original.id },
    })).ok()).toBeTruthy();
    const generic = await session(api, f.learning, "F1 普通空间会话");
    const before = await (await api.get(`/api/v1/sessions/${focused.id}`)).json();
    const writes = writesOn(page);
    await page.route(`**/api/v1/spaces/${f.learning.id}/sessions`, async route => {
      const response = await route.fetch();
      const rows = await response.json() as { id: string; current_focus?: Record<string, unknown> }[];
      const legacy = rows.map(row => row.id === focused.id && row.current_focus
        ? { ...row, current_focus: Object.fromEntries(Object.entries(row.current_focus).filter(([key]) => key !== "node_revision_id")) }
        : row);
      await route.fulfill({ response, json: legacy });
    });
    await page.route(`**/api/v1/sessions/${focused.id}`, async route => {
      const response = await route.fetch();
      const detail = await response.json() as { session: { current_focus: Record<string, unknown> }; focus: Record<string, unknown> };
      delete detail.session.current_focus.node_revision_id;
      delete detail.focus.node_revision_id;
      await route.fulfill({ response, json: detail });
    });
    await openTarget(page, { view: "learning", project: f.project.id, space: f.learning.id });
    await page.getByRole("button", { name: new RegExp(`^${focused.title}`) }).click();
    await expect(page.getByRole("heading", { name: node.title, exact: true })).toBeVisible();
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(draft);
    await expect.poll(() => Object.fromEntries(new URL(page.url()).searchParams)).toMatchObject({
      node: node.node_id, version: original.id, session: focused.id, tab: "map",
    });
    await page.reload();
    await expect(page.getByLabel("给当前导师留言", { exact: true })).toHaveValue(draft);
    await expect(page.getByRole("heading", { name: node.title, exact: true })).toBeVisible();
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/sessions/${focused.id}`)).json()).toEqual(before);
    await page.getByRole("button", { name: "返回学习地图", exact: true }).click();
    await page.getByRole("button", { name: new RegExp(`^${generic.title}`) }).click();
    await expect.poll(() => Object.fromEntries(new URL(page.url()).searchParams)).toMatchObject({ session: generic.id, tab: "session" });
    expect(new URL(page.url()).searchParams.get("node")).toBeNull();
    await expect(page.getByRole("heading", { name: node.title, exact: true })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: generic.title, exact: true })).toBeVisible();
  } finally {
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});

for (const tab of ["map", "resources", "session"]) {
  test(`暂停历史 · Learning 普通会话从 ${tab} 打开不自动恢复`, async ({page}) => {
    const api = await controlledApi();
    const f = await fixture(api);
    try {
      const saved = await session(api, f.learning, "暂停学习历史");
      const path = `/api/v1/sessions/${saved.id}`;
      expect((await api.patch(path, {data: {
        status: "paused", expected_revision: saved.revision,
      }})).ok()).toBeTruthy();
      const writes = writesOn(page);
      await openTarget(page, {view: "learning", project: f.project.id, space: f.learning.id, tab});
      await page.getByRole("button", {name: /暂停学习历史/}).click();
      await expect(page.getByRole("heading", {name: saved.title, exact: true})).toBeVisible();
      expect(writes).toEqual([]);
      const input = page.getByLabel("给当前导师留言", {exact: true});
      await expect(input).toBeDisabled();
      expect((await (await api.get(path)).json()).session.status).toBe("paused");
      await page.getByRole("button", {name: "恢复", exact: true}).click();
      await expect(input).toBeEnabled();
      expect(writes).toEqual([`POST ${path}/resume`]);
    } finally {
      await api.delete(`/api/v1/projects/${f.project.id}`);
      await api.dispose();
    }
  });
}
