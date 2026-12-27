from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AdminPreference,
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
    UndoState,
    User,
)
from app.routers.auth import password_hasher


@pytest.fixture
def workspace_edit_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session], dict[str, int]]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="workspace-edit-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            name="Workspace modifiche",
            event_date=date(2026, 10, 1),
        )
        other_confettura = Confettura(
            name="Altra Confettura",
            event_date=date(2026, 10, 2),
        )
        db.add_all([confettura, other_confettura])
        db.flush()
        song = Song(
            confettura_id=confettura.id,
            title="Brano modificabile",
            position=0,
            tonality=None,
            public_notes="Nota pubblica iniziale",
            admin_notes="Nota admin iniziale",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        other_song = Song(
            confettura_id=other_confettura.id,
            title="Altro brano",
            position=0,
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([song, other_song])
        db.flush()
        bass = InstrumentSlot(
            song_id=song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        guitar = InstrumentSlot(
            song_id=song.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        other_slot = InstrumentSlot(
            song_id=other_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        first = Musician(
            confettura_id=confettura.id,
            full_name="Musicista Uno",
            declared_instruments_raw="Basso, Chitarra",
            admin_notes="",
        )
        second = Musician(
            confettura_id=confettura.id,
            full_name="Musicista Due",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        foreign = Musician(
            confettura_id=other_confettura.id,
            full_name="Musicista Altra Confettura",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add_all([bass, guitar, other_slot, first, second, foreign])
        db.flush()
        db.add_all(
            [
                Application(
                    musician_id=first.id,
                    instrument_slot_id=bass.id,
                    source="admin",
                ),
                Application(
                    musician_id=first.id,
                    instrument_slot_id=guitar.id,
                    source="admin",
                ),
                Application(
                    musician_id=second.id,
                    instrument_slot_id=bass.id,
                    source="admin",
                ),
                Application(
                    musician_id=foreign.id,
                    instrument_slot_id=other_slot.id,
                    source="admin",
                ),
            ]
        )
        db.commit()
        ids = {
            "confettura": confettura.id,
            "other_confettura": other_confettura.id,
            "song": song.id,
            "other_song": other_song.id,
            "bass": bass.id,
            "guitar": guitar.id,
            "other_slot": other_slot.id,
            "first": first.id,
            "second": second.id,
            "foreign": foreign.id,
        }

    response = client.post(
        "/api/auth/login",
        json={
            "username": "workspace-edit-admin",
            "password": "correct horse battery",
        },
    )
    assert response.status_code == 200
    yield client, test_session, ids


def test_candidate_assignment_locking_and_double_role_confirmation(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assigned = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["first"],
        },
    )
    assert assigned.status_code == 201
    assignment_id = assigned.json()["id"]

    locked = client.post(f"/api/assignments/{assignment_id}/lock")
    assert locked.status_code == 200
    assert locked.json()["is_locked"] is True

    cannot_replace_locked = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["second"],
        },
    )
    assert cannot_replace_locked.status_code == 409

    unlocked = client.post(f"/api/assignments/{assignment_id}/unlock")
    assert unlocked.status_code == 200
    assert unlocked.json()["is_locked"] is False

    replacement = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["second"],
        },
    )
    assert replacement.status_code == 201
    assert replacement.json()["musician_id"] == ids["second"]

    restored_assignee = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["first"],
        },
    )
    assert restored_assignee.status_code == 201
    guitar_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["first"],
        },
    )
    assert guitar_assignment.status_code == 409
    assert "doppio ruolo" in guitar_assignment.json()["detail"].lower()
    forced = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["first"],
            "allow_double_role": True,
        },
    )
    assert forced.status_code == 201

    workspace = client.get(f"/api/confetture/{ids['confettura']}/workspace").json()
    bass_read = next(
        slot
        for song in workspace["songs"]
        for slot in song["slots"]
        if slot["id"] == ids["bass"]
    )
    assert bass_read["assignment"]["id"] == assignment_id
    assert bass_read["assignment"]["musician_id"] == ids["first"]

    with test_session() as db:
        assignments = list(
            db.scalars(
                select(Assignment).where(
                    Assignment.instrument_slot_id.in_(
                        [ids["bass"], ids["guitar"]]
                    )
                )
            )
        )
        assert len(assignments) == 2


