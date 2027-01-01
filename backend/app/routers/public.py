"""Area utenti senza password (docs/06-area-utenti.md, fetta 1).

Tutte le rotte sono sotto /api/public/, quindi escluse dal login admin
(`require_api_auth`). Le rotte sulle Confetture richiedono però un utente
scelto dalla modale (chiave di sessione `site_user_id`).
"""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.domain import PROPOSAL_PENDING, PROPOSAL_REJECTED
from app.models import (
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    FavoriteSong,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    SiteUser,
    Song,
)
from app.schemas.publishing import PublishedSnapshotContentRead
from app.services.notifications import (
    BallotChanges,
    record_ballot_notification,
    record_proposal_notification,
)
from app.services.song_proposals import (
    ProposalData,
    ProposalForbidden,
    ProposalSlot,
    create_proposal,
    delete_proposal,
    update_proposal,
)
from app.services.pdf import (
    PdfStyle,
    generate_latest_snapshot_pdf,
    pdf_content_disposition,
)

router = APIRouter(prefix="/api/public", tags=["public"])

SESSION_KEY = "site_user_id"
SESSION_CREATED_KEY = "site_user_created"


class SiteUserRead(BaseModel):
    id: int
    username: str


class SiteUserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=100)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        username = value.strip()
        if not username:
            raise ValueError("Lo username è obbligatorio.")
        return username


class SessionSelect(BaseModel):
    user_id: int = Field(gt=0)


class CurrentSiteUser(BaseModel):
    user: SiteUserRead | None


class PublicConfetturaRead(BaseModel):
    id: int
    name: str
    event_date: date
    status: Literal["current", "archived"]
    has_setlist: bool
    playlist_url: str | None


class PublicSlotRead(BaseModel):
    display_name: str
    musician: str | None
    status: Literal["locked", "tentative", "open"]


class PublicSongRead(BaseModel):
    position: int
    title: str
    tonality: str | None
    public_notes: str
    slots: list[PublicSlotRead]


class PublicMusicianRead(BaseModel):
    id: int
    name: str


class PublicSetlistRead(BaseModel):
    confettura_id: int
    confettura_name: str
    event_date: date
    snapshot_kind: Literal["provisional", "official"]
    published_at: datetime
    songs: list[PublicSongRead]
    musicians: list[PublicMusicianRead]


class CurrentSetlistRead(BaseModel):
    """Scaletta della Confettura attuale, visibile senza scegliere un utente."""

    confettura_name: str | None
    playlist_url: str | None
    setlist: PublicSetlistRead | None


def _user_read(user: SiteUser) -> SiteUserRead:
    return SiteUserRead(id=user.id, username=user.username)


def _clear_session_user(request: Request) -> None:
    request.session.pop(SESSION_KEY, None)
    request.session.pop(SESSION_CREATED_KEY, None)


def _session_user(request: Request, db: Session) -> SiteUser | None:
    user_id = request.session.get(SESSION_KEY)
    user = db.get(SiteUser, user_id) if isinstance(user_id, int) else None
    # Gli id si possono ripetere (utente cancellato, database svuotato): la data
    # di creazione evita che un vecchio cookie apra l'account di un altro.
    created = request.session.get(SESSION_CREATED_KEY)
    if user is not None and created != user.created_at.isoformat():
        user = None
    if user is None:
        _clear_session_user(request)
    return user


def get_site_user(request: Request, db: Session = Depends(get_db)) -> SiteUser:
    user = _session_user(request, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Scegli il tuo utente per continuare.",
        )
    return user


def _latest_snapshot(db: Session, confettura_id: int) -> PublishedSnapshot | None:
    return db.scalar(
        select(PublishedSnapshot)
        .where(PublishedSnapshot.confettura_id == confettura_id)
        .order_by(PublishedSnapshot.published_at.desc(), PublishedSnapshot.id.desc())
        .limit(1)
    )


