"""Bounded, server-owned planning request contracts."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from src.projects.service import InputModel

Identifier = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=36)]
Key = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]
Goal = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=20_000)]


class PlanningStart(InputModel):
    expected_revision: int = Field(ge=0, strict=True)
    request_id: Key
    start_new_session: bool = Field(default=False, strict=True)


class PlanningNode(InputModel):
    client_key: Key
    node_id: Identifier | None = None
    title: Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)]
    objective: Goal
    knowledge_points: list[Annotated[str, StringConstraints(strict=True, max_length=1000)]] = Field(default_factory=list, max_length=100)


class PlanningEdge(InputModel):
    source_key: Key
    target_key: Key
    kind: Literal["contains", "prerequisite"]


class PlanningCandidate(InputModel):
    expected_revision: int = Field(ge=1, strict=True)
    source_candidate_version_id: Identifier | None = None
    request_id: Key
    goal: Goal
    nodes: list[PlanningNode] = Field(min_length=1, max_length=200)
    edges: list[PlanningEdge] = Field(default_factory=list, max_length=500)


class PlanningGenerate(InputModel):
    expected_revision: int = Field(ge=1, strict=True)
    candidate_version_id: Identifier | None = None
    feedback: Goal
    request_id: Key
    record_in_discussion: bool = Field(default=False, strict=True)
    expected_draft_revision: int | None = Field(default=None, ge=0, strict=True)


class PlanningDecision(InputModel):
    expected_revision: int = Field(ge=1, strict=True)
    candidate_version_id: Identifier
    expected_active_version_id: Identifier | None = None
    decision: Literal["confirm", "reject"]
