"""add structured movie attachments to direct messages

Revision ID: f2a7c9d1e4b6
Revises: dc68252f2bc7
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa

revision = "f2a7c9d1e4b6"
down_revision = "dc68252f2bc7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("messages", sa.Column("movie_tmdb_id", sa.Integer(), nullable=True))
    op.add_column("messages", sa.Column("movie_title", sa.String(length=255), nullable=True))
    op.add_column("messages", sa.Column("movie_poster_path", sa.String(length=255), nullable=True))
    op.add_column("messages", sa.Column("movie_release_date", sa.String(length=20), nullable=True))
    op.create_index(op.f("ix_messages_movie_tmdb_id"), "messages", ["movie_tmdb_id"], unique=False)


def downgrade():
    op.drop_index(op.f("ix_messages_movie_tmdb_id"), table_name="messages")
    op.drop_column("messages", "movie_release_date")
    op.drop_column("messages", "movie_poster_path")
    op.drop_column("messages", "movie_title")
    op.drop_column("messages", "movie_tmdb_id")
