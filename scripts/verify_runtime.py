"""Explicit real-service verification. Uses an isolated local verification DB."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from src.config import Settings  # noqa: E402
from src.database import Database  # noqa: E402
from src.model_gateway.service import Gateway, response_text  # noqa: E402
from src.models import ExecutionRun, Project  # noqa: E402
from src.runtime.sandbox import probe_sandbox  # noqa: E402


async def verify(options):
    configuration = Settings(data_dir=ROOT / "data" / "verification")
    configuration.data_dir.mkdir(parents=True, exist_ok=True)
    database = Database(configuration.database_url)
    await database.create_tables()
    results = {}
    try:
        if options.sandbox:
            results["sandbox"] = await probe_sandbox(database, configuration)
        if options.model:
            async with database.session() as session:
                project = Project(title="真实服务验收", goal="检查模型连接及用量结算")
                session.add(project)
                await session.flush()
                run = ExecutionRun(project_id=project.id, kind="chat", status="running")
                session.add(run)
                await session.commit()
                run_id = run.id
            gateway = Gateway(database, configuration=configuration)
            try:
                payload = {"input": "Reply exactly OK.", "max_output_tokens": 128, "reasoning": {"effort": "low"}}
                event_count = 0
                if options.stream:
                    response = None
                    async for chunk in gateway.stream(run_id, "chat", payload):
                        for line in chunk.splitlines():
                            if line.startswith("data:"):
                                event = json.loads(line[5:].strip())
                                event_count += 1
                                if event.get("type") in {"response.completed", "response.failed", "response.incomplete"}:
                                    response = event["response"]
                    if response is None:
                        raise RuntimeError("Provider stream had no terminal response")
                else:
                    response = await gateway.respond(run_id, "chat", payload)
                usage = response.get("usage") or {}
                results["model"] = {"ready": response.get("status") == "completed" and bool(response_text(response).strip()), "status": response.get("status"), "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"), "stream_events": event_count}
                async with database.session() as session:
                    run = await session.get(ExecutionRun, run_id)
                    run.status = "succeeded" if results["model"]["ready"] else "failed"
                    run.result = results["model"]
                    await session.commit()
            except Exception as exc:
                results["model"] = {"ready": False, "error_type": type(exc).__name__, "error": str(exc)[:500]}
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all(result.get("ready") for result in results.values()) else 1
    finally:
        await database.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate real Codex sandbox and/or DeepSeek without exposing credentials")
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--stream", action="store_true", help="Verify native provider SSE with the fixed Reply exactly OK prompt")
    options = parser.parse_args()
    if not options.sandbox and not options.model:
        parser.error("Select --sandbox and/or --model")
    raise SystemExit(asyncio.run(verify(options)))
