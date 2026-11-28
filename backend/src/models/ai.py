from sqlalchemy import JSON, CheckConstraint, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity


class AgentDefinition(Entity, Base):
    __tablename__ = "agent_definition"
    role: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    context_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    tool_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    prompt_purposes: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="active")
    __table_args__ = (
        UniqueConstraint("role", "version", name="uq_agent_role_version"),
        CheckConstraint("role IN ('tutor','coder','navigator')", name="role"),
        CheckConstraint("status IN ('active','retired')", name="status"),
    )


class ProviderConfig(Entity, Base):
    __tablename__ = "provider_config"
    provider: Mapped[str] = mapped_column(String, unique=True, default="deepseek")
    model: Mapped[str] = mapped_column(String, default="deepseek-flash")
    daily_token_limit: Mapped[int] = mapped_column(Integer, default=1000000)
    run_token_limit: Mapped[int] = mapped_column(Integer, default=100000)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    daily_page_image_token_limit: Mapped[int] = mapped_column(Integer, default=1000000)
    daily_page_image_call_limit: Mapped[int] = mapped_column(Integer, default=300)
    input_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    cached_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_date: Mapped[str | None] = mapped_column(String, nullable=True)


class PromptVersion(Entity, Base):
    __tablename__ = "prompt_version"
    purpose: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("purpose", "version"),)


class UsageRecord(Entity, Base):
    __tablename__ = "usage_record"
    request_id: Mapped[str] = mapped_column(String, unique=True)
    project_id: Mapped[str] = mapped_column(String, index=True)
    run_id: Mapped[str] = mapped_column(String, index=True)
    purpose: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="reserved")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_date: Mapped[str | None] = mapped_column(String, nullable=True)
    price_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    request_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    response_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    prompt_version_id: Mapped[str | None] = mapped_column(String, nullable=True)


class Budget(Entity, Base):
    __tablename__ = "budget"
    day: Mapped[str] = mapped_column(String, unique=True)
    used_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)


class PageImageBudget(Entity, Base):
    __tablename__ = "page_image_budget"
    day: Mapped[str] = mapped_column(String, unique=True)
    used_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    used_calls: Mapped[int] = mapped_column(Integer, default=0)
    reserved_calls: Mapped[int] = mapped_column(Integer, default=0)
