import { expect, test } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

for (const sandboxReady of [false, true]) {
  test(`Python Practice execution follows sandbox readiness (${sandboxReady})`, async ({
    page,
  }) => {
    const api = await controlledApi();
    const created = await api.post("/api/v1/projects", {
      data: {
        title: `练习沙箱浏览器验收 ${Date.now()}`,
        goal: "验证练习执行在本机沙箱状态下启用或停用",
      },
    });
    expect(created.ok()).toBeTruthy();
    const project = (await created.json()) as { id: string };

    try {
      const spaces = (await (
        await api.get(`/api/v1/projects/${project.id}/spaces`)
      ).json()) as { id: string; capabilities: string[] }[];
      const learningSpace = spaces.find((space) =>
        space.capabilities.includes("learning"),
      );
      expect(learningSpace).toBeTruthy();

      const practiceResponse = await api.post(
        `/api/v1/spaces/${learningSpace!.id}/practices`,
        {
          data: {
            type: "coding",
            title: "加法函数",
            instructions: "实现两个数相加。",
            coding_config: {
              language: "python",
              starter_code: "def add(a, b):\n    pass\n",
              solution: "def add(a, b):\n    return a + b\n",
              test_code:
                "import unittest\nfrom solution import add\nclass Tests(unittest.TestCase):\n def test_add(self): self.assertEqual(add(2, 3), 5)\n",
            },
          },
        },
      );
      expect(practiceResponse.ok()).toBeTruthy();
      const practice = await practiceResponse.json() as { id: string };

      await page.route("**/api/v1/runtime/status", (route) =>
        route.fulfill({
          json: {
            sandbox_ready: sandboxReady,
            execution_enabled: sandboxReady,
            network_execution_enabled: false,
          },
        }),
      );
      await openApp(page, project.id);
      const route = new URLSearchParams({
        view: "learning", project: project.id, space: learningSpace!.id,
        tab: "practice", practice: practice.id,
      });
      await page.goto(`/?${route}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`);
      const practiceCard = page.getByRole("button", {
        name: "加法函数",
        exact: true,
      });
      await expect(practiceCard).toBeVisible();
      // The first practice is selected automatically. Clicking its picker would
      // initialize state and hide the displayed-template/empty-submission bug.
      const editor = page.getByLabel("Python 代码", { exact: true });
      await expect(editor).toHaveValue("def add(a, b):\n    pass\n");
      const runTests = page.getByRole("button", {
        name: "运行测试",
        exact: true,
      });

      if (sandboxReady) {
        await expect(runTests).toBeEnabled();
        const submitted: Record<string, unknown>[] = [];
        const fakeRun = {
          id: "e2e-practice-run",
          project_id: project.id,
          kind: "exercise",
          status: "cancelled",
          input_data: { network_enabled: false },
          result: {},
          permission_level: 0,
          cancel_requested: true,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          approvals: [],
        };
        await page.route(`**/api/v1/practices/*/attempts`, async (route) => {
          if (route.request().method() !== "POST") return route.continue();
          submitted.push(
            route.request().postDataJSON() as Record<string, unknown>,
          );
          await route.fulfill({
            status: 201,
            json: {
              attempt: { id: "e2e-attempt", status: "cancelled" },
              run: fakeRun,
            },
          });
        });
        await page.route("**/api/v1/runs/e2e-practice-run", (route) =>
          route.fulfill({ json: fakeRun }),
        );
        await page.route("**/api/v1/runs/e2e-practice-run/artifacts", (route) =>
          route.fulfill({ json: [] }),
        );
        await page.route("**/api/v1/runs/e2e-practice-run/events**", (route) =>
          route.fulfill({
            contentType: "text/event-stream",
            body: "",
          }),
        );
        await runTests.click();
        await expect.poll(() => submitted.length).toBe(1);
        expect(submitted[0].network_enabled).toBe(false);
        expect(submitted[0].submission).toEqual({
          language: "python",
          code: await editor.inputValue(),
        });
        await expect(
          page.getByRole("dialog", { name: "运行详情" }),
        ).toHaveCount(0);
        const tray = page.getByLabel("运行入口", {exact: true});
        const menu = tray.locator(":scope > details");
        if (await menu.getAttribute("open") === null) await menu.locator("summary").click();
        await menu.locator(".run-tray-list > button").first().click();
        await expect(
          page.getByRole("dialog", { name: "运行详情" }),
        ).toBeVisible();
        await page.getByRole("button", { name: "关闭运行详情" }).click();
        const changedCode = "def add(a, b):\n    return a + b\n";
        await editor.fill(changedCode);
        await runTests.click();
        await expect.poll(() => submitted.length).toBe(2);
        expect(submitted[1].submission).toEqual({
          language: "python",
          code: changedCode,
        });
        await expect(
          page.getByRole("dialog", { name: "运行详情" }),
        ).toHaveCount(0);
      } else {
        await expect(runTests).toBeDisabled();
        await expect(
          page.getByText("代码测试暂不可用；文本 AI 点评不受影响"),
        ).toBeVisible();
      }
    } finally {
      await api.delete(`/api/v1/projects/${project.id}`);
      await api.dispose();
    }
  });
}
