"""Add independent manual Task identity while preserving execution history."""

import sqlalchemy as sa
from alembic import op

revision = "20261010_0008_work_identity"
down_revision = "20261010_0007_learning_identity"
branch_labels = None
depends_on = None

# Frozen revision definitions; never import mutable application models.
OLD_COLUMNS = ("space_id", "session_id", "proposal_id", "title", "instructions",
               "acceptance_criteria", "status", "project_id", "id", "created_at", "updated_at")
TEMPORARY = "_s1w_new_task"
TABLE_SQL = """
CREATE TABLE _s1w_new_task (
    space_id VARCHAR(36),
    session_id VARCHAR(36),
    proposal_id VARCHAR(36),
    workspace_id VARCHAR(36) NOT NULL,
    revision INTEGER NOT NULL,
    creation_kind VARCHAR(20) NOT NULL,
    origin VARCHAR(20) NOT NULL,
    title VARCHAR NOT NULL,
    instructions TEXT NOT NULL,
    acceptance_criteria TEXT NOT NULL,
    status VARCHAR NOT NULL,
    project_id VARCHAR(36),
    id VARCHAR(36) NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    CONSTRAINT pk_task PRIMARY KEY (id),
    CONSTRAINT ck_task_revision CHECK (revision >= 1),
    CONSTRAINT ck_task_origin CHECK (origin IN ('work','proposal','unknown')),
    CONSTRAINT ck_task_mode CHECK (
        (creation_kind = 'manual' AND project_id IS NULL AND space_id IS NULL
         AND proposal_id IS NULL AND session_id IS NULL
         AND status IN ('planned','in_progress','completed') AND origin IN ('work','unknown'))
        OR (creation_kind = 'proposal' AND project_id IS NOT NULL AND space_id IS NOT NULL
            AND proposal_id IS NOT NULL AND status IN ('planned','running','waiting_review','completed')
            AND origin IN ('proposal','unknown'))
    ),
    CONSTRAINT ck_task_manual_content CHECK (
        creation_kind != 'manual' OR (length(title) BETWEEN 1 AND 200 AND length(trim(title)) >= 1
            AND length(instructions) <= 100000 AND length(acceptance_criteria) <= 100000)
    ),
    CONSTRAINT fk_task_space_id_space FOREIGN KEY (space_id) REFERENCES space (id) ON DELETE CASCADE,
    CONSTRAINT fk_task_session_id_session FOREIGN KEY (session_id) REFERENCES session (id) ON DELETE SET NULL,
    CONSTRAINT uq_task_proposal_id UNIQUE (proposal_id),
    CONSTRAINT fk_task_proposal_id_proposal FOREIGN KEY (proposal_id) REFERENCES proposal (id),
    CONSTRAINT fk_task_project_id_project FOREIGN KEY (project_id) REFERENCES project (id) ON DELETE CASCADE,
    CONSTRAINT fk_task_workspace_id_workspace FOREIGN KEY (workspace_id) REFERENCES workspace (id)
)
"""


def upgrade():
    connection = op.get_bind()
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
        raise RuntimeError("Work identity requires the controlled FK-disabled migration connection")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Work identity requires valid ownership and foreign keys")
    count = connection.exec_driver_sql("SELECT count(*) FROM task").scalar_one()
    mappings = connection.execute(sa.text(
        "SELECT t.id, w.id AS workspace_id FROM task t "
        "JOIN project p ON p.id=t.project_id JOIN workspace w ON w.id=p.workspace_id "
        "JOIN local_user u ON u.id=w.owner_user_id JOIN space s ON s.id=t.space_id "
        "JOIN proposal pr ON pr.id=t.proposal_id LEFT JOIN session se ON se.id=t.session_id "
        "WHERE s.project_id=t.project_id AND pr.project_id=t.project_id "
        "AND pr.delivery_space_id=t.space_id AND pr.status='confirmed' "
        "AND (t.session_id IS NULL OR (se.project_id=t.project_id AND se.space_id=t.space_id))"
    )).mappings().all()
    if len(mappings) != count:
        raise RuntimeError("Task ownership or confirmed Proposal source cannot be resolved; migration refused")
    connection.exec_driver_sql(TABLE_SQL)
    columns = ", ".join(f'"{column}"' for column in OLD_COLUMNS)
    for row in mappings:
        connection.execute(sa.text(
            f'INSERT INTO "{TEMPORARY}" ({columns}, workspace_id, revision, creation_kind, origin) '
            f"SELECT {columns}, :workspace_id, 1, 'proposal', 'unknown' FROM task WHERE id=:id"
        ), dict(row))
    if connection.exec_driver_sql(f'SELECT count(*) FROM "{TEMPORARY}"').scalar_one() != count:
        raise RuntimeError("Task count mismatch; migration refused")
    for source, target in (("task", TEMPORARY), (TEMPORARY, "task")):
        if connection.exec_driver_sql(
            f'SELECT {columns} FROM "{source}" EXCEPT SELECT {columns} FROM "{target}"'
        ).first() is not None:
            raise RuntimeError("Task historical content mismatch; migration refused")
    connection.exec_driver_sql('DROP TABLE "task"')
    connection.exec_driver_sql(f'ALTER TABLE "{TEMPORARY}" RENAME TO "task"')
    for column in ("project_id", "space_id", "workspace_id"):
        connection.exec_driver_sql(f'CREATE INDEX ix_task_{column} ON task ({column})')
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Work identity foreign-key validation failed")
    if connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok":
        raise RuntimeError("Work identity integrity validation failed")


def downgrade():
    raise RuntimeError("Work identity downgrade is unsafe; restore the consistent backup and baseline code")
