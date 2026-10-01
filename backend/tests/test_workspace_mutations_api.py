from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Application,
    Assignment,
    Confettura,
    InstrumentSlot,
    Musician,
    Song,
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
