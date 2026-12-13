import {expect, test} from "@playwright/test";
import type {Locator} from "@playwright/test";
import {openApp, expectInFrame} from "./helpers";
import {startReaderWorker, textPdf} from "./document-helpers";

test("默认暖纸基底与兼容色一致", async ({page}) => {
  await openApp(page);
  await expect(page.locator(":root")).toHaveCSS("background-color", "rgb(250, 249, 246)");
  const tokens = await page.evaluate(() => {
    const css = getComputedStyle(document.documentElement);
    return ["--green", "--panel", "--ink", "--surface-2"].map(key => css.getPropertyValue(key).trim().toUpperCase());
  });
  expect(tokens).toEqual(["#16614F", "#FFFFFF", "#1F201E", "#F2F1EC"]);
});

const palettes = {
  paper: ["#FAF9F6", "#F2F1EC", "#FFFFFF", "#1F201E", "#16614F"],
  "tech-light": ["#F6F8FB", "#F0F3F8", "#FFFFFF", "#182335", "#2563EB"],
  "tech-dark": ["#0D1117", "#11161F", "#161B22", "#E6EDF3", "#2563EB"],
};

async function checkPalette(theme: keyof typeof palettes, control: Locator) {
  const result = await control.evaluate(el => {
    const root = getComputedStyle(document.documentElement);
    const keys = ["--canvas", "--surface-subtle", "--surface", "--text", "--primary"];
    const luminance = (color: string) => {
      const [r,g,b] = color.match(/\d+/g)!.slice(0,3).map(value => Number(value) / 255)
        .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
      return 0.2126*r + 0.7152*g + 0.0722*b;
    };
    const ratio = (fg: string, bg: string) => {
      const a = luminance(fg), b = luminance(bg);
      return (Math.max(a,b) + 0.05) / (Math.min(a,b) + 0.05);
    };
    const css = getComputedStyle(el);
    // Transparent composers inherit the visible panel behind them.
    let background = css.backgroundColor;
    for (let parent = el.parentElement; parent && background === "rgba(0, 0, 0, 0)"; parent = parent.parentElement)
      background = getComputedStyle(parent).backgroundColor;
    return {tokens: keys.map(key => root.getPropertyValue(key).trim().toUpperCase()),
      body: ratio(root.color, root.backgroundColor), scheme: root.colorScheme,
      contrast: ratio(css.color, background), background};
  });
  expect(result.tokens).toEqual(palettes[theme]);
  expect(result.scheme).toBe(theme === "tech-dark" ? "dark" : "light");
  expect(result.body).toBeGreaterThanOrEqual(4.5);
  expect(result.background).not.toBe("rgba(0, 0, 0, 0)");
  expect(result.contrast).toBeGreaterThanOrEqual(4.5);
}

test.use({deviceScaleFactor: 1, timezoneId: "Asia/Shanghai", locale: "zh-CN"});