@router.get("/users", response_model=list[SiteUserRead])
def list_site_users(db: Session = Depends(get_db)) -> list[SiteUserRead]:
    users = db.scalars(select(SiteUser)).all()
    # Ordine alfabetico italiano, a parità di testo per id: nessun ordine nascosto.
    ordered = sorted(users, key=lambda user: (user.username.casefold(), user.id))
    return [_user_read(user) for user in ordered]


@router.post("/users", response_model=SiteUserRead, status_code=status.HTTP_201_CREATED)
def create_site_user(
    payload: SiteUserCreate, db: Session = Depends(get_db)
) -> SiteUserRead:
    # 06 D7: unico controllo è lo username identico già presente.
    if db.scalar(select(SiteUser.id).where(SiteUser.username == payload.username)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esiste già un utente con questo nome.",
        )
    user = SiteUser(username=payload.username)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esiste già un utente con questo nome.",
        ) from error
    db.refresh(user)
    return _user_read(user)


@router.get("/session", response_model=CurrentSiteUser)
def read_session(request: Request, db: Session = Depends(get_db)) -> CurrentSiteUser:
    user = _session_user(request, db)
    return CurrentSiteUser(user=_user_read(user) if user is not None else None)


@router.post("/session", response_model=CurrentSiteUser)
def select_site_user(
    payload: SessionSelect, request: Request, db: Session = Depends(get_db)
) -> CurrentSiteUser:
    user = db.get(SiteUser, payload.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Utente non trovato."
        )
    request.session[SESSION_KEY] = user.id
    request.session[SESSION_CREATED_KEY] = user.created_at.isoformat()
    return CurrentSiteUser(user=_user_read(user))


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
def leave_site_user(request: Request) -> Response:
    # Toglie solo l'utente pubblico: un'eventuale sessione admin resta.
    _clear_session_user(request)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/confetture", response_model=list[PublicConfetturaRead])
def list_public_confetture(
    _user: SiteUser = Depends(get_site_user), db: Session = Depends(get_db)
) -> list[PublicConfetturaRead]:
    confetture = db.scalars(
        select(Confettura).order_by(Confettura.event_date.desc(), Confettura.id.desc())
    ).all()
    with_snapshot = set(
        db.scalars(select(PublishedSnapshot.confettura_id).distinct()).all()
    )
    return [
        PublicConfetturaRead(
            id=confettura.id,
            name=confettura.name,
            event_date=confettura.event_date,
            status="current" if confettura.is_public_current else "archived",
            has_setlist=confettura.id in with_snapshot,
            playlist_url=confettura.playlist_url,
        )
        for confettura in confetture
    ]


def _setlist_read(confettura_id: int, snapshot: PublishedSnapshot) -> PublicSetlistRead:
    content = PublishedSnapshotContentRead.model_validate_json(snapshot.snapshot_json)
    musicians: dict[int, str] = {}
    for song in content.songs:
        for slot in song.slots:
            if slot.assignee_id is not None and slot.assignee is not None:
                musicians[slot.assignee_id] = slot.assignee
    return PublicSetlistRead(
        confettura_id=confettura_id,
        confettura_name=content.confettura_name,
        event_date=content.event_date,
        snapshot_kind=snapshot.kind,
        # SQLite perde il fuso: gli snapshot sono salvati in UTC.
        published_at=(
            snapshot.published_at.replace(tzinfo=UTC)
            if snapshot.published_at.tzinfo is None
            else snapshot.published_at
        ),
        songs=[
            PublicSongRead(
                position=song.position,
                title=song.title,
                tonality=song.tonality,
                public_notes=song.public_notes,
                slots=[
                    PublicSlotRead(
                        display_name=slot.name,
                        musician=slot.assignee,
                        status=slot.state,
                    )
                    for slot in song.slots
                ],
            )
            for song in content.songs
        ],
        musicians=[
            PublicMusicianRead(id=musician_id, name=name)
            for musician_id, name in sorted(
                musicians.items(), key=lambda item: (item[1].casefold(), item[0])
            )
        ],
    )


