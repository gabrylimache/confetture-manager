from __future__ import annotations

from dataclasses import dataclass

from app.services.algorithm import resolve_ties, run_algorithm


@dataclass(frozen=True)
class Musician:
    musician_id: str
    preferred_song_ids: tuple[str, ...] = ()
    favorite_song_ids: tuple[str, ...] = ()
    max_songs: int | None = None
    previous_load: int = 0
    is_organizer: bool = False


@dataclass(frozen=True)
class Slot:
    slot_id: str
    song_id: str
    family: str
    is_vocal: bool = False
    required: bool = True
    position: int = 1
    candidates: tuple[str, ...] = ()
    blocked_assignment: str | None = None


@dataclass(frozen=True)
class Song:
    song_id: str
    active: bool = True
    position: int = 1
    slots: tuple[Slot, ...] = ()


@dataclass(frozen=True)
class Assignment:
    slot_id: str
    musician_id: str
    locked: bool = False


@dataclass(frozen=True)
class AlgorithmInput:
    songs: tuple[Song, ...]
    musicians: dict[str, Musician]
    existing_assignments: tuple[Assignment, ...] = ()


def _run_case(
    *,
    songs: tuple[Song, ...],
    musicians: dict[str, Musician],
    existing_assignments: tuple[Assignment, ...] = (),
):
    return run_algorithm(
        AlgorithmInput(
            songs=songs,
            musicians=musicians,
            existing_assignments=existing_assignments,
        )
    )


def test_t1_single_candidate_voice_slot_is_assigned() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_voice",
                        song_id="s1",
                        family="Voce",
                        is_vocal=True,
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A")},
    )

    assert result.assignments == [("s1_voice", "A")]
    assert result.changed_count == 1


