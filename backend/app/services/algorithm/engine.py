"""Pure, deterministic assignment engine implementing phases 0–4 (ALG-1–ALG-9)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import Literal, Protocol

from .ranking import RankedMusician, decision_reason, top_candidates


class SlotInput(Protocol):
    slot_id: str
    song_id: str
    family: str
    required: bool
    is_vocal: bool
    position: int
    candidates: tuple[str, ...]
    blocked_assignment: str | None


class SongInput(Protocol):
    song_id: str
    active: bool
    position: int
    slots: tuple[SlotInput, ...]


class MusicianInput(RankedMusician, Protocol):
    is_organizer: bool


class AssignmentInput(Protocol):
    slot_id: str
    musician_id: str
    locked: bool


class AlgorithmInput(Protocol):
    songs: tuple[SongInput, ...]
    musicians: dict[str, MusicianInput]
    existing_assignments: tuple[AssignmentInput, ...]


@dataclass(frozen=True)
class SlotDecision:
    slot_id: str
    kind: Literal["TIE", "DOUBLE_ROLE"]
    candidates: tuple[str, ...]


@dataclass(frozen=True)
class CriticalOption:
    slot_id: str
    assigned_musician_id: str | None
    locked: bool


@dataclass(frozen=True)
class CriticalIssue:
    musician_id: str
    kind: Literal["NO_SONGS"]
    options: tuple[CriticalOption, ...]


@dataclass(frozen=True)
class AlgorithmResult:
    assignments: list[tuple[str, str]]
    slots_to_decide: tuple[SlotDecision, ...]
    critical: tuple[CriticalIssue, ...]
    changed_count: int
    resolved_ties_count: int = 0
    # Motivo in una riga per ogni proposta, per slot_id (§4, "perché").
    reasons: dict[str, str] | None = None


@dataclass(frozen=True)
class _Assignment:
    slot_id: str
    musician_id: str
    locked: bool


@dataclass(frozen=True)
class _AlgorithmInput:
    songs: tuple[SongInput, ...]
    musicians: dict[str, MusicianInput]
    existing_assignments: tuple[_Assignment, ...]


def _unique_in_order(values: tuple[str, ...]) -> list[str]:
    """Deduplica mantenendo l'ordine esplicito fornito dall'input (ALG-1)."""
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _song_class(song: SongInput, locked_slot_ids: set[str]) -> int:
    """Classifica i brani per copertura prima della posizione in scaletta (ALG-4)."""
    missing = [
        slot
        for slot in song.slots
        if slot.required and slot.slot_id not in locked_slot_ids and not slot.candidates
    ]
    if not missing:
        return 1
    if len(missing) == 1 and not missing[0].is_vocal:
        return 2
    missing_families = {slot.family.casefold() for slot in missing}
    if missing_families == {"basso", "batteria"} and len(missing) == 2:
        return 3
    return 4


def _is_eligible(
    musician_id: str,
    slot: SlotInput,
    assignments: dict[str, str],
    slots_by_id: dict[str, SlotInput],
) -> bool:
    """Verifica candidatura e limite di un ruolo non vocale per brano (MUS-2)."""
    if musician_id not in slot.candidates or slot.slot_id in assignments:
        return False
    if slot.is_vocal:
        return True
    return not any(
        assigned_id == musician_id
        and other_slot.song_id == slot.song_id
        and not other_slot.is_vocal
        for assigned_slot_id, assigned_id in assignments.items()
        if (other_slot := slots_by_id[assigned_slot_id]) is not slot
    )


def _eligible_candidates(
    slot: SlotInput,
    musicians: dict[str, MusicianInput],
    assignments: dict[str, str],
    slots_by_id: dict[str, SlotInput],
) -> list[str]:
    """Ricalcola i candidati eleggibili nello stato corrente (ALG-4, MUS-2)."""
    return [
        musician_id
        for musician_id in _unique_in_order(slot.candidates)
        if musician_id in musicians
        and _is_eligible(musician_id, slot, assignments, slots_by_id)
    ]


def _current_metrics(
    songs: list[SongInput],
    musicians: dict[str, MusicianInput],
    assignments: dict[str, str],
    slots_by_id: dict[str, SlotInput],
    for_song_id: str | None = None,
) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """Ricalcola carico, candidature e alternative dai soli brani attivi (ALG-5)."""
    active_song_ids = {song.song_id for song in songs}
    apps_by_musician = {musician_id: set() for musician_id in musicians}
    load_by_musician = {musician_id: set() for musician_id in musicians}
    alternatives_by_musician = {musician_id: set() for musician_id in musicians}

    for song in songs:
        for slot in song.slots:
            for musician_id in _unique_in_order(slot.candidates):
                if musician_id in apps_by_musician:
                    apps_by_musician[musician_id].add(song.song_id)
            if slot.slot_id not in assignments:
                for musician_id in _unique_in_order(slot.candidates):
                    if musician_id in alternatives_by_musician:
                        if song.song_id != for_song_id:
                            alternatives_by_musician[musician_id].add(song.song_id)

    for slot_id, musician_id in assignments.items():
        slot = slots_by_id[slot_id]
        if slot.song_id in active_song_ids and musician_id in load_by_musician:
            load_by_musician[musician_id].add(slot.song_id)

    apps = {
        musician_id: len(song_ids) for musician_id, song_ids in apps_by_musician.items()
    }
    loads = {
        musician_id: len(song_ids) for musician_id, song_ids in load_by_musician.items()
    }
    alternatives = {
        musician_id: len(song_ids)
        for musician_id, song_ids in alternatives_by_musician.items()
    }
    return loads, apps, alternatives


def _song_slots_in_order(song: SongInput) -> list[SlotInput]:
    """Ordina gli slot di un brano per posizione, preservando i pari ordine (ALG-1)."""
    return sorted(song.slots, key=lambda slot: slot.position)


def _candidate_rankings(
    candidates: list[str],
    song_id: str,
    musicians: dict[str, MusicianInput],
    loads: dict[str, int],
    apps: dict[str, int],
    alternatives: dict[str, int],
    floor: int,
) -> list[str]:
    """Applica l'unica funzione condivisa delle chiavi K1–K8 (ALG-2)."""
    return top_candidates(
        candidates,
        musicians,
        song_id,
        loads,
        apps,
        alternatives,
        floor,
    )