@router.get("/confetture/{confettura_id}/setlist", response_model=PublicSetlistRead)
def read_public_setlist(
    confettura_id: int,
    _user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> PublicSetlistRead:
    if db.get(Confettura, confettura_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Confettura non trovata."
        )
    snapshot = _latest_snapshot(db, confettura_id)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La scaletta di questa Confettura non è ancora disponibile.",
        )
    return _setlist_read(confettura_id, snapshot)


def _pdf_response(
    db: Session, confettura_id: int, musician_id: int | None, pdf_style: PdfStyle
) -> Response:
    try:
        content, filename = generate_latest_snapshot_pdf(
            db, confettura_id, musician_id, pdf_style
        )
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": pdf_content_disposition(filename)},
    )


@router.get("/confetture/{confettura_id}/pdf", response_class=Response)
def download_public_pdf(
    confettura_id: int,
    musician_id: int | None = Query(default=None, gt=0),
    mine: bool = Query(default=False),
    pdf_style: PdfStyle = Query(default="bw", alias="style"),
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> Response:
    if mine:
        # «Solo i miei brani»: il musicista dell'utente in questa Confettura.
        musician = _user_musician(db, confettura_id, user)
        if musician is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Non hai ancora brani in questa Confettura.",
            )
        musician_id = musician.id
    return _pdf_response(db, confettura_id, musician_id, pdf_style)


def _current_confettura(db: Session) -> Confettura | None:
    return db.scalar(select(Confettura).where(Confettura.is_public_current.is_(True)))


@router.get("/current-setlist", response_model=CurrentSetlistRead)
def read_current_setlist(db: Session = Depends(get_db)) -> CurrentSetlistRead:
    # Nessun utente richiesto: espone solo l'ultima scaletta pubblicata della
    # Confettura attuale, mai le archiviate né i voti.
    confettura = _current_confettura(db)
    if confettura is None:
        return CurrentSetlistRead(confettura_name=None, playlist_url=None, setlist=None)
    snapshot = _latest_snapshot(db, confettura.id)
    return CurrentSetlistRead(
        confettura_name=confettura.name,
        playlist_url=confettura.playlist_url,
        setlist=(
            _setlist_read(confettura.id, snapshot) if snapshot is not None else None
        ),
    )


@router.get("/current-setlist/pdf", response_class=Response)
def download_current_setlist_pdf(
    musician_id: int | None = Query(default=None, gt=0),
    pdf_style: PdfStyle = Query(default="bw", alias="style"),
    db: Session = Depends(get_db),
) -> Response:
    confettura = _current_confettura(db)
    if confettura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Non c'è una Confettura attuale.",
        )
    return _pdf_response(db, confettura.id, musician_id, pdf_style)


# --- Fetta 2: form di voto interno (docs/06-area-utenti.md §10) ---------------


# 01 §3 K4: «Ci tengo» su al massimo 4 brani (richiesta 2026-12-26).
MAX_FAVORITES = 4


class BallotSlotRead(BaseModel):
    id: int
    display_name: str
    family: str
    selected: bool


class BallotSongRead(BaseModel):
    id: int
    position: int
    title: str
    tonality: str | None
    note: str | None
    favorite: bool
    public_notes: str
    link: str | None
    is_proposal: bool
    proposed_by: str | None
    is_mine: bool
    slots: list[BallotSlotRead]


class BallotRead(BaseModel):
    confettura_id: int
    confettura_name: str
    event_date: date
    voting_open: bool
    has_voted: bool
    voted_at: datetime | None
    families: list[str]
    declared_families: list[str]
    declared_other: str
    general_comment: str
    max_songs: int | None
    max_favorites: int
    songs: list[BallotSongRead]


class BallotNote(BaseModel):
    song_id: int = Field(gt=0)
    text: str = Field(max_length=2000)


