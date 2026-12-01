import { defineConfig } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webDir = dirname(fileURLToPath(import.meta.url));
const backendDir = resolve(webDir, "../backend");
const backendPython = resolve(backendDir, ".venv", "Scripts", "python.exe");
const basePython = process.env.PLAYWRIGHT_BASE_PYTHON;
const testBackendServer = resolve(webDir, "tests", "test_backend_server.py");

const testDataDir = process.env.PLAYWRIGHT_TEST_DATA_DIR;
const capability = process.env.PLAYWRIGHT_CONTROL_CAPABILITY;
const apiOrigin = process.env.PLAYWRIGHT_API_ORIGIN;
if (!testDataDir || !capability || !apiOrigin) {
  throw new Error("Run browser tests with npm run test:e2e to create one isolated test environment.");
}
const preparedCapability = readFileSync(
  resolve(testDataDir, "control", "browser-capability"),
  "ascii",
).trim();
if (preparedCapability !== capability) {
  throw new Error("Playwright configuration and browser capability file do not match.");
}

const apiPort = 18765;
const webPort = 5174;

export default defineConfig({
  testDir: "./tests",
  outputDir: "../data/control/playwright-results",
  globalTeardown: "./tests/global-teardown.ts",
  fullyParallel: false,
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    headless: true,
    extraHTTPHeaders: { "X-Learning-OS-Control": capability },
    trace: "retain-on-failure",
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
    },
  },
  webServer: [
    {
      command: `"${basePython || backendPython}" -B "${testBackendServer}" --port ${apiPort}`,
      cwd: backendDir,
      url: `http://127.0.0.1:${apiPort}/api/v1/health`,
      env: {
        PLAYWRIGHT_CONTROL_CAPABILITY: capability,
        PLAYWRIGHT_TEST_DATA_DIR: testDataDir,
        ...(basePython ? { __PYVENV_LAUNCHER__: backendPython } : {}),
      },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort`,
      cwd: webDir,
      url: `http://127.0.0.1:${webPort}`,
      env: { LEARNING_OS_API_ORIGIN: apiOrigin },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
