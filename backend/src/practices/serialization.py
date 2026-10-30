from sqlalchemy import select

from src.models import (
    ContextSnapshot,
    ExecutionRun,
    Practice,
    PracticeCodingConfig,
    PracticeInteractionConfig,
)
from src.serialization import serialize


async def serialize_public_practices(session, practices: list[Practice]) -> list[dict]:
    if not practices:
        return []
    configs = await session.scalars(
        select(PracticeCodingConfig).where(
            PracticeCodingConfig.practice_id.in_([practice.id for practice in practices])
        )
    )
    configs_by_practice = {config.practice_id: config for config in configs}
    result = []
    for practice in practices:
        item = serialize(practice)
        interaction = await session.get(PracticeInteractionConfig, practice.id)
        item["interaction_config"] = {"schema_version": interaction.schema_version} if interaction else None
        item["node_focus"] = None
        source = await session.get(ExecutionRun, practice.source_run_id) if practice.source_run_id else None
        snapshot = await session.get(ContextSnapshot, source.context_snapshot_id) if source and source.context_snapshot_id else None
        focus = snapshot.focus if snapshot else {}
        if (source and snapshot and source.project_id == practice.project_id
                and snapshot.project_id == practice.project_id and snapshot.space_id == practice.space_id
                and focus.get("kind") == "node" and focus.get("graph_version_id")
                and focus.get("node_id") == practice.node_id
                and focus.get("node_revision_id") == practice.node_revision_id):
            item["node_focus"] = {key: focus[key] for key in (
                "kind", "graph_version_id", "node_id", "node_revision_id")}
        config = configs_by_practice.get(practice.id)
        item["coding_config"] = (
            {
                "language": config.language,
                "runner": config.runner,
                "starter_code": config.starter_code,
            }
            if config
            else None
        )
        result.append(item)
    return result


async def serialize_public_practice(session, practice: Practice) -> dict:
    return (await serialize_public_practices(session, [practice]))[0]