class BallotSubmit(BaseModel):
    declared_families: list[str] = Field(default_factory=list, max_length=50)
    declared_other: str = Field(default="", max_length=500)
    general_comment: str = Field(default="", max_length=5000)
    slot_ids: list[int] = Field(default_factory=list, max_length=2000)
    notes: list[BallotNote] = Field(default_factory=list, max_length=500)
    favorite_song_ids: list[int] = Field(default_factory=list, max_length=MAX_FAVORITES)
    # Si aggiorna solo se il campo è presente: il pulsante + non lo invia.
    max_songs: int | None = Field(default=None, ge=1, le=100)


def _visible_song():
    """Brani che gli utenti vedono: non nascosti e non proposte rifiutate."""
    return and_(
        Song.is_hidden.is_(False),
        or_(
            Song.proposal_status.is_(None),
            Song.proposal_status != PROPOSAL_REJECTED,
        ),
    )


def _get_or_create_musician(
    db: Session, confettura: Confettura, user: SiteUser
) -> Musician:
    musician = _user_musician(db, confettura.id, user)
    if musician is not None:
        return musician
    # Un musicista con lo stesso nome non ancora collegato (es. creato
    # dall'admin) viene collegato all'utente; se è di un altro utente, errore.
    musician = db.scalar(
        select(Musician).where(
            Musician.confettura_id == confettura.id,
            Musician.full_name == user.username,
        )
    )
    if musician is not None and musician.site_user_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esiste già un musicista con questo nome in questa Confettura.",
        )
    if musician is None:
        musician = Musician(
            confettura_id=confettura.id,
            full_name=user.username,
            declared_instruments_raw="",
            admin_notes="",
        )
        db.add(musician)
    musician.site_user_id = user.id
    db.flush()
    return musician


def _split_declared(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def _current_confettura_or_error(db: Session, confettura_id: int) -> Confettura:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Confettura non trovata."
        )
    if not confettura.is_public_current:
        # 06 §3: le archiviate sono in sola lettura per gli utenti.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Si può votare solo nella Confettura attuale.",
        )
    return confettura


def _user_musician(db: Session, confettura_id: int, user: SiteUser) -> Musician | None:
    return db.scalar(
        select(Musician).where(
            Musician.confettura_id == confettura_id, Musician.site_user_id == user.id
        )
    )


def _ballot(db: Session, confettura: Confettura, user: SiteUser) -> BallotRead:
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura.id, _visible_song())
            .order_by(Song.position, Song.id)
        )
    )
    song_ids = [song.id for song in songs]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(
                    InstrumentSlot.song_id, InstrumentSlot.position, InstrumentSlot.id
                )
            )
        )
        if song_ids
        else []
    )
    musician = _user_musician(db, confettura.id, user)
    selected: set[int] = set()
    notes: dict[int, str] = {}
    favorites: set[int] = set()
    if musician is not None:
        favorites = set(
            db.scalars(
                select(FavoriteSong.song_id).where(
                    FavoriteSong.musician_id == musician.id
                )
            )
        )
        selected = set(
            db.scalars(
                select(Application.instrument_slot_id).where(
                    Application.musician_id == musician.id
                )
            )
        )
        notes = {
            comment.song_id: comment.text
            for comment in db.scalars(
                select(ApplicationComment).where(
                    ApplicationComment.musician_id == musician.id
                )
            )
        }

    families = sorted({slot.family for slot in slots}, key=str.casefold)
    proposer_ids = {song.proposed_by_musician_id for song in songs} - {None}
    proposers = (
        {
            item.id: item
            for item in db.scalars(
                select(Musician).where(Musician.id.in_(proposer_ids))
            )
        }
        if proposer_ids
        else {}
    )
    declared = _split_declared(musician.declared_instruments_raw) if musician else []
    slots_by_song: dict[int, list[InstrumentSlot]] = {
        song_id: [] for song_id in song_ids
    }
    for slot in slots:
        slots_by_song[slot.song_id].append(slot)
    voted_at = musician.voted_at if musician else None
    if voted_at is not None and voted_at.tzinfo is None:
        voted_at = voted_at.replace(tzinfo=UTC)

    return BallotRead(
        confettura_id=confettura.id,
        confettura_name=confettura.name,
        event_date=confettura.event_date,
        voting_open=confettura.voting_open,
        has_voted=voted_at is not None,
        voted_at=voted_at,
        families=families,
        declared_families=[part for part in declared if part in families],
        declared_other=", ".join(part for part in declared if part not in families),
        general_comment=musician.general_comment if musician else "",
        max_songs=musician.max_songs if musician else None,
        max_favorites=MAX_FAVORITES,
        songs=[
            BallotSongRead(
                id=song.id,
                position=song.position,
                title=song.title,
                tonality=song.tonality,
                note=notes.get(song.id),
                favorite=song.id in favorites,
                public_notes=song.public_notes,
                link=song.link,
                is_proposal=song.proposal_status == PROPOSAL_PENDING,
                proposed_by=_proposer_name(proposers, song),
                is_mine=musician is not None
                and song.proposed_by_musician_id == musician.id,
                slots=[
                    BallotSlotRead(
                        id=slot.id,
                        display_name=slot.display_name,
                        family=slot.family,
                        selected=slot.id in selected,
                    )
                    for slot in slots_by_song[song.id]
                ],
            )
            for song in songs
        ],
    )


