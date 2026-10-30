"""Add inert practice workspaces; no rewrite of legacy practice or evidence."""
import sqlalchemy as sa
from alembic import op

revision = "20261023_0017_practice_workspace"
down_revision = "20261023_0016_plan_workspace"
branch_labels = None
depends_on = None


def upgrade():
    def fk():
        return sa.ForeignKey("practice.id", ondelete="CASCADE")
    op.create_table("practice_interaction_config",
        sa.Column("practice_id", sa.String(36), fk(), primary_key=True),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False), sa.Column("grading", sa.JSON(), nullable=False),
        sa.CheckConstraint("schema_version=1", name="ck_practice_interaction_config_schema_version"))
    op.create_table("practice_workspace", sa.Column("practice_id", sa.String(36), fk(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False), sa.Column("state", sa.JSON(), nullable=False),
        sa.CheckConstraint("revision>=1", name="ck_practice_workspace_revision"))
    op.create_table("practice_edit_proposal",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", sa.String(), nullable=False), sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("practice_id", sa.String(36), fk(), nullable=False),
        sa.Column("source_run_id", sa.String(36), sa.ForeignKey("execution_run.id", ondelete="CASCADE"), nullable=False),
        sa.Column("base_workspace_revision", sa.Integer(), nullable=False), sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(), nullable=False), sa.Column("accepted_workspace_revision", sa.Integer(), nullable=True),
        sa.Column("decision_request", sa.JSON(), nullable=True), sa.Column("decision_result", sa.JSON(), nullable=True),
        sa.CheckConstraint("status IN ('proposed','accepted','rejected')", name="ck_practice_edit_proposal_status"))
    op.create_index("ix_practice_edit_proposal_practice_id", "practice_edit_proposal", ["practice_id"])
    op.create_table("practice_step_check",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", sa.String(), nullable=False), sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("practice_id", sa.String(36), fk(), nullable=False), sa.Column("workspace_revision", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(100), nullable=False), sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("input", sa.JSON(), nullable=False), sa.Column("feedback", sa.JSON(), nullable=False),
        sa.UniqueConstraint("practice_id", "request_id", name="uq_practice_step_check_request"))
    op.create_index("ix_practice_step_check_practice_id", "practice_step_check", ["practice_id"])


def downgrade():
    # Disposable test databases only; business recovery must retain new user work.
    for table in ("practice_step_check", "practice_edit_proposal", "practice_workspace", "practice_interaction_config"):
        op.drop_table(table)
