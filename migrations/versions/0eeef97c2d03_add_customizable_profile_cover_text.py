"""add customizable profile cover text

Revision ID: 0eeef97c2d03
Revises: a1f0e94eff3a
"""

from alembic import op
import sqlalchemy as sa

revision = "0eeef97c2d03"
down_revision = "a1f0e94eff3a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("cover_text", sa.String(length=60), nullable=True),
    )


def downgrade():
    op.drop_column("users", "cover_text")
