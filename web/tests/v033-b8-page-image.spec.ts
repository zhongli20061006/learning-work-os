import { expect, test, type Page } from "@playwright/test";

const target = { kind: "node", graph_version_id: "gv-1", node_id: "node-1", node_revision_id: "nr-1" };
const session = {
  id: "sess-1",
  title: "几何推导讨论",
  status: "active",
  revision: 2,
  lifecycle_state: "active",
  learning_activity_id: "act-1",
  current_focus: target,
};

async function mountReader(page: Page, options: { visionSupported?: boolean; source?: "image" | "pdf"; failFirstPost?: boolean } = {}) {
  const { visionSupported = true, source = "image", failFirstPost = false } = options;
  const posts: Array<{ requestId: string | null; sourceKind: string | null; detail: string | null; question: string | null }> = [];
  const messages: Array<Record<string, unknown>> = [];

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path.endsWith("/page-image/preflight")) {
      return route.fulfill({
        json: {
          material_id: "mat-1",
          media_kind: source === "pdf" ? "pdf" : "image",
          source_sha256: "a".repeat(64),
          parse_result_id: source === "pdf" ? "parse-1" : null,
          page_count: source === "pdf" ? 5 : null,
          model: visionSupported ? "deepseek-flash" : "deepseek-chat",
          vision_supported: visionSupported,
          detail_options: ["high", "low"],
          limits: {
            max_image_bytes: 1_048_576,
            max_image_pixels: 4_000_000,
            max_request_bytes: 2_000_000,
            max_image_tokens: 1024,
            reserved_image_tokens: 1536,
          },
          budget: {
            day: "2026-11-28",
            used_tokens: 1200,
            reserved_tokens: 0,
            token_limit: 1_000_000,
            remaining_tokens: 998_800,
            used_calls: 2,
            reserved_calls: 0,
            call_limit: 300,
            remaining_calls: 298,
          },
        },
      });
    }
    if (path.endsWith("/page-image/question") && request.method() === "POST") {
      const raw = request.postDataBuffer()?.toString("utf-8") || "";
      const extract = (name: string) => {
        const match = raw.match(new RegExp(`name="${name}"\\r\\n\\r\\n([^\\r\\n]*)`));
        return match ? match[1] : null;
      };
      posts.push({
        requestId: extract("request_id"),
        sourceKind: extract("source_kind"),
        detail: extract("detail"),
        question: extract("question"),
      });
      if (failFirstPost && posts.length === 1) {
        return route.abort("connectionreset");
      }
      const userMessage = {
        id: "msg-img-1",
        session_id: session.id,
        role: "user",
        content: extract("question") || "请解释",
        created_at: "2026-11-28T03:00:00Z",
        page_image: {
          attachment_id: "att-1",
          material_id: "mat-1",
          material_title: source === "pdf" ? "线性代数讲义.pdf" : "几何示意图.png",
          source_kind: extract("source_kind") || "image_full",
          locator: extract("source_kind") === "image_full" ? { kind: "image_full" } : { kind: "pdf_page", page: 2 },
          detail: extract("detail") || "high",
          mime_type: "image/png",
          width: 128,
          height: 96,
          size_bytes: 512,
          image_sha256: "b".repeat(64),
          pixel_provenance: "client_canvas_export",
          hidden: false,
          delivery_status: "sent",
        },
      };
      messages.push(userMessage);
      return route.fulfill({
        status: 201,
        json: {
          session: { ...session, revision: session.revision + 1 },
          message: userMessage,
          page_image: userMessage.page_image,
          run: { id: "run-img-1", kind: "chat", status: "succeeded", session_id: session.id, created_at: "2026-11-28T03:00:00Z" },
        },
      });
    }
    if (path.endsWith("/learning-activities/current")) {
      return route.fulfill({
        json: {
          activity: { id: "act-1", kind: "node", canonical_target: target },
          session,
          current_session_id: session.id,
          revision: 1,
          history: [session],
          legal_actions: ["send", "new_round"],
        },
      });
    }
    if (/\/sessions\/[^/]+$/.test(path)) {
      return route.fulfill({ json: { session, drafts: [], runs: [], evidence: [] } });
    }
    if (path.endsWith("/messages")) {
      return route.fulfill({ json: messages });
    }
    if (path.includes("/drafts/")) {
      return route.fulfill({ json: { content: "", revision: 0, references: [] } });
    }
    if (path.endsWith("/reference-context")) {
      return route.fulfill({ status: 409, json: { error: { message: "当前没有选择引用。" } } });
    }
    if (path.includes("/runs/")) {
      return route.fulfill({ json: { id: "run-img-1", kind: "chat", status: "succeeded" } });
    }
    throw new Error("Unexpected request: " + path);
  });

  await page.goto(`/tests/v033-b8-page-image-harness.html?view=reader&source=${source}`);
  return { posts };
}

