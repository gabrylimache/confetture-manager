from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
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
def publishing_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session], dict[str, int]]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="publishing-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            name="Confettura snapshot",
            event_date=date(2026, 10, 1),
        )
        db.add(confettura)
        db.flush()

        visible_song = Song(
            confettura_id=confettura.id,
            title="Brano visibile",
            position=0,
            tonality="La minore",
            public_notes="Nota pubblica",
            admin_notes="Nota privata del brano",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        hidden_song = Song(
            confettura_id=confettura.id,
            title="Brano segreto",
            position=1,
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=True,
            is_admin_validated=False,
        )
        locked_musician = Musician(
            confettura_id=confettura.id,
            full_name="Musicista Bloccato",
            email="privato@example.test",
            declared_instruments_raw="Chitarra",
            admin_notes="Nota privata del musicista",
        )
        tentative_musician = Musician(
            confettura_id=confettura.id,
            full_name="Musicista Provvisorio",
            email="altro@example.test",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add_all([visible_song, hidden_song, locked_musician, tentative_musician])
        db.flush()

        locked_slot = InstrumentSlot(
            song_id=visible_song.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="Nota privata dello slot",
        )
        tentative_slot = InstrumentSlot(
            song_id=visible_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=1,
            admin_notes="",
        )
        open_slot = InstrumentSlot(
            song_id=visible_song.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=False,
            position=2,
            admin_notes="",
        )
        hidden_slot = InstrumentSlot(
            song_id=hidden_song.id,
            display_name="Batteria",
            family="Batteria",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        db.add_all([locked_slot, tentative_slot, open_slot, hidden_slot])
        db.flush()
        db.add_all(
            [
                Assignment(
                    instrument_slot_id=locked_slot.id,
                    musician_id=locked_musician.id,
                    is_locked=True,
                ),
                Assignment(
                    instrument_slot_id=tentative_slot.id,
                    musician_id=tentative_musician.id,
                    is_locked=False,
                ),
                Assignment(
                    instrument_slot_id=hidden_slot.id,
                    musician_id=locked_musician.id,
                    is_locked=True,
                ),
            ]
        )
        db.commit()
        ids = {
            "confettura": confettura.id,
            "visible_song": visible_song.id,
            "hidden_song": hidden_song.id,
            "locked_musician": locked_musician.id,
            "tentative_musician": tentative_musician.id,
            "locked_slot": locked_slot.id,
            "tentative_slot": tentative_slot.id,
            "open_slot": open_slot.id,
        }

    login = client.post(
        "/api/auth/login",
        json={
            "username": "publishing-admin",
            "password": "correct horse battery",
        },
    )
    assert login.status_code == 200
    yield client, test_session, ids


def test_publish_snapshot_captures_only_public_visible_data_and_slot_states(
    publishing_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, test_session, ids = publishing_client
    snapshots_url = f"/api/confetture/{ids['confettura']}/snapshots"
    assert client.get(snapshots_url).json() == []

    response = client.post(
        f"/api/confetture/{ids['confettura']}/publish",
        json={"kind": "provisional"},
    )

    assert response.status_code == 201
    published = response.json()
    assert published["kind"] == "provisional"
    assert published["schema_version"] == 1
    assert published["published_at"].endswith(("Z", "+00:00"))
    assert published["snapshot"] == {
        "confettura_name": "Confettura snapshot",
        "event_date": "2026-10-01",
        "songs": [
            {
                "position": 0,
                "title": "Brano visibile",
                "tonality": "La minore",
                "public_notes": "Nota pubblica",
                "slots": [
                    {
                        "name": "Chitarra",
                        "assignee": "Musicista Bloccato",
                        "assignee_id": ids["locked_musician"],
                        "assignee_short_name": None,
                        "state": "locked",
                    },
                    {
                        "name": "Basso",
                        "assignee": "Musicista Provvisorio",
                        "assignee_id": ids["tentative_musician"],
                        "assignee_short_name": None,
                        "state": "tentative",
                    },
                    {
                        "name": "Voce",
                        "assignee": None,
                        "assignee_id": None,
                        "assignee_short_name": None,
                        "state": "open",
                    },
                ],
            }
        ],
    }
    serialized = str(published["snapshot"])
    assert "Brano segreto" not in serialized
    assert "privato@example.test" not in serialized
    assert "Nota privata" not in serialized

    with test_session() as db:
        song = db.get(Song, ids["visible_song"])
        assert song is not None
        song.title = "Titolo cambiato nella bozza"
        song.public_notes = "Nuova nota della bozza"
        assignment = db.scalar(
            select(Assignment).where(
                Assignment.instrument_slot_id == ids["tentative_slot"]
            )
        )
        assert assignment is not None
        assignment.is_locked = True
        db.commit()

    history = client.get(snapshots_url)
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["snapshot"] == published["snapshot"]


def test_snapshot_list_is_newest_first_and_accepts_both_publication_kinds(
    publishing_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = publishing_client
    endpoint = f"/api/confetture/{ids['confettura']}/publish"

    provisional = client.post(endpoint, json={"kind": "provisional"})
    official = client.post(endpoint, json={"kind": "official"})

    assert provisional.status_code == official.status_code == 201
    assert official.json()["kind"] == "official"
    history = client.get(f"/api/confetture/{ids['confettura']}/snapshots")
    assert history.status_code == 200
    assert [item["id"] for item in history.json()] == [
        official.json()["id"],
        provisional.json()["id"],
    ]
    assert [item["kind"] for item in history.json()] == [
        "official",
        "provisional",
    ]


def test_publishing_endpoints_require_authentication_and_validate_resource(
    publishing_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = publishing_client
    assert client.post("/api/auth/logout").status_code == 204

    base = f"/api/confetture/{ids['confettura']}"
    assert client.post(f"{base}/publish", json={"kind": "official"}).status_code == 401
    assert client.get(f"{base}/snapshots").status_code == 401


def test_publish_rejects_invalid_kind_and_missing_confettura(
    publishing_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = publishing_client
    base = f"/api/confetture/{ids['confettura']}"

    assert client.post(f"{base}/publish", json={"kind": "draft"}).status_code == 422
    assert client.get("/api/confetture/999/snapshots").status_code == 404
    assert (
        client.post(
            "/api/confetture/999/publish", json={"kind": "official"}
        ).status_code
        == 404
    )


def test_published_snapshot_rows_are_not_updated_when_working_state_changes(
    publishing_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, test_session, ids = publishing_client
    published = client.post(
        f"/api/confetture/{ids['confettura']}/publish",
        json={"kind": "official"},
    )
    assert published.status_code == 201
    snapshot_id = published.json()["id"]

    with test_session() as db:
        song = db.get(Song, ids["visible_song"])
        assert song is not None
        song.is_hidden = True
        db.commit()
        row = db.get(PublishedSnapshot, snapshot_id)
        assert row is not None
        assert "Brano visibile" in row.snapshot_json
        assert "Brano segreto" not in row.snapshot_json

    latest = client.get(f"/api/confetture/{ids['confettura']}/snapshots")
    assert latest.status_code == 200
    assert latest.json()[0]["snapshot"] == published.json()["snapshot"]
