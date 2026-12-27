import hashlib
import json
from datetime import datetime, timezone
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    Application,
    ApplicationComment,
    Confettura,
    Import,
    InstrumentSlot,
    Musician,
    Song,
    official_song,
)
from app.schemas.csv_import import (
    CsvCellRepairRead,
    CsvColumnMapping,
    CsvColumnRead,
    CsvColumnRole,
    CsvImportRead,
    CsvResetRead,
    CsvMappingSubmit,
    CsvPreviewRead,
    CsvValidationIssueRead,
    CsvValidationRead,
)
from app.services.csv_import import (
    CsvParseError,
    parse_csv_text,
    propose_mojibake_repair,
)
from app.services.csv_workflow import (
    SongCsvOptions,
    apply_confirmed_cell_repairs,
    apply_csv_cell_edits,
    validate_csv_mapping,
)

router = APIRouter(prefix="/api/confetture", tags=["csv-import"])


def _get_confettura_or_404(db: Session, confettura_id: int) -> Confettura:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confettura non trovata.",
        )
    return confettura


def _get_import(db: Session, confettura_id: int) -> Import | None:
    return db.scalar(select(Import).where(Import.confettura_id == confettura_id))


def _get_songs(db: Session, confettura_id: int) -> list[SongCsvOptions]:
    songs = db.scalars(
        select(Song)
        .where(Song.confettura_id == confettura_id, official_song())
        .order_by(Song.position, Song.id)
    ).all()
    result = []
    for song in songs:
        slots = db.scalars(
            select(InstrumentSlot)
            .where(InstrumentSlot.song_id == song.id)
            .order_by(InstrumentSlot.position, InstrumentSlot.id)
        ).all()
        result.append(
            SongCsvOptions(
                id=song.id,
                title=song.title,
                slot_options=tuple(
                    (
                        slot.id,
                        slot.source_option_label or slot.display_name,
                    )
                    for slot in slots
                ),
            )
        )
    return result


def _suggest_column(
    header: str, songs: list[SongCsvOptions]
) -> tuple[CsvColumnRole, int | None]:
    proposal = propose_mojibake_repair(header)
    effective_header = proposal.proposed if proposal else header
    normalized = effective_header.casefold()

    matching_song = next(
        (song for song in songs if effective_header == song.title),
        None,
    )
    if matching_song:
        return CsvColumnRole.SONG, matching_song.id
    if any(token in normalized for token in ("email", "e-mail", "posta elettronica")):
        return CsvColumnRole.EMAIL, None
    if any(token in normalized for token in ("strument", "instrument")):
        return CsvColumnRole.DECLARED_INSTRUMENTS, None
    if any(token in normalized for token in ("comment", "dubbi")):
        return CsvColumnRole.GENERAL_COMMENT, None
    if normalized.strip() in ("nome", "nome e cognome", "name", "full name"):
        return CsvColumnRole.NAME, None
    return CsvColumnRole.IGNORE, None


def _preview(
    import_record: Import | None,
    songs: list[SongCsvOptions],
) -> CsvPreviewRead:
    if (
        import_record is None
        or import_record.original_csv_text is None
        or import_record.csv_sha256 is None
    ):
        return CsvPreviewRead(
            filename=None,
            sha256=None,
            imported=False,
            validated=False,
            columns=[],
            cell_repairs=[],
            sample_rows=[],
            row_numbers=[],
            row_count=0,
            mapping=None,
            cell_edits=[],
        )

    source = import_record.working_csv_text or import_record.original_csv_text
    try:
        document = parse_csv_text(source)
    except CsvParseError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Riga {error.line_number}: {error}",
        ) from error

    stored_columns: dict[int, CsvColumnMapping] = {}
    if import_record.mapping_json:
        try:
            mapping_data = json.loads(import_record.mapping_json)
            stored_columns = {
                column.column_index: column
                for column in (
                    CsvColumnMapping.model_validate(item)
                    for item in mapping_data.get("columns", [])
                )
            }
        except (json.JSONDecodeError, TypeError, ValueError):
            stored_columns = {}

    columns = []
    for index, header in enumerate(document.headers):
        proposal = propose_mojibake_repair(header)
        suggested_role, suggested_song_id = _suggest_column(header, songs)
        stored = stored_columns.get(index)
        columns.append(
            CsvColumnRead(
                column_index=index,
                header=header,
                repair_suggestion=proposal.proposed if proposal else None,
                suggested_role=stored.role if stored and stored.role else suggested_role,
                suggested_song_id=(
                    stored.song_id
                    if stored and stored.role == CsvColumnRole.SONG
                    else suggested_song_id
                ),
                sample_values=[
                    record.cells[index] for record in document.records[:10]
                ],
            )
        )

    original_document = parse_csv_text(import_record.original_csv_text)
    accepted_repairs = set()
    if import_record.mapping_json:
        try:
            stored_mapping_data = json.loads(import_record.mapping_json)
            accepted_repairs = {
                (item["row_number"], item["column_index"], item["accepted_value"])
                for item in stored_mapping_data.get("accepted_cell_repairs", [])
            }
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            accepted_repairs = set()

    cell_repairs = []
    for record in original_document.records:
        for index, value in enumerate(record.cells):
            proposal = propose_mojibake_repair(value)
            if proposal:
                cell_repairs.append(
                    CsvCellRepairRead(
                        row_number=record.row_number,
                        column_index=index,
                        header=original_document.headers[index],
                        original=proposal.original,
                        proposed=proposal.proposed,
                        accepted=(
                            record.row_number,
                            index,
                            proposal.proposed,
                        )
                        in accepted_repairs,
                    )
                )

    mapping = None
    cell_edits = []
    if import_record.mapping_json:
        stored_mapping = json.loads(import_record.mapping_json)
        mapping = [
            CsvColumnMapping.model_validate(item)
            for item in stored_mapping.get("columns", [])
        ]
        cell_edits = stored_mapping.get("cell_edits", [])

    return CsvPreviewRead(
        filename=import_record.csv_filename,
        sha256=import_record.csv_sha256,
        imported=import_record.csv_imported_at is not None,
        validated=import_record.validated_at is not None,
        columns=columns,
        cell_repairs=cell_repairs,
        sample_rows=[list(record.cells) for record in document.records],
        row_numbers=[record.row_number for record in original_document.records],
        row_count=len(document.records),
        mapping=mapping,
        cell_edits=cell_edits,
    )