@router.get("/confetture/{confettura_id}/ballot", response_model=BallotRead)
def read_ballot(
    confettura_id: int,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> BallotRead:
    confettura = _current_confettura_or_error(db, confettura_id)
    return _ballot(db, confettura, user)


@router.post("/confetture/{confettura_id}/ballot", response_model=BallotRead)
def submit_ballot(
    confettura_id: int,
    payload: BallotSubmit,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> BallotRead:
    confettura = _current_confettura_or_error(db, confettura_id)
    if not confettura.voting_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le votazioni di questa Confettura sono chiuse.",
        )

    visible_slots = {
        slot_id: song_id
        for slot_id, song_id in db.execute(
            select(InstrumentSlot.id, InstrumentSlot.song_id)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .where(Song.confettura_id == confettura.id, _visible_song())
        )
    }
    visible_songs = set(visible_slots.values()) | set(
        db.scalars(
            select(Song.id).where(Song.confettura_id == confettura.id, _visible_song())
        )
    )
    families = {
        family
        for (family,) in db.execute(
            select(InstrumentSlot.family)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .where(Song.confettura_id == confettura.id, _visible_song())
        )
    }
    if any(slot_id not in visible_slots for slot_id in payload.slot_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uno degli strumenti scelti non appartiene a questa Confettura.",
        )
    if any(note.song_id not in visible_songs for note in payload.notes):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Una nota si riferisce a un brano che non è in questa Confettura.",
        )
    if any(song_id not in visible_songs for song_id in payload.favorite_song_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="«Ci tengo» si riferisce a un brano che non è in questa Confettura.",
        )
    if any(family not in families for family in payload.declared_families):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uno degli strumenti dichiarati non è previsto in questa Confettura.",
        )

    musician = _get_or_create_musician(db, confettura, user)

    changes = BallotChanges(first_vote=musician.voted_at is None)
    # 06 F1: il voto si può solo ampliare, mai ridurre.
    declared = _split_declared(musician.declared_instruments_raw)
    for part in [*payload.declared_families, *_split_declared(payload.declared_other)]:
        if part not in declared:
            declared.append(part)
            changes.declared.append(part)
    musician.declared_instruments_raw = ", ".join(declared)
    comment = payload.general_comment.strip()
    if comment and not musician.general_comment:
        musician.general_comment = comment
        changes.general_comment = comment

    existing_slots = set(
        db.scalars(
            select(Application.instrument_slot_id).where(
                Application.musician_id == musician.id
            )
        )
    )
    changes.slot_ids = sorted(set(payload.slot_ids) - existing_slots)
    for slot_id in changes.slot_ids:
        db.add(
            Application(
                musician_id=musician.id, instrument_slot_id=slot_id, source="form"
            )
        )
    existing_notes = set(
        db.scalars(
            select(ApplicationComment.song_id).where(
                ApplicationComment.musician_id == musician.id
            )
        )
    )
    for note in payload.notes:
        text = note.text.strip()
        if text and note.song_id not in existing_notes:
            db.add(
                ApplicationComment(
                    musician_id=musician.id, song_id=note.song_id, text=text
                )
            )
            existing_notes.add(note.song_id)
            changes.notes[note.song_id] = text
    # «Ci tengo»: solo su brani dove si suona qualcosa, al massimo 4, e come il
    # resto del voto si può solo aggiungere (06 F1).
    applied_songs = {
        visible_slots[slot_id]
        for slot_id in existing_slots | set(payload.slot_ids)
        if slot_id in visible_slots
    }
    if any(song_id not in applied_songs for song_id in payload.favorite_song_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Puoi segnare «Ci tengo» solo sui brani in cui hai scelto uno strumento.",
        )
    existing_favorites = set(
        db.scalars(
            select(FavoriteSong.song_id).where(FavoriteSong.musician_id == musician.id)
        )
    )
    new_favorites = set(payload.favorite_song_ids) - existing_favorites
    if len(existing_favorites) + len(new_favorites) > MAX_FAVORITES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Puoi segnare «Ci tengo» al massimo su {MAX_FAVORITES} brani.",
        )
    for song_id in sorted(new_favorites):
        db.add(FavoriteSong(musician_id=musician.id, song_id=song_id))
    changes.favorite_song_ids = sorted(new_favorites)
    # Il massimo di brani è una preferenza: si può cambiare finché si vota.
    if (
        "max_songs" in payload.model_fields_set
        and payload.max_songs != musician.max_songs
    ):
        musician.max_songs = payload.max_songs
        changes.max_songs_changed = True
        changes.max_songs = payload.max_songs
    if musician.voted_at is None:
        musician.voted_at = datetime.now(UTC)
    record_ballot_notification(db, musician, changes)
    db.commit()
    return _ballot(db, confettura, user)