def test_t2_low_load_candidate_wins() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                position=1,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
            Song(
                song_id="s2",
                position=2,
                slots=(
                    Slot(
                        slot_id="s2_basso",
                        song_id="s2",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
            Song(
                song_id="s3",
                position=3,
                slots=(
                    Slot(
                        slot_id="s3_basso",
                        song_id="s3",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
            Song(
                song_id="s4",
                position=4,
                slots=(
                    Slot(
                        slot_id="s4_basso",
                        song_id="s4",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
        existing_assignments=(
            Assignment("s2_basso", "B", locked=True),
            Assignment("s3_basso", "B", locked=True),
            Assignment("s4_basso", "B", locked=True),
        ),
    )

    assert result.assignments == [("s1_basso", "A")]


def test_t3_tie_produces_slots_to_decide() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
    )

    assert result.assignments == []
    assert any(
        entry.slot_id == "s1_basso"
        and entry.kind == "TIE"
        and set(entry.candidates) == {"A", "B"}
        for entry in result.slots_to_decide
    )


def test_t3b_a_unique_assignment_resolves_an_earlier_tie() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                position=1,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
            Song(
                song_id="s2",
                position=2,
                slots=(
                    Slot(
                        slot_id="s2_basso",
                        song_id="s2",
                        family="Basso",
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A"), "B": Musician("B")},
    )

    assert ("s2_basso", "A") in result.assignments
    assert ("s1_basso", "B") in result.assignments
    assert result.slots_to_decide == ()


def test_t3c_opt_in_tie_resolution_draws_reproducibly_and_recalculates() -> None:
    base_input = AlgorithmInput(
        songs=(
            Song(
                song_id="s1",
                position=1,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("id-z", "id-a"),
                    ),
                ),
            ),
            Song(
                song_id="s2",
                position=2,
                slots=(
                    Slot(
                        slot_id="s2_basso",
                        song_id="s2",
                        family="Basso",
                        candidates=("id-z", "id-a"),
                    ),
                ),
            ),
        ),
        musicians={
            "id-z": Musician("id-z"),
            "id-a": Musician("id-a"),
        },
    )

    result = resolve_ties(base_input, seed="confettura-1")

    # Il sorteggio sceglie una persona per S1; S2 va poi all'altra (carico).
    first = dict(result.assignments)["s1_basso"]
    second = dict(result.assignments)["s2_basso"]
    assert {first, second} == {"id-z", "id-a"}
    assert result.slots_to_decide == ()
    assert result.resolved_ties_count == 1
    assert result.reasons["s1_basso"] == "Pareggio perfetto risolto con sorteggio."
    assert result.reasons["s2_basso"] == "Meno brani assegnati: 0 contro 1."
    # Stessi dati e stesso seme: stesso risultato.
    assert resolve_ties(base_input, seed="confettura-1") == result


def test_t3d_draw_is_not_alphabetical_across_seeds() -> None:
    def winner(seed: str) -> str:
        data = AlgorithmInput(
            songs=(
                Song(
                    song_id="s1",
                    slots=(
                        Slot(
                            slot_id="s1_basso",
                            song_id="s1",
                            family="Basso",
                            candidates=("A", "B"),
                        ),
                    ),
                ),
            ),
            musicians={"A": Musician("A"), "B": Musician("B")},
        )
        return dict(resolve_ties(data, seed=seed).assignments)["s1_basso"]

    # Con semi diversi vincono persone diverse: nessun vantaggio dal nome.
    assert {winner(f"conf-{index}") for index in range(20)} == {"A", "B"}


def test_t4_locked_slot_is_not_modified() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                        blocked_assignment="B",
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
    )

    assert result.assignments == []
    assert result.slots_to_decide == ()


def test_t5_voice_and_guitar_can_share_same_candidate() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_voice",
                        song_id="s1",
                        family="Voce",
                        is_vocal=True,
                        candidates=("A",),
                    ),
                    Slot(
                        slot_id="s1_guitar",
                        song_id="s1",
                        family="Chitarra",
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A")},
    )

    assert sorted(result.assignments) == [("s1_guitar", "A"), ("s1_voice", "A")]


def test_t6_double_role_requires_manual_decision() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_chitarra",
                        song_id="s1",
                        family="Chitarra",
                        candidates=("A",),
                    ),
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A")},
    )

    assert result.assignments == []
    assert [
        (entry.slot_id, entry.kind, entry.candidates)
        for entry in result.slots_to_decide
    ] == [
        ("s1_chitarra", "DOUBLE_ROLE", ("A",)),
        ("s1_basso", "DOUBLE_ROLE", ("A",)),
    ]


def test_t6b_unique_nonvocal_slot_removes_candidate_from_the_other_role() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_chitarra",
                        song_id="s1",
                        family="Chitarra",
                        candidates=("A",),
                    ),
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A"), "B": Musician("B")},
    )

    assert result.assignments == [
        ("s1_chitarra", "A"),
        ("s1_basso", "B"),
    ]


def test_t7_admin_preference_beats_ranked_selection() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                position=1,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
            Song(
                song_id="s2",
                position=2,
                slots=(
                    Slot(
                        slot_id="s2_basso",
                        song_id="s2",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
            Song(
                song_id="s3",
                position=3,
                slots=(
                    Slot(
                        slot_id="s3_basso",
                        song_id="s3",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician(
                "B",
                preferred_song_ids=("s1",),
            ),
        },
        existing_assignments=(
            Assignment("s2_basso", "B", locked=True),
            Assignment("s3_basso", "B", locked=True),
        ),
    )

    assert result.assignments == [("s1_basso", "B")]


def test_k4_lower_fill_wins_after_equal_floor_and_load_keys() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                position=1,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
            Song(
                song_id="s2",
                position=2,
                slots=(
                    Slot(
                        slot_id="s2_basso",
                        song_id="s2",
                        family="Basso",
                        candidates=("A",),
                    ),
                ),
            ),
            Song(
                song_id="s3",
                position=3,
                slots=(
                    Slot(
                        slot_id="s3_basso",
                        song_id="s3",
                        family="Basso",
                        candidates=("B",),
                    ),
                ),
            ),
            Song(
                song_id="s4",
                position=4,
                slots=(
                    Slot(
                        slot_id="s4_basso",
                        song_id="s4",
                        family="Basso",
                        candidates=("B", "C"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
            "C": Musician("C"),
        },
        existing_assignments=(
            Assignment("s2_basso", "A", locked=True),
            Assignment("s3_basso", "B", locked=True),
            Assignment("s4_basso", "C", locked=True),
        ),
    )

    assert ("s1_basso", "B") in result.assignments


def test_t8_candidate_over_max_songs_is_still_assigned_if_unique() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A", max_songs=0)},
    )

    assert result.assignments == [("s1_basso", "A")]


def test_t9_hidden_song_is_ignored() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                active=False,
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A",),
                    ),
                ),
            ),
        ),
        musicians={"A": Musician("A")},
    )

    assert result.assignments == []
    assert result.critical == ()


def test_t10_fewer_alternatives_wins_when_other_keys_are_equal() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
            *(
                Song(
                    song_id=f"s{index}",
                    position=index,
                    slots=(
                        Slot(
                            slot_id=f"s{index}_basso",
                            song_id=f"s{index}",
                            family="Basso",
                            candidates=("A", "C"),
                        ),
                    ),
                )
                for index in range(2, 6)
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
            "C": Musician("C"),
        },
    )

    assert ("s1_basso", "B") in result.assignments


def test_t11_tentative_manual_assignment_is_replaced_on_rerun() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A", previous_load=2),
            "B": Musician("B", previous_load=0),
        },
        existing_assignments=(Assignment("s1_basso", "A", locked=False),),
    )

    assert result.assignments == [("s1_basso", "B")]


