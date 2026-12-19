"""Memory writes carry explicit identity, idempotency and optimistic versions."""

from typing import Annotated, Literal

from pydantic import Field, StrictInt, model_validator

from src.projects.service import InputModel, Text

RequestId = Annotated[str, Field(min_length=1, max_length=100)]
Revision = Annotated[StrictInt, Field(ge=1)]


class CandidateCreate(InputModel):
    layer: Literal["personal", "project", "session", "learning"]
    content: Text
    request_id: RequestId
    source: str = Field(default="user", max_length=10_000)
    context_space_id: str | None = Field(default=None, min_length=1, max_length=36)
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    node_id: str | None = Field(default=None, min_length=1, max_length=36)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def scope_fields(self):
        if self.context_space_id and self.layer != "project":
            raise ValueError("Only project-layer topic memory can name a context Space.")
        if (self.session_id is not None) != (self.layer == "session"):
            raise ValueError("Session memory requires exactly its Session identity.")
        if (self.node_id is not None) != (self.layer == "learning"):
            raise ValueError("Learning memory requires exactly its node identity.")
        return self


class Decision(InputModel):
    decision: Literal["confirm", "reject"]
    expected_revision: Revision
    request_id: RequestId


class MemoryPatch(InputModel):
    content: Text
    expected_revision: Revision
    request_id: RequestId


class MemoryConfirmation(InputModel):
    source_message_id: str | None = Field(default=None, min_length=1, max_length=36)
    content: Text
    scope: Literal["topic", "personal"]
    expected_session_revision: Revision
    request_id: RequestId
