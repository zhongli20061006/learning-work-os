from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class LearningGraph(Entity, Base):
    __tablename__ = "learning_graph"
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), unique=True, nullable=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    origin: Mapped[str] = mapped_column(String(20), default="unknown")
    active_version_id: Mapped[str | None] = mapped_column(ForeignKey("learning_graph_version.id", use_alter=True), nullable=True)
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 200 AND length(trim(title)) >= 1", name="title"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint("origin IN ('learning','unknown')", name="origin"),
    )


class LearningGraphAssociation(Entity, Base):
    __tablename__ = "learning_graph_association"
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), nullable=True, index=True)
    __table_args__ = (
        CheckConstraint(
            "(project_id IS NOT NULL AND space_id IS NULL) OR "
            "(project_id IS NULL AND space_id IS NOT NULL)",
            name="target",
        ),
        UniqueConstraint("graph_id", "project_id", name="uq_learning_association_graph_project"),
        UniqueConstraint("graph_id", "space_id", name="uq_learning_association_graph_space"),
    )


class LearningGraphVersion(Entity, Base):
    __tablename__ = "learning_graph_version"
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="draft")
    source: Mapped[str] = mapped_column(String, default="manual")
    base_version_id: Mapped[str | None] = mapped_column(ForeignKey("learning_graph_version.id"), nullable=True)
    goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (
        UniqueConstraint("graph_id", "version", name="uq_graph_version_number"),
        CheckConstraint("status IN ('draft','confirmed','rejected')", name="status"),
        CheckConstraint("version >= 1", name="version"),
    )


class LearningPlanWorkspace(Base):
    __tablename__ = "learning_plan_workspace"
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id"), unique=True)
    candidate_version_id: Mapped[str | None] = mapped_column(ForeignKey("learning_graph_version.id"), nullable=True)
    base_active_version_id: Mapped[str | None] = mapped_column(ForeignKey("learning_graph_version.id"), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (CheckConstraint("revision >= 1", name="revision"),)


class LearningPlanSession(Base):
    __tablename__ = "learning_plan_session"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), primary_key=True)
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), index=True)
    started_from_version_id: Mapped[str | None] = mapped_column(ForeignKey("learning_graph_version.id"), nullable=True)


class LearningPlanRequest(Entity, Base):
    """Idempotency/provenance receipts, containing hashes and IDs, never graph copies."""
    __tablename__ = "learning_plan_request"
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id"))
    operation: Mapped[str] = mapped_column(String(20))
    request_id: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    result_refs: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("graph_id", "operation", "request_id", name="uq_plan_request"),)


class LearningNode(ProjectEntity, Base):
    __tablename__ = "learning_node"
    graph_id: Mapped[str] = mapped_column(ForeignKey("learning_graph.id", ondelete="CASCADE"), index=True)


