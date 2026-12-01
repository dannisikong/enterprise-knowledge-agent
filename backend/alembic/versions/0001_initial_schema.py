"""Create or adopt the Enterprise Knowledge Agent schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa

from app.storage.schema import metadata

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # create_all creates missing tables and their indexes without replacing
    # existing SQLite databases. This lets legacy installations adopt Alembic.
    metadata.create_all(bind=bind, checkfirst=True)

    inspector = sa.inspect(bind)
    dialect = bind.dialect.name
    legacy_additions = {
        "documents": {
            "session_id": sa.Column("session_id", sa.String(), nullable=True),
            "embedding_status": sa.Column("embedding_status", sa.String(), nullable=False, server_default="pending"),
            "embedding_error": sa.Column("embedding_error", sa.Text(), nullable=True),
        },
        "request_traces": {
            "diagnostics_json": sa.Column("diagnostics_json", sa.Text(), nullable=False, server_default="{}"),
            "question": sa.Column("question", sa.Text(), nullable=True),
            "answer": sa.Column("answer", sa.Text(), nullable=True),
            "sources_json": sa.Column("sources_json", sa.Text(), nullable=False, server_default="[]"),
            "diagnostic_chunks_json": sa.Column("diagnostic_chunks_json", sa.Text(), nullable=False, server_default="[]"),
        },
    }
    if dialect == "postgresql":
        legacy_additions["messages"] = {
            "sequence_id": sa.Column("sequence_id", sa.BigInteger(), sa.Identity(), unique=True),
        }
    for table_name, columns in legacy_additions.items():
        if not inspector.has_table(table_name):
            continue
        existing = {column["name"] for column in inspector.get_columns(table_name)}
        for column_name, column in columns.items():
            if column_name not in existing:
                op.add_column(table_name, column)
                if table_name == "messages" and column_name == "sequence_id":
                    op.create_unique_constraint(
                        "uq_messages_sequence_id", "messages", ["sequence_id"]
                    )
    # Existing tables may predate the index declarations in metadata.create_all.
    inspector = sa.inspect(bind)
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing_indexes = {item["name"] for item in inspector.get_indexes(table.name)}
        for index in table.indexes:
            if index.name and index.name not in existing_indexes:
                index.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    # The baseline is an adoption migration. A destructive downgrade could
    # drop user data, so rollback is intentionally handled by restoring backup.
    raise RuntimeError("The initial schema adoption migration is irreversible; restore a verified backup to roll back.")