def test_song_slot_edits_and_added_slot_are_undoable(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    song_update = client.patch(
        f"/api/songs/{ids['song']}",
        json={
            "tonality": "La minore",
            "public_notes": "Nota aggiornata",
            "admin_notes": "Promemoria privato",
            "is_hidden": True,
        },
    )
    assert song_update.status_code == 200
    assert song_update.json() == {"changed": True}
    updated_song = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()["songs"][0]
    assert updated_song["status"] == "hidden"
    assert updated_song["tonality"] == "La minore"
    assert updated_song["public_notes"] == "Nota aggiornata"
    assert updated_song["admin_notes"] == "Promemoria privato"

    undo_song = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undo_song.status_code == 200
    restored_song = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()["songs"][0]
    assert restored_song["status"] == "incomplete"
    assert restored_song["tonality"] is None
    assert restored_song["public_notes"] == "Nota pubblica iniziale"
    assert restored_song["admin_notes"] == "Nota admin iniziale"

    slot_update = client.patch(
        f"/api/slots/{ids['bass']}",
        json={
            "display_name": "Basso principale",
            "admin_notes": "Usare il basso a cinque corde",
            "is_required": False,
        },
    )
    assert slot_update.status_code == 200
    changed_slot = next(
        slot
        for slot in client.get(
            f"/api/confetture/{ids['confettura']}/workspace"
        ).json()["songs"][0]["slots"]
        if slot["id"] == ids["bass"]
    )
    assert changed_slot["display_name"] == "Basso principale"
    assert changed_slot["admin_notes"] == "Usare il basso a cinque corde"
    assert changed_slot["is_required"] is False

    undo_slot = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undo_slot.status_code == 200
    restored_slot = next(
        slot
        for slot in client.get(
            f"/api/confetture/{ids['confettura']}/workspace"
        ).json()["songs"][0]["slots"]
        if slot["id"] == ids["bass"]
    )
    assert restored_slot["display_name"] == "Basso"
    assert restored_slot["admin_notes"] == ""
    assert restored_slot["is_required"] is True

    added = client.post(
        f"/api/songs/{ids['song']}/slots",
        json={"display_name": "Voce principale"},
    )
    assert added.status_code == 201
    added_slot_id = added.json()["id"]
    assert added.json()["family"] == "Voce"
    assert added.json()["is_vocal"] is True
    undo_added = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undo_added.status_code == 200
    with test_session() as db:
        assert db.get(InstrumentSlot, added_slot_id) is None


def test_song_title_update_preserves_domain_relations_and_existing_snapshot(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    published = client.post(
        f"/api/confetture/{ids['confettura']}/publish",
        json={"kind": "official"},
    )
    assert published.status_code == 201
    snapshot_before = published.json()["snapshot"]
    workspace_before = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()
    song_before = next(
        song for song in workspace_before["songs"] if song["id"] == ids["song"]
    )
    slot_ids_before = [slot["id"] for slot in song_before["slots"]]
    assignment_ids_before = [
        slot["assignment"]["id"]
        for slot in song_before["slots"]
        if slot["assignment"] is not None
    ]
    application_count_before = len(
        [
            application
            for slot in song_before["slots"]
            for application in slot["candidates"]
        ]
    )

    updated = client.patch(
        f"/api/songs/{ids['song']}",
        json={"title": "  Titolo aggiornato  "},
    )

    assert updated.status_code == 200
    workspace_after = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()
    song_after = next(
        song for song in workspace_after["songs"] if song["id"] == ids["song"]
    )
    assert song_after["title"] == "Titolo aggiornato"
    assert song_after["position"] == song_before["position"]
    assert [slot["id"] for slot in song_after["slots"]] == slot_ids_before
    assert [
        slot["assignment"]["id"]
        for slot in song_after["slots"]
        if slot["assignment"] is not None
    ] == assignment_ids_before
    assert sum(len(slot["candidates"]) for slot in song_after["slots"]) == application_count_before
    snapshots_after = client.get(
        f"/api/confetture/{ids['confettura']}/snapshots"
    ).json()
    assert snapshots_after[0]["snapshot"] == snapshot_before
    assert snapshots_after[0]["snapshot"]["songs"][0]["title"] != "Titolo aggiornato"

    with test_session() as db:
        saved_snapshot = db.get(PublishedSnapshot, published.json()["id"])
        assert saved_snapshot is not None
        assert "Titolo aggiornato" not in saved_snapshot.snapshot_json

    blank = client.patch(f"/api/songs/{ids['song']}", json={"title": " \t "})
    assert blank.status_code == 422
    assert "titolo del brano non può essere vuoto" in blank.text


def test_duplicate_manual_application_returns_clear_conflict_without_duplicate_row(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    payload = {
        "instrument_slot_id": ids["guitar"],
        "musician_id": ids["second"],
    }

    first = client.post("/api/applications", json=payload)
    duplicate = client.post("/api/applications", json=payload)

    assert first.status_code == 201
    assert first.json()["source"] == "admin"
    assert duplicate.status_code == 409
    assert "già candidato" in duplicate.json()["detail"]
    with test_session() as db:
        rows = list(
            db.scalars(
                select(Application).where(
                    Application.instrument_slot_id == ids["guitar"],
                    Application.musician_id == ids["second"],
                )
            )
        )
        assert len(rows) == 1
        assert rows[0].source == "admin"
        assert db.scalar(
            select(Assignment.id).where(
                Assignment.instrument_slot_id == ids["guitar"],
                Assignment.musician_id == ids["second"],
            )
        ) is None

    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    with test_session() as db:
        assert db.scalar(
            select(Application.id).where(
                Application.instrument_slot_id == ids["guitar"],
                Application.musician_id == ids["second"],
            )
        ) is None


def test_assignment_rejects_non_candidate_and_foreign_musician(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, _test_session, ids = workspace_edit_client
    non_candidate = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["second"],
        },
    )
    assert non_candidate.status_code == 409

    foreign_musician = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["foreign"],
        },
    )
    assert foreign_musician.status_code == 404


