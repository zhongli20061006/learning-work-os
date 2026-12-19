import { expect, test } from "@playwright/test";
import { controlledApi, expectInFrame } from "./helpers";

async function mapFixture(withEdges: boolean, count = 4) {
  const api = await controlledApi();
  const created = await api.post("/api/v1/projects", { data: { title: `V032 地图 ${Date.now()}`, goal: "合成地图关系与版本验证" } });
  expect(created.status()).toBe(201);
  const project = await created.json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
  const space = spaces.find((value: { capabilities: string[] }) => value.capabilities.includes("learning"));
  const detail = await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json();
  const candidate = await api.post(`/api/v1/graphs/${detail.graph.id}/versions`, { data: {
    nodes: Array.from({ length: count }, (_, i) => ({ client_key: `n${i}`, title: i === 0 ? "C++ 程序结构" : i === 1 ? "变量与表达式" : i === 2 ? "控制流程与循环" : `独立练习 ${i}：${"较长的学习标题".repeat(5)}`, objective: `真实目标 ${i}`, knowledge_points: [`知识点 ${i}`] })),
    edges: withEdges ? [{ source_key: "n0", target_key: "n1", kind: "contains" }, { source_key: "n0", target_key: "n2", kind: "contains" }, { source_key: "n1", target_key: "n2", kind: "prerequisite" }] : [],
  } });
  expect(candidate.status()).toBe(201);
  const version = await candidate.json();
  expect((await api.post(`/api/v1/graph-versions/${version.id}/decision`, { data: { decision: "confirm", expected_active_version_id: null } })).ok()).toBeTruthy();
  return { api, project, space, version, url: `/?${new URLSearchParams({ view: "learning", project: project.id, space: space.id, tab: "map" })}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}` };
}

test("V2 real grouped branches, prerequisites, selection, keyboard and list keep the immutable node version", async ({ page }) => {
  const fixture = await mapFixture(true);
  const { api, project, space, version } = fixture;
  try {
    const writes: string[] = [];
    page.on("request", request => { if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push(request.url()); });
    await page.goto(fixture.url);
    const map = page.getByTestId("learning-map");
    await expect(map).toBeVisible();
    await expect(map.locator("[data-map-group]")).toHaveCount(1);
    await expect(map.locator('[data-edge-kind="contains"]')).toHaveCount(2);
    await expect(map.locator('[data-edge-kind="prerequisite"]')).toHaveCount(1);
    await expect(map.locator('[data-edge-kind="prerequisite"]')).toHaveAttribute("marker-end", /url/);
    await expect(map.getByRole("button", { name: "变量与表达式，未评估", exact: true })).toBeVisible();
    await map.getByRole("button", { name: "变量与表达式，未评估", exact: true }).click();
    await expect(map.getByRole("region", { name: "选中节点详情" })).toContainText("真实目标 1");
    await map.getByRole("button", { name: "放大地图", exact: true }).click();
    const viewport = map.getByRole("application", { name: "学习地图画布" });
    await viewport.focus();
    const transform = await map.locator("[data-map-viewport]").getAttribute("transform");
    await viewport.press("ArrowRight");
    await expect(map.locator("[data-map-viewport]")).not.toHaveAttribute("transform", transform!);
    await map.getByRole("button", { name: "定位当前节点", exact: true }).click();
    await map.getByRole("button", { name: "列表", exact: true }).click();
    await expect(map.getByRole("list", { name: "地图节点列表" }).getByRole("listitem")).toHaveCount(4);
    await page.reload();
    await expect(map.getByRole("list", { name: "地图节点列表" }).getByRole("listitem")).toHaveCount(4);
    await map.getByRole("list", { name: "地图节点列表" }).getByRole("button", { name: "控制流程与循环 未评估", exact: true }).click();
    await page.reload();
    await expect(map.getByRole("region", { name: "选中节点详情" })).toContainText("控制流程与循环");
    await map.getByRole("list", { name: "地图节点列表" }).getByRole("button", { name: "变量与表达式 未评估", exact: true }).click();
    await map.getByRole("button", { name: "总览", exact: true }).click();
    await page.reload();
    await expect(map.getByRole("region", { name: "选中节点详情" })).toContainText("变量与表达式");
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${space.id}/sessions`)).json()).toEqual([]);
    await page.screenshot({ path: "../data/control/v032-merged-20261024/v2/map-desktop.png", fullPage: true });
    await map.getByRole("button", { name: "进入节点", exact: true }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("node")).toBe(version.nodes[1].node_id);
    expect(new URL(page.url()).searchParams.get("version")).toBe(version.id);
    await page.getByRole("button", { name: /返回.*地图/ }).click();
    await expect(map.getByRole("region", { name: "选中节点详情" })).toContainText("变量与表达式");
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

test("V2 a narrow map with many unconnected long titles has no fabricated edges or extra business writes", async ({ page }) => {
  const fixture = await mapFixture(false, 40);
  const { api, project, space } = fixture;
  try {
    await page.setViewportSize({ width: 390, height: 844 });
    const writes: string[] = [];
    page.on("request", request => { if (request.url().includes("/api/v1/") && !["GET", "HEAD", "OPTIONS"].includes(request.method())) writes.push(request.url()); });
    await page.addInitScript((versionId) => localStorage.setItem(`learning-os:map-ui:v1:${versionId}`, JSON.stringify({ selectedId: "foreign-node", x: 1e100, y: 0, scale: 1e100, mode: "map" })), fixture.version.id);
    await page.goto(fixture.url);
    const map = page.getByTestId("learning-map");
    await expect(map.locator("[data-map-node]")).toHaveCount(40);
    await expect(map.locator("[data-edge-kind]")).toHaveCount(0);
    await expect(map.getByText("此版本没有关系，节点独立呈现。", { exact: true })).toBeVisible();
    await map.getByRole("button", { name: "适应全图", exact: true }).click();
    await map.getByRole("button", { name: "缩小地图", exact: true }).click();
    await map.getByRole("button", { name: "列表", exact: true }).click();
    await expect(map.getByRole("list", { name: "地图节点列表" }).getByRole("listitem")).toHaveCount(40);
    expect(await map.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBeTruthy();
    await page.screenshot({ path: "../data/control/v032-merged-20261024/v2/map-narrow.png", fullPage: true });
    expect(writes).toEqual([]);
    expect(await (await api.get(`/api/v1/spaces/${space.id}/sessions`)).json()).toEqual([]);
  } finally { await api.delete(`/api/v1/projects/${project.id}`); await api.dispose(); }
});

for (const [width,height] of [[1366,768], [1024,768], [390,844]]) {
  test(`地图首屏 ${width} 真实节点可操作`, async ({page}) => {
    const f = await mapFixture(true, 3);
    try {
      await page.setViewportSize({width,height});
      await page.goto(f.url);
      const boxes = page.locator("[data-map-node] > rect");
      await expect(boxes).toHaveCount(3);
      await page.evaluate(() => document.fonts.ready);
      expect(await page.evaluate(() => scrollY)).toBe(0);
      for (let i = 0; i < (width === 390 ? 1 : 3); i++)
        await expectInFrame(page, boxes.nth(i), ".learning-map-canvas");
      const viewport = page.locator("[data-map-viewport]");
      await page.getByRole("button", {name: "放大地图"}).click();
      const transform = await viewport.getAttribute("transform");
      await page.reload();
      await expect(viewport).toHaveAttribute("transform", transform!);
      await page.getByRole("button", {name: "列表", exact: true}).click();
      await expect(page.locator(".learning-map-list li")).toHaveCount(3);
    } finally {await f.api.dispose();}
  });
}
