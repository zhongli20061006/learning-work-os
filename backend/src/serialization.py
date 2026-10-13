from sqlalchemy import inspect

from src.models import ExecutionRun, RunEvent
from src.security import redact_secrets, redact_text


def serialize(entity, *, exclude=()):
    value = {column.key: getattr(entity, column.key) for column in inspect(entity).mapper.column_attrs if column.key not in exclude}
    # Old persisted errors remain untouched; every response receives a safe copy.
    if isinstance(entity, ExecutionRun) and isinstance(value.get("error"), str):
        value["error"] = redact_text(value["error"])
    if isinstance(entity, RunEvent) and "payload" in value:
        value["payload"] = redact_secrets(value["payload"])
    return value
