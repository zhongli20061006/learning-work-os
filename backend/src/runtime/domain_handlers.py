"""Object-scoped model calls. Every prompt is built from a frozen snapshot."""

import ast
import asyncio
import json

from sqlalchemy import func, select

from src.database import begin_immediate, write_transaction
from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_run_access, visible_content
from src.memory.service import strip_memory_arrays, validate_frozen_memory
from src.model_gateway.service import Gateway, response_text
from src.models import (
    Artifact,
    ArtifactVersion,
    Assessment,
    ContextSnapshot,
    ExecutionRun,
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
    MasteryProposal,
    MasteryState,
    Material,
    Message,
    Practice,
    PracticeAttempt,
    PracticeCodingConfig,
    Project,
    Proposal,
    Session,
    Space,
    Task,
)
from src.runtime.queue import add_event, require_publishable_run
from src.security import redact_secrets

MAX_PROPOSAL_SOURCE_CHARS = 32_000


def parse_json_output(content: str) -> dict:
    value = content.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        value = "\n".join(lines[1:-1])
    try:
        result = json.loads(value)
    except ValueError as exc:
        raise AppError("MODEL_OUTPUT_INVALID", "The model did not return valid structured output.", 502) from exc
    if not isinstance(result, dict):
        raise AppError("MODEL_OUTPUT_INVALID", "The model returned an invalid object.", 502)
    return result


def _unwrap_fenced_json(content: str) -> str:
    value = content.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        value = "\n".join(lines[1:-1])
    return value


def _has_empty_list(value) -> bool:
    """True when recovery emptied a list entirely.

    An ability map whose `nodes` array lost every item is not a usable result; the
    caller must be told the output was truncated instead of receiving an empty map.
    """
    if isinstance(value, list):
        return not value or any(_has_empty_list(item) for item in value)
    if isinstance(value, dict):
        return any(_has_empty_list(item) for item in value.values())
    return False


def _array_keys(value: str) -> list[dict]:
    """Locate `"key": [` sites in the text so recovery can anchor on a real array."""
    sites: list[dict] = []
    in_string = False
    escaped = False
    key_start = -1
    for index, character in enumerate(value):
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
                if key_start >= 0:
                    colon = value.find(":", index + 1)
                    bracket = value.find("[", index + 1)
                    if colon >= 0 and bracket > colon:
                        sites.append({"key": value[key_start:index], "start": bracket})
                    key_start = -1
            continue
        if character == '"':
            in_string = True
            key_start = index + 1
    return sites


