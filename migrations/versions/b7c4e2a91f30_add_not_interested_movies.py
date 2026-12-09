"""add per-member not interested movie preferences

Revision ID: b7c4e2a91f30
Revises: fead9d16649c
"""
from alembic import op
import sqlalchemy as sa

revision = "b7c4e2a91f30"
down_revision = "fead9d16649c"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "not_interested_movies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "tmdb_id", name="unique_user_not_interested_movie"
        ),
    )
    op.create_index(
        "ix_not_interested_movies_user_id", "not_interested_movies", ["user_id"]
    )
    op.create_index(
        "ix_not_interested_movies_tmdb_id", "not_interested_movies", ["tmdb_id"]
    )


def downgrade():
    op.drop_index("ix_not_interested_movies_tmdb_id", table_name="not_interested_movies")
    op.drop_index("ix_not_interested_movies_user_id", table_name="not_interested_movies")
    op.drop_table("not_interested_movies")
