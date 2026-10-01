"""Database adapter and transaction boundary for the pure algorithm (ALG-3, ALG-4)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    AdminPreference,
    Application,
    Assignment,
    Confettura,
    InstrumentSlot,
    Musician,
    Song,
    UndoState,
)
from app.services.algorithm import AlgorithmResult, resolve_ties, run_algorithm


@dataclass(frozen=True)
class AlgorithmSlot:
    slot_id: str
    song_id: str
    family: str
    is_vocal: bool
    required: bool
    position: int
    candidates: tuple[str, ...]
    blocked_assignment: str | None = None


@dataclass(frozen=True)
class AlgorithmSong:
    song_id: str
    active: bool
    position: int
    slots: tuple[AlgorithmSlot, ...]


@dataclass(frozen=True)
class AlgorithmMusician:
    musician_id: str
    reliability: float
    preferred_song_ids: tuple[str, ...]
    is_organizer: bool
    full_name: str


@dataclass(frozen=True)
class AlgorithmAssignment:
    slot_id: str
    musician_id: str
    locked: bool


@dataclass(frozen=True)
class AlgorithmData:
    songs: tuple[AlgorithmSong, ...]
    musicians: dict[str, AlgorithmMusician]
    existing_assignments: tuple[AlgorithmAssignment, ...]


def _load_algorithm_data(db: Session, confettura_id: int) -> AlgorithmData:
    """Carica e adatta i dati di una Confettura al modulo puro (ALG-4, ALG-7)."""
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.position, Song.id)
        )
    )
    song_ids = [song.id for song in songs]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(InstrumentSlot.position, InstrumentSlot.id)
            )
        )
        if song_ids
        else []
    )
    slot_ids = [slot.id for slot in slots]
    application_rows = (
        list(
            db.execute(
                select(Application.musician_id, Application.instrument_slot_id)
                .where(Application.instrument_slot_id.in_(slot_ids))
                .order_by(Application.instrument_slot_id, Application.musician_id)
            )
        )
        if slot_ids
        else []
    )
    musicians = list(
        db.scalars(
            select(Musician)
            .where(Musician.confettura_id == confettura_id)
            .order_by(Musician.id)
        )
    )
    preferences = list(
        db.execute(
            select(AdminPreference.musician_id, AdminPreference.song_id)
            .join(Musician, Musician.id == AdminPreference.musician_id)
            .where(Musician.confettura_id == confettura_id)
            .order_by(AdminPreference.musician_id, AdminPreference.song_id)
        )
    )
    assignments = list(
        db.execute(
            select(
                Assignment.instrument_slot_id,
                Assignment.musician_id,
                Assignment.is_locked,
            )
            .join(InstrumentSlot, InstrumentSlot.id == Assignment.instrument_slot_id)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .where(Song.confettura_id == confettura_id)
            .order_by(Assignment.instrument_slot_id)
        )
    )

    candidates_by_slot: dict[int, list[str]] = {slot.id: [] for slot in slots}
    for musician_id, slot_id in application_rows:
        candidates_by_slot[slot_id].append(str(musician_id))
    preferences_by_musician: dict[int, list[str]] = {
        musician.id: [] for musician in musicians
    }
    for musician_id, song_id in preferences:
        preferences_by_musician[musician_id].append(str(song_id))
    musician_id_set = {musician.id for musician in musicians}
    musician_ids_as_strings = {str(musician_id) for musician_id in musician_id_set}
    assignment_by_slot = {
        slot_id: AlgorithmAssignment(
            slot_id=str(slot_id),
            musician_id=str(musician_id),
            locked=is_locked,
        )
        for slot_id, musician_id, is_locked in assignments
    }
    if any(
        musician_id not in musician_id_set for musician_id, _slot_id in application_rows
    ):
        raise ValueError(
            "Una candidatura fa riferimento a un musicista di un'altra Confettura."
        )
    if any(song_id not in song_ids for _musician_id, song_id in preferences):
        raise ValueError(
            "Una preferenza fa riferimento a un brano di un'altra Confettura."
        )
    if any(
        assignment.musician_id not in musician_ids_as_strings
        for assignment in assignment_by_slot.values()
    ):
        raise ValueError(
            "Un'assegnazione fa riferimento a un musicista di un'altra Confettura."
        )

    slots_by_song: dict[int, list[AlgorithmSlot]] = {song.id: [] for song in songs}
    for slot in slots:
        saved_assignment = assignment_by_slot.get(slot.id)
        slots_by_song[slot.song_id].append(
            AlgorithmSlot(
                slot_id=str(slot.id),
                song_id=str(slot.song_id),
                family=slot.family,
                is_vocal=slot.is_vocal,
                required=slot.is_required,
                position=slot.position,
                candidates=tuple(candidates_by_slot[slot.id]),
                blocked_assignment=(
                    saved_assignment.musician_id
                    if saved_assignment is not None and saved_assignment.locked
                    else None
                ),
            )
        )

    return AlgorithmData(
        songs=tuple(
            AlgorithmSong(
                song_id=str(song.id),
                active=not song.is_hidden,
                position=song.position,
                slots=tuple(slots_by_song[song.id]),
            )
            for song in songs
        ),
        musicians={
            str(musician.id): AlgorithmMusician(
                musician_id=str(musician.id),
                reliability=musician.reliability,
                preferred_song_ids=tuple(preferences_by_musician[musician.id]),
                is_organizer=musician.is_organizer,
                full_name=musician.full_name,
            )
            for musician in musicians
        },
        existing_assignments=tuple(assignment_by_slot.values()),
    )


def _assignment_snapshot(db: Session, confettura_id: int) -> str:
    """Serializza tutte le assegnazioni prima della modifica (UI-6, ALG-4)."""
    rows = db.execute(
        select(
            Assignment.id,
            Assignment.instrument_slot_id,
            Assignment.musician_id,
            Assignment.is_locked,
        )
        .join(InstrumentSlot, InstrumentSlot.id == Assignment.instrument_slot_id)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .where(Song.confettura_id == confettura_id)
        .order_by(Assignment.instrument_slot_id)
    )
    state = [
        {
            "id": assignment_id,
            "instrument_slot_id": slot_id,
            "musician_id": musician_id,
            "is_locked": is_locked,
        }
        for assignment_id, slot_id, musician_id, is_locked in rows
    ]
    return json.dumps({"assignments": state}, separators=(",", ":"), sort_keys=True)


def _save_undo_state(
    db: Session,
    confettura_id: int,
    state_json: str,
    action_type: str,
) -> None:
    """Salva uno snapshot pre-operazione e conserva gli ultimi 20 undo (UI-6)."""
    db.add(
        UndoState(
            confettura_id=confettura_id,
            action_type=action_type,
            state_json=state_json,
        )
    )
    db.flush()
    old_undo_ids = list(
        db.scalars(
            select(UndoState.id)
            .where(UndoState.confettura_id == confettura_id)
            .order_by(UndoState.created_at.desc(), UndoState.id.desc())
            .offset(20)
        )
    )
    for undo_id in old_undo_ids:
        db.delete(db.get(UndoState, undo_id))


def _replace_active_proposals(
    db: Session,
    confettura_id: int,
    result: AlgorithmResult,
) -> None:
    """Sostituisce solo assegnazioni non bloccate dei brani attivi (ALG-3, ALG-4)."""
    db.execute(
        delete(Assignment).where(
            Assignment.instrument_slot_id.in_(
                select(InstrumentSlot.id)
                .join(Song, Song.id == InstrumentSlot.song_id)
                .where(
                    Song.confettura_id == confettura_id,
                    Song.is_hidden.is_(False),
                )
            ),
            Assignment.is_locked.is_(False),
        )
    )
    db.add_all(
        Assignment(
            instrument_slot_id=int(slot_id),
            musician_id=int(musician_id),
            is_locked=False,
        )
        for slot_id, musician_id in result.assignments
    )


def run_algorithm_for_confettura(db: Session, confettura_id: int) -> AlgorithmResult:
    """Esegue e salva una proposta in modo atomico, preservando blocchi (ALG-3, ALG-4)."""
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")

    data = _load_algorithm_data(db, confettura_id)
    state_json = _assignment_snapshot(db, confettura_id)
    result = run_algorithm(data)
    _save_undo_state(db, confettura_id, state_json, "algorithm_run")
    _replace_active_proposals(db, confettura_id, result)
    db.commit()
    return result


def resolve_ties_for_confettura(db: Session, confettura_id: int) -> AlgorithmResult:
    """Risolvi i pareggi solo su richiesta e salva l'operazione per Undo (D-03)."""
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")

    data = _load_algorithm_data(db, confettura_id)
    names = {
        musician_id: musician.full_name
        for musician_id, musician in data.musicians.items()
    }
    result = resolve_ties(data, names)
    if result.resolved_ties_count == 0:
        raise ValueError("Non ci sono pareggi da risolvere.")

    state_json = _assignment_snapshot(db, confettura_id)
    _save_undo_state(db, confettura_id, state_json, "resolve_ties")
    _replace_active_proposals(db, confettura_id, result)
    db.commit()
    return result