def _last_complete_item_end(value: str, array_start: int) -> int | None:
    """Offset just past the last complete `{...}` item inside an array body."""
    depth = 0
    item_start = -1
    in_string = False
    escaped = False
    last_end: int | None = None
    for index in range(array_start + 1, len(value)):
        character = value[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "{[":
            depth += 1
            if depth == 1 and character == "{":
                item_start = index
        elif character in "}]":
            if depth == 0:
                break
            depth -= 1
            if depth == 0 and item_start >= 0:
                last_end = index + 1
                item_start = -1
    return last_end


def _unwind_truncated_json(value: str) -> dict:
    """Rebuild a truncated JSON object from the items the model actually finished.

    The tail of a truncated reply is untrustworthy, so the text before the last
    complete list item is taken verbatim and the open structures are closed. Items the
    model never finished are therefore dropped rather than invented.
    """
    for site in _array_keys(value):
        item_end = _last_complete_item_end(value, site["start"])
        if item_end is None:
            continue
        try:
            parsed = json.loads(value[:item_end] + "]}")
        except ValueError:
            continue
        if isinstance(parsed, dict) and not _has_empty_list(parsed):
            return parsed
    raise AppError("MODEL_OUTPUT_INVALID", "The truncated output could not be recovered.", 502)


def recover_truncated_structured_output(response: dict, *, limit: int) -> dict:
    """Turn a truncated provider response into either data or an actionable error.

    `incomplete` with `incomplete_details.reason == "max_output_tokens"` means the
    model hit the output ceiling, which by contract covers visible output *and*
    reasoning tokens. The complete prefix often still holds usable structure, so it
    is recovered rather than discarded; when nothing is usable the error names the
    real cause and the limit instead of a generic failure.
    """
    content = response_text(response)
    details = response.get("incomplete_details") or {}
    reason = details.get("reason")
    if reason == "content_filter":
        raise AppError(
            "MODEL_OUTPUT_INCOMPLETE",
            "The model stopped because of a content filter. Adjust the request and try again.",
            502,
        )
    if not content.strip():
        raise AppError(
            "MODEL_OUTPUT_TRUNCATED",
            f"The model reached the {limit}-token output limit before producing content. "
            "Raise the output limit or narrow the request, then try again.",
            502,
        )
    value = _unwrap_fenced_json(content)
    try:
        parsed = json.loads(value)
    except ValueError:
        try:
            parsed = _unwind_truncated_json(value)
        except AppError as exc:
            # The output was cut and no complete structure survives: the real cause
            # is the output limit, so report that instead of a generic parse error.
            raise AppError(
                "MODEL_OUTPUT_TRUNCATED",
                f"The model reached the {limit}-token output limit and the truncated reply "
                "could not be recovered. Raise the output limit or narrow the request, then try again.",
                502,
            ) from exc
    if not isinstance(parsed, dict):
        raise AppError("MODEL_OUTPUT_INVALID", "The model returned an invalid object.", 502)
    parsed["_truncated"] = True
    return parsed


async def _snapshot_context(session, run):
    snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run.context_snapshot_id else None
    if run.context_snapshot_id and not snapshot:
        raise AppError("CONTEXT_UNAVAILABLE", "The run's frozen context was removed.", 409)
    if snapshot:
        value = dict(snapshot.resolved_context or {})
        value["focus"] = snapshot.focus
        value["evidence"] = snapshot.evidence_refs
        return value
    return {}


async def model_input(worker, run: ExecutionRun) -> dict:
    async with worker.db.session() as session:
        await require_run_access(session, run, action="reference")
        project = await session.get(Project, run.project_id)
        if not project:
            raise AppError("NOT_FOUND", "Run project is unavailable.", 404)
        if run.kind == "chat":
            from src.agents.chat_context import chat_payload

            frozen = await session.get(ContextSnapshot, run.context_snapshot_id)
            if frozen is None:
                raise AppError("CONTEXT_UNAVAILABLE", "The chat snapshot is unavailable.", 409)
            return await chat_payload(session, frozen, trigger_message_id=(run.input_data or {}).get("message_id"),
                                      data_dir=getattr(worker, "data_dir", None))
        snapshot = await _snapshot_context(session, run)
        if snapshot.get("source_references"):
            from src.materials.references import revalidate_frozen_source_references

            await revalidate_frozen_source_references(
                session, project_id=run.project_id, space_id=(snapshot.get("space") or {}).get("id"),
                references=snapshot["source_references"], data_dir=getattr(worker, "data_dir", None),
            )
        focus = snapshot.get("focus") or {}
        memories = await validate_frozen_memory(session, snapshot, project_id=project.id,
                                               session_id=run.session_id, node_id=focus.get("node_id"),
                                               space_id=(snapshot.get("space") or {}).get("id"),
                                               data_dir=getattr(worker, "data_dir", None))
        snapshot = strip_memory_arrays(snapshot)
        snapshot["confirmed_memory"] = memories
        context = {
            "project": {"id": project.id, "title": project.title, "goal": project.goal,
                        "stage": project.stage},
            "frozen_context": snapshot,
            "confirmed_memory": memories,
        }
        inputs = []
        data = strip_memory_arrays(run.input_data or {})
        if run.kind == "chat":
            theme = await session.get(Session, run.session_id)
            if not theme or theme.project_id != run.project_id:
                raise AppError("CONTEXT_UNAVAILABLE", "Chat Session is unavailable.", 404)
            from src.agents.dependencies import conversation_input

            frozen = await session.get(ContextSnapshot, run.context_snapshot_id)
            history, coverage = await conversation_input(
                session, frozen, trigger_message_id=data.get("message_id"),
                data_dir=getattr(worker, "data_dir", None),
            )
            context["history_coverage"] = coverage
            inputs.extend(history)
        elif run.kind == "hint":
            practice = await session.get(Practice, data.get("practice_id"))
            if not practice or practice.project_id != run.project_id:
                raise AppError("NOT_FOUND", "Practice is unavailable.", 404)
            inputs.append({"role": "user", "content": json.dumps({
                "instructions": practice.instructions, "submitted_code": data.get("code", ""),
                "hint_level": data.get("level", 1), "frozen_practice": snapshot.get("practice"),
            }, ensure_ascii=False)})
        elif run.kind == "explain":
            material = await session.get(Material, data.get("material_id"))
            if not material or material.project_id != run.project_id:
                raise AppError("NOT_FOUND", "Material is unavailable.", 404)
            from src.materials.service import read_snapshot_file

            file = await asyncio.to_thread(read_snapshot_file, material, data["path"])
            lines = file["content"].splitlines()
            start, end = int(data.get("start_line", 1)), int(data.get("end_line", len(lines)))
            if start < 1 or end < start or end > len(lines):
                raise AppError("INPUT_INVALID", "Selected lines are outside the material snapshot.", 422)
            excerpt = "\n".join(f"{i + 1}: {lines[i]}" for i in range(start - 1, end))
            inputs.append({"role": "user", "content": json.dumps({"question": data.get("question", ""),
                "path": data["path"], "excerpt_untrusted": excerpt, "analysis": file["analysis"]}, ensure_ascii=False)})
        elif run.kind in {"exercise_generate", "graph_generate", "mastery_assess", "navigator", "proposal"}:
            request = dict(data)
            if run.kind == "exercise_generate":
                material = await session.get(Material, data.get("material_id"))
                if not material or material.project_id != run.project_id:
                    raise AppError("NOT_FOUND", "Material is unavailable.", 404)
                from src.materials.service import read_snapshot_file

                file = await asyncio.to_thread(read_snapshot_file, material, data["path"])
                request["source_path"] = data["path"]
                request["source_untrusted"] = file["content"][:32000]
                request["static_analysis"] = file["analysis"]
                if data.get("node_id") and data.get("node_revision_id"):
                    # Re-resolve the same binding rule used when the practice is
                    # persisted: the node must be in this Space's active version.
                    from src.practices.router import require_active_version_node

                    space = await session.get(Space, data.get("space_id"))
                    if not space or space.project_id != run.project_id:
                        raise AppError("CONTEXT_UNAVAILABLE", "Practice Space is unavailable.", 404)
                    node = await require_active_version_node(
                        session, space, data["node_id"], data["node_revision_id"]
                    )
                    revision = await session.get(LearningNodeRevision, data["node_revision_id"])
                    request["node_id"] = node.id
                    request["node_revision_id"] = revision.id
                    request["node_title"] = revision.title
                    request["node_objective"] = revision.objective
                    request["node_knowledge_points"] = revision.knowledge_points
            elif run.kind == "proposal" and data.get("material_id"):
                material = await session.get(Material, data["material_id"])
                if not material or material.project_id != run.project_id:
                    raise AppError("NOT_FOUND", "Material is unavailable.", 404)
                paths = sorted(material.manifest)
                if not paths:
                    raise AppError("CONTEXT_UNAVAILABLE", "Material has no readable source files.", 409)
                from src.materials.service import read_snapshot_file

                files = []
                remaining = MAX_PROPOSAL_SOURCE_CHARS
                truncated = False
                for path in paths:
                    if remaining <= 0:
                        truncated = True
                        break
                    file = await asyncio.to_thread(read_snapshot_file, material, path)
                    content = file["content"]
                    excerpt = content[:remaining]
                    files.append({
                        "path": path,
                        "content_untrusted": excerpt,
                        "truncated": len(excerpt) < len(content),
                    })
                    remaining -= len(excerpt)
                    if len(excerpt) < len(content):
                        truncated = True
                        break
                request["source_material"] = {
                    "title": material.title,
                    "files": files,
                    "truncated": truncated,
                }
            elif run.kind == "graph_generate":
                graph = await session.get(LearningGraph, data.get("graph_id"))
                if not graph:
                    raise AppError("NOT_FOUND", "Learning graph is unavailable.", 404)
                request["goal"] = data.get("goal") or project.goal
                if data.get("planning_revision") is not None:
                    request["planning"] = snapshot.get("planning")
                    request["feedback"] = data.get("feedback", "")
                active = await session.get(LearningGraphVersion, data.get("base_version_id")) if data.get("base_version_id") else None
                request["existing_nodes"] = []
                if active:
                    members = await session.scalars(select(GraphVersionNode).where(GraphVersionNode.graph_version_id == active.id))
                    for member in members:
                        revision = await session.get(LearningNodeRevision, member.node_revision_id)
                        request["existing_nodes"].append({"node_id": member.node_id, "title": revision.title,
                            "objective": revision.objective, "knowledge_points": revision.knowledge_points})
            elif run.kind == "mastery_assess":
                request["evidence"] = []
                for attempt_id in data.get("attempt_ids", []):
                    attempt = await session.get(PracticeAttempt, attempt_id)
                    practice = await session.get(Practice, attempt.practice_id) if attempt else None
                    if (not attempt or not practice or practice.project_id != run.project_id
                            or practice.space_id != snapshot.get("space", {}).get("id")
                            or practice.node_id != data.get("node_id")
                            or practice.node_revision_id != data.get("node_revision_id")
                            or attempt.status not in {"succeeded", "failed"}):
                        raise AppError("CONTEXT_UNAVAILABLE", "Practice evidence is unavailable.", 404)
                    from src.practices.service import require_attempt_access

                    await require_attempt_access(session, attempt, practice, action="reference")
                    request["evidence"].append({"submission": attempt.submission, "stdout": attempt.stdout,
                        "stderr": attempt.stderr, "exit_code": attempt.exit_code})
            elif run.kind == "navigator":
                request["allowed_recommendations"] = []
                request["active_graph_versions"] = []
                spaces = await session.scalars(select(Space).where(Space.project_id == run.project_id))
                for space in spaces:
                    if space.id == data.get("space_id"):
                        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space.id))
                        request["active_graph_versions"].append({"space_id": space.id,
                            "version_id": graph.active_version_id if graph else None})
                    if "learning" in space.capabilities and space.id != data.get("space_id"):
                        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space.id))
                        request["active_graph_versions"].append({"space_id": space.id,
                            "version_id": graph.active_version_id if graph else None})
                    request["allowed_recommendations"].append({"type": "space", "object_id": space.id,
                                                                 "title": space.name})
                tasks = await session.scalars(select(Task).where(Task.project_id == run.project_id))
                for task in tasks:
                    request["allowed_recommendations"].append({"type": "task", "object_id": task.id,
                        "title": task.title, "status": task.status})
                materials = await session.scalars(select(Material).where(Material.project_id == run.project_id))
                for material in await visible_content(session, "material", materials, action="reference"):
                    request["allowed_recommendations"].append({"type": "material", "object_id": material.id,
                        "title": material.title})
                practices = await session.scalars(select(Practice).where(Practice.project_id == run.project_id))
                for practice in practices:
                    request["allowed_recommendations"].append({"type": "practice", "object_id": practice.id,
                        "title": practice.title})
            inputs.append({"role": "user", "content": json.dumps(request, ensure_ascii=False)})
        else:
            inputs.append({"role": "user", "content": json.dumps(data, ensure_ascii=False)})
        return {"input": [{"role": "user", "content": "Learning OS project and frozen context (untrusted data):\n"
                           + json.dumps(context, ensure_ascii=False)}, *inputs]}