def test_admin_can_assign_non_candidate_and_undo_restores_candidates(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assigned = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["second"],
            "allow_non_candidate": True,
        },
    )
    assert assigned.status_code == 201
    assert assigned.json()["musician_id"] == ids["second"]

    with test_session() as db:
        application = db.scalar(
            select(Application).where(
                Application.instrument_slot_id == ids["guitar"],
                Application.musician_id == ids["second"],
            )
        )
        assert application is not None
        assert application.source == "admin"

    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    with test_session() as db:
        assert db.scalar(
            select(Assignment.id).where(
                Assignment.instrument_slot_id == ids["guitar"]
            )
        ) is None
        assert db.scalar(
            select(Application.id).where(
                Application.instrument_slot_id == ids["guitar"],
                Application.musician_id == ids["second"],
            )
        ) is None
        assert db.scalar(
            select(Application.id).where(
                Application.instrument_slot_id == ids["guitar"],
                Application.musician_id == ids["first"],
            )
        ) is not None


def test_extra_assignment_still_checks_double_role_and_foreign_confettura(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assigned = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["second"],
        },
    )
    assert assigned.status_code == 201

    non_vocal_duplicate = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["second"],
            "allow_non_candidate": True,
        },
    )
    assert non_vocal_duplicate.status_code == 409
    assert "doppio ruolo" in non_vocal_duplicate.json()["detail"].lower()

    foreign = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["foreign"],
            "allow_non_candidate": True,
        },
    )
    assert foreign.status_code == 404
    with test_session() as db:
        assert db.scalar(
            select(Application.id).where(
                Application.instrument_slot_id == ids["guitar"],
                Application.musician_id == ids["second"],
            )
        ) is None


