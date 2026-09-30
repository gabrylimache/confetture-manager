"""track musicians created by CSV imports

Revision ID: 0004
Revises: 0003
"""

import csv
import io
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.add_column(sa.Column("csv_import_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_musicians_csv_import_id_imports",
            "imports",
            ["csv_import_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_musicians_csv_import_id", ["csv_import_id"], unique=False
        )

    connection = op.get_bind()
    imports = connection.execute(
        sa.text(
            "SELECT id, confettura_id, original_csv_text, working_csv_text, "
            "mapping_json FROM imports WHERE csv_imported_at IS NOT NULL"
        )
    ).all()
    update_musicians = sa.text(
        "UPDATE musicians SET csv_import_id = :import_id "
        "WHERE confettura_id = :confettura_id AND full_name IN :names"
    ).bindparams(sa.bindparam("names", expanding=True))
    for imported in imports:
        try:
            mapping = json.loads(imported.mapping_json or "")
            name_column = next(
                column["column_index"]
                for column in mapping["columns"]
                if column["role"] == "name"
            )
            csv_text = imported.working_csv_text or imported.original_csv_text
            rows = csv.reader(io.StringIO(csv_text or "", newline=""), strict=True)
            next(rows)
            musician_names = {
                row[name_column].strip()
                for row in rows
                if len(row) > name_column and row[name_column].strip()
            }
        except (csv.Error, KeyError, StopIteration, TypeError, ValueError):
            continue
        if musician_names:
            connection.execute(
                update_musicians,
                {
                    "import_id": imported.id,
                    "confettura_id": imported.confettura_id,
                    "names": sorted(musician_names),
                },
            )


def downgrade() -> None:
    with op.batch_alter_table("musicians", schema=None) as batch_op:
        batch_op.drop_index("ix_musicians_csv_import_id")
        batch_op.drop_constraint(
            "fk_musicians_csv_import_id_imports", type_="foreignkey"
        )
        batch_op.drop_column("csv_import_id")
