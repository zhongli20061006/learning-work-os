import { randomBytes, randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
// Keep TEMP/TMP inside the repository. The machine-wide temporary directory is not
// reliably writable for child processes here, which produced false failures.
const repoRoot = resolve(webDir, "..");
const tempRoot = process.env.LEARNING_OS_TEST_TEMP || join(repoRoot, "data", "control", "test-temp");
mkdirSync(tempRoot, { recursive: true });
const testDataDir = resolve(
  tempRoot,
  `learning-os-playwright-${process.pid}-${randomUUID()}`,
);

/**
 * Resolve the Chromium launch target.
 *
 * Playwright 1.55.1 pins chromium revision 1193, but only a newer revision may be
 * installed on this machine, so the pinned download is missing and every test
 * fails to launch a browser. Detect an installed revision newest-first and let
 * playwright.config.ts use it. An explicit PLAYWRIGHT_CHROMIUM_EXECUTABLE always
 * wins; when nothing is found the variable stays unset so Playwright reports its
 * own actionable "Executable doesn't exist" error.
 */
function detectChromiumExecutable(home = homedir()) {
  const cacheRoots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    join(home, "AppData", "Local", "ms-playwright"),
    join(home, "Library", "Caches", "ms-playwright"),
    join(home, ".cache", "ms-playwright"),
  ].filter((candidate) => candidate && existsSync(candidate));
  const candidates = [];
  for (const root of cacheRoots) {
    for (const entry of readdirSync(root)) {
      const match = /^(chromium|chromium_headless_shell)-(\d+)$/.exec(entry);
      if (!match) continue;
      for (const relative of [
        ["chrome-win64", "chrome.exe"],
        ["chrome-win", "chrome.exe"],
        ["chrome-headless-shell-win64", "chrome-headless-shell.exe"],
        ["chrome-headless-shell-win", "chrome-headless-shell.exe"],
      ]) {
        const executable = join(root, entry, ...relative);
        if (existsSync(executable)) {
          candidates.push({ revision: Number(match[2]), executable });
        }
      }
    }
  }
  candidates.sort((left, right) => right.revision - left.revision);
  return candidates[0]?.executable;
}

const chromiumExecutable =
  process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || detectChromiumExecutable();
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
    TEMP: tempRoot,
    TMP: tempRoot,
    PLAYWRIGHT_CONTROL_CAPABILITY: capability,
    PLAYWRIGHT_TEST_DATA_DIR: testDataDir,
    PLAYWRIGHT_API_ORIGIN: "http://127.0.0.1:18765",
    ...(chromiumExecutable
      ? { PLAYWRIGHT_CHROMIUM_EXECUTABLE: chromiumExecutable }
      : {}),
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
