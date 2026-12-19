"""Exact targets and bounded locators. No copied draft or source body."""
from typing import Literal

from pydantic import Field, model_validator

from src.learning.activity_contracts import ActivityTarget, NodeTarget
from src.projects.service import InputModel


class SessionPosition(InputModel):
    id: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=1)


class ResumeSessions(InputModel):
    node: SessionPosition | None = None
    practice: SessionPosition | None = None
    discussion: SessionPosition | None = None


class ReadingLocator(InputModel):
    kind: Literal["source", "pdf_page", "docx_block", "pptx_slide", "xlsx_sheet", "text"]
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    parse_result_id: str | None = Field(default=None, min_length=1, max_length=36)
    page: int | None = Field(default=None, ge=1, le=100000)
    block_id: int | None = Field(default=None, ge=0, le=100000)
    slide: int | None = Field(default=None, ge=1, le=100000)
    sheet: str | None = Field(default=None, min_length=1, max_length=200)
    path: str | None = Field(default=None, min_length=1, max_length=1024)
    start_line: int | None = Field(default=None, ge=1, le=1000000)

    @model_validator(mode="after")
    def typed_position(self):
        if self.kind == "source":
            if any(getattr(self, name) is not None for name in ("page", "block_id", "slide", "sheet", "path", "start_line")):
                raise ValueError("Source-only positions contain no page or block.")
            return self
        field = {"pdf_page": "page", "docx_block": "block_id", "pptx_slide": "slide",
                 "xlsx_sheet": "sheet", "text": "path"}[self.kind]
        positions = ("page", "block_id", "slide", "sheet", "path")
        if getattr(self, field) is None or any(getattr(self, name) is not None for name in positions if name != field):
            raise ValueError("Locator fields must match the selected kind.")
        if self.kind != "text" and not self.parse_result_id:
            raise ValueError("Structured positions require the exact parse result.")
        if self.kind != "text" and self.start_line is not None:
            raise ValueError("Only text positions accept a line.")
        return self


class ResumePut(InputModel):
    target: ActivityTarget
    locator: "ReadingLocator | PracticeLocator | None" = None
    node_target: NodeTarget | None = None
    sessions: ResumeSessions = Field(default_factory=ResumeSessions)
    event: Literal["reading", "open"]
    request_id: str = Field(min_length=1, max_length=100)
    expected_revision: int = Field(ge=0)

    @model_validator(mode="after")
    def target_locator_pair(self):
        if self.locator:
            if self.target.kind == "practice" and self.locator.kind != "practice":
                raise ValueError("Practice requires a practice position.")
            if self.target.kind == "material" and self.locator.kind == "practice":
                raise ValueError("Reading requires a source position.")
            if self.target.kind not in {"practice", "material"}:
                raise ValueError("This target has no source locator.")
        return self


class PracticeLocator(InputModel):
    kind: Literal["practice"]
    workspace_revision: int = Field(ge=0)
    step_id: str | None = Field(default=None, max_length=100)
    file_id: str | None = Field(default=None, max_length=100)


ResumePut.model_rebuild()
