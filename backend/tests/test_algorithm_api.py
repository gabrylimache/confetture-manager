from collections.abc import Iterator
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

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
    User,
)
from app.routers.auth import password_hasher


@pytest.fixture
def algorithm_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="algorithm-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={
            "username": "algorithm-admin",
            "password": "correct horse battery",
        },
    )
    assert response.status_code == 200
    yield client, test_session


def test_algorithm_run_saves_undo_replaces_proposals_and_preserves_locked_hidden(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        confettura = Confettura(name="Algoritmo", event_date=date(2026, 10, 1))
        db.add(confettura)
        db.flush()

        preferred = Musician(
            confettura_id=confettura.id,
            full_name="Preferito",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        previous = Musician(
            confettura_id=confettura.id,
            full_name="Precedente",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add_all([preferred, previous])
        db.flush()

        active_song = Song(
            confettura_id=confettura.id,
            title="Brano attivo",
            position=1,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        hidden_song = Song(
            confettura_id=confettura.id,
            title="Brano nascosto",
            position=2,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=True,
            is_admin_validated=False,
        )
        db.add_all([active_song, hidden_song])
        db.flush()

        preferred_slot = InstrumentSlot(
            song_id=active_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        empty_slot = InstrumentSlot(
            song_id=active_song.id,
            display_name="Batteria",
            family="Batteria",
            is_vocal=False,
            is_required=True,
            position=2,
            admin_notes="",
        )
        locked_slot = InstrumentSlot(
            song_id=active_song.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=True,
            position=3,
            admin_notes="",
        )
        hidden_slot = InstrumentSlot(
            song_id=hidden_song.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        db.add_all([preferred_slot, empty_slot, locked_slot, hidden_slot])
        db.flush()

        db.add_all(
            [
                Application(
                    musician_id=preferred.id,
                    instrument_slot_id=preferred_slot.id,
                    source="admin",
                ),
                Application(
                    musician_id=previous.id,
                    instrument_slot_id=preferred_slot.id,
                    source="admin",
                ),
                Application(
                    musician_id=preferred.id,
                    instrument_slot_id=locked_slot.id,
                    source="admin",
                ),
                Application(
                    musician_id=previous.id,
                    instrument_slot_id=hidden_slot.id,
                    source="admin",
                ),
                AdminPreference(musician_id=preferred.id, song_id=active_song.id),
                Assignment(
                    instrument_slot_id=preferred_slot.id,
                    musician_id=previous.id,
                ),
                Assignment(
                    instrument_slot_id=empty_slot.id,
                    musician_id=previous.id,
                ),
                Assignment(
                    instrument_slot_id=locked_slot.id,
                    musician_id=preferred.id,
                    is_locked=True,
                ),
                Assignment(
                    instrument_slot_id=hidden_slot.id,
                    musician_id=previous.id,
                ),
            ]
        )
        db.commit()
        confettura_id = confettura.id
        preferred_slot_id = preferred_slot.id
        empty_slot_id = empty_slot.id
        locked_slot_id = locked_slot.id
        hidden_slot_id = hidden_slot.id
        preferred_id = preferred.id
        previous_id = previous.id

    response = client.post(f"/api/confetture/{confettura_id}/algorithm/run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["assignments"] == [
        {"slot_id": preferred_slot_id, "musician_id": preferred_id}
    ]
    assert payload["slots_to_decide"] == []
    assert payload["changed_count"] == 2
    issue = next(
        item for item in payload["critical"] if item["musician_id"] == previous_id
    )
    assert issue["kind"] == "NO_SONGS"
    assert issue["options"] == [
        {
            "slot_id": preferred_slot_id,
            "assigned_musician_id": preferred_id,
            "locked": False,
        },
    ]

    with test_session() as db:
        assignments = {
            assignment.instrument_slot_id: (
                assignment.musician_id,
                assignment.is_locked,
            )
            for assignment in db.scalars(
                select(Assignment).order_by(Assignment.instrument_slot_id)
            )
        }
        assert assignments == {
            preferred_slot_id: (preferred_id, False),
            locked_slot_id: (preferred_id, True),
            hidden_slot_id: (previous_id, False),
        }
        undo_state = db.scalar(
            select(UndoState).where(
                UndoState.confettura_id == confettura_id,
                UndoState.action_type == "algorithm_run",
            )
        )
        assert undo_state is not None
        previous_state = json.loads(undo_state.state_json)
        assert {
            item["instrument_slot_id"] for item in previous_state["assignments"]
        } == {
            preferred_slot_id,
            empty_slot_id,
            locked_slot_id,
            hidden_slot_id,
        }


def test_algorithm_run_returns_ties_without_assigning(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        confettura = Confettura(name="Pareggio", event_date=date(2026, 10, 1))
        db.add(confettura)
        db.flush()
        musicians = [
            Musician(
                confettura_id=confettura.id,
                full_name=name,
                declared_instruments_raw="Basso",
                admin_notes="",
            )
            for name in ("Uno", "Due")
        ]
        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=1,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([*musicians, song])
        db.flush()
        slot = InstrumentSlot(
            song_id=song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        db.add(slot)
        db.flush()
        db.add_all(
            Application(
                musician_id=musician.id,
                instrument_slot_id=slot.id,
                source="admin",
            )
            for musician in musicians
        )
        db.commit()
        confettura_id = confettura.id
        slot_id = slot.id
        musician_ids = {musician.id for musician in musicians}

    response = client.post(f"/api/confetture/{confettura_id}/algorithm/run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["assignments"] == []
    assert payload["slots_to_decide"] == [
        {
            "slot_id": slot_id,
            "kind": "TIE",
            "candidates": sorted(musician_ids),
        }
    ]
    assert payload["changed_count"] == 0


def test_resolve_ties_draws_opt_in_saves_reason_and_can_be_undone(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        confettura = Confettura(
            name="Risoluzione pareggi", event_date=date(2026, 10, 1)
        )
        db.add(confettura)
        db.flush()
        zulu = Musician(
            confettura_id=confettura.id,
            full_name="Zulu",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        alfa = Musician(
            confettura_id=confettura.id,
            full_name="alfa",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=1,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([zulu, alfa, song])
        db.flush()
        slot = InstrumentSlot(
            song_id=song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        db.add(slot)
        db.flush()
        db.add_all(
            [
                Application(
                    musician_id=zulu.id,
                    instrument_slot_id=slot.id,
                    source="admin",
                ),
                Application(
                    musician_id=alfa.id,
                    instrument_slot_id=slot.id,
                    source="admin",
                ),
            ]
        )
        db.commit()
        confettura_id = confettura.id
        slot_id = slot.id
        candidate_ids = {alfa.id, zulu.id}

    resolved = client.post(f"/api/confetture/{confettura_id}/algorithm/resolve-ties")

    assert resolved.status_code == 200
    payload = resolved.json()
    [proposal] = payload["assignments"]
    assert proposal["slot_id"] == slot_id
    assert proposal["musician_id"] in candidate_ids
    winner_id = proposal["musician_id"]
    assert payload["slots_to_decide"] == []
    assert payload["resolved_ties_count"] == 1
    assert payload["changed_count"] == 1
    with test_session() as db:
        assignment = db.scalar(
            select(Assignment).where(Assignment.instrument_slot_id == slot_id)
        )
        assert assignment is not None
        assert assignment.musician_id == winner_id
        assert assignment.is_locked is False
        assert assignment.reason == "Pareggio perfetto risolto con sorteggio."
        undo_state = db.scalar(
            select(UndoState).where(
                UndoState.confettura_id == confettura_id,
                UndoState.action_type == "resolve_ties",
            )
        )
        assert undo_state is not None

    undone = client.post(f"/api/confetture/{confettura_id}/undo")

    assert undone.status_code == 200
    assert undone.json() == {
        "restored": True,
        "action_type": "resolve_ties",
        "description": "sorteggio dei pareggi (1 assegnazione cambiata)",
        "assignments": [],
    }
    with test_session() as db:
        assert (
            db.scalar(
                select(Assignment).where(Assignment.instrument_slot_id == slot_id)
            )
            is None
        )
        assert (
            db.scalar(select(UndoState).where(UndoState.confettura_id == confettura_id))
            is None
        )


def test_undo_restores_exact_assignments_and_lock_flags(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        confettura = Confettura(
            name="Annullamento algoritmo", event_date=date(2026, 10, 1)
        )
        db.add(confettura)
        db.flush()
        musician_a = Musician(
            confettura_id=confettura.id,
            full_name="Candidata",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        musician_b = Musician(
            confettura_id=confettura.id,
            full_name="Assegnato",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=1,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([musician_a, musician_b, song])
        db.flush()
        candidate_slot = InstrumentSlot(
            song_id=song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        locked_slot = InstrumentSlot(
            song_id=song.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=True,
            position=2,
            admin_notes="",
        )
        db.add_all([candidate_slot, locked_slot])
        db.flush()
        original_candidate_assignment = Assignment(
            instrument_slot_id=candidate_slot.id,
            musician_id=musician_b.id,
        )
        original_locked_assignment = Assignment(
            instrument_slot_id=locked_slot.id,
            musician_id=musician_b.id,
            is_locked=True,
        )
        db.add_all(
            [
                Application(
                    musician_id=musician_a.id,
                    instrument_slot_id=candidate_slot.id,
                    source="admin",
                ),
                original_candidate_assignment,
                original_locked_assignment,
            ]
        )
        db.commit()
        confettura_id = confettura.id
        candidate_slot_id = candidate_slot.id
        locked_slot_id = locked_slot.id
        musician_a_id = musician_a.id
        musician_b_id = musician_b.id
        original_assignment_ids = {
            candidate_slot_id: original_candidate_assignment.id,
            locked_slot_id: original_locked_assignment.id,
        }

    run_response = client.post(f"/api/confetture/{confettura_id}/algorithm/run")
    assert run_response.status_code == 200
    assert run_response.json()["assignments"] == [
        {"slot_id": candidate_slot_id, "musician_id": musician_a_id}
    ]
    with test_session() as db:
        proposed = db.scalar(
            select(Assignment).where(Assignment.instrument_slot_id == candidate_slot_id)
        )
        assert proposed is not None
        assert proposed.musician_id == musician_a_id

    undo_response = client.post(f"/api/confetture/{confettura_id}/undo")

    assert undo_response.status_code == 200
    assert undo_response.json()["action_type"] == "algorithm_run"
    with test_session() as db:
        assignments = {
            assignment.instrument_slot_id: (
                assignment.id,
                assignment.musician_id,
                assignment.is_locked,
            )
            for assignment in db.scalars(select(Assignment))
        }
        assert assignments == {
            candidate_slot_id: (
                original_assignment_ids[candidate_slot_id],
                musician_b_id,
                False,
            ),
            locked_slot_id: (
                original_assignment_ids[locked_slot_id],
                musician_b_id,
                True,
            ),
        }


def test_resolve_ties_without_ties_and_undo_without_history_return_conflict(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        confettura = Confettura(name="Nessuna operazione", event_date=date(2026, 10, 1))
        db.add(confettura)
        db.commit()
        confettura_id = confettura.id

    resolve_response = client.post(
        f"/api/confetture/{confettura_id}/algorithm/resolve-ties"
    )
    undo_response = client.post(f"/api/confetture/{confettura_id}/undo")

    assert resolve_response.status_code == 409
    assert undo_response.status_code == 409


def test_resolve_ties_and_undo_require_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = auth_client

    assert client.post("/api/confetture/1/algorithm/resolve-ties").status_code == 401
    assert client.post("/api/confetture/1/undo").status_code == 401


def test_algorithm_run_requires_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = auth_client

    response = client.post("/api/confetture/1/algorithm/run")

    assert response.status_code == 401


def test_algorithm_run_returns_not_found_for_unknown_confettura(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = algorithm_client

    response = client.post("/api/confetture/999/algorithm/run")

    assert response.status_code == 404


def test_algorithm_saves_reasons_uses_favorites_max_and_previous_confettura(
    algorithm_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = algorithm_client
    with test_session() as db:
        previous = Confettura(name="Precedente", event_date=date(2026, 9, 1))
        current = Confettura(name="Attuale", event_date=date(2026, 10, 1))
        db.add_all([previous, current])
        db.flush()

        def song(confettura_id: int, title: str, position: int) -> Song:
            return Song(
                confettura_id=confettura_id,
                title=title,
                position=position,
                public_notes="",
                admin_notes="",
                almost_rule="auto",
                is_hidden=False,
                is_admin_validated=False,
            )

        def slot(song_id: int, name: str) -> InstrumentSlot:
            return InstrumentSlot(
                song_id=song_id,
                display_name=name,
                family=name,
                is_vocal=False,
                is_required=True,
                position=1,
                admin_notes="",
            )

        def musician(confettura_id: int, name: str, **extra) -> Musician:
            return Musician(
                confettura_id=confettura_id,
                full_name=name,
                declared_instruments_raw="Basso",
                admin_notes="",
                **extra,
            )

        # Nella Confettura precedente "Anna" ha suonato due brani, "Bruno" nessuno.
        old_songs = [song(previous.id, f"Vecchio {i}", i) for i in range(2)]
        old_anna = musician(previous.id, "Anna")
        db.add_all([*old_songs, old_anna])
        db.flush()
        old_slots = [slot(item.id, "Basso") for item in old_songs]
        db.add_all(old_slots)
        db.flush()
        db.add_all(
            Assignment(instrument_slot_id=item.id, musician_id=old_anna.id)
            for item in old_slots
        )

        rotation_song = song(current.id, "Rotazione", 1)
        favorite_song = song(current.id, "Ci tengo", 2)
        max_song = song(current.id, "Massimo", 3)
        anna = musician(current.id, "anna")
        bruno = musician(current.id, "Bruno")
        carla = musician(current.id, "Carla", max_songs=1)
        dario = musician(current.id, "Dario")
        db.add_all([rotation_song, favorite_song, max_song, anna, bruno, carla, dario])
        db.flush()
        rotation_slot = slot(rotation_song.id, "Basso")
        favorite_slot = slot(favorite_song.id, "Chitarra")
        max_slot = slot(max_song.id, "Tastiere")
        db.add_all([rotation_slot, favorite_slot, max_slot])
        db.flush()
        db.add_all(
            [
                Application(
                    musician_id=anna.id,
                    instrument_slot_id=rotation_slot.id,
                    source="form",
                ),
                Application(
                    musician_id=bruno.id,
                    instrument_slot_id=rotation_slot.id,
                    source="form",
                ),
                Application(
                    musician_id=carla.id,
                    instrument_slot_id=favorite_slot.id,
                    source="form",
                ),
                Application(
                    musician_id=dario.id,
                    instrument_slot_id=favorite_slot.id,
                    source="form",
                ),
                FavoriteSong(musician_id=dario.id, song_id=favorite_song.id),
            ]
        )
        db.commit()
        ids = {
            "current": current.id,
            "rotation": rotation_slot.id,
            "favorite": favorite_slot.id,
            "bruno": bruno.id,
            "dario": dario.id,
        }

    response = client.post(f"/api/confetture/{ids['current']}/algorithm/run")
    assert response.status_code == 200

    with test_session() as db:
        saved = {
            row.instrument_slot_id: (row.musician_id, row.reason)
            for row in db.scalars(select(Assignment)).all()
        }
    assert saved[ids["rotation"]] == (
        ids["bruno"],
        "Ha suonato meno nella Confettura precedente: 0 contro 2 brani.",
    )
    assert saved[ids["favorite"]] == (
        ids["dario"],
        "Ha segnato «Ci tengo» su questo brano.",
    )

    workspace = client.get(f"/api/confetture/{ids['current']}/workspace").json()
    reasons = {
        slot_read["id"]: slot_read["assignment"]["reason"]
        for song_read in workspace["songs"]
        for slot_read in song_read["slots"]
        if slot_read["assignment"]
    }
    assert reasons[ids["favorite"]] == "Ha segnato «Ci tengo» su questo brano."
