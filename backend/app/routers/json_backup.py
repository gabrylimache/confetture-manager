"""Authenticated JSON backup endpoints (BKP-1–BKP-4)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.confettura import ConfetturaRead
from app.schemas.json_backup import ConfetturaBackupImportRequest
from app.services.json_backup import (
    backup_json_bytes,
    export_confettura_backup,
    export_json_filename,
    import_confettura_backup,
    json_content_disposition,
)

router = APIRouter(prefix="/api/confetture", tags=["json-backup"])


@router.get("/{confettura_id}/export/json")
def export_confettura_json(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> Response:
    try:
        backup = export_confettura_backup(db, confettura_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    return Response(
        content=backup_json_bytes(backup),
        media_type="application/json",
        headers={
            "Content-Disposition": json_content_disposition(
                export_json_filename(backup.confettura.name)
            )
        },
    )


@router.post(
    "/import/json",
    response_model=ConfetturaRead,
    status_code=status.HTTP_201_CREATED,
)
def import_confettura_json(
    payload: ConfetturaBackupImportRequest,
    db: Session = Depends(get_db),
) -> ConfetturaRead:
    try:
        confettura = import_confettura_backup(
            db,
            payload.backup,
            payload.name_override,
        )
    except FileExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il backup contiene dati in conflitto e non è stato importato.",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    return ConfetturaRead.model_validate(confettura)