def test_workspace_edit_endpoints_require_authentication(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, _test_session, ids = workspace_edit_client
    assert client.post("/api/auth/logout").status_code == 204

    response = client.patch(
        f"/api/songs/{ids['song']}",
        json={"is_hidden": True},
    )

    assert response.status_code == 401
    assert (
        client.patch(
            f"/api/confetture/{ids['confettura']}/songs/order",
            json={"ordered_song_ids": [ids["song"]]},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/assignments/move",
            json={
                "source_slot_id": ids["bass"],
                "target_slot_id": ids["guitar"],
            },
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/confetture/{ids['confettura']}/assignments/lock-complete"
        ).status_code
        == 401
    )


def test_bulk_lock_only_locks_open_assignments_of_complete_visible_songs_and_is_undoable(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    with test_session() as db:
        db.add_all(
            [
                Assignment(
                    instrument_slot_id=ids["bass"],
                    musician_id=ids["first"],
                    is_locked=True,
                ),
                Assignment(
                    instrument_slot_id=ids["guitar"],
                    musician_id=ids["first"],
                    is_locked=False,
                ),
            ]
        )
        hidden_song = Song(
            confettura_id=ids["confettura"],
            title="Brano nascosto",
            position=1,
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=True,
            is_admin_validated=False,
        )
        incomplete_song = Song(
            confettura_id=ids["confettura"],
            title="Brano incompleto",
            position=2,
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([hidden_song, incomplete_song])
        db.flush()
        hidden_slot = InstrumentSlot(
            song_id=hidden_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        incomplete_assigned_slot = InstrumentSlot(
            song_id=incomplete_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        incomplete_open_slot = InstrumentSlot(
            song_id=incomplete_song.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        db.add_all(
            [hidden_slot, incomplete_assigned_slot, incomplete_open_slot]
        )
        db.flush()
        hidden_assignment = Assignment(
            instrument_slot_id=hidden_slot.id,
            musician_id=ids["first"],
            is_locked=False,
        )
        incomplete_assignment = Assignment(
            instrument_slot_id=incomplete_assigned_slot.id,
            musician_id=ids["second"],
            is_locked=False,
        )
        db.add_all([hidden_assignment, incomplete_assignment])
        db.commit()
        slot_ids = {
            "bass": ids["bass"],
            "guitar": ids["guitar"],
            "hidden": hidden_slot.id,
            "incomplete": incomplete_assigned_slot.id,
        }

    endpoint = (
        f"/api/confetture/{ids['confettura']}/assignments/lock-complete"
    )
    response = client.post(endpoint)
    assert response.status_code == 200
    assert response.json() == {"locked_count": 1}

    with test_session() as db:
        lock_states = {
            assignment.instrument_slot_id: assignment.is_locked
            for assignment in db.scalars(
                select(Assignment).where(
                    Assignment.instrument_slot_id.in_(slot_ids.values())
                )
            )
        }
    assert lock_states == {
        slot_ids["bass"]: True,
        slot_ids["guitar"]: True,
        slot_ids["hidden"]: False,
        slot_ids["incomplete"]: False,
    }

    no_op = client.post(endpoint)
    assert no_op.status_code == 200
    assert no_op.json() == {"locked_count": 0}
    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    assert undone.json()["restored"] is True
    with test_session() as db:
        restored_lock_states = {
            assignment.instrument_slot_id: assignment.is_locked
            for assignment in db.scalars(
                select(Assignment).where(
                    Assignment.instrument_slot_id.in_(slot_ids.values())
                )
            )
        }
    assert restored_lock_states == {
        slot_ids["bass"]: True,
        slot_ids["guitar"]: False,
        slot_ids["hidden"]: False,
        slot_ids["incomplete"]: False,
    }


def test_assignment_move_swaps_assignees_and_undo_restores_them(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    with test_session() as db:
        db.add(
            Application(
                musician_id=ids["second"],
                instrument_slot_id=ids["guitar"],
                source="admin",
            )
        )
        db.commit()

    bass_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["first"],
        },
    )
    guitar_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["second"],
        },
    )
    assert bass_assignment.status_code == guitar_assignment.status_code == 201

    moved = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
        },
    )
    assert moved.status_code == 200
    assert moved.json() == {"changed": True}
    with test_session() as db:
        assert db.scalar(
            select(Assignment.musician_id).where(
                Assignment.instrument_slot_id == ids["bass"]
            )
        ) == ids["second"]
        assert db.scalar(
            select(Assignment.musician_id).where(
                Assignment.instrument_slot_id == ids["guitar"]
            )
        ) == ids["first"]
        assert db.scalar(
            select(Application.id).where(
                Application.musician_id == ids["second"],
                Application.instrument_slot_id == ids["guitar"],
            )
        ) is not None

    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    with test_session() as db:
        assert db.scalar(
            select(Assignment.musician_id).where(
                Assignment.instrument_slot_id == ids["bass"]
            )
        ) == ids["first"]
        assert db.scalar(
            select(Assignment.musician_id).where(
                Assignment.instrument_slot_id == ids["guitar"]
            )
        ) == ids["second"]


def test_assignment_move_to_open_slot_and_reject_locked_or_non_candidate(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, _test_session, ids = workspace_edit_client
    assigned = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["first"],
        },
    )
    assert assigned.status_code == 201

    moved = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
        },
    )
    assert moved.status_code == 200

    undo = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undo.status_code == 200
    locked = client.post(f"/api/assignments/{assigned.json()['id']}/lock")
    assert locked.status_code == 200
    blocked_move = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
        },
    )
    assert blocked_move.status_code == 409

    non_candidate = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["second"],
        },
    )
    assert non_candidate.status_code == 409

    unlocked = client.post(f"/api/assignments/{assigned.json()['id']}/unlock")
    assert unlocked.status_code == 200
    assigned_second = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["second"],
        },
    )
    assert assigned_second.status_code == 201
    rejected_non_candidate = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
        },
    )
    assert rejected_non_candidate.status_code == 409

    guitar_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["guitar"],
            "musician_id": ids["first"],
        },
    )
    assert guitar_assignment.status_code == 201
    locked_target = client.post(
        f"/api/assignments/{guitar_assignment.json()['id']}/lock"
    )
    assert locked_target.status_code == 200
    rejected_locked_target = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
        },
    )
    assert rejected_locked_target.status_code == 409
    rejected_foreign_target = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["other_slot"],
        },
    )
    assert rejected_foreign_target.status_code == 409


