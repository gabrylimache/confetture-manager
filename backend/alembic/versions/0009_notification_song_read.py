"""per-song read state for admin notifications

Revision ID: 0009
Revises: 0008
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("admin_notification_songs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True)
        )
    # Le notifiche già lette valgono come viste su tutti i loro brani.
    op.execute(
        "UPDATE admin_notification_songs SET read_at = ("
        "SELECT read_at FROM admin_notifications "
        "WHERE admin_notifications.id = admin_notification_songs.notification_id)"
    )


def downgrade() -> None:
    with op.batch_alter_table("admin_notification_songs", schema=None) as batch_op:
        batch_op.drop_column("read_at")