def test_t12_algorithm_does_not_mutate_the_input_undo_snapshot() -> None:
    base_input = AlgorithmInput(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
        existing_assignments=(Assignment("s1_basso", "A", locked=False),),
    )

    original_assignments = base_input.existing_assignments
    result = run_algorithm(base_input)

    assert base_input.existing_assignments == original_assignments
    assert result.assignments == []
    assert result.changed_count == 1


def test_t13_same_input_produces_same_result() -> None:
    base_input = AlgorithmInput(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
    )

    first = run_algorithm(base_input)
    second = run_algorithm(base_input)

    assert first == second


def test_t14_no_songs_critical_marks_the_musician_without_changes() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B"),
        },
        existing_assignments=(Assignment("s1_basso", "B", locked=True),),
    )

    issue = next(
        item
        for item in result.critical
        if item.musician_id == "A" and item.kind == "NO_SONGS"
    )
    assert len(issue.options) == 1
    assert issue.options[0].slot_id == "s1_basso"
    assert issue.options[0].assigned_musician_id == "B"
    assert issue.options[0].locked
    assert result.assignments == []


def _contested_basso(musicians: dict[str, Musician]):
    return _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=tuple(musicians),
                    ),
                ),
            ),
        ),
        musicians=musicians,
    )


def test_t15_user_favorite_wins_between_equal_candidates() -> None:
    result = _contested_basso(
        {"A": Musician("A"), "B": Musician("B", favorite_song_ids=("s1",))}
    )
    assert result.assignments == [("s1_basso", "B")]
    assert result.reasons == {"s1_basso": "Ha segnato «Ci tengo» su questo brano."}


def test_t16_below_floor_beats_favorite_of_busier_musician() -> None:
    songs = (
        Song(
            song_id="s1",
            position=1,
            slots=(
                Slot(
                    slot_id="s1_basso",
                    song_id="s1",
                    family="Basso",
                    candidates=("A", "B"),
                ),
            ),
        ),
    ) + tuple(
        Song(
            song_id=f"x{index}",
            position=10 + index,
            slots=(
                Slot(
                    slot_id=f"x{index}_basso",
                    song_id=f"x{index}",
                    family="Basso",
                    candidates=("B",),
                    blocked_assignment="B",
                ),
            ),
        )
        for index in range(3)
    )
    result = _run_case(
        songs=songs,
        musicians={
            "A": Musician("A"),
            "B": Musician("B", favorite_song_ids=("s1",)),
        },
    )
    # B ha già 3 brani (bloccati): A, a zero, passa nonostante il «Ci tengo» di B.
    assert ("s1_basso", "A") in result.assignments
    assert result.reasons["s1_basso"] == "Era sotto il minimo di 3 brani (0 assegnati)."


def test_t17_musician_at_max_songs_goes_last() -> None:
    # Senza la regola del massimo vincerebbe A (ha segnato «Ci tengo»), ma A ha
    # chiesto 0 brani in più: passa in fondo, pur restando candidato.
    result = _contested_basso(
        {
            "A": Musician("A", max_songs=0, favorite_song_ids=("s1",)),
            "B": Musician("B", previous_load=5),
        }
    )
    assert result.assignments == [("s1_basso", "B")]
    assert result.reasons == {
        "s1_basso": "Gli altri candidati hanno già raggiunto il loro massimo di brani."
    }


def test_t18_rotation_breaks_otherwise_perfect_tie_with_reason() -> None:
    result = _contested_basso(
        {"A": Musician("A", previous_load=3), "B": Musician("B", previous_load=1)}
    )
    assert result.assignments == [("s1_basso", "B")]
    assert result.reasons == {
        "s1_basso": "Ha suonato meno nella Confettura precedente: 1 contro 3 brani."
    }


def test_t19_admin_preference_reason_and_unique_candidate_reason() -> None:
    result = _run_case(
        songs=(
            Song(
                song_id="s1",
                slots=(
                    Slot(
                        slot_id="s1_basso",
                        song_id="s1",
                        family="Basso",
                        candidates=("A", "B"),
                    ),
                    Slot(
                        slot_id="s1_voce",
                        song_id="s1",
                        family="Voce",
                        is_vocal=True,
                        position=2,
                        candidates=("C",),
                    ),
                ),
            ),
        ),
        musicians={
            "A": Musician("A"),
            "B": Musician("B", preferred_song_ids=("s1",)),
            "C": Musician("C"),
        },
    )
    assert result.reasons == {
        "s1_basso": "Preferenza dell’admin per questo brano.",
        "s1_voce": "Unico candidato disponibile.",
    }
