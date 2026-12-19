"""S6-C: real-model end-to-end verification of the Learning closed loop.

Runs the actual product surface (FastAPI app + durable worker) against an isolated
data directory and a real DeepSeek call, with the process environment free of every
proxy variable. Nothing here touches the production database.

Flow: Project -> candidate ability map (real model) -> explicit confirmation ->
node learning session -> real tutor answer over SSE -> reopen the same Session.

Budget: the run aborts as soon as recorded usage would exceed --token-budget.
No credential value is ever printed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"

PROXY_VARIABLES = (
    "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy",
    "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy",
)


def clean_environment(data_dir: Path, api_key: str) -> dict:
    """Environment with every proxy variable removed and the key injected."""
    environment = {key: value for key, value in os.environ.items() if key not in PROXY_VARIABLES}
    environment["LEARNING_OS_DATA_DIR"] = str(data_dir)
    environment["DEEPSEEK_API_KEY"] = api_key
    environment["LEARNING_OS_DEEPSEEK_API_KEY"] = api_key
    environment["PYTHONIOENCODING"] = "utf-8"
    environment.pop("PLAYWRIGHT_CHROMIUM_EXECUTABLE", None)
    return environment


class Api:
    def __init__(self, origin: str, capability: str) -> None:
        self.origin = origin
        self.capability = capability

    def request(self, method: str, path: str, body: dict | None = None, *, timeout: float = 30.0):
        url = f"{self.origin}/api/v1{path}"
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=payload, method=method)
        request.add_header("X-Learning-OS-Control", self.capability)
        if payload is not None:
            request.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else None

    def stream(self, path: str, body: dict, *, timeout: float = 180.0) -> list[str]:
        """Consume the provider SSE surface for a message submission."""
        url = f"{self.origin}/api/v1{path}"
        payload = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(url, data=payload, method="POST")
        request.add_header("X-Learning-OS-Control", self.capability)
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "text/event-stream")
        chunks: list[str] = []
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8").strip()
                if line.startswith("data:"):
                    chunks.append(line[5:].strip())
        return chunks


def wait_http(url: str, *, attempts: int = 120, delay: float = 0.5) -> bool:
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(delay)
    return False


def read_usage(database: Path) -> dict:
    import sqlite3

    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
    try:
        row = connection.execute(
            """
            SELECT COUNT(*),
                   COALESCE(SUM(CASE WHEN status = 'settled' THEN input_tokens + output_tokens ELSE 0 END), 0),
                   COALESCE(SUM(CASE WHEN status IN ('settled','released') THEN 0 ELSE reserved_tokens END), 0)
            FROM usage_record
            """
        ).fetchone()
        return {"rows": row[0], "settled_tokens": row[1], "pending_reserved_tokens": row[2]}
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--port", type=int, default=18841)
    parser.add_argument("--token-budget", type=int, default=6000)
    parser.add_argument("--out", required=True, help="JSON evidence path")
    args = parser.parse_args()

    data_dir = Path(args.data_dir).resolve()
    out = Path(args.out).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        api_key = os.environ.get("LEARNING_OS_DEEPSEEK_API_KEY", "")
    if not api_key:
        print("FAIL no model credential in this process environment", file=sys.stderr)
        return 2

    environment = clean_environment(data_dir, api_key)
    if any(name in environment for name in PROXY_VARIABLES):
        print("FAIL proxy variables survived environment cleanup", file=sys.stderr)
        return 2

    database = data_dir / "learning.db"
    origin = f"http://127.0.0.1:{args.port}"
    python = str(BACKEND / ".venv" / "Scripts" / "python.exe")
    logs = out.parent / "s6c-server-logs"
    logs.mkdir(parents=True, exist_ok=True)
    server_log = (logs / "api.log").open("w", encoding="utf-8")
    worker_log = (logs / "worker.log").open("w", encoding="utf-8")

    report: dict = {
        "data_dir": str(data_dir),
        "origin": origin,
        "proxy_variables_present": False,
        "token_budget": args.token_budget,
        "steps": [],
    }

    def step(name: str, detail) -> None:
        report["steps"].append({"step": name, "ok": True, "detail": detail})
        print(f"[ok] {name}: {json.dumps(detail, ensure_ascii=False)[:400]}", flush=True)

    def fail(name: str, detail) -> None:
        report["steps"].append({"step": name, "ok": False, "detail": detail})
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:800]}", file=sys.stderr, flush=True)

    server = subprocess.Popen(
        [python, "-m", "uvicorn", "src.main:app", "--app-dir", str(BACKEND),
         "--host", "127.0.0.1", "--port", str(args.port)],
        cwd=str(BACKEND), env=environment, stdout=server_log, stderr=subprocess.STDOUT,
    )
    worker = subprocess.Popen(
        [python, "-m", "src.runtime.worker"],
        cwd=str(BACKEND), env=environment, stdout=worker_log, stderr=subprocess.STDOUT,
    )
    exit_code = 1
    try:
        if not wait_http(f"{origin}/api/v1/health"):
            fail("api_bootstrap", {"reason": "health endpoint never became ready"})
            return 1
        step("api_bootstrap", {"health": True, "proxy_variables_cleared": True})

        capability_path = data_dir / "control" / "browser-capability"
        for _ in range(40):
            if capability_path.exists():
                break
            time.sleep(0.25)
        capability = capability_path.read_text(encoding="ascii").strip()
        api = Api(origin, capability)
        step("control_capability", {"present": True, "length": len(capability)})

        project = api.request("POST", "/projects", {
            "title": "S6-C 真实闭环", "goal": "理解 Python 函数与返回值",
        })
        project_id = project["id"]
        overview = api.request("GET", f"/projects/{project_id}/overview")
        learning_space = next(
            space for space in overview["spaces"] if "learning" in space["capabilities"]
        )
        step("project_created", {"project_id": project_id, "space_id": learning_space["id"]})

        graph = api.request("GET", f"/spaces/{learning_space['id']}/graph")["graph"]
        generate = api.request("POST", f"/graphs/{graph['id']}/generate", {
            "goal": "理解 Python 函数与返回值",
            "base_version_id": graph.get("active_version_id"),
        })
        run_id = generate["id"]
        step("graph_generate_queued", {"run_id": run_id, "base_version_id": graph.get("active_version_id")})

        draft = None
        deadline = time.time() + 240
        while time.time() < deadline:
            run = api.request("GET", f"/runs/{run_id}")
            if run["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
                report["graph_run"] = {"status": run["status"], "result": run.get("result")}
                if run["status"] != "succeeded":
                    fail("graph_generate_run", {"status": run["status"], "result": run.get("result")})
                    break
                versions = api.request("GET", f"/graphs/{graph['id']}/versions")
                drafts = [item for item in versions if item["status"] == "draft"]
                if drafts:
                    draft = drafts[0]
                    break
            time.sleep(2)
        if draft is None:
            fail("graph_candidate", {"reason": "no draft candidate produced by the real worker"})
            return 1
        node_titles = [node["title"] for node in draft["nodes"]]
        step("graph_candidate_ready", {
            "version_id": draft["id"], "nodes": len(draft["nodes"]), "titles": node_titles,
        })

        usage_after_map = read_usage(database)
        report["usage_after_map"] = usage_after_map
        if usage_after_map["settled_tokens"] > args.token_budget:
            fail("budget_guard", {"settled": usage_after_map["settled_tokens"], "budget": args.token_budget})
            return 1

        confirmed = api.request("POST", f"/graph-versions/{draft['id']}/decision", {
            "decision": "confirm",
            "expected_active_version_id": graph.get("active_version_id"),
        })
        step("graph_confirmed", {"version_id": confirmed["id"], "status": confirmed.get("status")})

        active = api.request("GET", f"/spaces/{learning_space['id']}/graph")["active_version"]
        node = active["nodes"][0]
        step("node_visible", {
            "nodes": len(active["nodes"]), "node_id": node["node_id"], "title": node["title"],
        })

        mastery = api.request(
            "GET",
            f"/nodes/{node['node_id']}/mastery?node_revision_id={node['node_revision_id']}",
        )
        step("mastery_read", {"scope": mastery["scope"], "level": mastery["state"]["level"]})

        session = api.request("POST", f"/spaces/{learning_space['id']}/sessions", {
            "title": f"{node['title']} · 节点学习",
            "focus": {
                "kind": "node",
                "graph_version_id": active["id"],
                "node_id": node["node_id"],
                "node_revision_id": node["node_revision_id"],
            },
        })
        session_id = session["session"]["id"] if "session" in session else session["id"]
        revision = session["session"]["revision"] if "session" in session else session["revision"]
        step("session_created", {"session_id": session_id, "revision": revision})

        chunks = api.stream(f"/sessions/{session_id}/messages", {
            "content": "用一个 Python 函数例子说明返回值与 print 的区别，控制在 120 字内。",
            "request_id": str(uuid.uuid4()),
            "expected_session_revision": revision,
        })
        text_delta = 0
        assistant_text = ""
        for chunk in chunks:
            try:
                event = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "response.output_text.delta":
                text_delta += 1
                assistant_text += event.get("delta", "")
        step("tutor_stream", {"sse_chunks": len(chunks), "text_delta_events": text_delta,
                              "answer_chars": len(assistant_text)})

        opened = api.request("GET", f"/sessions/{session_id}")
        messages = api.request("GET", f"/sessions/{session_id}/messages")
        step("session_reopened", {
            "session_id": opened["session"]["id"] if "session" in opened else opened["id"],
            "messages": len(messages),
        })

        usage = read_usage(database)
        report["usage_final"] = usage
        report["answer_chars"] = len(assistant_text)
        report["answer_preview"] = assistant_text[:200]
        report["sse_chunks"] = len(chunks)
        report["text_delta_events"] = text_delta

        checks = {
            "real_map_from_model": bool(draft["nodes"]),
            "node_visible_after_confirm": len(active["nodes"]) > 0,
            "tutor_answer_non_empty": len(assistant_text.strip()) > 0,
            "tutor_streamed": text_delta > 0,
            "session_reopen_has_history": len(messages) >= 2,
            "within_token_budget": usage["settled_tokens"] <= args.token_budget,
            "no_pending_reservation": usage["pending_reserved_tokens"] == 0,
        }
        report["checks"] = checks
        report["passed"] = all(checks.values())
        for name, ok in checks.items():
            print(f"[{'ok' if ok else 'FAIL'}] check {name} = {ok}", flush=True)
        exit_code = 0 if report["passed"] else 1
        return exit_code
    finally:
        report["final_exit_code"] = exit_code
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        for process in (worker, server):
            process.terminate()
        for process in (worker, server):
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
        server_log.close()
        worker_log.close()
        print(f"report = {out}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
