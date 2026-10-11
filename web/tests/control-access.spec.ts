import { expect, test } from "@playwright/test";
import { mkdirSync, unlinkSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { controlledApi } from "./helpers";

test("private launch establishes persistent browser API access without exposing fragment", async ({
  page,
}) => {
  await page.context().setExtraHTTPHeaders({});
  const token = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
  expect(token).toBeTruthy();
  expect(
    readFileSync(
      join(process.env.PLAYWRIGHT_TEST_DATA_DIR!, "control", "browser-capability"),
      "ascii",
    ).trim(),
  ).toBe(token);
  const api = await controlledApi();
  const directProjects = await api.get("/api/v1/projects");
  expect(directProjects.status()).toBe(200);
  await api.dispose();
  const statuses: number[] = [];
  page.on("response", (response) => {
    if (response.url().includes("/api/v1/projects"))
      statuses.push(response.status());
  });
  await page.goto("/#access=" + token);
  expect(
    await page.evaluate(() => localStorage.getItem("learning-os-control")),
  ).toBe(token);
  await expect.poll(() => statuses.includes(200)).toBe(true);
  expect(await page.evaluate(() => location.hash)).toBe("");
  expect(
    await page.evaluate(
      () => localStorage.getItem("learning-os-control") === null,
    ),
  ).toBe(false);
  await page.reload();
  await expect
    .poll(() => statuses.filter((status) => status === 200).length)
    .toBeGreaterThan(1);
});

test("public page cannot issue a browser capability", async ({ page }) => {
  await page.context().setExtraHTTPHeaders({});
  await page.goto("/");
  await expect(
    page.getByText("请通过本机启动入口打开 Learning OS。", { exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => localStorage.getItem("learning-os-control")),
  ).toBeNull();
});

test("development server denies browser traces and private control files", async ({
  request,
}) => {
  const directory = new URL("../test-results/", import.meta.url);
  mkdirSync(directory, { recursive: true });
  const name = "control-check-" + randomUUID() + ".txt";
  const fixture = new URL(name, directory);
  writeFileSync(fixture, "fake test header; no real credential");
  try {
    expect((await request.get("/test-results/" + name)).status()).toBe(403);
    const controlPath = fileURLToPath(
      new URL("../../data/control/browser-capability", import.meta.url),
    ).replaceAll("\\", "/");
    expect((await request.get("/@fs/" + encodeURI(controlPath))).status()).toBe(
      403,
    );
  } finally {
    unlinkSync(fixture);
  }
});
