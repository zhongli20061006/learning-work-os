"""Session-local inheritance policy and immutable idempotency receipts."""

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity


class SessionReferenceState(Entity, Base):
    __tablename__ = "session_reference_state"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), unique=True, index=True)
    suppressed_keys: Mapped[list] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (CheckConstraint("revision >= 1", name="revision"),)


class SessionReferencePolicyReceipt(Entity, Base):
    __tablename__ = "session_reference_policy_receipt"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[str] = mapped_column(String(100))
    signature: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("session_id", "request_id", name="uq_reference_policy_request"),)
