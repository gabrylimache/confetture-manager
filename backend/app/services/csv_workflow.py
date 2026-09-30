import csv
import io
from dataclasses import dataclass
from collections.abc import Sequence

from app.schemas.csv_import import CsvColumnMapping, CsvColumnRole
from app.services.csv_import import (
    CsvDocument,
    match_song_options,
    parse_csv_text,
    propose_mojibake_repair,
)


@dataclass(frozen=True)
class SongCsvOptions:
    id: int
    title: str
    slot_options: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class CsvValidationIssue:
    code: str
    message: str
    row_number: int | None = None
    column_index: int | None = None
    header: str | None = None


@dataclass(frozen=True)
class CsvApplication:
    song_id: int
    slot_id: int


@dataclass(frozen=True)
class CsvApplicationComment:
    song_id: int
    text: str


@dataclass(frozen=True)
class CsvParticipant:
    row_number: int
    full_name: str
    email: str | None
    declared_instruments_raw: str
    general_comment: str | None
    applications: tuple[CsvApplication, ...]
    comments: tuple[CsvApplicationComment, ...]


@dataclass(frozen=True)
class CsvValidationResult:
    issues: tuple[CsvValidationIssue, ...]
    participants: tuple[CsvParticipant, ...]

    @property
    def valid(self) -> bool:
        return not self.issues


def validate_csv_mapping(
    document: CsvDocument,
    columns: Sequence[CsvColumnMapping],
    songs: Sequence[SongCsvOptions],
    existing_musician_names: set[str],
) -> CsvValidationResult:
    issues: list[CsvValidationIssue] = []
    columns_by_index = {column.column_index: column for column in columns}
    song_by_id = {song.id: song for song in songs}

    if len(columns) != len(document.headers) or set(columns_by_index) != set(
        range(len(document.headers))
    ):
        issues.append(
            CsvValidationIssue(
                code="invalid_mapping",
                message="Ogni colonna CSV deve avere un ruolo assegnato.",
            )
        )

    for column in columns:
        if column.column_index >= len(document.headers):
            issues.append(
                CsvValidationIssue(
                    code="invalid_mapping",
                    message="La mappatura contiene una colonna non presente nel CSV.",
                    column_index=column.column_index,
                )
            )

    active_columns = [
        column
        for column in columns
        if column.column_index < len(document.headers) and column.role is not None
    ]
    if any(column.role is None for column in columns):
        issues.append(
            CsvValidationIssue(
                code="missing_required_column",
                message="Assegnare un ruolo a ogni colonna CSV.",
            )
        )
    name_columns = [
        column for column in active_columns if column.role == CsvColumnRole.NAME
    ]
    if len(name_columns) != 1:
        issues.append(
            CsvValidationIssue(
                code="missing_required_column",
                message="Mappare esattamente una colonna come nome del musicista.",
            )
        )

    for role in (
        CsvColumnRole.EMAIL,
        CsvColumnRole.DECLARED_INSTRUMENTS,
        CsvColumnRole.GENERAL_COMMENT,
    ):
        role_columns = [column for column in active_columns if column.role == role]
        if len(role_columns) > 1:
            issues.append(
                CsvValidationIssue(
                    code="invalid_mapping",
                    message=f"È possibile mappare una sola colonna come '{role.value}'.",
                )
            )

    song_columns = [
        column for column in active_columns if column.role == CsvColumnRole.SONG
    ]
    song_ids = [column.song_id for column in song_columns]
    if len(song_ids) != len(set(song_ids)):
        issues.append(
            CsvValidationIssue(
                code="invalid_mapping",
                message="Un brano può essere associato a una sola colonna CSV.",
            )
        )
    for column in song_columns:
        if column.song_id not in song_by_id:
            issues.append(
                CsvValidationIssue(
                    code="unassociated_song_column",
                    message="La colonna non è associata a un brano della Confettura.",
                    column_index=column.column_index,
                    header=(
                        document.headers[column.column_index]
                        if column.column_index < len(document.headers)
                        else None
                    ),
                )
            )
        elif not column.header_text.strip():
            issues.append(
                CsvValidationIssue(
                    code="invalid_mapping",
                    message="Il testo della colonna-brano non può essere vuoto.",
                    column_index=column.column_index,
                    header=document.headers[column.column_index],
                )
            )

    if issues:
        return CsvValidationResult(tuple(issues), ())

    name_column = name_columns[0]
    email_column = _first_role(active_columns, CsvColumnRole.EMAIL)
    instruments_column = _first_role(
        active_columns, CsvColumnRole.DECLARED_INSTRUMENTS
    )
    general_comment_column = _first_role(
        active_columns, CsvColumnRole.GENERAL_COMMENT
    )
    seen_names: set[str] = set()
    participants: list[CsvParticipant] = []

    for record in document.records:
        full_name = record.cells[name_column.column_index]
        if not full_name:
            issues.append(
                CsvValidationIssue(
                    code="missing_name",
                    message="Il nome del musicista è vuoto.",
                    row_number=record.row_number,
                    column_index=name_column.column_index,
                    header=document.headers[name_column.column_index],
                )
            )
            continue
        if full_name in seen_names:
            issues.append(
                CsvValidationIssue(
                    code="duplicate_musician",
                    message=f"Musicista duplicato nel CSV: {full_name}.",
                    row_number=record.row_number,
                    column_index=name_column.column_index,
                    header=document.headers[name_column.column_index],
                )
            )
            continue
        seen_names.add(full_name)
        if full_name in existing_musician_names:
            issues.append(
                CsvValidationIssue(
                    code="existing_musician",
                    message=f"Il musicista ha già un invio: {full_name}.",
                    row_number=record.row_number,
                    column_index=name_column.column_index,
                    header=document.headers[name_column.column_index],
                )
            )

        applications: list[CsvApplication] = []
        comments: list[CsvApplicationComment] = []
        row_slot_ids: set[int] = set()

        for column in song_columns:
            assert column.song_id is not None
            cell_value = record.cells[column.column_index]
            if not cell_value:
                continue
            song = song_by_id[column.song_id]
            match = match_song_options(
                cell_value,
                [label for _slot_id, label in song.slot_options],
            )
            slot_ids_by_label: dict[str, list[int]] = {}
            for slot_id, label in song.slot_options:
                slot_ids_by_label.setdefault(label, []).append(slot_id)

            for label in match.matched_options:
                candidate_slot_ids = slot_ids_by_label[label]
                slot_id = candidate_slot_ids[0]
                if slot_id in row_slot_ids:
                    issues.append(
                        CsvValidationIssue(
                            code="duplicate_application",
                            message=(
                                f"Candidatura duplicata per '{label}' "
                                f"nel brano '{song.title}'."
                            ),
                            row_number=record.row_number,
                            column_index=column.column_index,
                            header=document.headers[column.column_index],
                        )
                    )
                    continue
                row_slot_ids.add(slot_id)
                applications.append(
                    CsvApplication(song_id=song.id, slot_id=slot_id)
                )

            if match.comment:
                if not match.matched_options:
                    issues.append(
                        CsvValidationIssue(
                            code="unknown_instrument",
                            message=(
                                f"Strumento non presente nella struttura: "
                                f"'{match.comment}' (brano '{song.title}')."
                            ),
                            row_number=record.row_number,
                            column_index=column.column_index,
                            header=document.headers[column.column_index],
                        )
                    )
                else:
                    comments.append(
                        CsvApplicationComment(song_id=song.id, text=match.comment)
                    )

        participants.append(
            CsvParticipant(
                row_number=record.row_number,
                full_name=full_name,
                email=(
                    record.cells[email_column.column_index] or None
                    if email_column
                    else None
                ),
                declared_instruments_raw=(
                    record.cells[instruments_column.column_index]
                    if instruments_column
                    else ""
                ),
                general_comment=(
                    record.cells[general_comment_column.column_index] or None
                    if general_comment_column
                    else None
                ),
                applications=tuple(applications),
                comments=tuple(comments),
            )
        )

    return CsvValidationResult(tuple(issues), tuple(participants))