@dataclass(frozen=True)
class UndoResult:
    action_type: str
    assignments: tuple[AlgorithmAssignment, ...]


def _parse_undo_snapshot(state_json: str) -> list[dict[str, object]]:
    """Valida il formato dello snapshot prima di ripristinare righe (UI-6)."""
    try:
        snapshot = json.loads(state_json)
    except json.JSONDecodeError as error:
        raise ValueError("Lo stato Undo salvato non è un JSON valido.") from error
    if not isinstance(snapshot, dict) or not isinstance(
        snapshot.get("assignments"), list
    ):
        raise ValueError("Lo stato Undo salvato non contiene le assegnazioni.")
    assignments = snapshot["assignments"]
    for item in assignments:
        if (
            not isinstance(item, dict)
            or type(item.get("id")) is not int
            or type(item.get("instrument_slot_id")) is not int
            or type(item.get("musician_id")) is not int
            or not isinstance(item.get("is_locked"), bool)
        ):
            raise ValueError("Lo stato Undo contiene un'assegnazione non valida.")
    if len({item["instrument_slot_id"] for item in assignments}) != len(assignments):
        raise ValueError("Lo stato Undo contiene slot duplicati.")
    return assignments


def undo_last_operation(db: Session, confettura_id: int) -> UndoResult:
    """Ripristina l'ultimo snapshot di lavoro e consuma la voce Undo (A16, UI-6)."""
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")

    undo_state = db.scalar(
        select(UndoState)
        .where(UndoState.confettura_id == confettura_id)
        .order_by(UndoState.created_at.desc(), UndoState.id.desc())
        .limit(1)
    )
    if undo_state is None:
        raise ValueError("Non ci sono operazioni da annullare.")

    snapshot_assignments = _parse_undo_snapshot(undo_state.state_json)
    confettura_slot_ids = set(
        db.scalars(
            select(InstrumentSlot.id)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .where(Song.confettura_id == confettura_id)
        )
    )
    confettura_musician_ids = set(
        db.scalars(select(Musician.id).where(Musician.confettura_id == confettura_id))
    )
    if any(
        item["instrument_slot_id"] not in confettura_slot_ids
        or item["musician_id"] not in confettura_musician_ids
        for item in snapshot_assignments
    ):
        raise ValueError(
            "Lo stato Undo non è più compatibile con la struttura della Confettura."
        )

    db.execute(
        delete(Assignment).where(Assignment.instrument_slot_id.in_(confettura_slot_ids))
    )
    restored = tuple(
        AlgorithmAssignment(
            slot_id=str(item["instrument_slot_id"]),
            musician_id=str(item["musician_id"]),
            locked=bool(item["is_locked"]),
        )
        for item in snapshot_assignments
    )
    db.add_all(
        Assignment(
            id=int(item["id"]),
            instrument_slot_id=int(item["instrument_slot_id"]),
            musician_id=int(item["musician_id"]),
            is_locked=bool(item["is_locked"]),
        )
        for item in snapshot_assignments
    )
    db.delete(undo_state)
    db.commit()
    return UndoResult(action_type=undo_state.action_type, assignments=restored)
