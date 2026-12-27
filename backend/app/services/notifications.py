"""Notifiche per l'admin: voti e aggiunte degli utenti (richiesta 2026-12-27)."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    AdminNotification,
    AdminNotificationSong,
    Confettura,
    InstrumentSlot,
    Musician,
    Song,
)

FIRST_VOTE = "first_vote"
ADDITION = "addition"
SONG_PROPOSAL = "song_proposal"
READ_HISTORY_LIMIT = 50
_PREVIEW = 140


def _preview(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _PREVIEW else f"{text[: _PREVIEW - 1]}…"


@dataclass
class BallotChanges:
    """Cosa ha aggiunto un invio del form rispetto a prima."""

    first_vote: bool
    slot_ids: list[int] = field(default_factory=list)
    notes: dict[int, str] = field(default_factory=dict)
    favorite_song_ids: list[int] = field(default_factory=list)
    declared: list[str] = field(default_factory=list)
    general_comment: str = ""
    max_songs_changed: bool = False
    max_songs: int | None = None


def record_ballot_notification(
    db: Session, musician: Musician, changes: BallotChanges
) -> AdminNotification | None:
    """Aggiunge alla sessione la notifica dell'invio; nessuna se non è cambiato nulla."""
    songs: dict[int, Song] = {}
    song_ids = {*changes.notes, *changes.favorite_song_ids}
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.id.in_(changes.slot_ids))
                .order_by(InstrumentSlot.position, InstrumentSlot.id)
            )
        )
        if changes.slot_ids
        else []
    )
    song_ids |= {slot.song_id for slot in slots}
    if song_ids:
        songs = {
            song.id: song
            for song in db.scalars(select(Song).where(Song.id.in_(song_ids)))
        }

    def song_order(song_id: int) -> tuple[int, int]:
        return (songs[song_id].position, song_id)

    details: list[str] = []
    if slots:
        by_song: dict[int, list[str]] = {}
        for slot in slots:
            by_song.setdefault(slot.song_id, []).append(slot.display_name)
        details.extend(
            f"{', '.join(names)} in «{songs[song_id].title}»"
            for song_id, names in sorted(
                by_song.items(), key=lambda item: song_order(item[0])
            )
        )
    if changes.favorite_song_ids:
        titles = ", ".join(
            f"«{songs[song_id].title}»"
            for song_id in sorted(changes.favorite_song_ids, key=song_order)
        )
        details.append(f"Ci tengo: {titles}")
    for song_id in sorted(changes.notes, key=song_order):
        details.append(
            f"Nota su «{songs[song_id].title}»: {_preview(changes.notes[song_id])}"
        )
    if changes.declared:
        details.append(f"Suona: {', '.join(changes.declared)}")
    if changes.max_songs_changed:
        details.append(
            f"Massimo brani: {changes.max_songs}"
            if changes.max_songs
            else "Massimo brani tolto"
        )
    if changes.general_comment:
        details.append(f"Commento: {_preview(changes.general_comment)}")

    if not details and not changes.first_vote:
        return None
    notification = AdminNotification(
        confettura_id=musician.confettura_id,
        musician_id=musician.id,
        kind=FIRST_VOTE if changes.first_vote else ADDITION,
        details=json.dumps(details, ensure_ascii=False),
    )
    db.add(notification)
    db.flush()
    db.add_all(
        AdminNotificationSong(notification_id=notification.id, song_id=song_id)
        for song_id in sorted(song_ids)
    )
    return notification


def record_proposal_notification(db: Session, musician: Musician, song: Song) -> None:
    """Nuova canzone proposta da un utente (06 §11.3)."""
    slots = list(
        db.scalars(
            select(InstrumentSlot)
            .where(InstrumentSlot.song_id == song.id)
            .order_by(InstrumentSlot.position, InstrumentSlot.id)
        )
    )
    details = [f"«{song.title}»"]
    if slots:
        details.append(f"Strumenti: {', '.join(slot.display_name for slot in slots)}")
    if song.link:
        details.append(f"Link: {song.link}")
    if song.public_notes:
        details.append(f"Nota: {_preview(song.public_notes)}")
    notification = AdminNotification(
        confettura_id=song.confettura_id,
        musician_id=musician.id,
        kind=SONG_PROPOSAL,
        details=json.dumps(details, ensure_ascii=False),
    )
    db.add(notification)
    db.flush()
    db.add(AdminNotificationSong(notification_id=notification.id, song_id=song.id))