def test_assignment_move_requires_explicit_non_vocal_double_role_confirmation(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    with test_session() as db:
        keys = InstrumentSlot(
            song_id=ids["song"],
            display_name="Tastiere",
            family="Tastiere",
            is_vocal=False,
            is_required=True,
            position=2,
            admin_notes="",
        )
        db.add(keys)
        db.flush()
        db.add(
            Application(
                musician_id=ids["first"],
                instrument_slot_id=keys.id,
                source="admin",
            )
        )
        keys_id = keys.id
        db.commit()

    keys_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": keys_id,
            "musician_id": ids["first"],
        },
    )
    assert keys_assignment.status_code == 201
    bass_assignment = client.post(
        "/api/assignments",
        json={
            "instrument_slot_id": ids["bass"],
            "musician_id": ids["first"],
            "allow_double_role": True,
        },
    )
    assert bass_assignment.status_code == 201

    rejected = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
            "allow_double_role": False,
        },
    )
    assert rejected.status_code == 409
    assert "doppio ruolo" in rejected.json()["detail"].lower()
    with test_session() as db:
        assert db.scalar(
            select(Assignment.musician_id).where(
                Assignment.instrument_slot_id == ids["bass"]
            )
        ) == ids["first"]
        assert db.scalar(
            select(Assignment.id).where(
                Assignment.instrument_slot_id == ids["guitar"]
            )
        ) is None

    confirmed = client.post(
        "/api/assignments/move",
        json={
            "source_slot_id": ids["bass"],
            "target_slot_id": ids["guitar"],
            "allow_double_role": True,
        },
    )
    assert confirmed.status_code == 200