class LearningNodeResource(Entity, Base):
    """A user-selected web reference attached to a stable learning node."""

    __tablename__ = "learning_node_resource"
    node_id: Mapped[str] = mapped_column(ForeignKey("learning_node.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(2048))
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    __table_args__ = (
        UniqueConstraint("node_id", "url", name="uq_learning_node_resource_url"),
        CheckConstraint("length(trim(title)) BETWEEN 1 AND 200", name="title"),
        CheckConstraint("length(trim(url)) BETWEEN 1 AND 2048", name="url"),
        CheckConstraint("revision >= 1", name="revision"),
        Index("ix_learning_node_resource_node_created", "node_id", "created_at"),
    )


class LearningNodeRevision(Entity, Base):
    __tablename__ = "learning_node_revision"
    node_id: Mapped[str] = mapped_column(ForeignKey("learning_node.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    competency_version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(Text)
    knowledge_points: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (
        UniqueConstraint("node_id", "revision", name="uq_node_revision_number"),
        UniqueConstraint("id", "node_id", name="uq_node_revision_identity"),
        CheckConstraint("revision >= 1 AND competency_version >= 1", name="positive_versions"),
    )


class GraphVersionNode(Entity, Base):
    __tablename__ = "graph_version_node"
    graph_version_id: Mapped[str] = mapped_column(ForeignKey("learning_graph_version.id", ondelete="CASCADE"), index=True)
    node_id: Mapped[str] = mapped_column(ForeignKey("learning_node.id", ondelete="CASCADE"), index=True)
    node_revision_id: Mapped[str] = mapped_column(String)
    position: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        UniqueConstraint("graph_version_id", "node_id", name="uq_graph_version_member"),
        ForeignKeyConstraint(["node_revision_id", "node_id"], ["learning_node_revision.id", "learning_node_revision.node_id"], name="fk_graph_member_revision_identity", ondelete="CASCADE"),
        CheckConstraint("position >= 0", name="position"),
    )


class GraphEdge(Entity, Base):
    __tablename__ = "graph_edge"
    graph_version_id: Mapped[str] = mapped_column(ForeignKey("learning_graph_version.id", ondelete="CASCADE"), index=True)
    source_node_id: Mapped[str] = mapped_column(String)
    target_node_id: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    __table_args__ = (
        UniqueConstraint("graph_version_id", "source_node_id", "target_node_id", "kind", name="uq_graph_edge_identity"),
        ForeignKeyConstraint(["graph_version_id", "source_node_id"], ["graph_version_node.graph_version_id", "graph_version_node.node_id"], name="fk_graph_edge_source_member", ondelete="CASCADE"),
        ForeignKeyConstraint(["graph_version_id", "target_node_id"], ["graph_version_node.graph_version_id", "graph_version_node.node_id"], name="fk_graph_edge_target_member", ondelete="CASCADE"),
        CheckConstraint("kind IN ('contains','prerequisite')", name="kind"),
        CheckConstraint("source_node_id != target_node_id", name="non_self"),
    )


class MasteryState(ProjectEntity, Base):
    __tablename__ = "mastery_state"
    user_id: Mapped[str] = mapped_column(ForeignKey("local_user.id"), index=True)
    node_id: Mapped[str] = mapped_column(ForeignKey("learning_node.id", ondelete="CASCADE"), index=True)
    competency_version: Mapped[int] = mapped_column(Integer)
    # Explicit scope: "general" for standalone learning, or "project:<project_id>".
    # The owning Project (and its Space) is a separate, validated fact; every Space of
    # one Project shares the same scope_key, so per-Space dimensions never exist.
    # Required on purpose: a guessed default scope would silently mix states.
    scope_key: Mapped[str] = mapped_column(String)
    level: Mapped[str] = mapped_column(String, default="unknown")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    source: Mapped[str] = mapped_column(String, default="self_report")
    confirmed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        UniqueConstraint("user_id", "node_id", "competency_version", "scope_key",
                         name="uq_mastery_user_node_competency_scope"),
        CheckConstraint(
            "scope_key = 'general' OR (scope_key LIKE 'project:_%' AND length(scope_key) <= 64)",
            name="scope",
        ),
        CheckConstraint("level IN ('unknown','learning','understood','applied','mastered')", name="level"),
        CheckConstraint("revision >= 1 AND competency_version >= 1", name="positive_versions"),
    )


class Assessment(ProjectEntity, Base):
    __tablename__ = "assessment"
    node_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node.id", ondelete="SET NULL"), nullable=True, index=True)
    node_revision_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node_revision.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    attempt_id: Mapped[str | None] = mapped_column(ForeignKey("practice_attempt.id", ondelete="SET NULL"), nullable=True)
    context_snapshot_id: Mapped[str | None] = mapped_column(ForeignKey("context_snapshot.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String)
    findings: Mapped[dict] = mapped_column(JSON, default=dict)
    source_run_id: Mapped[str | None] = mapped_column(ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True)
    confirmed_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmation_revision: Mapped[int] = mapped_column(Integer, default=1)
    confirmed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        CheckConstraint("kind IN ('practice_test','tutor_evaluation','self_report','legacy_import')", name="kind"),
        CheckConstraint("confirmation_revision >= 1", name="confirmation_revision"),
    )


class MasteryProposal(Entity, Base):
    __tablename__ = "mastery_proposal"
    node_id: Mapped[str] = mapped_column(ForeignKey("learning_node.id", ondelete="CASCADE"), index=True)
    competency_version: Mapped[int] = mapped_column(Integer)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"), index=True)
    base_mastery_revision: Mapped[int] = mapped_column(Integer)
    suggested_level: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="pending")
    __table_args__ = (
        CheckConstraint("status IN ('pending','confirmed','rejected')", name="status"),
        CheckConstraint("suggested_level IN ('unknown','learning','understood','applied','mastered')", name="suggested_level"),
    )
