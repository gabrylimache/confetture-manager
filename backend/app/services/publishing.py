"""Create and read immutable, privacy-safe published snapshots (PUB-2–PUB-4)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assignment,
    Confettura,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
    official_song,
)
from app.schemas.publishing import (
    PublishedSnapshotContentRead,
    PublishedSnapshotRead,
    SnapshotKind,
)

SNAPSHOT_SCHEMA_VERSION = 1


def _snapshot_content(
    db: Session, confettura: Confettura
) -> PublishedSnapshotContentRead:
    songs = list(
        db.scalars(
            select(Song)
            .where(
                Song.confettura_id == confettura.id,
                Song.is_hidden.is_(False),
                official_song(),
            )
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
    assignments_by_slot: dict[int, tuple[int, str, str | None, bool]] = {}
    if slot_ids:
        assignments_by_slot = {
            slot_id: (musician_id, musician_name, short_name, is_locked)
            for slot_id, musician_id, musician_name, short_name, is_locked in db.execute(
                select(
                    Assignment.instrument_slot_id,
                    Musician.id,
                    Musician.full_name,
                    Musician.short_name,
                    Assignment.is_locked,
                )
                .join(Musician, Musician.id == Assignment.musician_id)
                .where(Assignment.instrument_slot_id.in_(slot_ids))
            )
        }

    slots_by_song: dict[int, list[InstrumentSlot]] = {
        song_id: [] for song_id in song_ids
    }
    for slot in slots:
        slots_by_song[slot.song_id].append(slot)

    return PublishedSnapshotContentRead(
        confettura_name=confettura.name,
        event_date=confettura.event_date,
        songs=[
            {
                "position": song.position,
                "title": song.title,
                "tonality": song.tonality,
                "public_notes": song.public_notes,
                "slots": [
                    {
                        "name": slot.display_name,
                        "assignee": (
                            assignments_by_slot[slot.id][1]
                            if slot.id in assignments_by_slot
                            else None
                        ),
                        "assignee_id": (
                            assignments_by_slot[slot.id][0]
                            if slot.id in assignments_by_slot
                            else None
                        ),
                        "assignee_short_name": (
                            assignments_by_slot[slot.id][2]
                            if slot.id in assignments_by_slot
                            else None
                        ),
                        "state": (
                            "locked"
                            if slot.id in assignments_by_slot
                            and assignments_by_slot[slot.id][3]
                            else "tentative"
                            if slot.id in assignments_by_slot
                            else "open"
                        ),
                    }
                    for slot in slots_by_song[song.id]
                ],
            }
            for song in songs
        ],
    )


def _read_snapshot(row: PublishedSnapshot) -> PublishedSnapshotRead:
    if row.kind not in ("provisional", "official"):
        raise ValueError("Tipo di snapshot non valido nel database.")
    kind: SnapshotKind = "provisional" if row.kind == "provisional" else "official"
    published_at = row.published_at
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return PublishedSnapshotRead(
        id=row.id,
        kind=kind,
        schema_version=row.schema_version,
        published_at=published_at,
        snapshot=PublishedSnapshotContentRead.model_validate_json(row.snapshot_json),
    )


def create_published_snapshot(
    db: Session, confettura_id: int, kind: SnapshotKind
) -> PublishedSnapshotRead:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise LookupError("Confettura non trovata.")

    content = _snapshot_content(db, confettura)
    published_at = datetime.now(timezone.utc)
    row = PublishedSnapshot(
        confettura_id=confettura_id,
        kind=kind,
        schema_version=SNAPSHOT_SCHEMA_VERSION,
        snapshot_json=content.model_dump_json(),
        published_at=published_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _read_snapshot(row)


def list_published_snapshots(
    db: Session, confettura_id: int
) -> list[PublishedSnapshotRead]:
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")
    rows = db.scalars(
        select(PublishedSnapshot)
        .where(PublishedSnapshot.confettura_id == confettura_id)
        .order_by(PublishedSnapshot.published_at.desc(), PublishedSnapshot.id.desc())
    )
    return [_read_snapshot(row) for row in rows]
