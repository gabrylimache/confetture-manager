from collections.abc import Iterator
from datetime import date, datetime, timezone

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
    PublishedSnapshot,
    Song,
    User,
)
from app.routers.auth import password_hasher


@pytest.fixture
def workspace_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="workspace-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={
            "username": "workspace-admin",
            "password": "correct horse battery",
        },
    )
    assert response.status_code == 200
    yield client, test_session


def test_workspace_calculates_song_states_and_analytics_from_current_assignments(
    workspace_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = workspace_client
    with test_session() as db:
        confettura = Confettura(
            name="Workspace numeri",
            event_date=date(2026, 10, 1),
            form_url="https://forms.example.test/form",
        )
        db.add(confettura)
        db.flush()

        alfa = Musician(
            confettura_id=confettura.id,
            full_name="Alfa",
            declared_instruments_raw="Basso, Voce",
            reliability=5,
            admin_notes="",
        )
        beta = Musician(
            confettura_id=confettura.id,
            full_name="Beta",
            declared_instruments_raw="Basso",
            reliability=5,
            suggested_song_limit=0,
            admin_notes="",
        )
        charlie = Musician(
            confettura_id=confettura.id,
            full_name="Charlie",
            declared_instruments_raw="Chitarra",
            reliability=7,
            admin_notes="",
        )
        delta = Musician(
            confettura_id=confettura.id,
            full_name="Delta",
            declared_instruments_raw="Chitarra",
            reliability=9,
            admin_notes="",
        )
        organizer = Musician(
            confettura_id=confettura.id,
            full_name="Organizzatore",
            declared_instruments_raw="Chitarra",
            reliability=5,
            is_organizer=True,
            admin_notes="",
        )
        db.add_all([alfa, beta, charlie, delta, organizer])
        db.flush()

        complete = Song(
            confettura_id=confettura.id,
            title="Completo",
            position=1,
            public_notes="Nota pubblica",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        almost = Song(
            confettura_id=confettura.id,
            title="Quasi completo",
            position=2,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        incomplete = Song(
            confettura_id=confettura.id,
            title="Incompleto",
            position=3,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=True,
        )
        hidden = Song(
            confettura_id=confettura.id,
            title="Nascosto",
            position=4,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=True,
            is_admin_validated=False,
        )
        db.add_all([complete, almost, incomplete, hidden])
        db.flush()

        bass_complete = InstrumentSlot(
            song_id=complete.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        voice_complete = InstrumentSlot(
            song_id=complete.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=True,
            position=2,
            admin_notes="",
        )
        guitar_complete = InstrumentSlot(
            song_id=complete.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=False,
            position=3,
            admin_notes="",
        )
        bass_almost = InstrumentSlot(
            song_id=almost.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        guitar_almost = InstrumentSlot(
            song_id=almost.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=2,
            admin_notes="",
        )
        voice_incomplete = InstrumentSlot(
            song_id=incomplete.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=True,
            position=1,
            admin_notes="",
        )
        bass_incomplete = InstrumentSlot(
            song_id=incomplete.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=2,
            admin_notes="",
        )
        bass_hidden = InstrumentSlot(
            song_id=hidden.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        db.add_all(
            [
                bass_complete,
                voice_complete,
                guitar_complete,
                bass_almost,
                guitar_almost,
                voice_incomplete,
                bass_incomplete,
                bass_hidden,
            ]
        )
        db.flush()

        db.add_all(
            [
                Application(
                    musician_id=alfa.id,
                    instrument_slot_id=bass_complete.id,
                    source="admin",
                ),
                Application(
                    musician_id=alfa.id,
                    instrument_slot_id=voice_complete.id,
                    source="admin",
                ),
                Application(
                    musician_id=charlie.id,
                    instrument_slot_id=guitar_complete.id,
                    source="admin",
                ),
                Application(
                    musician_id=delta.id,
                    instrument_slot_id=guitar_complete.id,
                    source="admin",
                ),
                Application(
                    musician_id=beta.id,
                    instrument_slot_id=bass_almost.id,
                    source="admin",
                ),
                Application(
                    musician_id=alfa.id,
                    instrument_slot_id=bass_incomplete.id,
                    source="admin",
                ),
                Application(
                    musician_id=beta.id,
                    instrument_slot_id=bass_incomplete.id,
                    source="admin",
                ),
                Application(
                    musician_id=beta.id,
                    instrument_slot_id=voice_incomplete.id,
                    source="admin",
                ),
                Application(
                    musician_id=organizer.id,
                    instrument_slot_id=bass_hidden.id,
                    source="admin",
                ),
                Assignment(
                    instrument_slot_id=bass_complete.id,
                    musician_id=alfa.id,
                ),
                Assignment(
                    instrument_slot_id=voice_complete.id,
                    musician_id=alfa.id,
                ),
                Assignment(
                    instrument_slot_id=guitar_complete.id,
                    musician_id=delta.id,
                ),
                Assignment(
                    instrument_slot_id=bass_almost.id,
                    musician_id=beta.id,
                ),
                Assignment(
                    instrument_slot_id=bass_hidden.id,
                    musician_id=organizer.id,
                ),
                PublishedSnapshot(
                    confettura_id=confettura.id,
                    kind="provisional",
                    schema_version=1,
                    snapshot_json="{}",
                    published_at=datetime.now(timezone.utc),
                ),
                PublishedSnapshot(
                    confettura_id=confettura.id,
                    kind="official",
                    schema_version=1,
                    snapshot_json="{}",
                    published_at=datetime.now(timezone.utc),
                ),
            ]
        )
        db.commit()
        confettura_id = confettura.id
        slot_open_id = guitar_almost.id
        assert db.scalar(select(Confettura).where(Confettura.id == confettura_id))

    response = client.get(f"/api/confetture/{confettura_id}/workspace")

    assert response.status_code == 200
    workspace = response.json()
    assert workspace["confettura"] == {
        "id": confettura_id,
        "name": "Workspace numeri",
        "event_date": "2026-10-01",
        "form_url": "https://forms.example.test/form",
        "is_public_current": False,
    }
    assert workspace["song_summary"] == {
        "total": 4,
        "complete": 1,
        "complete_percentage": pytest.approx(100 / 3),
        "almost_complete": 1,
        "missing_one": 1,
        "missing_two": 1,
        "without_voice": 1,
        "incomplete": 1,
        "hidden": 1,
        "published_snapshots": 2,
    }
    assert [song["status"] for song in workspace["songs"]] == [
        "complete",
        "almost_complete",
        "incomplete",
        "hidden",
    ]
    assert workspace["songs"][2]["is_admin_validated"] is True
    assert workspace["songs"][2]["missing_required_slots"] == 2
    assert workspace["songs"][2]["missing_voice"] is True
    assert workspace["songs"][0]["missing_voice"] is False

    musicians = {musician["full_name"]: musician for musician in workspace["musicians"]}
    assert musicians["Alfa"]["load"] == 1
    assert musicians["Alfa"]["applications"] == 2
    assert musicians["Alfa"]["fill"] == 0.5
    assert musicians["Alfa"]["family_applications"] == {"Basso": 2, "Voce": 1}
    assert musicians["Alfa"]["is_critical"] is True
    assert musicians["Alfa"]["critical_kind"] == "BELOW_FLOOR"
    assert musicians["Beta"]["load"] == 1
    assert musicians["Beta"]["applications"] == 2
    assert musicians["Beta"]["is_high_load"] is True
    assert musicians["Charlie"]["critical_kind"] == "NO_SONGS"
    assert musicians["Charlie"]["is_below_family_average"] is True
    assert musicians["Organizzatore"]["load"] == 0
    assert musicians["Organizzatore"]["is_below_family_average"] is False
    assert musicians["Organizzatore"]["is_high_load"] is False
    assert workspace["musician_summary"] == {
        "total": 4,
        "with_assignments": 3,
        "without_assignments": 1,
        "with_one_song": 3,
        "critical": 3,
        "below_family_average": 1,
        "high_load": 1,
    }

    family_averages = {
        family["family"]: family["average_load"]
        for family in workspace["family_analytics"]
    }
    assert family_averages["Basso"] == 1.0
    assert family_averages["Chitarra"] == 0.5

    guitar_suggestions = next(
        suggestion
        for suggestion in workspace["extra_suggestions"]
        if suggestion["slot_id"] == slot_open_id
    )
    assert [
        group["candidates"][0]["musician_name"]
        for group in guitar_suggestions["groups"]
    ] == [
        "Delta",
        "Charlie",
    ]
    assert guitar_suggestions["groups"][0]["candidates"][0]["warning"] is True
    assert guitar_suggestions["groups"][1]["candidates"][0]["warning"] is False


def test_workspace_reports_tied_slots_without_persisting_derived_data(
    workspace_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = workspace_client
    with test_session() as db:
        confettura = Confettura(name="Workspace pareggio", event_date=date(2026, 10, 1))
        db.add(confettura)
        db.flush()
        first = Musician(
            confettura_id=confettura.id,
            full_name="Primo",
            declared_instruments_raw="Basso",
            reliability=5,
            admin_notes="",
        )
        second = Musician(
            confettura_id=confettura.id,
            full_name="Secondo",
            declared_instruments_raw="Basso",
            reliability=5,
            admin_notes="",
        )
        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=1,
            public_notes="",
            admin_notes="",
            almost_rule="strict",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add_all([first, second, song])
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
                    musician_id=first.id,
                    instrument_slot_id=slot.id,
                    source="admin",
                ),
                Application(
                    musician_id=second.id,
                    instrument_slot_id=slot.id,
                    source="admin",
                ),
            ]
        )
        db.commit()
        confettura_id = confettura.id
        slot_id = slot.id
        musician_ids = {first.id, second.id}

    response = client.get(f"/api/confetture/{confettura_id}/workspace")

    assert response.status_code == 200
    workspace = response.json()
    assert workspace["slots_to_decide"] == [
        {
            "slot_id": slot_id,
            "kind": "TIE",
            "candidates": sorted(musician_ids),
        }
    ]
    assert workspace["critical"] == [
        {
            "musician_id": musician_id,
            "kind": "NO_SONGS",
            "options": [
                {
                    "slot_id": slot_id,
                    "slot_name": "Basso",
                    "song_id": workspace["songs"][0]["id"],
                    "song_title": "Brano",
                    "assigned_musician_id": None,
                    "assigned_musician_name": None,
                    "is_locked": False,
                }
            ],
        }
        for musician_id in sorted(musician_ids)
    ]
    with test_session() as db:
        assert (
            db.scalar(
                select(Assignment).where(Assignment.instrument_slot_id == slot_id)
            )
            is None
        )


def test_workspace_uses_zero_complete_percentage_when_no_active_songs_exist(
    workspace_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = workspace_client
    with test_session() as db:
        confettura = Confettura(
            name="Workspace vuoto",
            event_date=date(2026, 10, 1),
        )
        db.add(confettura)
        db.commit()
        confettura_id = confettura.id

    response = client.get(f"/api/confetture/{confettura_id}/workspace")

    assert response.status_code == 200
    summary = response.json()["song_summary"]
    assert summary["total"] == 0
    assert summary["complete"] == 0
    assert summary["complete_percentage"] == 0


def test_workspace_requires_authentication_and_returns_not_found(
    workspace_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = workspace_client
    logout = client.post("/api/auth/logout")

    assert logout.status_code == 204
    assert client.get("/api/confetture/1/workspace").status_code == 401
    login = client.post(
        "/api/auth/login",
        json={
            "username": "workspace-admin",
            "password": "correct horse battery",
        },
    )
    assert login.status_code == 200
    assert client.get("/api/confetture/999/workspace").status_code == 404
