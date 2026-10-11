import { request as playwrightRequest, type Page } from "@playwright/test";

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
  if (projectId) {
    await page.addInitScript((id) => {
      localStorage.setItem("learning-os-project", id);
      localStorage.setItem("learning-os-learning-context", "project");
    }, projectId);
  }
  await page.goto(`/#access=${encodeURIComponent(token)}`);
}
