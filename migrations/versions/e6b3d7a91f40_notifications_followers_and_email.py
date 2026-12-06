"""notifications: follower alerts and email delivery tracking

Revision ID: e6b3d7a91f40
Revises: d4e8b1a7c392
Create Date: 2026-12-06 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "e6b3d7a91f40"
down_revision = "d4e8b1a7c392"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notifications", schema=None) as batch_op:
        batch_op.alter_column(
            "movie_id",
            existing_type=sa.Integer(),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column("actor_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "email_sent_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_notifications_actor_id_users",
            "users",
            ["actor_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            "ix_notifications_actor_id",
            ["actor_id"],
            unique=False,
        )

    # Notifications created before this migration must never be emailed.
    op.execute("UPDATE notifications SET email_sent_at = created_at")


def downgrade():
    op.execute("DELETE FROM notifications WHERE movie_id IS NULL")

    with op.batch_alter_table("notifications", schema=None) as batch_op:
        batch_op.drop_index("ix_notifications_actor_id")
        batch_op.drop_constraint(
            "fk_notifications_actor_id_users",
            type_="foreignkey",
        )
        batch_op.drop_column("email_sent_at")
        batch_op.drop_column("actor_id")
        batch_op.alter_column(
            "movie_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
