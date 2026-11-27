from sqlalchemy import inspect

from src.models import ExecutionRun, RunEvent, Session
from src.security import redact_secrets, redact_text


def normalize_focus(focus: dict) -> dict:
    """Expose one discriminator without rewriting saved focus or historical markers."""
    value = dict(focus)
    kind = value.get("kind") or value.get("type")
    if kind is not None:
        value["kind"] = kind
    value.pop("type", None)
    return value


def serialize(entity, *, exclude=()):
    value = {column.key: getattr(entity, column.key) for column in inspect(entity).mapper.column_attrs if column.key not in exclude}
    if isinstance(entity, Session) and isinstance(value.get("current_focus"), dict):
        value["current_focus"] = normalize_focus(value["current_focus"])
    # Old persisted errors remain untouched; every response receives a safe copy.
    if isinstance(entity, ExecutionRun) and isinstance(value.get("error"), str):
        value["error"] = redact_text(value["error"])
    if isinstance(entity, ExecutionRun) and entity.kind == "learning_handoff" and "result" in value:
        # The handoff endpoint verifies the exact selected sources before exposing the summary.
        value["result"] = {}
    if isinstance(entity, RunEvent) and "payload" in value:
        value["payload"] = redact_secrets(value["payload"])
    return value
