"""Add an optional, self-selected country for CineTwin.

Revision ID: c1e7a2f4d903
Revises: e9a4c1d7b2f6
"""

from alembic import op
import sqlalchemy as sa

revision = "c1e7a2f4d903"
down_revision = "e9a4c1d7b2f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("country_code", sa.String(length=2), nullable=True))


def downgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("country_code")
