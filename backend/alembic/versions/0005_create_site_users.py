"""create site_users and link musicians to them (06 §8)

Revision ID: 0005
Revises: 0004
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "site_users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.add_column(sa.Column("site_user_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_musicians_site_user_id_site_users",
            "site_users",
            ["site_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_musicians_site_user_id", ["site_user_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.drop_index("ix_musicians_site_user_id")
        batch_op.drop_constraint(
            "fk_musicians_site_user_id_site_users", type_="foreignkey"
        )
        batch_op.drop_column("site_user_id")
    op.drop_table("site_users")
