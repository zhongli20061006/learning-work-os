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

async function checkPageText(main: Locator) {
  const result = await main.evaluate(root => {
    const small: string[] = [];
    const header = document.querySelectorAll(".topbar .project-heading h2, .topbar .badge, .topbar .quiet, .topbar-path");
    const content = root.querySelectorAll("p, small, .eyebrow, .tiny, .badge, .card-meta, .tag-list span, .field > span, .structure-details dt, .budget-values span, .usage-totals span, td, th, time, button");
    for (const el of [...Array.from(header), ...Array.from(content)]) {
      if (!el.getClientRects().length || !el.textContent?.trim()) continue;
      const min = el.matches(".page-intro p, .project-grid p, .learning-overview-heading p") ? 14 : 12;
      const size = parseFloat(getComputedStyle(el).fontSize);
      if (size < min) small.push(el.tagName + "." + el.className + " " + size + " " + el.textContent.trim().slice(0, 16));
    }
    return {small:[...new Set(small)], overflow:document.documentElement.scrollWidth - innerWidth};
  });
  expect.soft(result, "外围页面字号和页面宽度").toEqual({small:[],overflow:0});
  await expect(main).not.toContainText(/服务端分页前筛选|真实来源|B[234] 资料批次|B3\/B4 读取器|Project Space|独立作用域/);
}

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
        await page.addStyleTag({content: "* { transition: none !important; animation: none !important; }"});
        await page.evaluate(() => document.fonts.ready);
        for (const theme of Object.keys(palettes) as Array<keyof typeof palettes>) {
          const quick = page.getByRole("group", {name:"快捷切换主题"});
          if (width === 390) await page.getByRole("button", {name:"切换导航菜单"}).click();
          const label = {paper:"书卷暖纸", "tech-light":"轻科技蓝", "tech-dark":"深色极客"}[theme];
          await quick.getByRole("button", {name:label}).click();
          if (width === 390) await page.keyboard.press("Escape");
          await page.mouse.move(0,0);
          await expect(page.locator(":root")).toHaveAttribute("data-theme",theme);
          if (name === "settings") await expect(page.getByRole("group", {name:"外观主题"})
            .getByRole("button",{name:label})).toHaveAttribute("aria-pressed","true");
          await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
          await checkPalette(theme, control);
          await geometry?.();
          if (["work","learning","projects","explore","records","memory","settings","usage"].includes(name))
            await checkPageText(page.getByRole("main"));
          if (name === "planner") {
            const send = page.locator(".planner-composer .discussion-send");
            await expect(send).toBeDisabled();
            await checkPalette(theme, send);
            await control.fill("了解向量");
            await send.hover();
            await expect.poll(() => send.evaluate(el => {
              const style = getComputedStyle(el);
              const target = style.getPropertyValue("--primary-hover").trim();
              const rgb = target.slice(1).match(/../g)!.map(v => parseInt(v,16)).join(", ");
              return style.backgroundColor === "rgb(" + rgb + ")";
            })).toBe(true);
            await checkPalette(theme, send);
            await control.fill("");
            await control.blur();
            await page.mouse.move(0,0);
          }
          const file = `${name}-${theme}-${width}x${height}.png`;
          const options = {animations: "disabled", caret: "hide", fullPage: false} as const;
          await page.screenshot({path: testInfo.outputPath(file), ...options});
          if (width === 1366 && ["overview-paper", "map-tech-light", "node-tech-dark"].includes(`${name}-${theme}`))
            await expect(page).toHaveScreenshot(file, {...options, maxDiffPixelRatio: 0.002});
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
      const tone = page.locator(".pdf-tone");
      await expect(page.locator(".pdf-page-content canvas")).toHaveCSS("filter", /invert/);
      await tone.click();
      await page.screenshot({path:testInfo.outputPath("node-tech-dark-original.png")});
      await tone.click();
      await entry.click();
      await page.locator(".learning-workspace-entry-popover").screenshot({path: testInfo.outputPath("practice.png")});

      await visit({view:"work"});
      await matrix("work", page.getByRole("button", {name:"进入 Work Space", exact:true}),
        () => expectInFrame(page, page.getByRole("button", {name:"新建任务",exact:true})));
      await visit({view:"learning"});
      await matrix("learning", page.getByRole("button", {name:"进入学习项目",exact:true}));
      await visit({view:"projects",project:project.id});
      await expect(page.getByRole("heading", {name:"项目空间",exact:true})).toBeVisible();
      await expect(page.locator(".space-card .badge").first()).toHaveText("可用");
      await matrix("projects", page.getByRole("button", {name:"刷新结构",exact:true}));
      // Explore home uses the project picker. A project deep link also requires a space.
      await visit({view:"explore"});
      const picker = page.getByLabel("探索项目", {exact:true});
      await picker.selectOption(project.id);
      await expect(picker).toHaveValue(project.id);
      await matrix("explore", page.getByRole("button",{name:/^进入阅读：/}).first());
      await visit({...base,tab:"memory"});
      await matrix("memory", page.locator(".learning-memory .domain-main-column").getByRole("button",{name:"从本项目选择"}));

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
      await page.route("**/api/v1/usage", route => route.fulfill({json:{
        budget:{used_tokens:12345678,reserved_tokens:23456},totals:{},records:[{
          id:"usage",created_at:time,model:"example-model-long-name-for-local-table-scroll",
          purpose:"阅读讨论",status:"完成",input_tokens:12345,cached_tokens:6789,output_tokens:2100,
          cost:0.123456,price_date:"2026-12-01",
        }],
      }}));
      await visit({view:"settings"});
      const model = page.getByRole("tab", {name:"模型与 API"});
      await model.click();
      const usage = page.getByRole("region",{name:"模型用量明细"});
      await expect(usage).toBeVisible();
      await expect(page.getByLabel("DeepSeek API Key")).toHaveAttribute("type","password");
      await matrix("usage", model, async () => {
        // Closing the mobile drawer returns focus to the top bar on each theme change.
        await usage.scrollIntoViewIfNeeded();
        await expectInFrame(page, usage);
        if (width <= 1024) {
          const canScroll = await usage.evaluate(el => {
            el.scrollLeft = el.scrollWidth;
            const moved = el.scrollLeft > 0;
            el.scrollLeft = 0;
            return moved && getComputedStyle(el).overflowX === "auto";
          });
          expect(canScroll).toBe(true);
        }
      });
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

const key = "learning-os-ui-preferences-v1";
for (const scenario of ["paper", "tech-light", "tech-dark", "unknown", "bad-json", "denied", "legacy"] as const) {
  test(`冷启动 ${scenario}`, async ({page}) => {
    const theme = scenario in palettes ? scenario as keyof typeof palettes : "paper";
    const raw = scenario === "bad-json" ? "{" : JSON.stringify({version:1, workDiscussionOpen:false,
      theme:scenario === "unknown" ? "constructor" : scenario === "legacy" ? undefined : theme});
    await page.addInitScript(({key, raw, denied}) => {
      if (!denied) localStorage.setItem(key, raw);
      else {
        const {getItem, setItem} = Storage.prototype;
        Storage.prototype.getItem = function(name) {
          if (name === key) throw new DOMException("Blocked", "SecurityError");
          return getItem.call(this, name);
        };
        Storage.prototype.setItem = function(name, value) {
          if (name === key) throw new DOMException("Blocked", "SecurityError");
          setItem.call(this, name, value);
        };
      }
      const observer = new MutationObserver(() => {
        const root = document.documentElement;
        if (!root?.style.backgroundColor) return;
        observer.disconnect();
        root.dataset.boot = JSON.stringify([root.dataset.theme, root.style.backgroundColor,
          document.querySelector('meta[name="theme-color"]')?.getAttribute("content"), root.style.colorScheme]);
      });
      observer.observe(document, {subtree:true, attributes:true, attributeFilter:["style"]});
    }, {key, raw, denied: scenario === "denied"});
    await openApp(page);
    const hex = palettes[theme][0];
    const rgb = "rgb(" + hex.slice(1).match(/../g)!.map(n => parseInt(n,16)).join(", ") + ")";
    const root = page.locator(":root");
    await expect(root).toHaveAttribute("data-boot", JSON.stringify([theme, rgb, hex, theme === "tech-dark" ? "dark" : "light"]));
    const picker = page.getByRole("group", {name:"快捷切换主题"});
    await expect(picker).toBeVisible();
    await expect(root).toHaveCSS("background-color", rgb);
    await expect(root).toHaveAttribute("data-theme", theme);
    if (scenario !== "denied") expect(await page.evaluate(key => localStorage.getItem(key), key)).toBe(raw);
    if (scenario === "denied") {
      await picker.getByRole("button", {name:"深色极客"}).click();
      await expect(root).toHaveAttribute("data-theme", "tech-dark");
      await expect(picker.getByRole("button", {name:"深色极客"})).toHaveAttribute("aria-pressed","true");
    }
  });
}

test("快捷切换和通用偏好同步，保留旧偏好和焦点，刷新后生效且没有写请求", async ({page,request}) => {
  expect((await request.get("/api/v1/settings")).ok()).toBeTruthy();
  await page.setViewportSize({width:1366,height:768});
  await page.addInitScript(key => {
    if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify({version:1, workDiscussionOpen:false}));
  }, key);
  const writes: string[] = [];
  page.on("request", r => {if (r.url().includes("/api/v1/") && !["GET","HEAD","OPTIONS"].includes(r.method())) writes.push(r.url());});
  await openApp(page);
  await page.getByRole("button", {name:"收起主导航"}).click();
  const quick = page.getByRole("group", {name:"快捷切换主题"});
  const dark = quick.getByRole("button", {name:"深色极客"});
  await dark.focus();
  await page.keyboard.press("Enter");
  await expect(dark).toBeFocused();
  await expect(page.locator(":root")).toHaveAttribute("data-theme","tech-dark");
  await page.getByRole("button", {name:"设置与用量",exact:true}).click();
  await page.getByRole("tab", {name:"通用偏好"}).click();
  const preview = page.getByRole("group",{name:"外观主题"});
  await expect(preview.getByRole("button", {name:"深色极客"})).toHaveAttribute("aria-pressed","true");
  const light = preview.getByRole("button", {name:"轻科技蓝"});
  await light.click();
  await expect(light).toBeFocused();
  await expect(quick.getByRole("button", {name:"轻科技蓝"})).toHaveAttribute("aria-pressed","true");
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", palettes["tech-light"][0]);
  await page.reload();
  await expect(page.locator(":root")).toHaveAttribute("data-theme","tech-light");
  await expect(page.getByRole("button", {name:"展开主导航"})).toBeVisible();
  expect(await page.evaluate(key => JSON.parse(localStorage.getItem(key)!), key)).toMatchObject({
    theme:"tech-light", navigationCollapsed:true, workDiscussionOpen:false,
  });
  expect(writes).toEqual([]);
});