def _validate_saved_mapping(
    db: Session,
    confettura_id: int,
    import_record: Import,
    document_text: str,
    mapping_data: dict,
) -> tuple[CsvValidationRead, str]:
    try:
        document = parse_csv_text(document_text)
    except CsvParseError as error:
        return (
            CsvValidationRead(
                valid=False,
                issues=[
                    CsvValidationIssueRead(
                        code="unreadable_row",
                        message=f"Riga {error.line_number}: {error}",
                        row_number=error.line_number,
                        column_index=None,
                        header=None,
                    )
                ],
                musician_count=0,
                application_count=0,
            ),
            document_text,
        )

    payload = CsvMappingSubmit.model_validate(mapping_data)
    for mapping in payload.columns:
        if mapping.column_index >= len(document.headers):
            continue
        proposal = propose_mojibake_repair(
            document.headers[mapping.column_index]
        )
        if (
            proposal
            and mapping.role == CsvColumnRole.SONG
            and mapping.header_text.strip() == proposal.original
        ):
            issue = CsvValidationIssueRead(
                code="unassociated_song_column",
                message=(
                    "Confermare o correggere l'intestazione proposta prima "
                    "di associare la colonna a un brano."
                ),
                row_number=None,
                column_index=mapping.column_index,
                header=document.headers[mapping.column_index],
            )
            return (
                CsvValidationRead(
                    valid=False,
                    issues=[issue],
                    musician_count=0,
                    application_count=0,
                ),
                document_text,
            )

    songs = _get_songs(db, confettura_id)
    working_text = document_text
    repair_edits = []
    if payload.accepted_cell_repairs:
        repair_edits = [
            (
                repair.row_number,
                repair.column_index,
                repair.accepted_value,
            )
            for repair in payload.accepted_cell_repairs
        ]
        try:
            apply_confirmed_cell_repairs(document, repair_edits)
        except ValueError as error:
            result_issue = CsvValidationIssueRead(
                code="invalid_repair",
                message=str(error),
                row_number=None,
                column_index=None,
                header=None,
            )
            return (
                CsvValidationRead(
                    valid=False,
                    issues=[result_issue],
                    musician_count=0,
                    application_count=0,
                ),
                document_text,
            )

    document = parse_csv_text(document_text)
    edits = list(repair_edits)
    edits.extend(
        (edit.row_number, edit.column_index, edit.value)
        for edit in payload.cell_edits
    )
    edits.extend(
        (1, column.column_index, column.header_text)
        for column in payload.columns
        if column.column_index < len(document.headers)
        and column.header_text.strip() != document.headers[column.column_index]
    )
    if edits:
        try:
            working_text = apply_csv_cell_edits(document, edits)
        except ValueError as error:
            result_issue = CsvValidationIssueRead(
                code="invalid_edit",
                message=str(error),
                row_number=None,
                column_index=None,
                header=None,
            )
            return (
                CsvValidationRead(
                    valid=False,
                    issues=[result_issue],
                    musician_count=0,
                    application_count=0,
                ),
                document_text,
            )

    document = parse_csv_text(working_text)
    result = validate_csv_mapping(
        document=document,
        columns=payload.columns,
        songs=songs,
        existing_musician_names=set(
            db.scalars(
                select(Musician.full_name).where(
                    Musician.confettura_id == confettura_id
                )
            ).all()
        ),
    )

    issues = [
        CsvValidationIssueRead(
            code=issue.code,
            message=issue.message,
            row_number=issue.row_number,
            column_index=issue.column_index,
            header=issue.header,
        )
        for issue in result.issues
    ]
    return (
        CsvValidationRead(
            valid=result.valid,
            issues=issues,
            musician_count=len(result.participants) if result.valid else 0,
            application_count=(
                sum(len(participant.applications) for participant in result.participants)
                if result.valid
                else 0
            ),
        ),
        working_text,
    )