def apply_confirmed_cell_repairs(
    document: CsvDocument,
    accepted_repairs: Sequence[tuple[int, int, str]],
) -> str:
    for row_number, column_index, accepted_value in accepted_repairs:
        if row_number < 2:
            raise ValueError("La correzione indica una riga non valida.")
        if column_index < 0 or column_index >= len(document.headers):
            raise ValueError("La correzione indica una colonna inesistente.")
        record = next(
            (record for record in document.records if record.row_number == row_number),
            None,
        )
        if record is None or column_index >= len(record.cells):
            raise ValueError("La correzione indica una cella inesistente.")
        proposal = propose_mojibake_repair(record.cells[column_index])
        if proposal is None or proposal.proposed != accepted_value:
            raise ValueError("La correzione non corrisponde a una proposta valida.")
    return apply_csv_cell_edits(document, accepted_repairs)


def apply_csv_cell_edits(
    document: CsvDocument,
    edits: Sequence[tuple[int, int, str]],
) -> str:
    rows = [list(document.headers)]
    rows.extend([list(record.cells) for record in document.records])
    row_indexes = {
        record.row_number: index + 1
        for index, record in enumerate(document.records)
    }

    for row_number, column_index, value in edits:
        if column_index < 0 or column_index >= len(document.headers):
            raise ValueError("La correzione indica una colonna inesistente.")
        row_index = 0 if row_number == 1 else row_indexes.get(row_number)
        if row_index is None:
            raise ValueError("La correzione indica una riga inesistente.")
        if row_index > 0 and column_index >= len(document.records[row_index - 1].cells):
            raise ValueError("La correzione indica una cella inesistente.")
        rows[row_index][column_index] = value.strip()

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerows(rows)
    return output.getvalue()


def _first_role(
    columns: Sequence[CsvColumnMapping], role: CsvColumnRole
) -> CsvColumnMapping | None:
    return next((column for column in columns if column.role == role), None)


def sample_csv_document(document: CsvDocument, limit: int = 10) -> list[list[str]]:
    return [list(record.cells) for record in document.records[:limit]]


def parse_csv_working_copy(text: str) -> CsvDocument:
    return parse_csv_text(text)
