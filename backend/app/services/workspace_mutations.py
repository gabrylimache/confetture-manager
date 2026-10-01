"""Application mutations used by the admin workspace (DOM-10, UI-3, UI-6)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    Assignment,
    Confettura,
    InstrumentSlot,
    Musician,
    Song,
)
from app.schemas.workspace_mutations import (
    WorkspaceAssignmentCreate,
    WorkspaceSlotCreate,
    WorkspaceSlotUpdate,
    WorkspaceSongUpdate,
)
from app.services.algorithm_run import save_workspace_undo
from app.services.slot_families import propose_slot_family


class DoubleRoleConflict(ValueError):
    """Manual non-vocal double role needs explicit admin confirmation (MUS-3)."""


def _get_song(db: Session, song_id: int) -> Song:
    song = db.get(Song, song_id)
    if song is None:
        raise LookupError("Brano non trovato.")
    return song


def _get_slot_and_song(db: Session, slot_id: int) -> tuple[InstrumentSlot, Song]:
    row = db.execute(
        select(InstrumentSlot, Song)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .where(InstrumentSlot.id == slot_id)
    ).one_or_none()
    if row is None:
        raise LookupError("Slot non trovato.")
    return row


def update_song(
    db: Session, song_id: int, payload: WorkspaceSongUpdate
) -> bool:
    song = _get_song(db, song_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes or all(getattr(song, key) == value for key, value in changes.items()):
        return False

    confettura_id = song.confettura_id
    save_workspace_undo(db, confettura_id, "song_update")
    for key, value in changes.items():
        setattr(song, key, value)
    db.commit()
    return True


def add_song_slot(
    db: Session, song_id: int, payload: WorkspaceSlotCreate
) -> InstrumentSlot:
    song = _get_song(db, song_id)
    proposal = propose_slot_family(payload.display_name)
    position = (
        db.scalar(
            select(func.max(InstrumentSlot.position)).where(
                InstrumentSlot.song_id == song_id
            )
        )
        or -1
    ) + 1
    save_workspace_undo(db, song.confettura_id, "slot_create")
    slot = InstrumentSlot(
        song_id=song_id,
        source_option_label=None,
        display_name=payload.display_name,
        family=proposal.family,
        is_vocal=proposal.is_vocal,
        is_required=proposal.is_required,
        position=position,
        admin_notes="",
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def update_slot(
    db: Session, slot_id: int, payload: WorkspaceSlotUpdate
) -> bool:
    slot, song = _get_slot_and_song(db, slot_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes or all(getattr(slot, key) == value for key, value in changes.items()):
        return False

    save_workspace_undo(db, song.confettura_id, "slot_update")
    for key, value in changes.items():
        setattr(slot, key, value)
    db.commit()
    return True


def assign_candidate(db: Session, payload: WorkspaceAssignmentCreate) -> Assignment:
    row = db.execute(
        select(InstrumentSlot, Song, Confettura)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .join(Confettura, Confettura.id == Song.confettura_id)
        .where(InstrumentSlot.id == payload.instrument_slot_id)
    ).one_or_none()
    if row is None:
        raise LookupError("Slot non trovato.")
    slot, song, confettura = row
    musician = db.get(Musician, payload.musician_id)
    if musician is None or musician.confettura_id != confettura.id:
        raise LookupError("Musicista non trovato in questa Confettura.")
    if db.scalar(
        select(Application.id).where(
            Application.instrument_slot_id == slot.id,
            Application.musician_id == musician.id,
        )
    ) is None:
        raise ValueError("Il musicista non è candidato per questo slot.")

    assignment = db.scalar(
        select(Assignment).where(Assignment.instrument_slot_id == slot.id)
    )
    if assignment is not None and assignment.is_locked:
        raise ValueError("L'assegnazione è bloccata e non può essere modificata.")
    if assignment is not None and assignment.musician_id == musician.id:
        return assignment

    if not slot.is_vocal:
        conflict = db.execute(
            select(InstrumentSlot.display_name)
            .join(Assignment, Assignment.instrument_slot_id == InstrumentSlot.id)
            .where(
                InstrumentSlot.song_id == song.id,
                InstrumentSlot.id != slot.id,
                InstrumentSlot.is_vocal.is_(False),
                Assignment.musician_id == musician.id,
            )
        ).first()
        if conflict is not None and not payload.allow_double_role:
            raise DoubleRoleConflict(
                f"{musician.full_name} ha già un ruolo non vocale in questo brano "
                f"({conflict[0]}). Conferma il doppio ruolo per assegnare anche "
                f"{slot.display_name}."
            )

    save_workspace_undo(db, confettura.id, "assignment")
    if assignment is None:
        assignment = Assignment(
            instrument_slot_id=slot.id,
            musician_id=musician.id,
            is_locked=False,
        )
        db.add(assignment)
    else:
        assignment.musician_id = musician.id
    db.commit()
    db.refresh(assignment)
    return assignment


def set_assignment_locked(
    db: Session, assignment_id: int, *, locked: bool
) -> Assignment:
    row = db.execute(
        select(Assignment, Song, Confettura)
        .join(InstrumentSlot, InstrumentSlot.id == Assignment.instrument_slot_id)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .join(Confettura, Confettura.id == Song.confettura_id)
        .where(Assignment.id == assignment_id)
    ).one_or_none()
    if row is None:
        raise LookupError("Assegnazione non trovata.")
    assignment, _song, confettura = row
    if assignment.is_locked == locked:
        return assignment

    save_workspace_undo(db, confettura.id, "assignment_lock")
    assignment.is_locked = locked
    db.commit()
    db.refresh(assignment)
    return assignment
