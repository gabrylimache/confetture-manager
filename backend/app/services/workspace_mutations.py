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
    WorkspaceAssignmentMove,
    WorkspaceApplicationCreate,
    WorkspaceSlotCreate,
    WorkspaceSlotUpdate,
    WorkspaceSongOrderUpdate,
    WorkspaceSongUpdate,
)
from app.services.algorithm_run import save_workspace_undo
from app.services.slot_families import propose_slot_family
from app.services.workspace import get_workspace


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


def add_application(
    db: Session, payload: WorkspaceApplicationCreate
) -> Application:
    row = db.execute(
        select(InstrumentSlot, Song)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .where(InstrumentSlot.id == payload.instrument_slot_id)
    ).one_or_none()
    if row is None:
        raise LookupError("Slot non trovato.")
    slot, song = row
    musician = db.get(Musician, payload.musician_id)
    if musician is None:
        raise LookupError("Musicista non trovato in questa Confettura.")
    if musician.confettura_id != song.confettura_id:
        raise LookupError("Il musicista non appartiene a questa Confettura.")
    existing = db.scalar(
        select(Application).where(
            Application.musician_id == musician.id,
            Application.instrument_slot_id == slot.id,
        )
    )
    if existing is not None:
        raise ValueError("Il musicista è già candidato per questo slot.")

    save_workspace_undo(db, song.confettura_id, "application_create")
    application = Application(
        musician_id=musician.id,
        instrument_slot_id=slot.id,
        source="admin",
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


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
    application = db.scalar(
        select(Application.id).where(
            Application.instrument_slot_id == slot.id,
            Application.musician_id == musician.id,
        )
    )
    if application is None and not payload.allow_non_candidate:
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
    if application is None:
        db.add(
            Application(
                musician_id=musician.id,
                instrument_slot_id=slot.id,
                source="admin",
            )
        )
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


def lock_complete_song_assignments(
    db: Session, confettura_id: int
) -> int:
    """Blocca le assegnazioni aperte dei soli brani completi e visibili (UI-5)."""
    workspace = get_workspace(db, confettura_id)
    complete_song_ids = [
        song.id for song in workspace.songs if song.status == "complete"
    ]
    if not complete_song_ids:
        return 0

    assignments = list(
        db.scalars(
            select(Assignment)
            .join(
                InstrumentSlot,
                InstrumentSlot.id == Assignment.instrument_slot_id,
            )
            .where(
                InstrumentSlot.song_id.in_(complete_song_ids),
                Assignment.is_locked.is_(False),
            )
            .order_by(Assignment.instrument_slot_id)
        )
    )
    if not assignments:
        return 0

    save_workspace_undo(db, confettura_id, "lock_complete_songs")
    for assignment in assignments:
        assignment.is_locked = True
    db.commit()
    return len(assignments)


def move_assignment(db: Session, payload: WorkspaceAssignmentMove) -> bool:
    if payload.source_slot_id == payload.target_slot_id:
        return False

    rows = list(
        db.execute(
            select(InstrumentSlot, Song, Confettura)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .join(Confettura, Confettura.id == Song.confettura_id)
            .where(
                InstrumentSlot.id.in_(
                    [payload.source_slot_id, payload.target_slot_id]
                )
            )
        )
    )
    slots = {slot.id: (slot, song, confettura) for slot, song, confettura in rows}
    if payload.source_slot_id not in slots or payload.target_slot_id not in slots:
        raise LookupError("Slot non trovato.")

    source_slot, source_song, source_confettura = slots[payload.source_slot_id]
    target_slot, target_song, target_confettura = slots[payload.target_slot_id]
    if source_confettura.id != target_confettura.id:
        raise ValueError("Gli slot devono appartenere alla stessa Confettura.")

    source_assignment = db.scalar(
        select(Assignment).where(
            Assignment.instrument_slot_id == source_slot.id
        )
    )
    if source_assignment is None:
        raise ValueError("Lo slot di origine non ha un'assegnazione da spostare.")
    if source_assignment.is_locked:
        raise ValueError("L'assegnazione di origine è bloccata.")

    target_assignment = db.scalar(
        select(Assignment).where(
            Assignment.instrument_slot_id == target_slot.id
        )
    )
    if target_assignment is not None and target_assignment.is_locked:
        raise ValueError("L'assegnazione di destinazione è bloccata.")
    if (
        target_assignment is not None
        and source_assignment.musician_id == target_assignment.musician_id
    ):
        return False

    source_musician_id = source_assignment.musician_id
    target_musician_id = (
        target_assignment.musician_id if target_assignment is not None else None
    )
    destination_musicians = [(source_musician_id, target_slot, target_song)]
    if target_assignment is not None:
        destination_musicians.append(
            (target_assignment.musician_id, source_slot, source_song)
        )

    for musician_id, destination_slot, destination_song in destination_musicians:
        musician = db.get(Musician, musician_id)
        if musician is None or musician.confettura_id != source_confettura.id:
            raise LookupError("Musicista non trovato in questa Confettura.")
        if db.scalar(
            select(Application.id).where(
                Application.instrument_slot_id == destination_slot.id,
                Application.musician_id == musician_id,
            )
        ) is None:
            raise ValueError(
                "Il musicista non è candidato per lo slot di destinazione."
            )
        if not destination_slot.is_vocal and _has_non_vocal_assignment(
            db,
            musician_id,
            destination_song.id,
            excluded_slot_ids={source_slot.id, target_slot.id},
        ):
            if not payload.allow_double_role:
                raise DoubleRoleConflict(
                    f"{musician.full_name} ha già un ruolo non vocale in questo brano. "
                    "Conferma il doppio ruolo per continuare."
                )

    save_workspace_undo(db, source_confettura.id, "assignment_move")
    if target_assignment is None:
        source_assignment.instrument_slot_id = target_slot.id
    else:
        source_assignment.musician_id = target_musician_id
        target_assignment.musician_id = source_musician_id
    db.commit()
    return True


def _has_non_vocal_assignment(
    db: Session,
    musician_id: int,
    song_id: int,
    *,
    excluded_slot_ids: set[int],
) -> bool:
    return (
        db.scalar(
            select(Assignment.id)
            .join(
                InstrumentSlot,
                InstrumentSlot.id == Assignment.instrument_slot_id,
            )
            .where(
                InstrumentSlot.song_id == song_id,
                InstrumentSlot.is_vocal.is_(False),
                InstrumentSlot.id.not_in(sorted(excluded_slot_ids)),
                Assignment.musician_id == musician_id,
            )
            .limit(1)
        )
        is not None
    )


def reorder_songs(
    db: Session, confettura_id: int, payload: WorkspaceSongOrderUpdate
) -> bool:
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.position, Song.id)
        )
    )
    if not songs:
        raise LookupError("Confettura non trovata o senza brani.")

    current_ids = {song.id for song in songs}
    requested_ids = payload.ordered_song_ids
    if (
        len(requested_ids) != len(current_ids)
        or len(set(requested_ids)) != len(requested_ids)
        or set(requested_ids) != current_ids
    ):
        raise ValueError(
            "L'ordine deve contenere una volta ciascun brano di questa Confettura."
        )

    if requested_ids == [song.id for song in songs]:
        return False

    save_workspace_undo(db, confettura_id, "song_reorder")
    songs_by_id = {song.id: song for song in songs}
    for position, song_id in enumerate(requested_ids):
        songs_by_id[song_id].position = position
    db.commit()
    return True
