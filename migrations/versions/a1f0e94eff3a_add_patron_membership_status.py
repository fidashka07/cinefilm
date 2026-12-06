"""add patron membership status

Revision ID: a1f0e94eff3a
Revises: e6b3d7a91f40
"""

from alembic import op
import sqlalchemy as sa

revision = "a1f0e94eff3a"
down_revision = "e6b3d7a91f40"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "is_patron",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade():
    op.drop_column("users", "is_patron")