def run_algorithm(data: AlgorithmInput, floor: int = 3) -> AlgorithmResult:
    """Ricostruisce le proposte non bloccate con le fasi 0–4 (ALG-1–ALG-9)."""
    if floor < 0:
        raise ValueError("floor non può essere negativo")

    songs = [song for song in data.songs if song.active]
    musicians = data.musicians
    active_slots_by_id = {slot.slot_id: slot for song in songs for slot in song.slots}
    locked_assignments: dict[str, str] = {}
    previous_assignments: dict[str, str] = {}
    for assignment in data.existing_assignments:
        if assignment.slot_id not in active_slots_by_id:
            continue
        previous_assignments[assignment.slot_id] = assignment.musician_id
        if assignment.locked:
            locked_assignments[assignment.slot_id] = assignment.musician_id
    for slot in active_slots_by_id.values():
        if slot.blocked_assignment is not None:
            current = locked_assignments.get(slot.slot_id)
            if current is not None and current != slot.blocked_assignment:
                raise ValueError(
                    f"Assegnazioni bloccate in conflitto per {slot.slot_id}"
                )
            previous = previous_assignments.get(slot.slot_id)
            if previous is not None and previous != slot.blocked_assignment:
                raise ValueError(f"Assegnazioni in conflitto per {slot.slot_id}")
            locked_assignments[slot.slot_id] = slot.blocked_assignment

    locked_slot_ids = set(locked_assignments)
    ordered_songs = sorted(
        songs,
        key=lambda song: (_song_class(song, locked_slot_ids), song.position),
    )
    ordered_slots = [
        slot for song in ordered_songs for slot in _song_slots_in_order(song)
    ]
    slots_by_id = {slot.slot_id: slot for slot in ordered_slots}

    for slot in ordered_slots:
        for musician_id in slot.candidates:
            if musician_id not in musicians:
                raise ValueError(f"Musicista candidato sconosciuto: {musician_id}")
    for slot_id, musician_id in locked_assignments.items():
        if musician_id not in musicians:
            raise ValueError(f"Musicista assegnato sconosciuto: {musician_id}")
        if slot_id not in slots_by_id:
            raise ValueError(f"Slot bloccato sconosciuto: {slot_id}")

    assignments = dict(locked_assignments)
    reasons: dict[str, str] = {}
    double_role_slots: dict[str, tuple[str, ...]] = {}

    # Fase 1: assegna i candidati unici, iterando dopo ogni aggiornamento.
    while True:
        singletons: list[tuple[SlotInput, str]] = []
        for slot in ordered_slots:
            if slot.slot_id in assignments or slot.slot_id in double_role_slots:
                continue
            eligible = _eligible_candidates(slot, musicians, assignments, slots_by_id)
            if len(eligible) == 1:
                singletons.append((slot, eligible[0]))

        unique_nonvocal: dict[tuple[str, str], list[str]] = {}
        for slot, musician_id in singletons:
            if not slot.is_vocal:
                unique_nonvocal.setdefault((slot.song_id, musician_id), []).append(
                    slot.slot_id
                )
        for (_, musician_id), slot_ids in unique_nonvocal.items():
            if len(slot_ids) >= 2:
                for slot_id in slot_ids:
                    double_role_slots[slot_id] = (musician_id,)

        new_assignments = [
            (slot, musician_id)
            for slot, musician_id in singletons
            if slot.slot_id not in double_role_slots
        ]
        if not new_assignments:
            break
        for slot, musician_id in new_assignments:
            assignments[slot.slot_id] = musician_id
            reasons[slot.slot_id] = "Unico candidato disponibile."

    # Fase 2: risolve i contesi, rinviando i pareggi finché il carico può cambiare.
    pending = [
        slot
        for slot in ordered_slots
        if slot.slot_id not in assignments
        and slot.slot_id not in double_role_slots
        and len(_eligible_candidates(slot, musicians, assignments, slots_by_id)) >= 2
    ]
    while True:
        progress = False
        for slot in pending:
            eligible = _eligible_candidates(slot, musicians, assignments, slots_by_id)
            if not eligible:
                continue
            if len(eligible) == 1:
                assignments[slot.slot_id] = eligible[0]
                reasons[slot.slot_id] = "Unico candidato ancora disponibile."
                progress = True
                continue
            loads, apps, alternatives = _current_metrics(
                songs, musicians, assignments, slots_by_id, slot.song_id
            )
            best = _candidate_rankings(
                eligible,
                slot.song_id,
                musicians,
                loads,
                apps,
                alternatives,
                floor,
            )
            if len(best) == 1:
                assignments[slot.slot_id] = best[0]
                reasons[slot.slot_id] = decision_reason(
                    best[0],
                    eligible,
                    musicians,
                    slot.song_id,
                    loads,
                    apps,
                    alternatives,
                    floor,
                )
                progress = True
        if not progress:
            break

    # Fase 3: segnala solo i musicisti non organizzatori senza brani (ALG-9).
    loads, apps, _ = _current_metrics(songs, musicians, assignments, slots_by_id)
    critical: list[CriticalIssue] = []
    for musician_id, musician in musicians.items():
        if musician.is_organizer or apps[musician_id] == 0 or loads[musician_id] != 0:
            continue
        options = tuple(
            CriticalOption(
                slot_id=slot.slot_id,
                assigned_musician_id=assignments.get(slot.slot_id),
                locked=slot.slot_id in locked_assignments,
            )
            for slot in ordered_slots
            if musician_id in slot.candidates
        )
        critical.append(
            CriticalIssue(musician_id=musician_id, kind="NO_SONGS", options=options)
        )

    # Fase 4: costruisce le decisioni nell'ordine esplicito degli slot.
    decisions_by_slot: dict[str, SlotDecision] = {}
    for slot_id, candidates in double_role_slots.items():
        decisions_by_slot[slot_id] = SlotDecision(
            slot_id=slot_id,
            kind="DOUBLE_ROLE",
            candidates=candidates,
        )
    for slot in pending:
        if slot.slot_id in assignments:
            continue
        eligible = _eligible_candidates(slot, musicians, assignments, slots_by_id)
        if len(eligible) < 2:
            continue
        loads, apps, alternatives = _current_metrics(
            songs, musicians, assignments, slots_by_id, slot.song_id
        )
        best = _candidate_rankings(
            eligible,
            slot.song_id,
            musicians,
            loads,
            apps,
            alternatives,
            floor,
        )
        if len(best) >= 2:
            decisions_by_slot[slot.slot_id] = SlotDecision(
                slot_id=slot.slot_id,
                kind="TIE",
                candidates=tuple(best),
            )
    decisions = tuple(
        decisions_by_slot[slot.slot_id]
        for slot in ordered_slots
        if slot.slot_id in decisions_by_slot
    )

    proposals = [
        (slot.slot_id, assignments[slot.slot_id])
        for slot in ordered_slots
        if slot.slot_id in assignments and slot.slot_id not in locked_assignments
    ]
    resulting_assignment_by_slot = dict(assignments)
    changed_count = sum(
        previous_assignments.get(slot.slot_id)
        != resulting_assignment_by_slot.get(slot.slot_id)
        for slot in ordered_slots
        if slot.slot_id not in locked_assignments
    )
    return AlgorithmResult(
        assignments=proposals,
        slots_to_decide=decisions,
        critical=tuple(critical),
        changed_count=changed_count,
        reasons={
            slot_id: reasons[slot_id] for slot_id, _ in proposals if slot_id in reasons
        },
    )


