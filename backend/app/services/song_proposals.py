"""Canzoni proposte dagli utenti (docs/06-area-utenti.md §11.3)."""

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    Confettura,
    FavoriteSong,
    InstrumentSlot,
    Musician,
    Song,
    official_song,
)
from app.models.domain import PROPOSAL_ACCEPTED, PROPOSAL_PENDING, PROPOSAL_REJECTED
from app.services.slot_families import slot_family_for


@dataclass
class ProposalSlot:
    id: int | None
    display_name: str
    family: str | None
    i_play: bool


@dataclass
class ProposalData:
    title: str
    link: str | None
    note: str
    slots: list[ProposalSlot]


class ProposalForbidden(Exception):
    """L'utente non può modificare questa proposta."""


def _sync_slots(
    db: Session, song: Song, musician: Musician, slots: list[ProposalSlot]
) -> None:
    existing = {
        slot.id: slot
        for slot in db.scalars(
            select(InstrumentSlot).where(InstrumentSlot.song_id == song.id)
        )
    }
    if any(item.id is not None and item.id not in existing for item in slots):
        raise ValueError("Uno degli strumenti non appartiene a questa proposta.")
    keep = {item.id for item in slots if item.id is not None}
    removed = [slot_id for slot_id in existing if slot_id not in keep]
    if removed:
        # 06 §11.3: togliere uno strumento cancella anche le candidature.
        db.execute(delete(InstrumentSlot).where(InstrumentSlot.id.in_(removed)))
    mine = set(
        db.scalars(
            select(Application.instrument_slot_id).where(
                Application.musician_id == musician.id
            )
        )
    )
    for position, item in enumerate(slots):
        family = slot_family_for(item.display_name, item.family)
        if item.id is None:
            slot = InstrumentSlot(
                song_id=song.id,
                display_name=item.display_name,
                family=family.family,
                is_vocal=family.is_vocal,
                is_required=True,
                position=position,
                admin_notes="",
            )
            db.add(slot)
            db.flush()
        else:
            slot = existing[item.id]
            slot.display_name = item.display_name
            slot.family = family.family
            slot.is_vocal = family.is_vocal
            slot.position = position
        if item.i_play and slot.id not in mine:
            db.add(
                Application(
                    musician_id=musician.id, instrument_slot_id=slot.id, source="form"
                )
            )
        elif not item.i_play and slot.id in mine:
            db.execute(
                delete(Application).where(
                    Application.musician_id == musician.id,
                    Application.instrument_slot_id == slot.id,
                )
            )


def create_proposal(
    db: Session, confettura: Confettura, musician: Musician, data: ProposalData
) -> Song:
    last = db.scalar(
        select(func.max(Song.position)).where(Song.confettura_id == confettura.id)
    )
    song = Song(
        confettura_id=confettura.id,
        title=data.title,
        position=(last if last is not None else -1) + 1,
        public_notes=data.note,
        admin_notes="",
        almost_rule="auto",
        is_hidden=False,
        is_admin_validated=False,
        proposal_status=PROPOSAL_PENDING,
        proposed_by_musician_id=musician.id,
        link=data.link,
    )
    db.add(song)
    db.flush()
    _sync_slots(db, song, musician, data.slots)
    return song


def _own_pending(db: Session, song_id: int, musician: Musician | None) -> Song:
    song = db.get(Song, song_id)
    if song is None or song.proposal_status is None:
        raise LookupError("Proposta non trovata.")
    if musician is None or song.proposed_by_musician_id != musician.id:
        raise ProposalForbidden("Puoi modificare solo le canzoni proposte da te.")
    if song.proposal_status != PROPOSAL_PENDING:
        raise ValueError("L'admin ha già deciso su questa proposta.")
    return song


def update_proposal(
    db: Session, song_id: int, musician: Musician | None, data: ProposalData
) -> Song:
    song = _own_pending(db, song_id, musician)
    song.title = data.title
    song.link = data.link
    song.public_notes = data.note
    _sync_slots(db, song, musician, data.slots)
    return song


def delete_proposal(db: Session, song_id: int, musician: Musician | None) -> None:
    song = _own_pending(db, song_id, musician)
    db.execute(delete(Song).where(Song.id == song.id))


def _pending(db: Session, song_id: int) -> Song:
    song = db.get(Song, song_id)
    if song is None or song.proposal_status is None:
        raise LookupError("Proposta non trovata.")
    if song.proposal_status != PROPOSAL_PENDING:
        raise ValueError("Su questa proposta è già stato deciso.")
    return song


def accept_proposal(db: Session, song_id: int) -> Song:
    """Diventa un brano ufficiale in fondo alla scaletta, con le candidature."""
    song = _pending(db, song_id)
    last = db.scalar(
        select(func.max(Song.position)).where(
            Song.confettura_id == song.confettura_id, official_song()
        )
    )
    song.position = (last if last is not None else -1) + 1
    song.proposal_status = PROPOSAL_ACCEPTED
    db.commit()
    db.refresh(song)
    return song


def reject_proposal(db: Session, song_id: int, reason: str = "") -> Song:
    """Sparisce per gli utenti; le candidature vengono cancellate.

    Il motivo va in `admin_notes`, sempre vuoto finché la proposta è in attesa:
    così il database online non cambia struttura (richiesta 2027-01-01).
    """
    song = _pending(db, song_id)
    slot_ids = select(InstrumentSlot.id).where(InstrumentSlot.song_id == song.id)
    db.execute(delete(Application).where(Application.instrument_slot_id.in_(slot_ids)))
    # Un «Ci tengo» su una canzone rifiutata non deve occupare uno dei 4 posti.
    db.execute(delete(FavoriteSong).where(FavoriteSong.song_id == song.id))
    song.proposal_status = PROPOSAL_REJECTED
    song.admin_notes = reason.strip()
    db.commit()
    db.refresh(song)
    return song