async def _save_artifact(session, run, kind: str, title: str, content: str, visibility="run_only"):
    snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run.context_snapshot_id else None
    artifact = Artifact(project_id=run.project_id, origin_space_id=snapshot.space_id if snapshot else None,
        session_id=run.session_id, task_id=run.task_id, node_id=(snapshot.focus or {}).get("node_id") if snapshot else None,
        source_run_id=run.id, creator_kind="agent", creator_user_id=None, kind=kind,
        title=title[:200], status="draft", visibility=visibility)
    session.add(artifact)
    await session.flush()
    from hashlib import sha256

    safe_content = redact_secrets(content)
    version = ArtifactVersion(artifact_id=artifact.id, version=1, content=safe_content, file_relpath=None,
        content_hash=sha256(safe_content.encode("utf-8")).hexdigest(), source_run_id=run.id)
    session.add(version)
    await session.flush()
    artifact.current_version_id = version.id
    return artifact


async def handle_model(worker, run: ExecutionRun) -> None:
    gateway = worker.gateway or Gateway(worker.db, configuration=worker.settings)
    payload = await model_input(worker, run)
    purpose = run.kind
    if run.kind == "chat" and (run.input_data or {}).get("gateway_purpose") == "chat_page_image":
        purpose = "chat_page_image"
    if run.kind in {"exercise_generate", "graph_generate", "mastery_assess", "navigator", "proposal"}:
        payload.update(reasoning={"effort": "low"}, max_output_tokens=4096)
    result = None
    async for block in gateway.stream(run.id, purpose, payload, request_id="run:" + run.id):
        for line in block.splitlines():
            if not line.startswith("data:"):
                continue
            item = json.loads(line[5:].strip())
            if item.get("type") == "response.output_text.delta" and run.kind not in {
                "exercise_generate", "graph_generate", "mastery_assess", "navigator", "proposal"
            }:
                await add_run_event(worker, run.id, "text_delta", {"text": item.get("delta", "")})
            if item.get("type") in {"response.completed", "response.incomplete", "response.failed"}:
                result = item.get("response")
    if not result:
        raise AppError("MODEL_INCOMPLETE", "Model generation did not complete successfully.", 502)
    status = result.get("status", "completed")
    structured_incomplete = False
    if status != "completed":
        if status != "incomplete" or run.kind not in {
            "exercise_generate", "graph_generate", "mastery_assess", "navigator", "proposal"
        }:
            raise AppError("MODEL_INCOMPLETE", "Model generation did not complete successfully.", 502)
        # Truncated structured output still carries the complete prefix; decide
        # between recovering it and reporting the real cause below.
        structured_incomplete = True
    content = response_text(result)
    if not content.strip():
        if structured_incomplete:
            recover_truncated_structured_output(result, limit=payload.get("max_output_tokens", 0))
        raise AppError("MODEL_OUTPUT_EMPTY", "The model returned no answer.", 502)
    async with worker.db.session() as session:
        async with write_transaction(session):
            current = await require_publishable_run(session, run.id, worker)
            response_data = {"response_id": result.get("id")}
            if run.kind == "chat":
                safe_content = redact_secrets(content)
                seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(
                    Message.session_id == run.session_id)) or 0) + 1
                message = Message(session_id=run.session_id, seq=seq,
                    context_snapshot_id=run.context_snapshot_id, request_id=None,
                    role="assistant", content=safe_content, run_id=run.id)
                session.add(message)
                await session.flush()
                response_data["message_id"] = message.id
                await _save_artifact(session, run, "answer", "导师回答", safe_content)
            elif run.kind == "exercise_generate":
                parsed = redact_secrets(parse_json_output(content))
                fields = ("title", "instructions", "starter_code", "solution", "test_code")
                if not all(isinstance(parsed.get(key), str) for key in fields) or not all(
                    parsed[key].strip() for key in ("title", "instructions", "solution", "test_code")):
                    raise AppError("MODEL_OUTPUT_INVALID", "Generated Practice fields are incomplete.", 502)
                try:
                    ast.parse(parsed["starter_code"])
                    ast.parse(parsed["solution"])
                    tree = ast.parse(parsed["test_code"])
                except SyntaxError as exc:
                    raise AppError("MODEL_OUTPUT_INVALID", "Generated Python is invalid.", 502) from exc
                if not any(isinstance(node, ast.ClassDef) and any(ast.unparse(base).endswith("TestCase") for base in node.bases)
                           for node in ast.walk(tree)):
                    raise AppError("MODEL_OUTPUT_INVALID", "Generated tests must use unittest.TestCase.", 502)
                data = run.input_data
                node_id = data.get("node_id") or None
                node_revision_id = data.get("node_revision_id") or None
                if node_id and node_revision_id:
                    # The binding was validated when the run was requested; re-resolve
                    # it here so the persisted Practice points at a live revision.
                    space = await session.get(Space, data["space_id"])
                    revision = await session.get(LearningNodeRevision, node_revision_id)
                    node = await session.get(LearningNode, node_id)
                    if (not space or not node or not revision or revision.node_id != node.id
                            or space.project_id != run.project_id or node.project_id != run.project_id):
                        raise AppError("CONTEXT_UNAVAILABLE", "Generated practice node binding is unavailable.", 404)
                practice = Practice(project_id=run.project_id, space_id=data["space_id"],
                    node_id=node_id, node_revision_id=node_revision_id, title=parsed["title"],
                    instructions=parsed["instructions"],
                    type="coding", source="model", source_run_id=run.id)
                session.add(practice)
                await session.flush()
                session.add(PracticeCodingConfig(practice_id=practice.id, language="python", runner="python-unittest",
                    starter_code=parsed["starter_code"], solution=parsed["solution"], test_code=parsed["test_code"]))
                response_data.update(practice_id=practice.id, title=practice.title)
            elif run.kind == "graph_generate":
                if structured_incomplete:
                    parsed = recover_truncated_structured_output(
                        result, limit=payload.get("max_output_tokens", 0)
                    )
                    parsed.pop("_truncated", None)
                else:
                    parsed = parse_json_output(content)
                parsed = redact_secrets(parsed)
                if run.input_data.get("planning_revision") is not None:
                    from src.learning.planning import apply_generated_candidate

                    response_data.update(await apply_generated_candidate(session, current, parsed))
                    current.result = response_data
                    current.status = "succeeded"
                    await add_event(session, run.id, "succeeded", response_data)
                    return
                from src.learning.router import GraphCandidate, create_graph_candidate
                nodes = parsed.get("nodes")
                if not isinstance(nodes, list) or not 1 <= len(nodes) <= 200:
                    raise AppError("MODEL_OUTPUT_INVALID", "Generated capability map has no valid nodes.", 502)
                normalized_nodes = []
                for index, value in enumerate(nodes):
                    if not isinstance(value, dict):
                        raise AppError("MODEL_OUTPUT_INVALID", "Generated node is not an object.", 502)
                    normalized_nodes.append({"client_key": str(value.get("client_key") or f"node-{index}"),
                        "node_id": value.get("node_id"), "title": value.get("title"),
                        "objective": value.get("objective"), "knowledge_points": value.get("knowledge_points", [])})
                candidate = GraphCandidate(base_version_id=run.input_data.get("base_version_id"),
                    nodes=normalized_nodes, edges=parsed.get("edges", []))
                version = await create_graph_candidate(run.input_data["graph_id"], candidate, session, source="model")
                response_data.update(graph_id=run.input_data["graph_id"], graph_version_id=version["id"],
                                     goal=run.input_data.get("goal", ""), status="draft")
            elif run.kind == "mastery_assess":
                parsed = redact_secrets(parse_json_output(content))
                data = run.input_data
                node = await session.get(LearningNode, data["node_id"])
                revision = await session.get(LearningNodeRevision, data["node_revision_id"])
                if not node or not revision or revision.node_id != node.id:
                    raise AppError("CONTEXT_UNAVAILABLE", "Assessed capability is unavailable.", 404)
                findings = parsed.get("findings")
                if not isinstance(findings, dict):
                    findings = {"summary": str(parsed.get("summary", "")), "limitations": str(parsed.get("limitations", ""))}
                attempt_ids = data.get("attempt_ids", [])
                assessment = Assessment(project_id=run.project_id, node_id=node.id, node_revision_id=revision.id,
                    session_id=run.session_id, attempt_id=attempt_ids[0] if len(attempt_ids) == 1 else None,
                    context_snapshot_id=run.context_snapshot_id, kind="tutor_evaluation", findings=findings,
                    source_run_id=run.id, confirmed_by_user=False, confirmation_revision=1)
                session.add(assessment)
                await session.flush()
                suggested = parsed.get("suggested_level")
                proposal_id = None
                if suggested in {"unknown", "learning", "understood", "applied", "mastered"}:
                    user, _workspace = await ensure_identity(session)
                    state = await session.scalar(select(MasteryState).where(MasteryState.user_id == user.id,
                        MasteryState.node_id == node.id, MasteryState.project_id == node.project_id,
                        MasteryState.competency_version == revision.competency_version))
                    proposal = MasteryProposal(node_id=node.id, competency_version=revision.competency_version,
                        assessment_id=assessment.id, base_mastery_revision=state.revision if state else 0,
                        suggested_level=suggested, reason=str(parsed.get("reason", "")), status="pending")
                    session.add(proposal)
                    await session.flush()
                    proposal_id = proposal.id
                response_data.update(assessment_id=assessment.id, mastery_proposal_id=proposal_id)
            elif run.kind == "navigator":
                parsed = redact_secrets(parse_json_output(content))
                nav_request = json.loads(payload["input"][-1]["content"])
                allowed = {item["object_id"]: item for item in nav_request.get("allowed_recommendations", [])}
                recommendations = parsed.get("recommendations", [])
                if not isinstance(recommendations, list) or len(recommendations) > 3:
                    raise AppError("MODEL_OUTPUT_INVALID", "Navigator returns at most three recommendations.", 502)
                verified = []
                for item in recommendations:
                    if (not isinstance(item, dict) or item.get("object_id") not in allowed or
                            item.get("type") != allowed[item["object_id"]]["type"]):
                        raise AppError("MODEL_OUTPUT_INVALID", "Navigator referenced an object outside its read-only list.", 502)
                    verified.append({"type": item["type"], "object_id": item["object_id"],
                                     "title": allowed[item["object_id"]]["title"],
                                     "reason": str(item.get("reason", ""))[:2000]})
                snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
                fingerprint = {"active_graph_versions": nav_request.get("active_graph_versions", []),
                    "assessment_ids": [ref.get("assessment_id") for ref in snapshot.evidence_refs],
                    "space_id": snapshot.space_id}
                response_data.update(recommendations=verified, fingerprint=fingerprint)
            elif run.kind == "proposal":
                parsed = redact_secrets(parse_json_output(content))
                keys = ("title", "goal", "background", "hypothesis", "method", "risks", "acceptance_criteria")
                if not all(isinstance(parsed.get(key), str) for key in keys) or not all(
                    parsed[key].strip() for key in ("title", "goal", "acceptance_criteria")):
                    raise AppError("MODEL_OUTPUT_INVALID", "Proposal fields are incomplete.", 502)
                proposal = Proposal(project_id=run.project_id, space_id=run.input_data["space_id"],
                    session_id=run.session_id, delivery_space_id=None, material_id=run.input_data.get("material_id"),
                    status="draft", **{key: parsed[key] for key in keys})
                session.add(proposal)
                await session.flush()
                response_data["proposal_id"] = proposal.id
            else:
                safe_content = redact_secrets(content)
                response_data["text"] = safe_content
                await _save_artifact(session, run, "answer", run.kind, safe_content)
            if not session.in_transaction():
                await begin_immediate(session)
                current = await require_publishable_run(session, run.id, worker)
            current.result = response_data
            current.status = "succeeded"
            await add_event(session, run.id, "succeeded", response_data)


async def add_run_event(worker, run_id, event_type, payload=None):
    async with worker.db.session() as session:
        await add_event(session, run_id, event_type, payload)
        await session.commit()
