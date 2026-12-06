"""add image and GIF attachments

Revision ID: fead9d16649c
Revises: 0eeef97c2d03
"""

from alembic import op
import sqlalchemy as sa

revision = "fead9d16649c"
down_revision = "0eeef97c2d03"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("comments", sa.Column("media_url", sa.String(500), nullable=True))
    op.add_column("comments", sa.Column("media_type", sa.String(10), nullable=True))
    op.add_column("messages", sa.Column("media_url", sa.String(500), nullable=True))
    op.add_column("messages", sa.Column("media_type", sa.String(10), nullable=True))


def downgrade():
    op.drop_column("messages", "media_type")
    op.drop_column("messages", "media_url")
    op.drop_column("comments", "media_type")
    op.drop_column("comments", "media_url")
