from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.config import settings
from app.models import Confettura
from app.schemas.confettura import ConfetturaCreate, ConfetturaRead, ConfetturaUpdate
from app.schemas.publishing import (
    PublishRequest,
    PublishedSnapshotRead,
)
from app.schemas.publish_site import PublishToSiteRead
from app.services.publish_github import (
    GitHubPublishError,
    publish_latest_snapshot_to_github,
)
from app.services.publishing import (
    create_published_snapshot,
    list_published_snapshots,
)

router = APIRouter(prefix="/api/confetture", tags=["confetture"])


def _conflict_error(error: IntegrityError) -> HTTPException:
    message = str(error.orig)
    if (
        "uq_confetture_single_public_current" in message
        or "confetture.is_public_current" in message
    ):
        detail = "Esiste già una Confettura pubblica corrente."
    elif "confetture.name" in message or "uq_confetture_name" in message:
        detail = "Esiste già una Confettura con questo nome."
    else:
        detail = "La modifica viola un vincolo del database."
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _get_confettura_or_404(db: Session, confettura_id: int) -> Confettura:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confettura non trovata.",
        )
    return confettura


def _archive_other_current(db: Session, keep_id: int | None) -> None:
    # 06 §3: una sola Confettura attuale; segnarne una archivia la precedente.
    statement = update(Confettura).where(Confettura.is_public_current.is_(True))
    if keep_id is not None:
        statement = statement.where(Confettura.id != keep_id)
    db.execute(statement.values(is_public_current=False))
    db.flush()


@router.get("", response_model=list[ConfetturaRead])
def list_confetture(db: Session = Depends(get_db)) -> list[Confettura]:
    return list(
        db.scalars(
            select(Confettura).order_by(
                Confettura.event_date.desc(), Confettura.id.desc()
            )
        )
    )


@router.post("", response_model=ConfetturaRead, status_code=status.HTTP_201_CREATED)
def create_confettura(
    payload: ConfetturaCreate, db: Session = Depends(get_db)
) -> Confettura:
    if payload.is_public_current:
        _archive_other_current(db, keep_id=None)
    confettura = Confettura(
        name=payload.name,
        event_date=payload.event_date,
        form_url=str(payload.form_url) if payload.form_url else None,
        playlist_url=str(payload.playlist_url) if payload.playlist_url else None,
        is_public_current=payload.is_public_current,
        voting_open=payload.voting_open,
    )
    db.add(confettura)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise _conflict_error(error) from error
    db.refresh(confettura)
    return confettura


@router.get("/{confettura_id}", response_model=ConfetturaRead)
def get_confettura(confettura_id: int, db: Session = Depends(get_db)) -> Confettura:
    return _get_confettura_or_404(db, confettura_id)


@router.post(
    "/{confettura_id}/publish",
    response_model=PublishedSnapshotRead,
    status_code=status.HTTP_201_CREATED,
)
def publish_confettura(
    confettura_id: int,
    payload: PublishRequest,
    db: Session = Depends(get_db),
) -> PublishedSnapshotRead:
    try:
        return create_published_snapshot(db, confettura_id, payload.kind)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@router.get(
    "/{confettura_id}/snapshots",
    response_model=list[PublishedSnapshotRead],
)
def read_published_snapshots(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> list[PublishedSnapshotRead]:
    try:
        return list_published_snapshots(db, confettura_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@router.post(
    "/{confettura_id}/publish-to-site",
    response_model=PublishToSiteRead,
)
def publish_confettura_to_site(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> PublishToSiteRead:
    try:
        return publish_latest_snapshot_to_github(db, confettura_id, settings)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except GitHubPublishError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error


@router.patch("/{confettura_id}", response_model=ConfetturaRead)
def update_confettura(
    confettura_id: int,
    payload: ConfetturaUpdate,
    db: Session = Depends(get_db),
) -> Confettura:
    confettura = _get_confettura_or_404(db, confettura_id)
    updates = payload.model_dump(exclude_unset=True)
    for field in ("form_url", "playlist_url"):
        if field in updates and updates[field] is not None:
            updates[field] = str(updates[field])
    if updates.get("is_public_current"):
        _archive_other_current(db, keep_id=confettura.id)
    for field, value in updates.items():
        setattr(confettura, field, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise _conflict_error(error) from error
    db.refresh(confettura)
    return confettura


@router.delete("/{confettura_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_confettura(confettura_id: int, db: Session = Depends(get_db)) -> Response:
    confettura = _get_confettura_or_404(db, confettura_id)
    db.delete(confettura)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
