"""Drive only a named isolated browser-test Run; fake the provider, not the app."""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from secrets import compare_digest

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from src.config import Settings  # noqa: E402
from src.database import Database  # noqa: E402
from src.model_gateway.service import Gateway  # noqa: E402
from src.models import ContextSnapshot, ExecutionRun, PracticeAttempt  # noqa: E402
from src.runtime.queue import add_event  # noqa: E402
from src.runtime.worker import Worker  # noqa: E402


def planner_output(mode, candidate):
    if mode == "invalid":
        return "这里没有合法的路线 JSON。"
    if mode == "initial":
        assert candidate is None
        goal = "能够用 Python 编写小型命令行程序"
        nodes = [
            {"client_key": "expressions", "node_id": None, "title": "变量与表达式",
             "objective": "解释变量和基本运算", "knowledge_points": ["赋值", "算术运算"]},
            {"client_key": "control", "node_id": None, "title": "控制流理论",
             "objective": "理解分支与循环", "knowledge_points": ["条件", "循环"]},
        ]
    else:
        assert candidate["goal"] == "能够用 Python 自动整理本地文件"
        goal = candidate["goal"]
        old = next(node for node in candidate["nodes"] if node["title"] == "变量与表达式")
        nodes = [
            {"client_key": "expressions", "node_id": old["node_id"], "title": "变量与表达式实练",
             "objective": "练习赋值与表达式求值", "knowledge_points": ["赋值", "表达式"]},
            {"client_key": "files", "node_id": None, "title": "文件整理实战",
             "objective": "遍历目录并规划文件归档", "knowledge_points": ["路径", "文件归档"]},
        ]
    return {"goal": goal, "nodes": nodes, "edges": [
        {"source_key": nodes[0]["client_key"], "target_key": nodes[1]["client_key"], "kind": "prerequisite"},
    ]}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true")
    mode.add_argument("--planner", choices=("initial", "revision", "invalid"))
    args = parser.parse_args()
    directory = args.data_dir.resolve()
    assert directory == Path(os.environ["PLAYWRIGHT_TEST_DATA_DIR"]).resolve()
    assert any(directory.is_relative_to(root.resolve()) for root in (ROOT / "data" / "control", ROOT / ".task-temp"))
    assert directory.name.startswith("learning-os-playwright-")
    capability = (directory / "control" / "browser-capability").read_text(encoding="ascii").strip()
    assert compare_digest(capability, os.environ["PLAYWRIGHT_CONTROL_CAPABILITY"])
    assert (directory / "learning.db").is_file()
    settings = Settings(data_dir=directory, deepseek_api_key="")
    db = Database(f"sqlite+aiosqlite:///{directory / 'learning.db'}")
    async with db.session() as session:
        run = await session.get(ExecutionRun, args.run_id)
        assert run and run.status == "queued"
        kind = run.kind
        request = run.input_data.get("request", {})
        if args.planner:
            assert kind == "graph_generate"
            snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
            output = planner_output(args.planner, snapshot.resolved_context["planning"]["candidate"])
        elif kind == "practice_assist":
            assert args.interactive
            snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
            frozen = snapshot.resolved_context["interaction"]
            assert frozen["request"] == request
            assert request["practice_id"] == run.input_data["practice_id"]
            selected = request.get("selected_text", "")
            assert selected == "return 5", selected
            output = {"message": "已结合选中片段解释返回值；仅供学习参考，未执行程序。", "changes": []}
            if request["action"] == "suggest_change":
                before = frozen["workspace"]["state"]["files"]["main"]
                assert "return 5" in before
                output = {"message": "建议将返回值改为6，请对比后决定；未执行程序。", "changes": [{"file_id": "main", "text": before.replace("return 5", "return 6")}]}
        elif args.interactive:
            assert kind == "practice_review"
            attempt = await session.get(PracticeAttempt, run.input_data["attempt_id"])
            assert attempt.submission["state"]["files"]["main"] == "int main(){return 6;}"
            output = {"summary": "交互工作区点评已完成：修改目标清楚", "strengths": ["先审阅再接受建议"], "improvements": ["补充改动理由"], "next_steps": ["解释返回值与输出的区别"], "limitations": "仅评阅保存的交互工作区，未编译或执行代码。"}
        else:
            assert kind in {"node_practice_generate", "practice_review"}
            output = ({"type": "coding", "title": "编译环境检查练习", "instructions": "解释C++编译器安装与版本检查，不执行代码。", "difficulty": 1}
                      if kind == "node_practice_generate" else
                      {"summary": "编译步骤清楚", "strengths": ["区分编译器与编辑器"], "improvements": ["补充版本检查"], "next_steps": ["解释链接步骤"], "limitations": "仅评阅文本，未执行代码或验证本机环境。"})
        run.status = "running"
        await add_event(session, run.id, "running", {"fixture": "external_provider_only"})
        await session.commit()
    outbound = []
    planner_calls = []
    def response(_request):
        if args.interactive:
            body = json.loads(_request.content)
            context = json.loads(body["input"][0]["content"])
            def no_private_fields(value):
                if isinstance(value, dict):
                    assert not ({"grading", "required_fragments"} & value.keys())
                    for child in value.values():
                        no_private_fields(child)
                elif isinstance(value, list):
                    for child in value:
                        no_private_fields(child)
            no_private_fields(context)
            if kind == "practice_review":
                assert context["frozen_context"]["practice"]["interaction"]["steps"]
            outbound.append({"run_id": args.run_id, "kind": kind, "action": request.get("action"), "public_context_keys": sorted(context), "private_fields_absent": True, "mock_transport_only": True})
        content = output if isinstance(output, str) else json.dumps(output)
        payload = {
            "id": "browser-planner-fixture" if args.planner else "browser-practice-fixture",
            "status": "completed",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": content}]}],
            "usage": {"input_tokens": 20, "output_tokens": 20},
        }
        if args.planner:
            body = json.loads(_request.content)
            assert body["stream"] is True and body["text"] == {"format": {"type": "json_object"}}
            planner_calls.append(body["text"]["format"]["type"])
            event = {"type": "response.completed", "response": payload}
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                text="event: response.completed\ndata: " + json.dumps(event) + "\n\n")
        return httpx.Response(200, json=payload)
    gateway = Gateway(db, api_key="fixture", transport=httpx.MockTransport(response), configuration=settings)
    await Worker(db, data_dir=directory, configuration=settings, gateway=gateway).execute(args.run_id)
    async with db.session() as session:
        run = await session.get(ExecutionRun, args.run_id)
        assert run.status == ("failed" if args.planner == "invalid" else "succeeded"), run.error
    if args.planner:
        assert len(planner_calls) == (2 if args.planner == "invalid" else 1)
    if args.interactive:
        assert len(outbound) == 1
        audit = directory / "control" / f"interaction-fixture-{args.run_id}.json"
        audit.write_text(json.dumps(outbound[0], ensure_ascii=False, indent=2), encoding="utf-8")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
