"""add profile theme and mute notifications

Revision ID: b7c2d9e41a05
Revises: fead9d16649c
"""

from alembic import op
import sqlalchemy as sa

revision = "b7c2d9e41a05"
down_revision = "fead9d16649c"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("profile_theme", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "notifications_muted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade():
    op.drop_column("users", "notifications_muted")
    op.drop_column("users", "profile_theme")
