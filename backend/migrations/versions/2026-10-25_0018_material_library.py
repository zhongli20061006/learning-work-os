"""Add uploaded material provenance, immutable parse results, receipts and node links."""

import sqlalchemy as sa
from alembic import op

revision = "20261025_0018_material_library"
down_revision = "20261023_0017_practice_workspace"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "material_parse_result",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("material_id", sa.String(36), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("parser_name", sa.String(80), nullable=False),
        sa.Column("parser_version", sa.String(40), nullable=False),
        sa.Column("schema_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("result_relpath", sa.Text(), nullable=True),
        sa.Column("result_sha256", sa.String(64), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("diagnostics", sa.JSON(), nullable=False),
        sa.Column("source_run_id", sa.String(36), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','running','ready','partial','failed','unsupported','cancelled')",
            name="ck_material_parse_result_status",
        ),
        sa.CheckConstraint("length(source_sha256)=64", name="ck_material_parse_result_source_sha256"),
        sa.CheckConstraint("schema_version=1", name="ck_material_parse_result_schema_version"),
        sa.ForeignKeyConstraint(["material_id"], ["material.id"], ondelete="CASCADE",
                                name="fk_material_parse_result_material_id_material"),
        sa.ForeignKeyConstraint(["source_run_id"], ["execution_run.id"], ondelete="SET NULL",
                                name="fk_material_parse_result_source_run_id_execution_run"),
        sa.PrimaryKeyConstraint("id", name="pk_material_parse_result"),
        sa.UniqueConstraint("material_id", "source_run_id", name="uq_material_parse_run"),
    )
    op.create_index("ix_material_parse_result_material_id", "material_parse_result", ["material_id"])
    op.create_index("ix_material_parse_result_source_run_id", "material_parse_result", ["source_run_id"])
    op.create_index("ix_material_parse_material_created", "material_parse_result", ["material_id", "created_at"])

    op.create_table(
        "material_document",
        sa.Column("material_id", sa.String(36), nullable=False),
        sa.Column("source_kind", sa.String(24), nullable=False),
        sa.Column("media_kind", sa.String(16), nullable=False),
        sa.Column("original_relpath", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(200), nullable=False),
        sa.Column("parse_status", sa.String(20), server_default="not_requested", nullable=False),
        sa.Column("current_parse_result_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "source_kind IN ('uploaded_file','uploaded_directory','legacy_snapshot')",
            name="ck_material_document_source_kind",
        ),
        sa.CheckConstraint(
            "media_kind IN ('text','code','directory','pdf','docx','pptx','xlsx','image')",
            name="ck_material_document_media_kind",
        ),
        sa.CheckConstraint(
            "parse_status IN ('not_requested','queued','running','ready','partial','failed','unsupported','cancelled')",
            name="ck_material_document_parse_status",
        ),
        sa.CheckConstraint("length(source_sha256)=64", name="ck_material_document_source_sha256"),
        sa.CheckConstraint("size_bytes >= 0", name="ck_material_document_size_bytes"),
        sa.CheckConstraint("revision >= 1", name="ck_material_document_revision"),
        sa.ForeignKeyConstraint(["material_id"], ["material.id"], ondelete="CASCADE",
                                name="fk_material_document_material_id_material"),
        sa.ForeignKeyConstraint(["current_parse_result_id"], ["material_parse_result.id"], ondelete="SET NULL",
                                name="fk_material_document_current_parse_result_id_material_parse_result"),
        sa.PrimaryKeyConstraint("material_id", name="pk_material_document"),
    )

    op.create_table(
        "material_request",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("space_id", sa.String(36), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result_refs", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "operation IN ('upload','parse','link','unlink')", name="ck_material_request_operation"
        ),
        sa.CheckConstraint("length(request_hash)=64", name="ck_material_request_request_hash"),
        sa.ForeignKeyConstraint(["space_id"], ["space.id"], ondelete="CASCADE",
                                name="fk_material_request_space_id_space"),
        sa.PrimaryKeyConstraint("id", name="pk_material_request"),
        sa.UniqueConstraint("space_id", "operation", "request_id", name="uq_material_request"),
    )
    op.create_index("ix_material_request_space_id", "material_request", ["space_id"])

    op.create_table(
        "learning_node_material",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("node_id", sa.String(36), nullable=False),
        sa.Column("material_id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_in_space_id", sa.String(36), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), nullable=True),
        sa.CheckConstraint("revision >= 1", name="ck_learning_node_material_revision"),
        sa.ForeignKeyConstraint(["node_id"], ["learning_node.id"], ondelete="CASCADE",
                                name="fk_learning_node_material_node_id_learning_node"),
        sa.ForeignKeyConstraint(["material_id"], ["material.id"], ondelete="CASCADE",
                                name="fk_learning_node_material_material_id_material"),
        sa.ForeignKeyConstraint(["created_in_space_id"], ["space.id"], ondelete="CASCADE",
                                name="fk_learning_node_material_created_in_space_id_space"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["local_user.id"], ondelete="SET NULL",
                                name="fk_learning_node_material_created_by_user_id_local_user"),
        sa.PrimaryKeyConstraint("id", name="pk_learning_node_material"),
        sa.UniqueConstraint("node_id", "material_id", name="uq_learning_node_material_pair"),
    )
    op.create_index("ix_learning_node_material_node_id", "learning_node_material", ["node_id"])
    op.create_index("ix_learning_node_material_material_id", "learning_node_material", ["material_id"])
    op.create_index("ix_learning_node_material_created_in_space_id", "learning_node_material", ["created_in_space_id"])


def downgrade():
    raise RuntimeError(
        "Material provenance, parse results and node links are user data; restore a consistent backup instead of downgrading."
    )
