import { randomBytes, randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const tempRoot = process.env.TEMP || "D:/pip_tmp";
const testDataDir = resolve(
  tempRoot,
  `learning-os-playwright-${process.pid}-${randomUUID()}`,
);
const capability = randomBytes(32).toString("base64url");
mkdirSync(resolve(testDataDir, "control"), { recursive: true });
writeFileSync(
  resolve(testDataDir, "control", "browser-capability"),
  capability,
  { encoding: "ascii", mode: 0o600 },
);

const playwrightCli = resolve(
  webDir,
  "node_modules",
  "@playwright",
  "test",
  "cli.js",
);
const child = spawn(
  process.execPath,
  [playwrightCli, "test", ...process.argv.slice(2)],
  {
  cwd: webDir,
  env: {
    ...process.env,
    PLAYWRIGHT_CONTROL_CAPABILITY: capability,
    PLAYWRIGHT_TEST_DATA_DIR: testDataDir,
    PLAYWRIGHT_API_ORIGIN: "http://127.0.0.1:18765",
  },
  stdio: "inherit",
  windowsHide: true,
  },
);

child.on("error", (error) => {
  process.stderr.write(`Could not start Playwright: ${error.message}\n`);
  process.exitCode = 1;
});
child.on("exit", (code, signal) => {
  process.exitCode = code ?? (signal ? 1 : 0);
});
