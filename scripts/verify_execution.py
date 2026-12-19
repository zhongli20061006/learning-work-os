"""Verify real native execution through the local API/Worker, with optional paid coding turn."""

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from src.config import settings  # noqa: E402
from src.control_access import CONTROL_HEADER, control_capability  # noqa: E402

TERMINAL = {"succeeded", "failed", "cancelled", "interrupted", "awaiting_review"}
TESTS = """import unittest
from solution import add
class AdditionTests(unittest.TestCase):
    def test_positive(self): self.assertEqual(add(2, 3), 5)
    def test_negative(self): self.assertEqual(add(-2, 2), 0)
    def test_zero(self): self.assertEqual(add(0, 0), 0)
"""


async def verify(options):
    report = {}
    headers = {CONTROL_HEADER: control_capability(settings.data_dir)}
    async with httpx.AsyncClient(base_url=options.base_url + "/api/v1", timeout=90, trust_env=False, headers=headers) as api:
        async def call(method, path, **kwargs):
            response = await api.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else None

        async def wait(run_id, timeout=90, cancel_when_running=False):
            deadline = asyncio.get_running_loop().time() + timeout
            cancelled = False
            while asyncio.get_running_loop().time() < deadline:
                run = await call("GET", f"/runs/{run_id}")
                if run["status"] in TERMINAL:
                    return run
                if cancel_when_running and run["status"] == "running" and not cancelled:
                    await asyncio.sleep(1)
                    await call("POST", f"/runs/{run_id}/cancel")
                    cancelled = True
                for approval in run.get("approvals", []):
                    if approval["status"] == "pending":
                        decision = "accept" if approval.get("can_accept") else "decline"
                        await call("POST", f"/approvals/{approval['id']}/decision", json={"decision": decision})
                await asyncio.sleep(0.5)
            await call("POST", f"/runs/{run_id}/cancel")
            raise RuntimeError(f"Run {run_id} exceeded verification deadline")

        probe = await call("POST", "/runtime/probe")
        report["probe"] = probe
        assert probe["ready"] and probe["network_ready"], probe.get("error")
        print("Native offline and online probes passed.", flush=True)
        project = await call("POST", "/projects", json={"title": "原生执行验收", "goal": "验证真实练习与隔离交付"})
        try:
            exercise = await call(
                "POST", f"/projects/{project['id']}/exercises",
                json={"title": "原生加法练习", "instructions": "Implement add(a,b)", "starter_code": "def add(a,b): pass", "solution": "def add(a,b): return a+b", "test_code": TESTS},
            )

            async def attempt(name, code, expected, network_enabled=False, cancel=False):
                created = await call("POST", f"/exercises/{exercise['id']}/attempts", json={"code": code, "network_enabled": network_enabled})
                run = await wait(created["run"]["id"], cancel_when_running=cancel)
                report[name] = {"run_id": run["id"], "status": run["status"], "error": run.get("error"), "result": run["result"]}
                assert run["status"] == expected, report[name]
                print(f"{name}: {run['status']}", flush=True)

            await attempt("offline_pass", "def add(a,b): return a+b", "succeeded")
            await attempt("real_failure", "def add(a,b): return a-b", "failed")
            online_code = (
                "import urllib.request, urllib.error\n"
                f"request = urllib.request.Request({options.base_url + '/api/v1/projects'!r}, headers={{'Origin':'http://127.0.0.1:8000'}})\n"
                "try:\n"
                "    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5)\n"
                "except urllib.error.HTTPError as exc:\n"
                "    assert exc.code == 401, exc.code\n"
                "else:\n"
                "    raise AssertionError('Networked task accessed privileged control API')\n"
                "def add(a,b): return a+b\n"
            )
            await attempt("online_pass", online_code, "succeeded", network_enabled=True)
            await attempt("timeout", "def add(a,b):\n    while True: pass", "failed")
            await attempt("cancellation", "import time\ndef add(a,b):\n    time.sleep(30)\n    return a+b", "cancelled", cancel=True)

            if options.coding:
                source = ROOT / "data" / "execution-verification" / str(uuid4())
                source.mkdir(parents=True)
                original = "def add(a, b):\n    return a - b\n"
                (source / "math_ops.py").write_text(original, encoding="utf-8")
                (source / "test_math_ops.py").write_text(TESTS.replace("from solution", "from math_ops"), encoding="utf-8")
                material = await call("POST", f"/projects/{project['id']}/materials/import", json={"path": str(source)})
                proposal = await call("POST", f"/projects/{project['id']}/proposals", json={
                    "title": "修复加法函数", "goal": "Fix add in math_ops.py so it returns a+b. Make the smallest change.",
                    "method": "Read math_ops.py and test_math_ops.py and run the baseline unittest in one command. Then replace 'return a - b' with 'return a + b' in the existing file, preserving its line breaks, and run python -B -m unittest -v in a second command. Do not reconstruct the file using PowerShell -NoNewline arrays. Do not modify tests. Do not create bytecode or install dependencies. No internet is needed. Batch these operations to stay within the configured token budget; report the final result after the two commands.",
                    "acceptance_criteria": "All three existing unittest cases pass. Only math_ops.py changes.", "material_id": material["id"],
                })
                confirmed = await call("POST", f"/proposals/{proposal['id']}/decision", json={"decision": "confirm"})
                task = confirmed["tasks"][0]
                launched = await call("POST", f"/tasks/{task['id']}/runs", json={"permission_level": 1, "network_enabled": True})
                print("Real coding turn started (uses configured model API).", flush=True)
                run = await wait(launched["id"], timeout=420)
                artifacts = await call("GET", f"/runs/{run['id']}/artifacts")
                report["coding"] = {"run_id": run["id"], "status": run["status"], "error": run.get("error"), "result": run["result"]}
                with sqlite3.connect((ROOT / "data" / "learning.db").as_uri() + "?mode=ro", uri=True) as connection:
                    report["coding"]["events"] = [
                        {"type": event_type, "payload": json.loads(payload)}
                        for event_type, payload in connection.execute(
                            "SELECT type,payload FROM run_event WHERE run_id = ? ORDER BY seq", (run["id"],)
                        )
                    ]
                print(f"Real coding turn: {run['status']}; error={run.get('error')}", flush=True)
                assert run["status"] == "awaiting_review", {
                    "run_id": run["id"], "status": run["status"], "error": run.get("error")
                }
                assert (source / "math_ops.py").read_text(encoding="utf-8") == original
                test_report = next(json.loads(item["content"]) for item in artifacts if item["kind"] == "test_report")
                assert test_report["status"] == "passed", test_report
                assert run["result"]["changed_files"] == ["math_ops.py"], run["result"]
                accepted = await call("POST", f"/runs/{run['id']}/accept", json={"apply": True})
                assert accepted["status"] == "succeeded" and accepted["result"]["applied"]
                assert (source / "math_ops.py").read_text(encoding="utf-8") != original
                report["coding"].update({"accepted": True, "test_report": test_report})
                print("Coding diff, three tests, untouched source before review, and acceptance passed.", flush=True)
        finally:
            destination = ROOT / "data" / "execution-verification" / "report.json"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Saved verification report: {destination}", flush=True)
            await call("DELETE", f"/projects/{project['id']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--coding", action="store_true", help="Run a real paid model coding turn on temporary source files")
    asyncio.run(verify(parser.parse_args()))
