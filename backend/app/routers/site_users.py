"""Gestione degli utenti dell'area pubblica, riservata all'admin.

Le rotte non sono sotto /api/public/: `require_api_auth` chiede il login admin.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Application, Confettura, Musician, SiteUser
from app.routers.public import SiteUserCreate

router = APIRouter(prefix="/api/site-users", tags=["site-users"])


class AdminSiteUserRead(BaseModel):
    id: int
    username: str
    confetture_count: int
    # Voti (candidature) nella Confettura attuale: l'admin va avvisato.
    current_votes: int


def _get_user_or_404(db: Session, user_id: int) -> SiteUser:
    user = db.get(SiteUser, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Utente non trovato."
        )
    return user


def _read_users(db: Session, user_id: int | None = None) -> list[AdminSiteUserRead]:
    query = (
        select(SiteUser, func.count(Musician.id))
        .outerjoin(Musician, Musician.site_user_id == SiteUser.id)
        .group_by(SiteUser.id)
    )
    votes_query = (
        select(Musician.site_user_id, func.count(Application.id))
        .join(Application, Application.musician_id == Musician.id)
        .join(Confettura, Confettura.id == Musician.confettura_id)
        .where(Confettura.is_public_current.is_(True))
        .group_by(Musician.site_user_id)
    )
    if user_id is not None:
        query = query.where(SiteUser.id == user_id)
        votes_query = votes_query.where(Musician.site_user_id == user_id)
    votes = {owner: count for owner, count in db.execute(votes_query)}
    rows = sorted(
        db.execute(query), key=lambda row: (row[0].username.casefold(), row[0].id)
    )
    return [
        AdminSiteUserRead(
            id=user.id,
            username=user.username,
            confetture_count=count,
            current_votes=votes.get(user.id, 0),
        )
        for user, count in rows
    ]


@router.get("", response_model=list[AdminSiteUserRead])
def list_users(db: Session = Depends(get_db)) -> list[AdminSiteUserRead]:
    return _read_users(db)


@router.patch("/{user_id}", response_model=AdminSiteUserRead)
def rename_user(
    user_id: int, payload: SiteUserCreate, db: Session = Depends(get_db)
) -> AdminSiteUserRead:
    user = _get_user_or_404(db, user_id)
    if payload.username != user.username:
        if db.scalar(select(SiteUser.id).where(SiteUser.username == payload.username)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esiste già un utente con questo nome.",
            )
        user.username = payload.username
        # Il musicista prende il nome dall'utente: va rinominato insieme a lui.
        # Gli snapshot già pubblicati restano immutati.
        for musician in db.scalars(
            select(Musician)
            .where(Musician.site_user_id == user.id)
            .order_by(Musician.id)
        ):
            musician.full_name = payload.username
            musician.short_name = None
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esiste già un musicista con questo nome in una Confettura.",
            ) from error
    return _read_users(db, user.id)[0]


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, db: Session = Depends(get_db)) -> Response:
    # Voti e assegnazioni restano: il musicista viene solo scollegato (SET NULL).
    db.delete(_get_user_or_404(db, user_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
