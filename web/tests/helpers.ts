import { expect, request as playwrightRequest, type Locator, type Page } from "@playwright/test";

export async function controlledApi(extraHeaders: Record<string, string> = {}) {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  const baseURL = process.env.PLAYWRIGHT_API_ORIGIN;
  if (!token || !baseURL)
    throw new Error("Playwright API capability is missing.");
  return playwrightRequest.newContext({
    baseURL,
    extraHTTPHeaders: { "X-Learning-OS-Control": token, ...extraHeaders },
  });
}

export async function openApp(page: Page, projectId?: string) {
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  if (!token) throw new Error("Playwright browser capability is missing.");
  let address = "/";
  if (projectId) {
    const api = await controlledApi();
    try {
      const response = await api.get(`/api/v1/projects/${encodeURIComponent(projectId)}/spaces`);
      if (!response.ok()) throw new Error(`Cannot read learning Spaces for project ${projectId}.`);
      const spaces = await response.json() as { id: string; capabilities: string[] }[];
      const space = spaces.find(item => item.capabilities.includes("learning"));
      if (!space) throw new Error(`Project ${projectId} has no learning Space.`);
      address = `/?${new URLSearchParams({ view: "learning", project: projectId, space: space.id })}`;
    } finally {
      await api.dispose();
    }
  }
  await page.goto(`${address}#access=${encodeURIComponent(token)}`);
}

// Assert the visible intersection before Playwright can scroll the control into view.
export async function expectInFrame(page: Page, target: Locator, clip?: string) {
  await expect.poll(() => target.evaluate((el, selector) => {
    const b = el.getBoundingClientRect();
    const c = selector ? el.closest(selector)?.getBoundingClientRect() : null;
    const x = b.x + b.width / 2, y = b.y + b.height / 2;
    const hit = document.elementFromPoint(x, y);
    return {
      inside: b.width > 0 && b.height > 0 && (!selector || !!c) &&
        b.x >= Math.max(0, c?.x ?? 0) - 1 && b.y >= Math.max(0, c?.y ?? 0) - 1 &&
        b.right <= Math.min(innerWidth, c?.right ?? innerWidth) + 1 &&
        b.bottom <= Math.min(innerHeight, c?.bottom ?? innerHeight) + 1,
      reachable: !!hit && (el.contains(hit) || !!el.closest("[data-map-node]")?.contains(hit)),
    };
  }, clip ?? "")).toEqual({inside: true, reachable: true});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
}
