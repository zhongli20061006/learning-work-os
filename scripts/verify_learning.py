"""Exercise the live API -> independent worker -> real DeepSeek SSE pipeline."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from src.config import settings  # noqa: E402
from src.control_access import CONTROL_HEADER, control_capability  # noqa: E402

TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}


async def wait_run(client, run_id, timeout=180):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        response = await client.get(f"/runs/{run_id}")
        response.raise_for_status()
        run = response.json()
        if run["status"] in TERMINAL:
            if run["status"] != "succeeded":
                raise RuntimeError(f"{run['kind']}: {run['status']}: {run.get('error')}")
            return run
        await asyncio.sleep(0.5)
    await client.post(f"/runs/{run_id}/cancel")
    raise TimeoutError("Live model generation exceeded verification deadline")


async def verify(options):
    headers = {CONTROL_HEADER: control_capability(settings.data_dir)}
    async with httpx.AsyncClient(base_url=options.url.rstrip("/") + "/api/v1", timeout=30, headers=headers) as client:
        response = await client.get("/health")
        response.raise_for_status()
        response = await client.post("/projects", json={"title": "真实学习流水线验收", "goal": "学习一个 Python 工具调度项目"})
        response.raise_for_status()
        project_id = response.json()["id"]
        try:
            response = await client.post(f"/projects/{project_id}/roadmaps/generate", json={"goal": "用三个简短节点安排 Python 工具调度入门学习，只返回要求的 JSON。"})
            response.raise_for_status()
            roadmap_run = await wait_run(client, response.json()["id"])
            roadmap_id = roadmap_run["result"]["roadmap_id"]
            response = await client.post(f"/roadmaps/{roadmap_id}/decision", json={"decision": "confirm"})
            response.raise_for_status()
            roadmap = response.json()
            response = await client.post(f"/projects/{project_id}/roadmaps", json={"title": "拒绝建议验收", "nodes": [{"id": "unused", "title": "不采用"}]})
            response.raise_for_status()
            rejected_id = response.json()["id"]
            response = await client.post(f"/roadmaps/{rejected_id}/decision", json={"decision": "reject"})
            response.raise_for_status()
            response = await client.post(f"/projects/{project_id}/materials/import", json={"path": str(ROOT / "examples" / "python-agent")})
            response.raise_for_status()
            material = response.json()
            response = await client.post(f"/materials/{material['id']}/exercises/generate", json={"path": "agent.py", "goal": "创建一个简短、独立的纯 Python 函数练习来训练工具注册概念，使用 unittest，不依赖第三方或网络。"})
            response.raise_for_status()
            exercise_run = await wait_run(client, response.json()["id"])
            response = await client.get(f"/projects/{project_id}/overview")
            response.raise_for_status()
            overview = response.json()
            assert overview["project"]["active_roadmap_id"] == roadmap_id
            assert len(overview["exercises"]) == 1
            assert "solution" not in overview["exercises"][0]
            response = await client.get(f"/runs/{roadmap_run['id']}/events", headers={"Last-Event-ID": "0"})
            response.raise_for_status()
            events = [json.loads(line[5:].strip()) for line in response.text.splitlines() if line.startswith("data:")]
            assert any(event["type"] == "text_delta" for event in events)
            results = {"ready": True, "project_id": project_id, "roadmap_run_id": roadmap_run["id"], "exercise_run_id": exercise_run["id"], "roadmap_nodes": len(roadmap["nodes"]), "snapshot_files": len(material["manifest"]), "sse_events": len(events), "rejected_route_preserved_active_version": True, "solution_hidden": True, "retained_project": options.keep}
            print(json.dumps(results, ensure_ascii=False, indent=2))
            report = ROOT / "data" / "verification" / "learning-flow.json"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            return 0
        finally:
            if not options.keep:
                response = await client.get(f"/projects/{project_id}/overview")
                if response.status_code == 200:
                    for run in response.json()["runs"]:
                        if run["status"] not in TERMINAL:
                            await client.post(f"/runs/{run['id']}/cancel")
                    for _ in range(20):
                        response = await client.delete(f"/projects/{project_id}")
                        if response.status_code != 409:
                            response.raise_for_status()
                            break
                        await asyncio.sleep(0.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the running API with real DeepSeek SSE calls")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--keep", action="store_true", help="Keep the clearly labelled verification project")
    raise SystemExit(asyncio.run(verify(parser.parse_args())))
