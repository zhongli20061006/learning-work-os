"""Bounded user choices, without accepting server identity or state fields."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from src.learning.handoff_contracts import HandoffAdopt
from src.projects.service import InputModel, Title


class TargetBase(InputModel):
    space_id: str | None = Field(default=None, min_length=1, max_length=36)


class NodeTarget(TargetBase):
    kind: Literal["node"]
    graph_version_id: str = Field(min_length=1, max_length=36)
    node_id: str = Field(min_length=1, max_length=36)
    node_revision_id: str = Field(min_length=1, max_length=36)


class PracticeTarget(TargetBase):
    kind: Literal["practice"]
    practice_id: str = Field(min_length=1, max_length=36)


class MaterialTarget(TargetBase):
    kind: Literal["material"]
    material_id: str = Field(min_length=1, max_length=36)


class ExplorationTarget(TargetBase):
    kind: Literal["exploration"]
    exploration_id: str | None = Field(default=None, min_length=36, max_length=36)
    title: Title | None = None

    @model_validator(mode="after")
    def identity_or_title(self):
        if not self.exploration_id and not self.title:
            raise ValueError("Explicit exploration title or identity is required.")
        return self


ActivityTarget = Annotated[NodeTarget | PracticeTarget | MaterialTarget | ExplorationTarget, Field(discriminator="kind")]


class ActivitySessionInput(InputModel):
    target: ActivityTarget
    mode: Literal["reuse_or_start", "new_round", "select_existing", "continue_existing"]
    request_id: str = Field(min_length=1, max_length=100)
    expected_activity_revision: int = Field(ge=0)
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    expected_session_revision: int | None = Field(default=None, ge=1)
    handoff: HandoffAdopt | None = None

    @model_validator(mode="after")
    def explicit_selection(self):
        if self.handoff and (self.mode != "new_round" or self.target.kind != "node"):
            raise ValueError("A handoff can be adopted only when opening a new node discussion.")
        if self.mode in {"select_existing", "continue_existing"}:
            if not self.session_id or self.expected_session_revision is None:
                raise ValueError("Selecting a discussion requires its identity and revision.")
        elif self.session_id is not None or self.expected_session_revision is not None:
            raise ValueError("Session identity is only accepted for an explicit selection.")
        return self
