"""admin notifications for votes and additions

Revision ID: 0008
Revises: 0007
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Si parte senza storico: i voti arrivati prima valgono come già letti.
    op.create_table(
        "admin_notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("confettura_id", sa.Integer(), nullable=False),
        sa.Column("musician_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["confettura_id"], ["confetture.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["musician_id"], ["musicians.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("admin_notifications", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_admin_notifications_confettura_id"),
            ["confettura_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_admin_notifications_musician_id"),
            ["musician_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_admin_notifications_read_at"), ["read_at"], unique=False
        )
    op.create_table(
        "admin_notification_songs",
        sa.Column("notification_id", sa.Integer(), nullable=False),
        sa.Column("song_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["notification_id"], ["admin_notifications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["song_id"], ["songs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("notification_id", "song_id"),
    )
    with op.batch_alter_table("admin_notification_songs", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_admin_notification_songs_song_id"),
            ["song_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("admin_notification_songs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_admin_notification_songs_song_id"))
    op.drop_table("admin_notification_songs")
    with op.batch_alter_table("admin_notifications", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_admin_notifications_read_at"))
        batch_op.drop_index(batch_op.f("ix_admin_notifications_musician_id"))
        batch_op.drop_index(batch_op.f("ix_admin_notifications_confettura_id"))
    op.drop_table("admin_notifications")
