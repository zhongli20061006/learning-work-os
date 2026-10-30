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
