"""Bounded, inert interaction data. Never executable expressions or filesystem paths."""
from typing import Any, Literal

from pydantic import Field, StrictInt, model_validator

from src.materials.references import SourceReferenceInput
from src.projects.service import InputModel


class Choice(InputModel):
    id: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=2000)


class Step(InputModel):
    id: str = Field(min_length=1, max_length=100)
    kind: Literal["choice_prediction", "step_lab", "code_task"]
    prompt: str = Field(min_length=1, max_length=10000)
    choices: list[Choice] = Field(default_factory=list, max_length=20)
    file_ids: list[str] = Field(default_factory=list, max_length=10)


class PracticeFile(InputModel):
    id: str = Field(min_length=1, max_length=100)
    path: str = Field(min_length=1, max_length=200)
    language: str = Field(default="plaintext", max_length=40)
    starter_text: str = Field(default="", max_length=32000)

    @model_validator(mode="after")
    def inert_path(self):
        normalized = self.path.replace("\\", "/")
        if normalized.startswith("/") or ":" in normalized or any(p in {"", ".", ".."} for p in normalized.split("/")):
            raise ValueError("File paths are bounded relative labels")
        self.path = normalized
        return self


class Definition(InputModel):
    steps: list[Step] = Field(min_length=1, max_length=20)
    files: list[PracticeFile] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def relationships(self):
        def unique(values):
            if len(values) != len(set(values)):
                raise ValueError("IDs and paths must be unique")
        unique([s.id for s in self.steps])
        unique([f.id for f in self.files])
        unique([f.path.casefold() for f in self.files])
        ids = {f.id for f in self.files}
        if sum(len(f.starter_text) for f in self.files) > 100000:
            raise ValueError("Total file size exceeds limit")
        for step in self.steps:
            unique([c.id for c in step.choices])
            unique(step.file_ids)
            if not set(step.file_ids) <= ids or (step.kind == "code_task" and not step.file_ids):
                raise ValueError("Step refers to invalid files")
            if step.kind in {"choice_prediction", "step_lab"} and not step.choices:
                raise ValueError("Choice and lab steps require explicit options")
        return self


class GradingRule(InputModel):
    answer: str | list[str] | None = None
    required_fragments: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def bounded(self):
        values = ([self.answer] if isinstance(self.answer, str) else self.answer or []) + self.required_fragments
        if len(values) > 40 or any(not isinstance(v, str) or not v or len(v) > 2000 for v in values):
            raise ValueError("Invalid grading rule")
        return self


class InteractionConfig(InputModel):
    schema_version: Literal[1] = 1
    definition: Definition
    grading: dict[str, GradingRule]

    @model_validator(mode="after")
    def valid_grading(self):
        if set(self.grading) != {s.id for s in self.definition.steps}:
            raise ValueError("Every step needs its own rule")
        for step in self.definition.steps:
            rule = self.grading[step.id]
            if step.kind == "code_task":
                if not rule.required_fragments or rule.answer is not None:
                    raise ValueError("Code tasks use inert fragment checks")
            else:
                answers = [rule.answer] if isinstance(rule.answer, str) else rule.answer or []
                if not answers or not set(answers) <= {c.id for c in step.choices} or rule.required_fragments:
                    raise ValueError("Choice answers must refer to defined options")
                if step.kind == "choice_prediction" and not isinstance(rule.answer, str):
                    raise ValueError("A prediction requires exactly one option ID")
                if step.kind == "step_lab" and (not isinstance(rule.answer, list) or len(answers) != len(set(answers))):
                    raise ValueError("A lab rule requires unique option IDs")
        return self


class WorkspaceState(InputModel):
    active_step_id: str | None = None
    responses: dict[str, Any] = Field(default_factory=dict, max_length=20)
    files: dict[str, str] = Field(default_factory=dict, max_length=10)


class SaveWorkspace(InputModel):
    resume_file_id: str | None = Field(default=None, min_length=1, max_length=100)
    expected_revision: StrictInt = Field(ge=0)
    state: WorkspaceState


class CheckStep(InputModel):
    expected_revision: StrictInt = Field(ge=0)
    step_id: str = Field(min_length=1, max_length=100)
    response: str | list[str] = Field(max_length=100009)
    request_id: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def bounded_options(self):
        if isinstance(self.response, list) and (len(self.response) > 20 or any(len(v) > 100 for v in self.response)):
            raise ValueError("Responses must be bounded option IDs")
        return self


class AssistInput(InputModel):
    expected_revision: StrictInt = Field(ge=0)
    step_id: str = Field(min_length=1, max_length=100)
    action: Literal["explain", "hint", "suggest_change"]
    file_id: str | None = Field(default=None, max_length=100)
    selected_text: str = Field(default="", max_length=10000)
    question: str = Field(default="", max_length=5000)
    request_id: str = Field(min_length=1, max_length=100)
    session_id: str | None = None
    expected_session_revision: StrictInt | None = Field(default=None, ge=1)
    expected_activity_revision: StrictInt | None = Field(default=None, ge=0)
    expected_draft_revision: StrictInt | None = Field(default=None, ge=0)
    expected_references_revision: StrictInt | None = Field(default=None, ge=0)
    source_references: list[SourceReferenceInput] | None = Field(default=None, max_length=8)
    reference_plan_token: str | None = Field(default=None, max_length=64)
    selected_reference_keys: list[str] | None = Field(default=None, max_length=10_000)
    reference_policy_revision: StrictInt | None = Field(default=None, ge=0)


class Change(InputModel):
    file_id: str = Field(min_length=1, max_length=100)
    text: str = Field(max_length=32000)


class AssistResult(InputModel):
    message: str = Field(min_length=1, max_length=20000)
    changes: list[Change] = Field(default_factory=list, max_length=10)


class EditDecision(InputModel):
    expected_revision: StrictInt = Field(ge=0)
    decision: Literal["accept", "reject"]
    request_id: str = Field(min_length=1, max_length=100)