for (const [width, height] of [[1366,768], [1024,768], [390,844]]) {
  test(`主题矩阵 ${width}x${height}`, async ({page, request}, testInfo) => {
    test.setTimeout(120_000);
    await page.emulateMedia({reducedMotion: "reduce"});
    await page.setViewportSize({width, height});
    const project = await (await request.post("/api/v1/projects", {data: {
      title: "线性代数", goal: "从向量到线性变换",
    }})).json();
    try {
      const spaces = await (await request.get(`/api/v1/projects/${project.id}/spaces`)).json();
      const space = spaces.find((s: {capabilities: string[]}) => s.capabilities.includes("learning"));
      const {graph} = await (await request.get(`/api/v1/spaces/${space.id}/graph`)).json();
      const version = await (await request.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
        nodes: ["向量空间", "基与坐标", "矩阵变换"].map((title,i) => ({
          client_key: "n" + i, title, objective: "理解" + title, knowledge_points: [title],
        })),
        edges: [{source_key:"n0", target_key:"n1", kind:"contains"},
          {source_key:"n0", target_key:"n2", kind:"contains"}, {source_key:"n1", target_key:"n2", kind:"prerequisite"}],
      }})).json();
      expect((await request.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {
        decision: "confirm", expected_active_version_id: null,
      }})).ok()).toBeTruthy();
      const base = {view: "learning", project: project.id, space: space.id};
      const visit = async (params: Record<string,string>) => {
        await page.goto(`/?${new URLSearchParams(params)}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
        await page.mouse.move(0,0);
      };
      await page.route("**/api/v1/projects", route => route.fulfill({json: [project]}));
      const matrix = async (name: string, control: Locator, geometry?: () => Promise<void>) => {
        await expect(control).toBeVisible();
        await page.evaluate(() => document.fonts.ready);
        for (const theme of Object.keys(palettes) as Array<keyof typeof palettes>) {
          await page.evaluate(value => {document.documentElement.dataset.theme = value;}, theme);
          await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
          await checkPalette(theme, control);
          await geometry?.();
          const file = `${name}-${theme}-${width}x${height}.png`;
          const options = {animations: "disabled", caret: "hide", fullPage: false} as const;
          await page.screenshot({path: testInfo.outputPath(file), ...options});
        }
      };

      await visit({...base, tab: "overview"});
      const lead = page.locator(".learning-overview-lead button.primary");
      await expect(lead).toHaveText("打开学习地图");
      await matrix("overview", lead, () => expectInFrame(page, lead, ".learning-overview-lead"));

      await visit({...base, tab: "map", mode: "planning"});
      const composer = page.locator(".planner-composer textarea");
      await matrix("planner", composer, async () => {
        await expectInFrame(page, composer, ".planner-discussion");
        await expectInFrame(page, page.locator(".planner-composer .discussion-send"), ".planner-discussion");
      });

      await visit({...base, tab: "map"});
      const boxes = page.locator("[data-map-node] > rect");
      await expect(boxes).toHaveCount(3);
      await matrix("map", page.getByRole("button", {name: "放大地图"}), async () => {
        for (let i = 0; i < (width === 390 ? 1 : 3); i++) await expectInFrame(page, boxes.nth(i), ".learning-map-canvas");
      });

      const upload = await request.post(`/api/v1/spaces/${space.id}/materials/uploads`, {multipart: {
        kind: "file", request_id: crypto.randomUUID(), name: "vectors.pdf", paths: JSON.stringify(["vectors.pdf"]),
        files: {name: "vectors.pdf", mimeType: "application/pdf", buffer: textPdf("01   Vector spaces", "02   Basis")},
      }});
      expect(upload.ok()).toBeTruthy();
      const {material} = await upload.json();
      const worker = startReaderWorker(process.env.PLAYWRIGHT_TEST_DATA_DIR!);
      try {
        expect((await request.post(`/api/v1/materials/${material.id}/parse`, {data: {
          space_id: space.id, request_id: crypto.randomUUID(),
        }})).ok()).toBeTruthy();
        await expect.poll(async () => (await (await request.get(
          `/api/v1/materials/${material.id}/document?space_id=${space.id}`)).json()).document.current_parse_result_id,
        {timeout: 20_000}).toBeTruthy();
      } finally {worker?.kill();}
      await visit({...base, tab:"map", version:version.id, node:version.nodes[0].node_id, material:material.id});
      await expect(page.locator(".textLayer span").first()).toBeVisible({timeout: 20_000});
      const entry = page.locator('[aria-controls="learning-workspace-practice-entry"]');
      await matrix("node", entry, () => expectInFrame(page, entry));
      await entry.click();
      await page.locator(".learning-workspace-entry-popover").screenshot({path: testInfo.outputPath("practice.png")});

      await visit({view:"work"});
      await matrix("work", page.getByRole("button", {name:"进入 Work Space", exact:true}));

      const id = "theme-run", time = "2026-12-01T00:00:00Z";
      await page.route("**/api/v1/history?*", route => route.fulfill({json: {
        items: [{id, type: "run", title: "向量投影练习", status:"queued", created_at:time, updated_at:time,
          origin: {kind:"project", label:project.title}, relations:[],
          detail_target:{kind:"run", view:null, run_id:id}, can_continue:false}], next_cursor:null,
      }}));
      await visit({...base, tab:"records"});
      await page.getByRole("button", {name:/向量投影练习/}).click();
      await matrix("records", page.getByRole("button", {name:"查看只读运行详情"}));

      await page.route("**/api/v1/runs/" + id, route => route.fulfill({json: {
        id, project_id: project.id, kind: "exercise", status:"queued", created_at:time, updated_at:time,
        permission_level:0, input_data:{}, result:{}, cancel_requested:false, approvals:[],
      }}));
      await page.route(`**/runs/${id}/artifacts`, route => route.fulfill({json: []}));
      await page.route(`**/runs/${id}/events**`, route => route.fulfill({contentType:"text/event-stream", body:""}));
      await page.getByRole("button", {name:"查看只读运行详情"}).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.locator(".run-status")).toContainText(id.slice(0,8));
      await dialog.screenshot({path:testInfo.outputPath("run.png")});

      // Initialize the isolated provider row before settings and usage load concurrently.
      expect((await request.get("/api/v1/settings")).ok()).toBeTruthy();
      await visit({view:"settings"});
      const preferences = page.getByRole("tab", {name:"通用偏好"});
      await preferences.click();
      await matrix("settings", preferences);
      if (width === 390) {
        await page.getByRole("button", {name:"切换导航菜单"}).click();
        await page.getByRole("dialog", {name:"导航菜单"}).screenshot({path:testInfo.outputPath("drawer.png")});
      }
    } finally {await request.delete(`/api/v1/projects/${project.id}`);}
  });
}