def _draw_key(seed: str, slot_id: str, musician_id: str) -> str:
    """Chiave di sorteggio riproducibile: casuale tra persone, fissa a parità di dati."""
    return hashlib.sha256(f"{seed}|{slot_id}|{musician_id}".encode()).hexdigest()


def resolve_ties(
    data: AlgorithmInput,
    seed: str,
    floor: int = 3,
) -> AlgorithmResult:
    """Risolvi opt-in i pareggi con sorteggio a seme fisso e rilancia le fasi (D-03)."""
    locked_assignments = tuple(
        _Assignment(
            slot_id=assignment.slot_id,
            musician_id=assignment.musician_id,
            locked=True,
        )
        for assignment in data.existing_assignments
        if assignment.locked
    )
    active_slots = [slot for song in data.songs if song.active for slot in song.slots]
    active_slot_ids = {slot.slot_id for slot in active_slots}
    previous_assignments = {
        assignment.slot_id: assignment.musician_id
        for assignment in data.existing_assignments
        if assignment.slot_id in active_slot_ids
    }
    for slot in active_slots:
        if slot.blocked_assignment is not None:
            previous_assignments[slot.slot_id] = slot.blocked_assignment

    resolved: list[_Assignment] = []
    while True:
        iteration_input = _AlgorithmInput(
            songs=data.songs,
            musicians=data.musicians,
            existing_assignments=locked_assignments + tuple(resolved),
        )
        result = run_algorithm(iteration_input, floor=floor)
        tie = next(
            (decision for decision in result.slots_to_decide if decision.kind == "TIE"),
            None,
        )
        if tie is None:
            break
        selected = min(
            tie.candidates,
            key=lambda musician_id: (
                _draw_key(seed, tie.slot_id, musician_id),
                musician_id,
            ),
        )
        resolved.append(
            _Assignment(slot_id=tie.slot_id, musician_id=selected, locked=True)
        )

    locked_slot_ids = {assignment.slot_id for assignment in locked_assignments}
    pinned_by_slot = {
        assignment.slot_id: assignment.musician_id for assignment in resolved
    }
    proposals_by_slot = dict(result.assignments)
    proposals_by_slot.update(pinned_by_slot)

    active_songs = [song for song in data.songs if song.active]
    final_locked_ids = locked_slot_ids | set(pinned_by_slot)
    ordered_songs = sorted(
        active_songs,
        key=lambda song: (_song_class(song, final_locked_ids), song.position),
    )
    ordered_slots = [
        slot for song in ordered_songs for slot in _song_slots_in_order(song)
    ]
    proposals = [
        (slot.slot_id, proposals_by_slot[slot.slot_id])
        for slot in ordered_slots
        if slot.slot_id in proposals_by_slot and slot.slot_id not in locked_slot_ids
    ]
    final_assignments = _locked_assignments_by_slot(locked_assignments)
    final_assignments.update(pinned_by_slot)
    final_assignments.update(proposals_by_slot)
    changed_count = sum(
        previous_assignments.get(slot.slot_id) != final_assignments.get(slot.slot_id)
        for slot in ordered_slots
        if slot.slot_id not in locked_slot_ids
    )
    reasons = dict(result.reasons or {})
    for slot_id in pinned_by_slot:
        reasons[slot_id] = "Pareggio perfetto risolto con sorteggio."
    return replace(
        result,
        assignments=proposals,
        changed_count=changed_count,
        resolved_ties_count=len(resolved),
        reasons={
            slot_id: reasons[slot_id] for slot_id, _ in proposals if slot_id in reasons
        },
    )


def _locked_assignments_by_slot(
    assignments: tuple[_Assignment, ...],
) -> dict[str, str]:
    """Converte il sottoinsieme bloccato in mappa senza introdurre spareggi (ALG-3)."""
    return {assignment.slot_id: assignment.musician_id for assignment in assignments}