# --- Resoconto dei voti della Confettura attuale (richiesta 2026-12-26) -------


class OverviewCandidate(BaseModel):
    name: str
    is_me: bool
    # 06 §11.2: «confirmed»/«not_chosen» solo nei brani ufficialmente completi.
    status: Literal["proposed", "confirmed", "not_chosen"]


class OverviewSlot(BaseModel):
    id: int
    display_name: str
    is_vocal: bool
    is_required: bool
    candidates: list[OverviewCandidate]


class OverviewSong(BaseModel):
    id: int
    position: int
    title: str
    tonality: str | None
    public_notes: str
    link: str | None
    is_proposal: bool
    proposed_by: str | None
    is_mine: bool
    confirmed: bool
    slots: list[OverviewSlot]


class OverviewProposal(BaseModel):
    id: int
    title: str
    status: Literal["pending", "accepted", "rejected"]
    proposed_by: str | None
    is_mine: bool
    link: str | None
    # Motivo del rifiuto scritto dall'admin: lo vedono tutti.
    rejection_reason: str | None


class OverviewRead(BaseModel):
    voters: int
    singers: int
    players: int
    songs: list[OverviewSong]
    proposals: list[OverviewProposal]


@router.get("/confetture/{confettura_id}/overview", response_model=OverviewRead)
def read_overview(
    confettura_id: int,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> OverviewRead:
    """Chi si è candidato a cosa: le proposte sono visibili a tutti (06 §6).

    Solo nomi e strumenti: niente note personali, e-mail o note admin.
    06 §11.1: chi non ha ancora votato non lo vede (voto alla cieca).
    """
    confettura = _current_confettura_or_error(db, confettura_id)
    me = _user_musician(db, confettura.id, user)
    if me is None or me.voted_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vota prima per vedere come siamo messi.",
        )
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura.id, _visible_song())
            .order_by(Song.position, Song.id)
        )
    )
    song_ids = [song.id for song in songs]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(
                    InstrumentSlot.song_id, InstrumentSlot.position, InstrumentSlot.id
                )
            )
        )
        if song_ids
        else []
    )
    slot_ids = [slot.id for slot in slots]
    musicians = {
        musician.id: musician
        for musician in db.scalars(
            select(Musician).where(Musician.confettura_id == confettura.id)
        )
    }
    applied: dict[int, set[int]] = {slot_id: set() for slot_id in slot_ids}
    confirmed: dict[int, int] = {}
    locked: set[int] = set()
    if slot_ids:
        for slot_id, musician_id in db.execute(
            select(Application.instrument_slot_id, Application.musician_id).where(
                Application.instrument_slot_id.in_(slot_ids)
            )
        ):
            applied[slot_id].add(musician_id)
        for slot_id, musician_id, is_locked in db.execute(
            select(
                Assignment.instrument_slot_id,
                Assignment.musician_id,
                Assignment.is_locked,
            ).where(Assignment.instrument_slot_id.in_(slot_ids))
        ):
            confirmed[slot_id] = musician_id
            if is_locked:
                locked.add(slot_id)

    # Brano ufficialmente completo: obbligatori coperti e tutto bloccato.
    song_confirmed: dict[int, bool] = {}
    for song in songs:
        song_slots = [slot for slot in slots if slot.song_id == song.id]
        assigned = [slot for slot in song_slots if slot.id in confirmed]
        song_confirmed[song.id] = (
            song.proposal_status != PROPOSAL_PENDING
            and bool(assigned)
            and all(slot.id in confirmed for slot in song_slots if slot.is_required)
            and all(slot.id in locked for slot in assigned)
        )

    singers: set[int] = set()
    players: set[int] = set()
    slots_by_song: dict[int, list[OverviewSlot]] = {song_id: [] for song_id in song_ids}
    for slot in slots:
        people = set(applied[slot.id])
        if slot.id in confirmed:
            people.add(confirmed[slot.id])
        (singers if slot.is_vocal else players).update(people)
        is_final = song_confirmed[slot.song_id]
        candidates = [
            OverviewCandidate(
                name=musicians[musician_id].full_name,
                is_me=musicians[musician_id].site_user_id == user.id,
                status=(
                    "proposed"
                    if not is_final
                    else "confirmed"
                    if confirmed.get(slot.id) == musician_id
                    else "not_chosen"
                ),
            )
            for musician_id in people
        ]
        # Prima il confermato, poi ordine alfabetico: nessun ordine nascosto per id.
        candidates.sort(
            key=lambda item: (item.status != "confirmed", item.name.casefold())
        )
        slots_by_song[slot.song_id].append(
            OverviewSlot(
                id=slot.id,
                display_name=slot.display_name,
                is_vocal=slot.is_vocal,
                is_required=slot.is_required,
                candidates=candidates,
            )
        )

    voters = sum(
        1
        for musician in musicians.values()
        if musician.voted_at is not None
        or any(musician.id in people for people in applied.values())
    )
    return OverviewRead(
        voters=voters,
        singers=len(singers),
        players=len(players),
        songs=[
            OverviewSong(
                id=song.id,
                position=song.position,
                title=song.title,
                tonality=song.tonality,
                public_notes=song.public_notes,
                link=song.link,
                is_proposal=song.proposal_status == PROPOSAL_PENDING,
                proposed_by=_proposer_name(musicians, song),
                is_mine=song.proposed_by_musician_id == me.id,
                confirmed=song_confirmed[song.id],
                slots=slots_by_song[song.id],
            )
            for song in songs
        ],
        proposals=[
            OverviewProposal(
                id=song.id,
                title=song.title,
                status=song.proposal_status,
                proposed_by=_proposer_name(musicians, song),
                is_mine=song.proposed_by_musician_id == me.id,
                link=song.link,
                rejection_reason=(
                    song.admin_notes or None
                    if song.proposal_status == PROPOSAL_REJECTED
                    else None
                ),
            )
            for song in db.scalars(
                select(Song)
                .where(
                    Song.confettura_id == confettura.id,
                    Song.proposal_status.is_not(None),
                )
                .order_by(Song.created_at.desc(), Song.id.desc())
            )
        ],
    )


