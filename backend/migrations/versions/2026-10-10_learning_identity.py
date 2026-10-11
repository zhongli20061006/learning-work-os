"""Add standalone Learning identity without rewriting historical content."""

import sqlalchemy as sa
from alembic import op

revision = "20261010_0007_learning_identity"
down_revision = "20261009_0006_domain_constraints"
branch_labels = None
depends_on = None

# Frozen definitions: this revision must not import mutable application models.
OLD_COLUMNS = ("space_id", "goal", "active_version_id", "id", "created_at", "updated_at")
TEMPORARY = "_s1l_new_learning_graph"
TABLE_SQL = """
CREATE TABLE _s1l_new_learning_graph (
    space_id VARCHAR(36),
    workspace_id VARCHAR(36) NOT NULL,
    title VARCHAR(200) NOT NULL,
    goal TEXT NOT NULL,
    revision INTEGER NOT NULL,
    origin VARCHAR(20) NOT NULL,
    active_version_id VARCHAR(36),
    id VARCHAR(36) NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    CONSTRAINT pk_learning_graph PRIMARY KEY (id),
    CONSTRAINT uq_learning_graph_space_id UNIQUE (space_id),
    CONSTRAINT ck_learning_graph_title CHECK (
        length(title) BETWEEN 1 AND 200 AND length(trim(title)) >= 1
    ),
    CONSTRAINT ck_learning_graph_revision CHECK (revision >= 1),
    CONSTRAINT ck_learning_graph_origin CHECK (origin IN ('learning','unknown')),
    CONSTRAINT fk_learning_graph_space_id_space FOREIGN KEY (space_id)
        REFERENCES space (id) ON DELETE CASCADE,
    CONSTRAINT fk_learning_graph_workspace_id_workspace FOREIGN KEY (workspace_id)
        REFERENCES workspace (id),
    CONSTRAINT fk_learning_graph_active_version_id_learning_graph_version
        FOREIGN KEY (active_version_id) REFERENCES learning_graph_version (id)
)
"""


def upgrade():
    connection = op.get_bind()
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
        raise RuntimeError("Learning identity requires the controlled FK-disabled migration connection")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Learning identity requires valid ownership and foreign keys")
    count = connection.exec_driver_sql("SELECT count(*) FROM learning_graph").scalar_one()
    mappings = connection.execute(sa.text(
        "SELECT g.id, p.title, w.id AS workspace_id FROM learning_graph g "
        "JOIN space s ON s.id=g.space_id JOIN project p ON p.id=s.project_id "
        "JOIN workspace w ON w.id=p.workspace_id JOIN local_user u ON u.id=w.owner_user_id"
    )).mappings().all()
    if len(mappings) != count:
        raise RuntimeError("Learning Graph ownership cannot be resolved; migration refused")
    metadata = []
    for row in mappings:
        title = row["title"].strip() if isinstance(row["title"], str) else ""
        if not 1 <= len(title) <= 200:
            raise RuntimeError("Learning Graph display title is invalid; migration refused")
        # The current Project name is display metadata, never historical origin.
        metadata.append({"id": row["id"], "title": title, "workspace_id": row["workspace_id"]})
    connection.exec_driver_sql(TABLE_SQL)
    columns = ", ".join(f'"{column}"' for column in OLD_COLUMNS)
    for values in metadata:
        connection.execute(sa.text(
            f'INSERT INTO "{TEMPORARY}" ({columns}, title, workspace_id, revision, origin) '
            f"SELECT {columns}, :title, :workspace_id, 1, 'unknown' FROM learning_graph WHERE id=:id"
        ), values)
    if connection.exec_driver_sql(f'SELECT count(*) FROM "{TEMPORARY}"').scalar_one() != count:
        raise RuntimeError("Learning Graph count mismatch; migration refused")
    for source, target in (("learning_graph", TEMPORARY), (TEMPORARY, "learning_graph")):
        if connection.exec_driver_sql(
            f'SELECT {columns} FROM "{source}" EXCEPT SELECT {columns} FROM "{target}"'
        ).first() is not None:
            raise RuntimeError("Learning Graph historical content mismatch; migration refused")
    connection.exec_driver_sql('DROP TABLE "learning_graph"')
    connection.exec_driver_sql(f'ALTER TABLE "{TEMPORARY}" RENAME TO "learning_graph"')
    connection.exec_driver_sql("CREATE INDEX ix_learning_graph_workspace_id ON learning_graph (workspace_id)")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Learning identity foreign-key validation failed")
    if connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok":
        raise RuntimeError("Learning identity integrity validation failed")


def downgrade():
    raise RuntimeError("Learning identity downgrade is unsafe; restore the consistent backup and baseline code")
