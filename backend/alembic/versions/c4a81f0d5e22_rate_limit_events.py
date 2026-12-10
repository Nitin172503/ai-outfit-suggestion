"""rate limit events

Revision ID: c4a81f0d5e22
Revises: b7e1c4a9d2f0
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = "c4a81f0d5e22"
down_revision = "b7e1c4a9d2f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=400), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_rate_events_key", "rate_events", ["key"])
    op.create_index("ix_rate_events_created_at", "rate_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("rate_events")
