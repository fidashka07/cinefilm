"""merge cinetwin and message attachment migrations

Revision ID: 4510950ba58a
Revises: c1e7a2f4d903, f2a7c9d1e4b6
Create Date: 2026-12-20 01:25:33.223212

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '4510950ba58a'
down_revision = ('c1e7a2f4d903', 'f2a7c9d1e4b6')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
