"""Database adapter and transaction boundary for the pure algorithm (ALG-3, ALG-4)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    AdminPreference,
    Application,
    Assignment,
    Confettura,
    FavoriteSong,
    InstrumentSlot,
    Musician,
    Song,
    UndoState,
    official_song,
)
from app.services.algorithm import AlgorithmResult, resolve_ties, run_algorithm
from app.services.undo_description import describe_undo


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
    preferred_song_ids: tuple[str, ...]
    favorite_song_ids: tuple[str, ...]
    max_songs: int | None
    previous_load: int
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


def _previous_loads(
    db: Session, confettura_id: int, musicians: list[Musician]
) -> dict[int, int]:
    """Brani suonati da ciascuno nella Confettura precedente, per la rotazione (K8).

    La persona si riconosce dall'utente collegato oppure, per i musicisti senza
    utente (vecchi import CSV), dal nome completo senza maiuscole.
    """
    current = db.get(Confettura, confettura_id)
    if current is None:
        return {musician.id: 0 for musician in musicians}
    previous = db.scalar(
        select(Confettura)
        .where(
            Confettura.id != confettura_id,
            (Confettura.event_date < current.event_date)
            | (
                (Confettura.event_date == current.event_date)
                & (Confettura.id < confettura_id)
            ),
        )
        .order_by(Confettura.event_date.desc(), Confettura.id.desc())
        .limit(1)
    )
    if previous is None:
        return {musician.id: 0 for musician in musicians}
    rows = db.execute(
        select(
            Musician.site_user_id,
            Musician.full_name,
            func.count(func.distinct(Song.id)),
        )
        .join(Assignment, Assignment.musician_id == Musician.id)
        .join(InstrumentSlot, InstrumentSlot.id == Assignment.instrument_slot_id)
        .join(Song, Song.id == InstrumentSlot.song_id)
        .where(Musician.confettura_id == previous.id, Song.is_hidden.is_(False))
        .group_by(Musician.id)
    ).all()
    by_user = {user_id: count for user_id, _name, count in rows if user_id is not None}
    by_name = {name.casefold(): count for _user_id, name, count in rows}
    return {
        musician.id: (
            by_user[musician.site_user_id]
            if musician.site_user_id in by_user
            else by_name.get(musician.full_name.casefold(), 0)
        )
        for musician in musicians
    }


def load_algorithm_data(db: Session, confettura_id: int) -> AlgorithmData:
    """Carica e adatta i dati di una Confettura al modulo puro (ALG-4, ALG-7)."""
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id, official_song())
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
    favorites = list(
        db.execute(
            select(FavoriteSong.musician_id, FavoriteSong.song_id)
            .join(Musician, Musician.id == FavoriteSong.musician_id)
            .where(Musician.confettura_id == confettura_id)
            .order_by(FavoriteSong.musician_id, FavoriteSong.song_id)
        )
    )
    previous_loads = _previous_loads(db, confettura_id, musicians)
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
    favorites_by_musician: dict[int, list[str]] = {
        musician.id: [] for musician in musicians
    }
    for musician_id, song_id in favorites:
        favorites_by_musician[musician_id].append(str(song_id))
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
                preferred_song_ids=tuple(preferences_by_musician[musician.id]),
                favorite_song_ids=tuple(favorites_by_musician[musician.id]),
                max_songs=musician.max_songs,
                previous_load=previous_loads[musician.id],
                is_organizer=musician.is_organizer,
                full_name=musician.full_name,
            )
            for musician in musicians
        },
        existing_assignments=tuple(assignment_by_slot.values()),
    )


def _assignment_snapshot(db: Session, confettura_id: int) -> str:
    """Serializza lo stato modificabile della Confettura prima dell'operazione."""
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.id)
        )
    )
    song_ids = [song.id for song in songs]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(InstrumentSlot.id)
            )
        )
        if song_ids
        else []
    )
    slot_ids = [slot.id for slot in slots]
    application_rows = (
        list(
            db.execute(
                select(
                    Application.instrument_slot_id,
                    Application.musician_id,
                    Application.source,
                )
                .where(Application.instrument_slot_id.in_(slot_ids))
                .order_by(
                    Application.instrument_slot_id,
                    Application.musician_id,
                )
            )
        )
        if slot_ids
        else []
    )
    rows = db.execute(
        select(
            Assignment.id,
            Assignment.instrument_slot_id,
            Assignment.musician_id,
            Assignment.is_locked,
            Assignment.reason,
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
            "reason": reason,
        }
        for assignment_id, slot_id, musician_id, is_locked, reason in rows
    ]
    return json.dumps(
        {
            "assignments": state,
            "applications": [
                {
                    "instrument_slot_id": slot_id,
                    "musician_id": musician_id,
                    "source": source,
                }
                for slot_id, musician_id, source in application_rows
            ],
            "songs": [
                {
                    "id": song.id,
                    "title": song.title,
                    "position": song.position,
                    "tonality": song.tonality,
                    "public_notes": song.public_notes,
                    "admin_notes": song.admin_notes,
                    "is_hidden": song.is_hidden,
                    "is_admin_validated": song.is_admin_validated,
                }
                for song in songs
            ],
            "slots": [
                {
                    "id": slot.id,
                    "song_id": slot.song_id,
                    "display_name": slot.display_name,
                    "family": slot.family,
                    "is_vocal": slot.is_vocal,
                    "is_required": slot.is_required,
                    "position": slot.position,
                    "admin_notes": slot.admin_notes,
                }
                for slot in slots
            ],
        },
        separators=(",", ":"),
        sort_keys=True,
    )