def _proposer_name(musicians: dict[int, Musician], song: Song) -> str | None:
    proposer = musicians.get(song.proposed_by_musician_id or 0)
    return proposer.full_name if proposer else None


# --- Canzoni proposte dagli utenti (06 §11.3) --------------------------------


class ProposalSlotWrite(BaseModel):
    id: int | None = Field(default=None, gt=0)
    display_name: str = Field(min_length=1, max_length=100)
    family: str | None = Field(default=None, max_length=100)
    i_play: bool = False

    @field_validator("display_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il nome dello strumento è obbligatorio.")
        return value


class SongProposalWrite(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    link: str | None = Field(default=None, max_length=500)
    note: str = Field(default="", max_length=2000)
    slots: list[ProposalSlotWrite] = Field(default_factory=list, max_length=30)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il titolo è obbligatorio.")
        return value

    @field_validator("link")
    @classmethod
    def check_link(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        if not value.startswith(("http://", "https://")):
            raise ValueError("Il link deve iniziare con http:// o https://.")
        return value


class SongProposalCreated(BaseModel):
    id: int


def _proposal_data(payload: SongProposalWrite) -> ProposalData:
    return ProposalData(
        title=payload.title,
        link=payload.link,
        note=payload.note.strip(),
        slots=[
            ProposalSlot(
                id=item.id,
                display_name=item.display_name,
                family=item.family,
                i_play=item.i_play,
            )
            for item in payload.slots
        ],
    )


def _open_confettura_or_error(db: Session, confettura_id: int) -> Confettura:
    confettura = _current_confettura_or_error(db, confettura_id)
    if not confettura.voting_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le votazioni di questa Confettura sono chiuse.",
        )
    return confettura


def _proposal_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, ProposalForbidden):
        return HTTPException(status.HTTP_403_FORBIDDEN, detail=str(error))
    return HTTPException(status.HTTP_409_CONFLICT, detail=str(error))


