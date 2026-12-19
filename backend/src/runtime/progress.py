"""Small, non-sensitive progress facts projected from persisted RunEvents."""

from sqlalchemy import select

from src.models import RunEvent


async def attach_chat_progress(session, serialized_runs: list[dict]) -> list[dict]:
    """Add only the existence of a real text delta; never return its payload."""
    chat_ids = [
        run["id"]
        for run in serialized_runs
        if run.get("kind") == "chat" and isinstance(run.get("id"), str)
    ]
    generated_ids: set[str] = set()
    if chat_ids:
        generated_ids = set(
            await session.scalars(
                select(RunEvent.run_id)
                .where(RunEvent.run_id.in_(chat_ids), RunEvent.type == "text_delta")
                .distinct()
            )
        )
    for run in serialized_runs:
        if run.get("kind") == "chat" and isinstance(run.get("id"), str):
            run["progress"] = {"generation_started": run["id"] in generated_ids}
    return serialized_runs
