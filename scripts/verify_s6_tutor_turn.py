"""S6-C part 2: real tutor turn over the documented surfaces.

The message endpoint returns JSON (201) with the Run; the streaming surface is the
Run event stream, exactly as the product UI consumes it. This script drives that
sequence against an isolated data directory and a real model call, then proves the
Session reopens with its history.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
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

# The product's Run event stream names streamed text `text_delta`; the raw provider
# name is `response.output_text.delta`. Accept either so the check measures the
# product surface rather than one provider vocabulary.
TEXT_DELTA_TYPES = {"text_delta", "response.output_text.delta"}


def delta_text(event: dict) -> str:
    """Extract streamed text; an empty string is a valid value, so no `or` chain."""
    for key in ("text", "delta"):
        value = event.get(key)
        if isinstance(value, str):
            return value
    return ""


def clean_environment(data_dir: Path, api_key: str) -> dict:
    environment = {k: v for k, v in os.environ.items() if k not in PROXY_VARIABLES}
    environment["LEARNING_OS_DATA_DIR"] = str(data_dir)
    environment["DEEPSEEK_API_KEY"] = api_key
    environment["LEARNING_OS_DEEPSEEK_API_KEY"] = api_key
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def call(origin: str, capability: str, method: str, path: str, body: dict | None = None,
         *, timeout: float = 60.0):
    request = urllib.request.Request(
        f"{origin}/api/v1{path}",
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        method=method,
    )
    request.add_header("X-Learning-OS-Control", capability)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw else None


def read_events(origin: str, capability: str, run_id: str, *, timeout: float = 180.0) -> list[dict]:
    """Consume the Run SSE stream until it reports a terminal state."""
    request = urllib.request.Request(f"{origin}/api/v1/runs/{run_id}/events")
    request.add_header("X-Learning-OS-Control", capability)
    request.add_header("Accept", "text/event-stream")
    events: list[dict] = []
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload:
                    continue
                try:
                    events.append(json.loads(payload))
                except json.JSONDecodeError:
                    continue
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    return events


def wait_http(url: str, *, attempts: int = 120, delay: float = 0.5) -> bool:
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(delay)
    return False


def usage_totals(database: Path) -> dict:
    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
    try:
        row = connection.execute(
            """
            SELECT COUNT(*),
                   COALESCE(SUM(CASE WHEN status='settled' THEN input_tokens+output_tokens ELSE 0 END),0),
                   COALESCE(SUM(CASE WHEN status IN ('settled','released') THEN 0 ELSE reserved_tokens END),0)
            FROM usage_record
            """
        ).fetchone()
        by_purpose = [
            {"purpose": r[0], "rows": r[1], "tokens": r[2]}
            for r in connection.execute(
                """
                SELECT purpose, COUNT(*),
                       COALESCE(SUM(CASE WHEN status='settled' THEN input_tokens+output_tokens ELSE 0 END),0)
                FROM usage_record GROUP BY purpose ORDER BY purpose
                """
            )
        ]
        return {"rows": row[0], "settled_tokens": row[1],
                "pending_reserved_tokens": row[2], "by_purpose": by_purpose}
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--port", type=int, default=18842)
    parser.add_argument("--token-budget", type=int, default=6000)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    data_dir = Path(args.data_dir).resolve()
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    database = data_dir / "learning.db"

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("LEARNING_OS_DEEPSEEK_API_KEY") or ""
    if not api_key:
        print("FAIL no model credential in this process environment", file=sys.stderr)
        return 2
    environment = clean_environment(data_dir, api_key)
    if any(name in environment for name in PROXY_VARIABLES):
        print("FAIL proxy variables survived cleanup", file=sys.stderr)
        return 2

    origin = f"http://127.0.0.1:{args.port}"
    python = str(BACKEND / ".venv" / "Scripts" / "python.exe")
    logs = out.parent / "s6c-tutor-logs"
    logs.mkdir(parents=True, exist_ok=True)
    server_log = (logs / "api.log").open("w", encoding="utf-8")
    worker_log = (logs / "worker.log").open("w", encoding="utf-8")

    report: dict = {"data_dir": str(data_dir), "origin": origin, "token_budget": args.token_budget}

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
            print("FAIL api never became healthy", file=sys.stderr)
            return 1
        capability = (data_dir / "control" / "browser-capability").read_text(encoding="ascii").strip()

        before = usage_totals(database)
        report["usage_before"] = before
        print(f"usage before = {json.dumps(before, ensure_ascii=False)}", flush=True)

        # Worker startup recovery: an aborted run from a previous process must be
        # finalised (and its budget reservation released) before we continue.
        recovered = None
        deadline = time.time() + 60
        while time.time() < deadline:
            pending = usage_totals(database)["pending_reserved_tokens"]
            recovered = pending
            if pending == 0:
                break
            time.sleep(1.5)
        report["reservation_released_on_recovery"] = recovered == 0
        print(f"pending reserved after worker recovery = {recovered}", flush=True)

        projects = call(origin, capability, "GET", "/projects")
        project = next(item for item in projects if item["title"] == "S6-C 真实闭环")
        overview = call(origin, capability, "GET", f"/projects/{project['id']}/overview")
        space = next(s for s in overview["spaces"] if "learning" in s["capabilities"])
        active = call(origin, capability, "GET", f"/spaces/{space['id']}/graph")["active_version"]
        node = active["nodes"][0]
        report["node"] = {"id": node["node_id"], "revision_id": node["node_revision_id"], "title": node["title"]}

        sessions = call(origin, capability, "GET", f"/spaces/{space['id']}/sessions")
        rows = sessions if isinstance(sessions, list) else sessions.get("sessions", [])
        existing = next((s for s in rows if str(s.get("title", "")).startswith(node["title"])), None)
        if existing is None:
            print("FAIL no node-bound Session from part 1", file=sys.stderr)
            return 1
        session_id = existing["id"]
        # Re-read through the documented detail surface: resume reports the current
        # revision and never calls the model.
        resumed = call(origin, capability, "GET", f"/sessions/{session_id}")
        revision = resumed["session"]["revision"]
        report["session"] = {"id": session_id, "revision_before": revision}

        composed = "请用一句话说明 Python 返回值与 print 的区别，并给一个 3 行函数例子。"
        request_id = str(uuid.uuid4())
        submitted = call(origin, capability, "POST", f"/sessions/{session_id}/messages", {
            "content": composed,
            "request_id": request_id,
            "expected_session_revision": revision,
        }, timeout=60.0)
        run_id = submitted["run"]["id"] if isinstance(submitted.get("run"), dict) else submitted.get("run")
        report["submitted"] = {"run_id": run_id, "session_id": session_id}
        print(f"message submitted, run={run_id}", flush=True)

        # Read the Run to its terminal state, then consume its event stream.
        final_run = None
        deadline = time.time() + 240
        while time.time() < deadline:
            final_run = call(origin, capability, "GET", f"/runs/{run_id}")
            if final_run["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
                break
            time.sleep(2)
        report["run_status"] = final_run["status"] if final_run else None

        events = read_events(origin, capability, run_id, timeout=90.0)
        deltas = [e for e in events if e.get("type") in TEXT_DELTA_TYPES]
        streamed_text = "".join(delta_text(e) for e in deltas)
        report["run_stream"] = {
            "events": len(events),
            "text_delta_events": len(deltas),
            "streamed_chars": len(streamed_text),
            "event_types": sorted({str(e.get("type")) for e in events}),
        }
        print(f"run stream: events={len(events)} deltas={len(deltas)} chars={len(streamed_text)}", flush=True)

        messages = call(origin, capability, "GET", f"/sessions/{session_id}/messages")
        assistant = [m for m in messages if m.get("role") == "assistant"]
        user = [m for m in messages if m.get("role") == "user"]
        assistant_text = assistant[-1]["content"] if assistant else ""
        report["messages"] = {
            "total": len(messages), "user": len(user), "assistant": len(assistant),
            "assistant_chars": len(assistant_text),
        }
        report["answer_preview"] = assistant_text[:300]

        reopened = call(origin, capability, "GET", f"/sessions/{session_id}")
        report["reopened"] = {
            "id": reopened["session"]["id"] if "session" in reopened else reopened["id"],
            "revision": reopened["session"]["revision"] if "session" in reopened else reopened.get("revision"),
            "focus_kind": (reopened.get("focus") or {}).get("kind"),
        }

        after = usage_totals(database)
        report["usage_after"] = after
        print(f"usage after = {json.dumps(after, ensure_ascii=False)}", flush=True)

        checks = {
            "tutor_run_succeeded": report["run_status"] == "succeeded",
            "answer_non_empty": len(assistant_text.strip()) > 0,
            "streamed_deltas": len(deltas) > 0,
            "user_message_persisted": len(user) >= 1,
            "assistant_message_persisted": len(assistant) >= 1,
            "reopened_same_session": report["reopened"]["id"] == session_id,
            "reopen_has_history": len(messages) >= 3,
            "reservation_released_on_recovery": report["reservation_released_on_recovery"],
            "within_token_budget": after["settled_tokens"] <= args.token_budget,
            "no_pending_reservation": after["pending_reserved_tokens"] == 0,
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
