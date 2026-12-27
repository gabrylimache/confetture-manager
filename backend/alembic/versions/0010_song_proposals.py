"""song proposals from users

Revision ID: 0010
Revises: 0009
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 06 §11.3: i brani esistenti restano dell'admin (proposal_status vuoto).
    with op.batch_alter_table("songs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("proposal_status", sa.String(length=10), nullable=True)
        )
        batch_op.add_column(
            sa.Column("proposed_by_musician_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(sa.Column("link", sa.String(length=500), nullable=True))
        batch_op.create_foreign_key(
            "fk_songs_proposed_by_musician_id_musicians",
            "musicians",
            ["proposed_by_musician_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("songs", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_songs_proposed_by_musician_id_musicians", type_="foreignkey"
        )
        batch_op.drop_column("link")
        batch_op.drop_column("proposed_by_musician_id")
        batch_op.drop_column("proposal_status")