@router.get("/{confettura_id}/csv", response_model=CsvPreviewRead)
def get_csv_import(
    confettura_id: int, db: Session = Depends(get_db)
) -> CsvPreviewRead:
    _get_confettura_or_404(db, confettura_id)
    return _preview(_get_import(db, confettura_id), _get_songs(db, confettura_id))


@router.post("/{confettura_id}/csv/preview", response_model=CsvPreviewRead)
async def upload_csv_preview(
    confettura_id: int,
    request: Request,
    filename: str = Query(min_length=1, max_length=255),
    db: Session = Depends(get_db),
) -> CsvPreviewRead:
    _get_confettura_or_404(db, confettura_id)
    songs = _get_songs(db, confettura_id)
    if not songs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Crea o importa la struttura dei brani prima di caricare il CSV.",
        )

    existing_import = _get_import(db, confettura_id)
    if existing_import and existing_import.csv_sha256 is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "È già presente un CSV attivo. Per sostituirlo serve "
                "ripristinare l'importazione."
            ),
        )

    safe_filename = PurePosixPath(filename.replace("\\", "/")).name.strip()
    if not safe_filename or safe_filename in (".", ".."):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Nome file CSV non valido.",
        )

    raw_csv = await request.body()
    try:
        csv_text = raw_csv.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Il file CSV deve essere codificato in UTF-8.",
        ) from error
    try:
        parse_csv_text(csv_text)
    except CsvParseError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Riga {error.line_number}: {error}",
        ) from error

    if existing_import is None:
        existing_import = Import(
            confettura_id=confettura_id,
            form_structure_json=None,
            structure_imported_at=None,
        )
        db.add(existing_import)

    existing_import.csv_filename = safe_filename
    existing_import.csv_sha256 = hashlib.sha256(raw_csv).hexdigest()
    existing_import.original_csv_text = csv_text
    existing_import.working_csv_text = csv_text
    existing_import.mapping_json = None
    existing_import.csv_imported_at = None
    existing_import.validated_at = None
    db.commit()
    db.refresh(existing_import)
    return _preview(existing_import, songs)


@router.post(
    "/{confettura_id}/csv/validate",
    response_model=CsvValidationRead,
)
def validate_csv_import(
    confettura_id: int,
    payload: CsvMappingSubmit,
    db: Session = Depends(get_db),
) -> CsvValidationRead:
    _get_confettura_or_404(db, confettura_id)
    import_record = _get_import(db, confettura_id)
    if (
        import_record is None
        or import_record.original_csv_text is None
        or import_record.csv_sha256 is None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Carica prima il CSV della Confettura.",
        )
    if import_record.csv_imported_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo CSV è già stato importato.",
        )

    validation, working_text = _validate_saved_mapping(
        db,
        confettura_id,
        import_record,
        import_record.original_csv_text,
        payload.model_dump(mode="json"),
    )
    import_record.mapping_json = payload.model_dump_json()
    import_record.working_csv_text = working_text
    import_record.validated_at = datetime.now(timezone.utc) if validation.valid else None
    db.commit()
    return validation


