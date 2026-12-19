"""add movie credits summary (directors and top cast) for CINEFILM Wrapped

Revision ID: e9a4c1d7b2f6
Revises: dc68252f2bc7
"""

from alembic import op
import sqlalchemy as sa

revision = "e9a4c1d7b2f6"
down_revision = "dc68252f2bc7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "movies",
        sa.Column("credits_summary", sa.JSON(), nullable=True),
    )


def downgrade():
    op.drop_column("movies", "credits_summary")
