import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { basename, dirname, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

export default async function globalTeardown() {
  const candidate = process.env.PLAYWRIGHT_TEST_DATA_DIR;
  if (!candidate) return;

  const root = resolve(process.env.TEMP || "D:/pip_tmp");
  const target = resolve(candidate);
  const contained = relative(root, target);
  if (
    contained.startsWith(`..${sep}`) ||
    contained === ".." ||
    resolve(root, contained) !== target ||
    !basename(target).startsWith("learning-os-playwright-")
  ) {
    throw new Error(
      "Refusing to remove an unrecognized Playwright data directory.",
    );
  }

  const pidFile = resolve(target, "control", "backend.pid");
  if (existsSync(pidFile)) {
    const serverPidText = readFileSync(pidFile, "ascii").trim();
    if (!/^\d+$/.test(serverPidText)) {
      throw new Error("Refusing to stop an unrecognized Playwright API process.");
    }
    const serverPid = Number(serverPidText);
    const expectedServer = resolve(dirname(fileURLToPath(import.meta.url)), "test_backend_server.py");
    const expectedServerLiteral = "'" + expectedServer.replaceAll("'", "''") + "'";
    const script = [
      `$processId = ${serverPid}`,
      '$server = Get-CimInstance Win32_Process -Filter "ProcessId=$processId" -ErrorAction SilentlyContinue',
      'if ($null -ne $server) {',
      `  if ($server.Name -ne "python.exe" -or -not $server.CommandLine.Contains(${expectedServerLiteral}) -or -not $server.CommandLine.Contains("--port 18765")) { exit 23 }`,
      '  Stop-Process -Id $processId -Force',
      '  Wait-Process -Id $processId -Timeout 10 -ErrorAction SilentlyContinue',
      '}',
    ].join("\n");
    execFileSync("powershell.exe", [
      "-NoProfile",
      "-NonInteractive",
      "-EncodedCommand",
      Buffer.from(script, "utf16le").toString("base64"),
    ]);
  }
  if (process.env.LEARNING_OS_KEEP_TEST_DATA !== "1") {
    rmSync(target, { recursive: true, force: true });
  }
}