@router.post(
    "/{confettura_id}/csv/import",
    response_model=CsvImportRead,
)
def approve_csv_import(
    confettura_id: int, db: Session = Depends(get_db)
) -> CsvImportRead:
    _get_confettura_or_404(db, confettura_id)
    import_record = _get_import(db, confettura_id)
    if (
        import_record is None
        or import_record.original_csv_text is None
        or import_record.csv_sha256 is None
        or import_record.mapping_json is None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Carica il CSV e completa il mapping prima di approvare.",
        )
    if import_record.csv_imported_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questo CSV è già stato importato.",
        )

    validation, working_text = _validate_saved_mapping(
        db,
        confettura_id,
        import_record,
        import_record.original_csv_text,
        json.loads(import_record.mapping_json),
    )
    import_record.working_csv_text = working_text
    import_record.validated_at = datetime.now(timezone.utc) if validation.valid else None
    if not validation.valid:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Il CSV contiene errori bloccanti.",
                "issues": [issue.model_dump() for issue in validation.issues],
            },
        )

    document = parse_csv_text(working_text)
    stored_mapping = json.loads(import_record.mapping_json)
    mapping_payload = CsvMappingSubmit.model_validate(stored_mapping)
    # La validazione è ricalcolata immediatamente prima di qualsiasi scrittura.
    rechecked = validate_csv_mapping(
        document=document,
        columns=mapping_payload.columns,
        songs=_get_songs(db, confettura_id),
        existing_musician_names=set(
            db.scalars(
                select(Musician.full_name).where(
                    Musician.confettura_id == confettura_id
                )
            ).all()
        ),
    )
    if not rechecked.valid:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Il CSV contiene errori bloccanti.",
                "issues": [
                    issue.__dict__ for issue in rechecked.issues
                ],
            },
        )

    musicians_by_row: dict[int, Musician] = {}
    for participant in rechecked.participants:
        general_notes = (
            f"Commento del musicista in fase di import: {participant.general_comment}"
            if participant.general_comment
            else ""
        )
        musician = Musician(
            confettura_id=confettura_id,
            csv_import_id=import_record.id,
            full_name=participant.full_name,
            short_name=None,
            email=participant.email,
            declared_instruments_raw=participant.declared_instruments_raw,
            admin_notes=general_notes,
        )
        musicians_by_row[participant.row_number] = musician
        db.add(musician)

    try:
        db.flush()
        for participant in rechecked.participants:
            musician = musicians_by_row[participant.row_number]
            for application in participant.applications:
                db.add(
                    Application(
                        musician_id=musician.id,
                        instrument_slot_id=application.slot_id,
                        source="csv",
                    )
                )
            for comment in participant.comments:
                db.add(
                    ApplicationComment(
                        musician_id=musician.id,
                        song_id=comment.song_id,
                        text=comment.text,
                    )
                )
        import_record.csv_imported_at = datetime.now(timezone.utc)
        import_record.validated_at = datetime.now(timezone.utc)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'importazione viola un vincolo di unicità; nessun dato è stato importato.",
        ) from error

    return CsvImportRead(
        imported=True,
        musician_count=len(rechecked.participants),
        application_count=sum(
            len(participant.applications) for participant in rechecked.participants
        ),
    )


@router.post(
    "/{confettura_id}/csv/reset",
    response_model=CsvResetRead,
)
def reset_csv_import(
    confettura_id: int, db: Session = Depends(get_db)
) -> CsvResetRead:
    _get_confettura_or_404(db, confettura_id)
    import_record = _get_import(db, confettura_id)
    if import_record is None or import_record.csv_sha256 is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Non c'è un'importazione CSV da ripristinare.",
        )

    imported_musician_count = (
        db.scalar(
            select(func.count())
            .select_from(Musician)
            .where(Musician.csv_import_id == import_record.id)
        )
        or 0
    )
    imported_musician_ids = set(
        db.scalars(
            select(Musician.id).where(Musician.csv_import_id == import_record.id)
        ).all()
    )
    if import_record.csv_imported_at is not None:
        try:
            saved_mapping = CsvMappingSubmit.model_validate(
                json.loads(import_record.mapping_json or "")
            )
            name_column = next(
                column
                for column in saved_mapping.columns
                if column.role == CsvColumnRole.NAME
            )
            csv_document = parse_csv_text(
                import_record.working_csv_text or import_record.original_csv_text or ""
            )
        except (json.JSONDecodeError, StopIteration, ValueError) as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Non è possibile identificare con sicurezza tutti i dati "
                    "creati dal CSV; il ripristino è stato annullato."
                ),
            ) from error

        legacy_names = {
            record.cells[name_column.column_index]
            for record in csv_document.records
        }
        if legacy_names:
            imported_musician_ids.update(
                db.scalars(
                    select(Musician.id).where(
                        Musician.confettura_id == confettura_id,
                        Musician.csv_import_id.is_(None),
                        Musician.full_name.in_(legacy_names),
                    )
                ).all()
            )
        imported_musician_ids.update(
            db.scalars(
                select(Musician.id)
                .join(Application, Application.musician_id == Musician.id)
                .where(
                    Musician.confettura_id == confettura_id,
                    Musician.csv_import_id.is_(None),
                    Application.source == "csv",
                )
            ).all()
        )

    imported_musician_count = len(imported_musician_ids)
    if imported_musician_ids:
        db.execute(delete(Musician).where(Musician.id.in_(imported_musician_ids)))
    import_record.csv_filename = None
    import_record.csv_sha256 = None
    import_record.original_csv_text = None
    import_record.working_csv_text = None
    import_record.mapping_json = None
    import_record.csv_imported_at = None
    import_record.validated_at = None
    db.commit()
    return CsvResetRead(
        reset=True,
        deleted_musician_count=imported_musician_count,
    )