test("讨论版本尚在读取时，关闭预览会取消待提交图片", async ({ page }) => {
  const { posts } = await mountReader(page);
  const send = page.getByRole("button", { name: "确认发送本页并提问", exact: true });
  await expect(send).toBeEnabled();
  let release!: () => void;
  let started!: () => void;
  const ready = new Promise<void>(resolve => {started = resolve;});
  const wait = new Promise<void>(resolve => {release = resolve;});
  await page.route(`**/sessions/${session.id}`, async route => {
    started();
    await wait;
    await route.fulfill({json: {session, drafts: [], runs: [], evidence: []}}).catch(() => undefined);
  });
  await send.click();
  await ready;
  await page.getByRole("button", { name: "取消", exact: true }).click();
  release();
  await expect(page.getByText("确认发送页面图片提问 · 几何示意图.png")).toHaveCount(0);
  await expect(page.getByTestId("local-reading-anchor")).toBeVisible();
  await page.waitForTimeout(400);
  expect(posts).toHaveLength(0);
});

test("预览图片与额度，切换框选/整图，失败响应未知时幂等重试并在讨论区显示已发图标识", async ({ page }) => {
  const { posts } = await mountReader(page, { visionSupported: true, source: "image", failFirstPost: true });

  await expect(page.getByText("确认发送页面图片提问 · 几何示意图.png")).toBeVisible();
  await expect(page.getByText("框选区域 48×32 · 48 × 32 px")).toBeVisible();
  await expect(page.getByText("deepseek-flash")).toBeVisible();
  await expect(page.getByText(/剩余 298 \/ 300 次/)).toBeVisible();
  await expect(page.getByText(/998,800 \/ 1,000,000 tokens/)).toBeVisible();

  await page.getByRole("button", { name: "发送整张图片", exact: true }).click();
  await expect(page.getByText("整张图片 · 128 × 96 px")).toBeVisible();

  await page.getByRole("combobox", { name: "图像清晰度" }).selectOption("low");
  await page.getByLabel("向导师提问").fill("请判断图中的几何关系");
  await page.getByRole("button", { name: "确认发送本页并提问", exact: true }).click();

  await expect(page.getByTestId("local-reading-anchor")).toBeVisible();
  await expect(page.getByRole("button", { name: "确认原发图提问请求", exact: true })).toBeVisible();
  expect(posts).toHaveLength(1);

  await page.getByRole("button", { name: "确认原发图提问请求", exact: true }).click();
  expect(posts).toHaveLength(2);
  expect(posts[1].requestId).toBe(posts[0].requestId);
  expect(posts[1].sourceKind).toBe("image_full");
  expect(posts[1].detail).toBe("low");

  await expect(page.getByText("请判断图中的几何关系")).toBeVisible();
  await expect(page.getByText("已发送页面图片", { exact: true })).toBeVisible();
  await expect(page.getByText(/几何示意图\.png · 整张图片 · 128×96/)).toBeVisible();
  await expect(page.getByTestId("local-reading-anchor")).toBeVisible();
});

test("未核实支持图片的模型禁止发送，取消后不影响本地阅读", async ({ page }) => {
  const { posts } = await mountReader(page, { visionSupported: false, source: "pdf" });

  await expect(page.getByText("当前模型未核实支持图片输入，请先在设置中切换")).toBeVisible();
  await expect(page.getByRole("button", { name: "确认发送本页并提问", exact: true })).toBeDisabled();
  expect(posts).toHaveLength(0);

  await page.getByRole("button", { name: "取消", exact: true }).click();
  await expect(page.getByText("确认发送页面图片提问 · 线性代数讲义.pdf")).toHaveCount(0);
  await expect(page.getByTestId("local-reading-anchor")).toBeVisible();
});

