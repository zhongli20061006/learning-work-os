"""User selections and evidence-backed handoff sections."""

from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from src.projects.service import InputModel

Identity = Annotated[str, StringConstraints(min_length=1, max_length=36)]
SourceKey = Annotated[str, StringConstraints(min_length=1, max_length=160)]


class HandoffFinding(InputModel):
    text: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    source_refs: list[SourceKey] = Field(min_length=1, max_length=8)


class HandoffSections(InputModel):
    observed_actions: list[HandoffFinding] = Field(max_length=6)
    supported_findings: list[HandoffFinding] = Field(max_length=6)
    unresolved_questions: list[HandoffFinding] = Field(max_length=6)
    relevant_foundations: list[HandoffFinding] = Field(max_length=6)
    suggested_first_check: list[HandoffFinding] = Field(max_length=3)

    @model_validator(mode="after")
    def nonempty_bounded_sections(self):
        count = sum(len(values) for values in self.__dict__.values())
        if not 1 <= count <= 18:
            raise ValueError("The summary must contain 1–18 findings.")
        return self


class HandoffAdopt(InputModel):
    run_id: Identity
    sections: HandoffSections