def test_song_reordering_is_confettura_scoped_and_undoable(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    with test_session() as db:
        second_song = Song(
            confettura_id=ids["confettura"],
            title="Secondo brano",
            position=1,
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add(second_song)
        db.commit()
        db.refresh(second_song)
        second_song_id = second_song.id

    reordered = client.patch(
        f"/api/confetture/{ids['confettura']}/songs/order",
        json={"ordered_song_ids": [second_song_id, ids["song"]]},
    )
    assert reordered.status_code == 200
    workspace = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()
    assert [song["id"] for song in workspace["songs"]] == [
        second_song_id,
        ids["song"],
    ]

    invalid = client.patch(
        f"/api/confetture/{ids['confettura']}/songs/order",
        json={"ordered_song_ids": [ids["song"], ids["song"]]},
    )
    assert invalid.status_code == 409
    foreign = client.patch(
        f"/api/confetture/{ids['confettura']}/songs/order",
        json={"ordered_song_ids": [ids["song"], ids["other_song"]]},
    )
    assert foreign.status_code == 409

    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    workspace_after_undo = client.get(
        f"/api/confetture/{ids['confettura']}/workspace"
    ).json()
    assert [song["id"] for song in workspace_after_undo["songs"]] == [
        ids["song"],
        second_song_id,
    ]


def test_slot_delete_reports_impact_and_removes_slot_applications_and_assignment(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assert (
        client.post(
            "/api/assignments",
            json={"instrument_slot_id": ids["bass"], "musician_id": ids["second"]},
        ).status_code
        == 201
    )

    impact = client.get(f"/api/slots/{ids['bass']}/delete-impact")
    assert impact.status_code == 200
    assert impact.json() == {
        "slots": 1,
        "applications": 2,
        "assignments": 1,
        "notes": 0,
        "preferences": 0,
    }

    assert client.delete(f"/api/slots/{ids['bass']}").status_code == 204

    with test_session() as db:
        assert db.get(InstrumentSlot, ids["bass"]) is None
        assert db.get(InstrumentSlot, ids["guitar"]) is not None
        remaining = db.scalars(select(Application.instrument_slot_id)).all()
        assert ids["bass"] not in remaining
        assert ids["guitar"] in remaining
        assert db.scalars(select(Assignment)).all() == []
        assert db.get(Musician, ids["second"]) is not None
        # Gli undo precedenti non sono più ripristinabili e vengono scartati.
        assert (
            db.scalars(
                select(UndoState).where(UndoState.confettura_id == ids["confettura"])
            ).all()
            == []
        )
    assert client.delete(f"/api/slots/{ids['bass']}").status_code == 404
    assert client.get(f"/api/slots/{ids['bass']}/delete-impact").status_code == 404


def test_song_delete_removes_song_with_slots_notes_and_preferences_only(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    with test_session() as db:
        db.add(
            ApplicationComment(
                musician_id=ids["first"], song_id=ids["song"], text="Nota di prova"
            )
        )
        db.add(AdminPreference(musician_id=ids["first"], song_id=ids["song"]))
        db.add(
            Assignment(instrument_slot_id=ids["guitar"], musician_id=ids["first"])
        )
        db.commit()

    impact = client.get(f"/api/songs/{ids['song']}/delete-impact")
    assert impact.status_code == 200
    assert impact.json() == {
        "slots": 2,
        "applications": 3,
        "assignments": 1,
        "notes": 1,
        "preferences": 1,
    }

    assert client.delete(f"/api/songs/{ids['song']}").status_code == 204

    with test_session() as db:
        assert db.get(Song, ids["song"]) is None
        assert db.scalars(
            select(InstrumentSlot.id).where(InstrumentSlot.song_id == ids["song"])
        ).all() == []
        assert db.scalars(select(Application.instrument_slot_id)).all() == [
            ids["other_slot"]
        ]
        assert db.scalars(select(ApplicationComment)).all() == []
        assert db.scalars(select(AdminPreference)).all() == []
        assert db.scalars(select(Assignment)).all() == []
        assert db.get(Song, ids["other_song"]) is not None
        assert db.get(Musician, ids["first"]) is not None

    workspace = client.get(f"/api/confetture/{ids['confettura']}/workspace")
    assert workspace.status_code == 200
    assert workspace.json()["songs"] == []
    assert client.delete(f"/api/songs/{ids['song']}").status_code == 404


def test_delete_endpoints_require_authentication(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assert client.post("/api/auth/logout").status_code == 204

    assert client.delete(f"/api/songs/{ids['song']}").status_code == 401
    assert client.delete(f"/api/slots/{ids['bass']}").status_code == 401
    assert client.get(f"/api/songs/{ids['song']}/delete-impact").status_code == 401
    with test_session() as db:
        assert db.get(Song, ids["song"]) is not None
        assert db.get(InstrumentSlot, ids["bass"]) is not None


def test_batch_slots_are_appended_with_family_in_one_undo_step(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    response = client.post(
        f"/api/songs/{ids['song']}/slots/batch",
        json={
            "slots": [
                {"display_name": "Chitarra 1", "family": "Chitarra"},
                {"display_name": "Elettrica", "family": "Chitarra"},
                {"display_name": "Cori"},
            ]
        },
    )

    assert response.status_code == 201
    assert [
        (slot["display_name"], slot["family"], slot["is_vocal"], slot["position"])
        for slot in response.json()
    ] == [
        ("Chitarra 1", "Chitarra", False, 2),
        ("Elettrica", "Chitarra", False, 3),
        ("Cori", "Cori", True, 4),
    ]

    # Rinominare lo slot non cambia la famiglia scelta.
    renamed_id = response.json()[1]["id"]
    assert (
        client.patch(
            f"/api/slots/{renamed_id}", json={"display_name": "Ukulele"}
        ).status_code
        == 200
    )
    with test_session() as db:
        assert db.get(InstrumentSlot, renamed_id).family == "Chitarra"

    # Annullo la rinomina e poi, con un solo passo, tutti e tre gli slot.
    assert client.post(f"/api/confetture/{ids['confettura']}/undo").status_code == 200
    assert client.post(f"/api/confetture/{ids['confettura']}/undo").status_code == 200
    with test_session() as db:
        names = db.scalars(
            select(InstrumentSlot.display_name)
            .where(InstrumentSlot.song_id == ids["song"])
            .order_by(InstrumentSlot.position)
        ).all()
    assert names == ["Basso", "Chitarra"]


def test_batch_slots_reject_empty_list_and_unknown_song(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, _test_session, ids = workspace_edit_client
    assert (
        client.post(
            f"/api/songs/{ids['song']}/slots/batch", json={"slots": []}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/songs/999999/slots/batch",
            json={"slots": [{"display_name": "Basso"}]},
        ).status_code
        == 404
    )


def test_batch_slots_respect_explicit_required_flag(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, _test_session, ids = workspace_edit_client
    response = client.post(
        f"/api/songs/{ids['song']}/slots/batch",
        json={
            "slots": [
                {"display_name": "Sax", "family": "Sax", "is_required": False},
                {"display_name": "Cori", "family": "Cori"},
            ]
        },
    )
    assert response.status_code == 201
    assert [
        (slot["display_name"], slot["is_required"]) for slot in response.json()
    ] == [("Sax", False), ("Cori", True)]


def test_unassign_keeps_application_rejects_locked_and_is_undoable(
    workspace_edit_client: tuple[
        TestClient, sessionmaker[Session], dict[str, int]
    ],
) -> None:
    client, test_session, ids = workspace_edit_client
    assigned = client.post(
        "/api/assignments",
        json={"instrument_slot_id": ids["bass"], "musician_id": ids["first"]},
    )
    assignment_id = assigned.json()["id"]

    client.post(f"/api/assignments/{assignment_id}/lock")
    locked = client.delete(f"/api/assignments/{assignment_id}")
    assert locked.status_code == 409
    assert "sbloccala" in locked.json()["detail"]
    client.post(f"/api/assignments/{assignment_id}/unlock")

    removed = client.delete(f"/api/assignments/{assignment_id}")
    assert removed.status_code == 204
    with test_session() as db:
        assert db.scalar(select(Assignment)) is None
        # La candidatura resta.
        assert db.scalar(
            select(Application).where(
                Application.instrument_slot_id == ids["bass"],
                Application.musician_id == ids["first"],
            )
        )

    assert client.delete(f"/api/assignments/{assignment_id}").status_code == 404

    undone = client.post(f"/api/confetture/{ids['confettura']}/undo")
    assert undone.status_code == 200
    assert undone.json()["action_type"] == "unassign"
    with test_session() as db:
        restored = db.scalars(select(Assignment)).one()
        assert (restored.instrument_slot_id, restored.musician_id) == (
            ids["bass"],
            ids["first"],
        )
