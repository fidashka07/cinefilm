"""add admin badge flag

Revision ID: b7c2e5f1a9d3
Revises: fead9d16649c
"""

import os

from alembic import op
import sqlalchemy as sa

revision = "b7c2e5f1a9d3"
down_revision = "fead9d16649c"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "has_admin_badge",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    # Accounts already listed in ADMIN_EMAILS keep their access and get the badge.
    emails = [
        e.strip().lower()
        for e in os.getenv("ADMIN_EMAILS", "").split(",")
        if e.strip()
    ]
    if emails:
        users = sa.table(
            "users", sa.column("email", sa.String), sa.column("has_admin_badge", sa.Boolean)
        )
        op.execute(
            users.update()
            .where(sa.func.lower(users.c.email).in_(emails))
            .values(has_admin_badge=True)
        )


def downgrade():
    op.drop_column("users", "has_admin_badge")
