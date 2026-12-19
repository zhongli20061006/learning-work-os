from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class Session(ProjectEntity, Base):
    __tablename__ = "session"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    learning_activity_id: Mapped[str | None] = mapped_column(
        ForeignKey("learning_activity.id", ondelete="CASCADE"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String, default="active")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    current_focus: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (
        UniqueConstraint("id", "learning_activity_id", name="uq_session_learning_activity"),
        CheckConstraint("status IN ('active','paused','completed')", name="status"),
        CheckConstraint("revision >= 1", name="revision"),
    )


class ContextSnapshot(ProjectEntity, Base):
    __tablename__ = "context_snapshot"
    scope: Mapped[str] = mapped_column(String)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), nullable=True, index=True)
    focus: Mapped[dict] = mapped_column(JSON, default=dict)
    resolved_context: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String, default="user_action")
    __table_args__ = (CheckConstraint(
        "(scope='project' AND space_id IS NULL AND session_id IS NULL) OR "
        "(scope='space' AND space_id IS NOT NULL AND session_id IS NULL) OR "
        "(scope='session' AND space_id IS NOT NULL AND session_id IS NOT NULL)", name="scope_bindings"),)


class Message(Entity, Base):
    __tablename__ = "message"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    legacy_conversation_id: Mapped[str | None] = mapped_column(String, nullable=True)
    seq: Mapped[int] = mapped_column(Integer)
    context_snapshot_id: Mapped[str] = mapped_column(ForeignKey("context_snapshot.id"), index=True)
    request_id: Mapped[str | None] = mapped_column(String, nullable=True)
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        UniqueConstraint("session_id", "seq", name="uq_message_session_seq"),
        UniqueConstraint("session_id", "request_id", name="uq_message_session_request"),
        CheckConstraint("seq >= 1", name="seq"),
        CheckConstraint("role IN ('user','assistant','system')", name="role"),
    )


class SessionDraft(Entity, Base):
    __tablename__ = "session_draft"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String)
    target_id: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (
        UniqueConstraint("session_id", "kind", "target_id", name="uq_session_draft_target"),
        CheckConstraint("kind IN ('message_composer','practice_code')", name="kind"),
        CheckConstraint("revision >= 1", name="revision"),
    )


class SessionEvidence(Entity, Base):
    __tablename__ = "session_evidence"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("session_id", "assessment_id", name="uq_session_evidence_pair"),)
