"""internal voting form: voting_open, voted_at, general_comment, form source

Revision ID: 0006
Revises: 0005
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("confetture", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "voting_open", sa.Boolean(), server_default=sa.true(), nullable=False
            )
        )
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("general_comment", sa.Text(), server_default="", nullable=False)
        )
        batch_op.add_column(
            sa.Column("voted_at", sa.DateTime(timezone=True), nullable=True)
        )
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_constraint("ck_applications_source", type_="check")
        batch_op.create_check_constraint(
            "ck_applications_source", "source IN ('csv', 'admin', 'form')"
        )


def downgrade() -> None:
    op.execute("DELETE FROM applications WHERE source = 'form'")
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_constraint("ck_applications_source", type_="check")
        batch_op.create_check_constraint(
            "ck_applications_source", "source IN ('csv', 'admin')"
        )
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.drop_column("voted_at")
        batch_op.drop_column("general_comment")
    with op.batch_alter_table("confetture", schema=None) as batch_op:
        batch_op.drop_column("voting_open")
