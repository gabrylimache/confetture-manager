"""fair algorithm inputs: drop reliability, add max_songs, favorites, reasons

Revision ID: 0007
Revises: 0006
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 01 §3: l'affidabilità era un giudizio soggettivo dell'admin e viene tolta.
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.drop_column("reliability")
        batch_op.add_column(sa.Column("max_songs", sa.Integer(), nullable=True))
    with op.batch_alter_table("assignments", schema=None) as batch_op:
        batch_op.add_column(sa.Column("reason", sa.Text(), nullable=True))
    op.create_table(
        "musician_favorite_songs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("musician_id", sa.Integer(), nullable=False),
        sa.Column("song_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["musician_id"], ["musicians.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["song_id"], ["songs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "musician_id", "song_id", name="uq_musician_favorite_songs_musician_song"
        ),
    )
    op.create_index(
        "ix_musician_favorite_songs_musician_id",
        "musician_favorite_songs",
        ["musician_id"],
    )
    op.create_index(
        "ix_musician_favorite_songs_song_id", "musician_favorite_songs", ["song_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_musician_favorite_songs_song_id", table_name="musician_favorite_songs"
    )
    op.drop_index(
        "ix_musician_favorite_songs_musician_id", table_name="musician_favorite_songs"
    )
    op.drop_table("musician_favorite_songs")
    with op.batch_alter_table("assignments", schema=None) as batch_op:
        batch_op.drop_column("reason")
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.drop_column("max_songs")
        batch_op.add_column(
            sa.Column("reliability", sa.Float(), server_default="5", nullable=False)
        )