@dataclass
class NotificationRow:
    id: int
    confettura_id: int
    confettura_name: str
    musician_name: str
    kind: str
    details: list[str]
    song_ids: list[int]
    unread_song_ids: list[int]
    created_at: datetime
    read_at: datetime | None


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def list_notifications(db: Session) -> tuple[int, list[NotificationRow]]:
    """Tutte le notifiche da leggere più le ultime già lette, recenti prima."""
    base = (
        select(AdminNotification, Confettura.name, Musician.full_name)
        .join(Confettura, Confettura.id == AdminNotification.confettura_id)
        .join(Musician, Musician.id == AdminNotification.musician_id)
        .order_by(AdminNotification.created_at.desc(), AdminNotification.id.desc())
    )
    unread = list(db.execute(base.where(AdminNotification.read_at.is_(None))))
    read = list(
        db.execute(
            base.where(AdminNotification.read_at.is_not(None)).limit(READ_HISTORY_LIMIT)
        )
    )
    rows = unread + read
    ids = [notification.id for notification, _, _ in rows]
    songs: dict[int, list[int]] = {}
    unread_songs: dict[int, list[int]] = {}
    if ids:
        for notification_id, song_id, read_at in db.execute(
            select(
                AdminNotificationSong.notification_id,
                AdminNotificationSong.song_id,
                AdminNotificationSong.read_at,
            ).where(AdminNotificationSong.notification_id.in_(ids))
        ):
            songs.setdefault(notification_id, []).append(song_id)
            if read_at is None:
                unread_songs.setdefault(notification_id, []).append(song_id)
    return len(unread), [
        NotificationRow(
            id=notification.id,
            confettura_id=notification.confettura_id,
            confettura_name=confettura_name,
            musician_name=musician_name,
            kind=notification.kind,
            details=json.loads(notification.details),
            song_ids=sorted(songs.get(notification.id, [])),
            unread_song_ids=(
                sorted(unread_songs.get(notification.id, []))
                if notification.read_at is None
                else []
            ),
            created_at=_aware(notification.created_at),
            read_at=_aware(notification.read_at),
        )
        for notification, confettura_name, musician_name in rows
    ]


def mark_notifications_read(
    db: Session,
    *,
    notification_ids: list[int],
    song_id: int | None,
    confettura_id: int | None,
    everything: bool,
) -> int:
    """Segna come lette le notifiche scelte; restituisce quante sono cambiate.

    Con `song_id` si segna visto solo quel brano: la notifica diventa letta
    quando tutti i suoi brani sono stati visti.
    """
    now = datetime.now(UTC)
    if song_id is not None and not (everything or notification_ids or confettura_id):
        db.execute(
            update(AdminNotificationSong)
            .where(
                AdminNotificationSong.song_id == song_id,
                AdminNotificationSong.read_at.is_(None),
                AdminNotificationSong.notification_id.in_(
                    select(AdminNotification.id).where(
                        AdminNotification.read_at.is_(None)
                    )
                ),
            )
            .values(read_at=now)
            .execution_options(synchronize_session=False)
        )
        still_unread = select(AdminNotificationSong.notification_id).where(
            AdminNotificationSong.read_at.is_(None)
        )
        result = db.execute(
            update(AdminNotification)
            .where(
                AdminNotification.read_at.is_(None),
                AdminNotification.id.in_(
                    select(AdminNotificationSong.notification_id).where(
                        AdminNotificationSong.song_id == song_id
                    )
                ),
                AdminNotification.id.not_in(still_unread),
            )
            .values(read_at=now)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        return result.rowcount or 0

    statement = select(AdminNotification.id).where(AdminNotification.read_at.is_(None))
    if not everything:
        if not (notification_ids or confettura_id is not None):
            return 0
        if notification_ids:
            statement = statement.where(AdminNotification.id.in_(notification_ids))
        if confettura_id is not None:
            statement = statement.where(
                AdminNotification.confettura_id == confettura_id
            )
    ids = list(db.scalars(statement))
    if not ids:
        return 0
    db.execute(
        update(AdminNotification)
        .where(AdminNotification.id.in_(ids))
        .values(read_at=now)
        .execution_options(synchronize_session=False)
    )
    db.execute(
        update(AdminNotificationSong)
        .where(
            AdminNotificationSong.notification_id.in_(ids),
            AdminNotificationSong.read_at.is_(None),
        )
        .values(read_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return len(ids)
