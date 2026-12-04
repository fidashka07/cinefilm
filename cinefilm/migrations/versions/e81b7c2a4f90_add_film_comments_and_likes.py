"""add film comments and likes

Revision ID: e81b7c2a4f90
Revises: c3f1a9d27b54
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = "e81b7c2a4f90"
down_revision = "c3f1a9d27b54"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id"), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("comments.id"), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_comments_user_id", "comments", ["user_id"])
    op.create_index("ix_comments_movie_id", "comments", ["movie_id"])
    op.create_index("ix_comments_parent_id", "comments", ["parent_id"])

    op.create_table(
        "comment_likes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("comment_id", sa.Integer(), sa.ForeignKey("comments.id"), nullable=False),
        sa.UniqueConstraint("user_id", "comment_id", name="unique_user_comment_like"),
    )
    op.create_index("ix_comment_likes_user_id", "comment_likes", ["user_id"])
    op.create_index("ix_comment_likes_comment_id", "comment_likes", ["comment_id"])

    op.create_table(
        "movie_likes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id"), nullable=False),
        sa.UniqueConstraint("user_id", "movie_id", name="unique_user_movie_like"),
    )
    op.create_index("ix_movie_likes_user_id", "movie_likes", ["user_id"])
    op.create_index("ix_movie_likes_movie_id", "movie_likes", ["movie_id"])


def downgrade():
    op.drop_table("movie_likes")
    op.drop_table("comment_likes")
    op.drop_table("comments")
