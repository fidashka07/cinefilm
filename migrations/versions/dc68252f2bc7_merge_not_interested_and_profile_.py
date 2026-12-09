"""merge not interested and profile migrations

Revision ID: dc68252f2bc7
Revises: 449d8e7e5a9c, b7c4e2a91f30
Create Date: 2026-12-09 22:10:24.654737

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'dc68252f2bc7'
down_revision = ('449d8e7e5a9c', 'b7c4e2a91f30')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
