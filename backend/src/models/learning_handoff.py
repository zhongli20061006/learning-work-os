"""One explicit adoption of a generated handoff into a new discussion."""

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class LearningHandoffAdoption(Base):
    __tablename__ = "learning_handoff_adoption"
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("execution_run.id", ondelete="CASCADE"), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("session.id", ondelete="CASCADE"))
    sections: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("session_id", name="uq_learning_handoff_session"),)