@router.post(
    "/confetture/{confettura_id}/song-proposals",
    response_model=SongProposalCreated,
    status_code=status.HTTP_201_CREATED,
)
def post_song_proposal(
    confettura_id: int,
    payload: SongProposalWrite,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> SongProposalCreated:
    confettura = _open_confettura_or_error(db, confettura_id)
    musician = _get_or_create_musician(db, confettura, user)
    song = create_proposal(db, confettura, musician, _proposal_data(payload))
    record_proposal_notification(db, musician, song)
    db.commit()
    return SongProposalCreated(id=song.id)


def _proposal_confettura(db: Session, song_id: int) -> Confettura:
    song = db.get(Song, song_id)
    if song is None or song.proposal_status is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Proposta non trovata.")
    return _open_confettura_or_error(db, song.confettura_id)


@router.put("/song-proposals/{song_id}", response_model=SongProposalCreated)
def put_song_proposal(
    song_id: int,
    payload: SongProposalWrite,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> SongProposalCreated:
    confettura = _proposal_confettura(db, song_id)
    try:
        update_proposal(
            db,
            song_id,
            _user_musician(db, confettura.id, user),
            _proposal_data(payload),
        )
    except (LookupError, ValueError, ProposalForbidden) as error:
        db.rollback()
        raise _proposal_error(error) from error
    db.commit()
    return SongProposalCreated(id=song_id)


@router.delete("/song-proposals/{song_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_song_proposal(
    song_id: int,
    user: SiteUser = Depends(get_site_user),
    db: Session = Depends(get_db),
) -> Response:
    confettura = _proposal_confettura(db, song_id)
    try:
        delete_proposal(db, song_id, _user_musician(db, confettura.id, user))
    except (LookupError, ValueError, ProposalForbidden) as error:
        db.rollback()
        raise _proposal_error(error) from error
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