def save_workspace_undo(db: Session, confettura_id: int, action_type: str) -> None:
    """Salva lo stato completo prima di una modifica annullabile (UI-6)."""
    _save_undo_state(
        db,
        confettura_id,
        _assignment_snapshot(db, confettura_id),
        action_type,
    )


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
                    official_song(),
                )
            ),
            Assignment.is_locked.is_(False),
        )
    )
    reasons = result.reasons or {}
    db.add_all(
        Assignment(
            instrument_slot_id=int(slot_id),
            musician_id=int(musician_id),
            is_locked=False,
            reason=reasons.get(slot_id),
        )
        for slot_id, musician_id in result.assignments
    )


def run_algorithm_for_confettura(db: Session, confettura_id: int) -> AlgorithmResult:
    """Esegue e salva una proposta in modo atomico, preservando blocchi (ALG-3, ALG-4)."""
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")

    data = load_algorithm_data(db, confettura_id)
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

    data = load_algorithm_data(db, confettura_id)
    # Seme fisso per Confettura: il sorteggio è ripetibile a parità di dati.
    result = resolve_ties(data, seed=f"confettura-{confettura_id}")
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
    description: str
    assignments: tuple[AlgorithmAssignment, ...]


def _parse_undo_snapshot(state_json: str) -> dict[str, list[dict[str, object]]]:
    """Valida il formato dello snapshot prima di ripristinare righe (UI-6)."""
    try:
        snapshot = json.loads(state_json)
    except json.JSONDecodeError as error:
        raise ValueError("Lo stato Undo salvato non è un JSON valido.") from error
    if not isinstance(snapshot, dict) or not isinstance(
        snapshot.get("assignments"), list
    ):
        raise ValueError("Lo stato Undo salvato non contiene le assegnazioni.")
    parsed: dict[str, list[dict[str, object]]] = {
        "assignments": snapshot["assignments"]
    }
    for collection in ("applications", "songs", "slots"):
        if collection not in snapshot:
            continue
        values = snapshot[collection]
        if not isinstance(values, list):
            raise ValueError(f"Lo stato Undo contiene {collection} non validi.")
        parsed[collection] = values
    assignments = parsed["assignments"]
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
    for item in parsed.get("applications", []):
        if (
            not isinstance(item, dict)
            or type(item.get("instrument_slot_id")) is not int
            or type(item.get("musician_id")) is not int
            or item.get("source") not in ("csv", "admin", "form")
        ):
            raise ValueError("Lo stato Undo contiene una candidatura non valida.")
    if len(
        {
            (item["instrument_slot_id"], item["musician_id"])
            for item in parsed.get("applications", [])
        }
    ) != len(parsed.get("applications", [])):
        raise ValueError("Lo stato Undo contiene candidature duplicate.")
    for item in parsed["songs"]:
        if (
            not isinstance(item, dict)
            or type(item.get("id")) is not int
            or not isinstance(item.get("title"), str)
            or (
                "position" in item
                and type(item.get("position")) is not int
            )
            or (item.get("tonality") is not None and not isinstance(item["tonality"], str))
            or not isinstance(item.get("public_notes"), str)
            or not isinstance(item.get("admin_notes"), str)
            or not isinstance(item.get("is_hidden"), bool)
            or not isinstance(item.get("is_admin_validated"), bool)
        ):
            raise ValueError("Lo stato Undo contiene un brano non valido.")
    for item in parsed["slots"]:
        if (
            not isinstance(item, dict)
            or type(item.get("id")) is not int
            or type(item.get("song_id")) is not int
            or not isinstance(item.get("display_name"), str)
            or not isinstance(item.get("family"), str)
            or not isinstance(item.get("is_vocal"), bool)
            or not isinstance(item.get("is_required"), bool)
            or type(item.get("position")) is not int
            or not isinstance(item.get("admin_notes"), str)
        ):
            raise ValueError("Lo stato Undo contiene uno slot non valido.")
    if len({item["id"] for item in parsed["songs"]}) != len(parsed["songs"]):
        raise ValueError("Lo stato Undo contiene brani duplicati.")
    if len({item["id"] for item in parsed["slots"]}) != len(parsed["slots"]):
        raise ValueError("Lo stato Undo contiene slot duplicati.")
    return parsed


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

    snapshot = _parse_undo_snapshot(undo_state.state_json)
    current = json.loads(_assignment_snapshot(db, confettura_id))
    action = undo_state.action_type
    incompatible = (
        "Lo stato Undo non è più compatibile con la struttura della Confettura."
    )
    musicians = dict(
        db.execute(
            select(Musician.id, Musician.full_name).where(
                Musician.confettura_id == confettura_id
            )
        ).all()
    )
    slots_by_id = {
        slot.id: slot
        for slot in db.scalars(
            select(InstrumentSlot)
            .join(Song, Song.id == InstrumentSlot.song_id)
            .where(Song.confettura_id == confettura_id)
        )
    }
    # Le canzoni proposte appartengono agli utenti: l'Undo non le tocca.
    songs_by_id = {
        song.id: song
        for song in db.scalars(
            select(Song).where(Song.confettura_id == confettura_id, official_song())
        )
    }
    if any(
        item["instrument_slot_id"] not in slots_by_id
        or item["musician_id"] not in musicians
        for item in snapshot["assignments"]
    ):
        raise ValueError(incompatible)

    # I voti degli utenti non si annullano mai (richiesta 2027-01-01): tolgo
    # solo le candidature aggiunte dall'admin dopo lo snapshot.
    removed_applications: list[tuple[int, int]] = []
    if "applications" in snapshot:
        known = {
            (item["instrument_slot_id"], item["musician_id"])
            for item in snapshot["applications"]
        }
        removed_applications = [
            (item["instrument_slot_id"], item["musician_id"])
            for item in current["applications"]
            if item["source"] == "admin"
            and (item["instrument_slot_id"], item["musician_id"]) not in known
        ]
    added_slots: list[dict[str, object]] = []
    kept_slots: list[dict[str, object]] = []
    if action == "slot_create" and "slots" in snapshot:
        old_slots = {item["id"] for item in snapshot["slots"]}
        old_songs = {item["id"] for item in snapshot["songs"]}
        voted = {
            item["instrument_slot_id"]
            for item in current["applications"]
            if item["source"] != "admin"
        }
        added_slots = [
            item
            for item in current["slots"]
            if item["id"] not in old_slots
            and item["song_id"] in old_songs
            and item["song_id"] in songs_by_id
        ]
        kept_slots = [item for item in added_slots if item["id"] in voted]
    description = describe_undo(
        action,
        current,
        snapshot,
        musicians,
        added_slots,
        kept_slots,
        removed_applications,
    )

    db.execute(
        delete(Assignment).where(Assignment.instrument_slot_id.in_(list(slots_by_id)))
    )
    for slot_id, musician_id in removed_applications:
        db.execute(
            delete(Application).where(
                Application.instrument_slot_id == slot_id,
                Application.musician_id == musician_id,
            )
        )
    removed_slots = [item["id"] for item in added_slots if item not in kept_slots]
    if removed_slots:
        db.execute(delete(InstrumentSlot).where(InstrumentSlot.id.in_(removed_slots)))
    for item in snapshot.get("songs", []):
        song = songs_by_id.get(int(item["id"]))
        if song is None:
            continue
        if action == "song_reorder" and "position" in item:
            song.position = int(item["position"])
        elif action == "song_update":
            song.title = str(item["title"])
            song.tonality = (
                str(item["tonality"]) if item["tonality"] is not None else None
            )
            song.public_notes = str(item["public_notes"])
            song.admin_notes = str(item["admin_notes"])
            song.is_hidden = bool(item["is_hidden"])
            song.is_admin_validated = bool(item["is_admin_validated"])
    if action == "slot_update":
        for item in snapshot.get("slots", []):
            slot = slots_by_id.get(int(item["id"]))
            if slot is None or slot.song_id not in songs_by_id:
                continue
            slot.display_name = str(item["display_name"])
            slot.family = str(item["family"])
            slot.is_vocal = bool(item["is_vocal"])
            slot.is_required = bool(item["is_required"])
            slot.position = int(item["position"])
            slot.admin_notes = str(item["admin_notes"])
    snapshot_assignments = snapshot["assignments"]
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
            reason=item["reason"] if isinstance(item.get("reason"), str) else None,
        )
        for item in snapshot_assignments
    )
    db.delete(undo_state)
    db.commit()
    return UndoResult(
        action_type=action, description=description, assignments=restored
    )