test("设置页展示并保存独立页面图片每日预算（默认 100 万 token / 300 次）", async ({ page }) => {
  let savedPayload: Record<string, unknown> | null = null;
  let settingsState = {
    model: "deepseek-flash",
    vision_supported: true,
    api_key_configured: true,
    daily_token_limit: 200_000,
    run_token_limit: 50_000,
    max_output_tokens: 4000,
    max_output_tokens_limit: 393216,
    daily_page_image_token_limit: 1_000_000,
    daily_page_image_call_limit: 300,
    input_price: 0.15,
    cached_price: 0.003,
    output_price: 0.6,
    price_date: "2026-11-28",
  };

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.endsWith("/settings") && request.method() === "GET") {
      return route.fulfill({ json: settingsState });
    }
    if (path.endsWith("/settings") && request.method() === "PUT") {
      savedPayload = request.postDataJSON();
      settingsState = { ...settingsState, ...savedPayload };
      return route.fulfill({ json: settingsState });
    }
    if (path.endsWith("/usage")) {
      return route.fulfill({
        json: {
          budget: { day: "2026-11-28", used_tokens: 4000, reserved_tokens: 0, limit: 200_000 },
          page_image_budget: {
            day: "2026-11-28",
            used_tokens: 1500,
            reserved_tokens: 0,
            token_limit: settingsState.daily_page_image_token_limit,
            remaining_tokens: settingsState.daily_page_image_token_limit - 1500,
            used_calls: 1,
            reserved_calls: 0,
            call_limit: settingsState.daily_page_image_call_limit,
            remaining_calls: settingsState.daily_page_image_call_limit - 1,
          },
          total_tokens: 5500,
          estimated_cost: 0.001,
          unknown_count: 0,
          totals: {
            input_tokens: 4000,
            cached_tokens: 0,
            output_tokens: 1500,
            reserved_tokens: 0,
            cost: 0.001,
            known_cost: 0.001,
            unknown_cost_records: 0,
          },
          records: [],
        },
      });
    }
    if (path.endsWith("/runtime")) {
      return route.fulfill({
        json: {
          python: { ok: true, version: "3.11" },
          codex: { ok: true, available: true },
          worker: { running: true },
        },
      });
    }
    if (path.endsWith("/history")) {
      return route.fulfill({ json: { items: [], next_cursor: null } });
    }
    return route.fulfill({ json: { items: [] } });
  });

  await page.goto("/tests/v033-b8-page-image-harness.html?view=settings");
  await page.getByRole("tab", { name: "模型与 API", exact: true }).click();

  await expect(page.getByLabel("每日页面图片 Token 上限")).toHaveValue("1000000");
  await expect(page.getByLabel("每日页面图片次数上限")).toHaveValue("300");
  await expect(page.getByText("今日页面图片独立预算")).toBeVisible();
  await expect(page.getByText("1 / 300")).toBeVisible();

  const output = page.getByLabel("最大输出 Token");
  const save = page.getByRole("button", { name: "保存设置", exact: true });
  await output.fill("1000");
  await output.selectText();
  await output.press("Backspace");
  await expect(output).toHaveValue("");
  expect(await output.evaluate((input: HTMLInputElement) => input.validity.valueMissing)).toBe(true);
  await save.click();
  expect(savedPayload).toBeNull();
  await output.pressSequentially("10000");
  await expect(output).toHaveValue("10000");
  await page.getByLabel("单次 Token 上限").fill("500000");
  await output.fill("393217");
  expect(await output.evaluate((input: HTMLInputElement) => input.validity.rangeOverflow)).toBe(true);
  await save.click();
  expect(savedPayload).toBeNull();
  await expect(page.getByText(/393,216/)).toBeVisible();
  await output.fill("393216");
  expect(await output.evaluate((input: HTMLInputElement) => input.validity.valid)).toBe(true);
  await output.fill("10000");

  const runLimit = page.getByLabel("单次 Token 上限");
  await runLimit.fill("9999");
  await expect(save).toBeDisabled();
  for (const [label, value] of [
    ["每日 Token 上限", "600000"],
    ["单次 Token 上限", "60000"],
    ["每日页面图片 Token 上限", "1200000"],
    ["每日页面图片次数上限", "350"],
  ]) {
    const input = page.getByLabel(label);
    await input.clear();
    await expect(input).toHaveValue("");
    await input.pressSequentially(value);
    await expect(input).toHaveValue(value);
  }
  expect(savedPayload).toBeNull();
  await save.click();

  await expect(page.getByRole("status").filter({ hasText: "设置已保存" })).toBeVisible();
  expect(savedPayload).toMatchObject({
    daily_token_limit: 600_000,
    run_token_limit: 60_000,
    max_output_tokens: 10_000,
    daily_page_image_token_limit: 1_200_000,
    daily_page_image_call_limit: 350,
  });
  await expect(page.getByText("1 / 350")).toBeVisible();
});
