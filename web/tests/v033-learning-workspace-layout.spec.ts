import { expect, test, type APIRequestContext } from "@playwright/test";
import { controlledApi } from "./helpers";

async function fixture(api: APIRequestContext) {
  const project = await (await api.post("/api/v1/projects", {data: {
    title: `B1-C 几何 ${Date.now()}`, goal: "验证默认工作台、辅助层与窄屏",
  }})).json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
    id: string; capabilities: string[];
  }[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as {id: string};
  const version = await (await api.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
    nodes: [{client_key: "n", title: "布局与草稿", objective: "验证三组布局", knowledge_points: ["几何"]}], edges: [],
  }})).json() as {id: string; nodes: Array<{node_id: string; node_revision_id: string; title: string}>};
  expect((await api.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {
    decision: "confirm", expected_active_version_id: null,
  }})).ok()).toBeTruthy();
  const node = version.nodes[0];
  const session = (await (await api.post(`/api/v1/spaces/${space.id}/sessions`, {data: {
    title: "布局节点讨论", focus: {
      kind: "node", graph_version_id: version.id, node_id: node.node_id,
      node_revision_id: node.node_revision_id,
    },
  }})).json()).session as {id: string};
  const url = `/?${new URLSearchParams({view: "learning", project: project.id, space: space.id,
    tab: "map", version: version.id, node: node.node_id, session: session.id})}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`;
  return {project, version, node, session, url};
}

test("B1-C 三视口默认分屏、辅助层覆盖、内部对照与零业务写", async ({page}, testInfo) => {
  const api = await controlledApi();
  const f = await fixture(api);
  try {
    const writes: string[] = [];
    page.on("request", request => {
      if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push(request.url());
    });
    await page.setViewportSize({width: 1440, height: 900});
    await page.goto(f.url);
    await expect(page.getByRole("region", {name: "节点学习工作台", exact: true})).toBeVisible();
    const main = page.locator(".learning-workspace-main");
    const tutor = page.locator(".learning-workspace-ai");
    const geometry = async (locator: typeof main) => {
      const box = await locator.boundingBox();
      expect(box).not.toBeNull();
      return box!;
    };
    expect((await geometry(main)).width).toBeGreaterThan(0);
    expect((await geometry(tutor)).width).toBeGreaterThan(0);
    expect((await geometry(main)).y).toBeLessThan(900);
    await expect(page.getByRole("button", {name: "资料 / 视频", exact: true})).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".learning-workspace-practice")).toBeHidden();

    const mainBefore = await geometry(main);
    const notesTrigger = page.getByRole("button", {name: "目标与笔记", exact: true});
    await notesTrigger.click();
    const notes = page.getByLabel("节点目标与笔记", {exact: true});
    await expect(notes).toBeVisible();
    const mainAfter = await geometry(main);
    expect(Math.abs(mainAfter.y - mainBefore.y)).toBeLessThanOrEqual(2);
    await page.keyboard.press("Escape");
    await expect(notes).toBeHidden();
    await expect(notesTrigger).toBeFocused();

    await page.getByText("布局", {exact:true}).click();
    await expect(page.getByRole("button", {name:"资料与练习内部对照",exact:true})).toBeDisabled();
    await expect(page.locator(".learning-workspace-resource")).toBeVisible();
    await expect(page.locator(".learning-workspace-practice")).toBeHidden();
    await expect(tutor).toBeVisible();

    const separator = page.getByRole("separator", {name: "调整学习区域与导师的比例", exact: true});
    expect(Number(await separator.getAttribute("aria-valuenow"))).toBe(65);
    await page.getByRole("button", {name: "上下分屏", exact: true}).click();
    await expect(separator).toHaveAttribute("aria-orientation", "horizontal");
    await page.getByRole("button", {name:"布局",exact:true}).click();
    await page.getByRole("button", {name: "恢复默认", exact: true}).click();
    await expect(separator).toHaveAttribute("aria-orientation", "vertical");
    expect(Number(await separator.getAttribute("aria-valuenow"))).toBe(65);
    await expect(page.locator(".learning-workspace-practice")).toBeHidden();
    await expect(tutor).toBeVisible();

    await page.setViewportSize({width: 1024, height: 768});
    expect((await geometry(main)).width).toBeGreaterThan(0);
    await expect(tutor).toBeHidden();
    await page.getByRole("button",{name:"Tutor 面板",exact:true}).click();
    await expect(tutor).toBeVisible();
    await page.getByRole("button",{name:"学习区域",exact:true}).click();
    await page.screenshot({path: testInfo.outputPath("b1c-1024x768.png"), fullPage: true});

    await page.setViewportSize({width: 390, height: 844});
    await expect(page.getByRole("button", {name: "资料 / 视频", exact: true})).toBeVisible();
    const entry = page.getByRole("button", {name: "生成 / 选择练习", exact: true});
    await expect(entry).toHaveAttribute("aria-controls", "learning-workspace-practice-entry");
    await expect(page.getByRole("button", {name: "练习入口", exact: true})).toHaveCount(0);
    const checkTargets = async () => {
      const small = await page.locator(".learning-workspace button:visible").evaluateAll(buttons =>
        buttons.filter(button => {
          const {width, height} = button.getBoundingClientRect();
          return width < 32 || height < 32;
        }).map(button => button.outerHTML.slice(0, 100)));
      expect(small).toEqual([]);
    };
    await page.getByRole("button", {name: "布局", exact: true}).click();
    await entry.click();
    await expect(page.getByRole("group", {name: "工作台布局"})).toBeHidden();
    await expect(entry).toHaveAttribute("aria-expanded", "true");
    const popup = page.locator("#learning-workspace-practice-entry");
    const bounds = await geometry(popup);
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(390);
    await checkTargets();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Escape");
    await expect(entry).toBeFocused();
    await expect(popup).toBeHidden();
    await expect(page.getByRole("button", {name: "Tutor 面板", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "Tutor 面板", exact: true}).click();
    await expect(page.getByLabel("给当前导师留言", {exact: true})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();
    await checkTargets();
    await page.screenshot({path: testInfo.outputPath("b1c-390x844.png"), fullPage: true});
    expect(writes).toEqual([]);
  } finally {
    await api.delete(`/api/v1/projects/${f.project.id}`);
    await api.dispose();
  }
});
