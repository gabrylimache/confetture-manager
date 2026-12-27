import json
from collections.abc import Iterator
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AdminPreference,
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    Import,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
    User,
)
from app.routers.auth import password_hasher


@pytest.fixture
def backup_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session], int]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="backup-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            id=400,
            name="Backup d'autunno",
            event_date=date(2026, 10, 1),
            form_url="https://example.test/form",
            is_public_current=False,
        )
        db.add(confettura)
        db.flush()
        imported = Import(
            id=42,
            confettura_id=confettura.id,
            form_structure_json='{"items":[]}',
            structure_imported_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            csv_filename="risposte.csv",
            csv_sha256="a" * 64,
            original_csv_text="nome,email\r\nAda,ada@example.test\r\n",
            working_csv_text="nome,email\r\nAda,ada@example.test\r\n",
            mapping_json='{"nome":"name"}',
            csv_imported_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
            validated_at=datetime(2026, 1, 4, tzinfo=timezone.utc),
        )
        song = Song(
            id=55,
            confettura_id=confettura.id,
            source_item_id="source-song",
            title="Brano di prova",
            position=0,
            tonality="La minore",
            public_notes="Nota pubblica",
            admin_notes="Nota privata",
            almost_rule="strict",
            is_hidden=False,
            is_admin_validated=True,
        )
        db.add_all([imported, song])
        db.flush()
        slot = InstrumentSlot(
            id=66,
            song_id=song.id,
            source_option_label="Chitarra",
            display_name="Chitarra",
            family="Archi",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="Nota slot",
        )
        musician = Musician(
            id=77,
            confettura_id=confettura.id,
            csv_import_id=imported.id,
            full_name="Ada Musicista",
            short_name="Ada M.",
            email="ada@example.test",
            declared_instruments_raw="Chitarra, Voce",
            suggested_song_limit=3,
            is_organizer=True,
            admin_notes="Nota musicista",
        )
        db.add_all([slot, musician])
        db.flush()
        db.add_all(
            [
                Application(
                    musician_id=musician.id,
                    instrument_slot_id=slot.id,
                    source="csv",
                ),
                ApplicationComment(
                    musician_id=musician.id,
                    song_id=song.id,
                    text="Commento generale",
                ),
                AdminPreference(musician_id=musician.id, song_id=song.id),
                Assignment(
                    instrument_slot_id=slot.id,
                    musician_id=musician.id,
                    is_locked=True,
                ),
                PublishedSnapshot(
                    id=88,
                    confettura_id=confettura.id,
                    kind="official",
                    schema_version=1,
                    snapshot_json=json.dumps(
                        {
                            "confettura_name": confettura.name,
                            "event_date": confettura.event_date.isoformat(),
                            "songs": [
                                {
                                    "position": 0,
                                    "title": song.title,
                                    "tonality": song.tonality,
                                    "public_notes": song.public_notes,
                                    "slots": [
                                        {
                                            "name": slot.display_name,
                                            "assignee": musician.full_name,
                                            "assignee_id": musician.id,
                                            "assignee_short_name": musician.short_name,
                                            "state": "locked",
                                        }
                                    ],
                                }
                            ],
                        }
                    ),
                    published_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                ),
            ]
        )
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={
            "username": "backup-admin",
            "password": "correct horse battery",
        },
    )
    assert login.status_code == 200
    yield client, test_session, 400


def test_json_backup_round_trip_restores_all_data_with_new_ids(
    backup_client: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, test_session, source_id = backup_client
    export = client.get(f"/api/confetture/{source_id}/export/json")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("application/json")
    assert export.headers["content-disposition"].startswith("attachment;")
    backup = export.json()

    with test_session() as db:
        original = db.get(Confettura, source_id)
        assert original is not None
        db.delete(original)
        db.commit()
        assert db.scalar(select(func.count()).select_from(Confettura)) == 0

    restored = client.post("/api/confetture/import/json", json={"backup": backup})

    assert restored.status_code == 201, restored.text
    restored_id = restored.json()["id"]
    assert restored_id != source_id
    with test_session() as db:
        confettura = db.get(Confettura, restored_id)
        imported = db.scalar(select(Import).where(Import.confettura_id == restored_id))
        song = db.scalar(select(Song).where(Song.confettura_id == restored_id))
        musician = db.scalar(
            select(Musician).where(Musician.confettura_id == restored_id)
        )
        assert confettura is not None
        assert imported is not None
        assert song is not None
        assert song.id != 55
        assert musician is not None and musician.id != 77
        slot = db.scalar(
            select(InstrumentSlot).where(InstrumentSlot.song_id == song.id)
        )
        assert slot is not None and slot.id != 66
        assert musician.csv_import_id == imported.id
        assert imported.original_csv_text == backup["imports"][0]["original_csv_text"]
        assert imported.working_csv_text == backup["imports"][0]["working_csv_text"]
        assert db.scalar(select(func.count()).select_from(Application)) == 1
        assert db.scalar(select(func.count()).select_from(ApplicationComment)) == 1
        assert db.scalar(select(func.count()).select_from(AdminPreference)) == 1
        assignment = db.scalar(select(Assignment))
        assert assignment is not None
        assert assignment.instrument_slot_id == slot.id
        assert assignment.musician_id == musician.id
        snapshot = db.scalar(
            select(PublishedSnapshot).where(
                PublishedSnapshot.confettura_id == restored_id
            )
        )
        assert snapshot is not None
        snapshot_content = json.loads(snapshot.snapshot_json)
        assert snapshot_content["songs"][0]["slots"][0]["assignee_id"] == musician.id

    reexport = client.get(f"/api/confetture/{restored_id}/export/json").json()
    assert reexport["confettura"]["name"] == "Backup d'autunno"
    assert reexport["songs"][0]["title"] == backup["songs"][0]["title"]
    assert reexport["musicians"][0]["email"] == "ada@example.test"
    assert reexport["published_snapshots"][0]["kind"] == "official"


def test_json_backup_name_collision_does_not_overwrite_and_can_be_renamed(
    backup_client: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, test_session, source_id = backup_client
    backup = client.get(f"/api/confetture/{source_id}/export/json").json()

    collision = client.post("/api/confetture/import/json", json={"backup": backup})
    assert collision.status_code == 409
    assert "nome alternativo" in collision.json()["detail"]
    with test_session() as db:
        assert db.scalar(select(func.count()).select_from(Confettura)) == 1

    renamed = client.post(
        "/api/confetture/import/json",
        json={"backup": backup, "name_override": "Backup rinominato"},
    )
    assert renamed.status_code == 201, renamed.text
    assert renamed.json()["name"] == "Backup rinominato"
    with test_session() as db:
        assert db.scalar(select(func.count()).select_from(Confettura)) == 2
        assert db.get(Confettura, source_id).name == "Backup d'autunno"


def test_json_backup_rejects_unknown_schema_and_broken_references(
    backup_client: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _test_session, source_id = backup_client
    backup = client.get(f"/api/confetture/{source_id}/export/json").json()

    unsupported = {**backup, "schema_version": 99}
    assert (
        client.post(
            "/api/confetture/import/json", json={"backup": unsupported}
        ).status_code
        == 422
    )
    broken = json.loads(json.dumps(backup))
    broken["slots"][0]["song_id"] = 999999
    assert (
        client.post("/api/confetture/import/json", json={"backup": broken}).status_code
        == 422
    )


def test_json_backup_endpoints_require_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _test_session = auth_client
    assert client.get("/api/confetture/1/export/json").status_code == 401
    assert client.post("/api/confetture/import/json", json={}).status_code == 401


def test_json_backup_from_before_fair_algorithm_still_imports(
    backup_client: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _test_session, source_id = backup_client
    backup = client.get(f"/api/confetture/{source_id}/export/json").json()
    assert "reliability" not in backup["musicians"][0]
    assert "favorite_songs" in backup

    # Un backup esportato prima della rimozione dell'affidabilità.
    for musician in backup["musicians"]:
        musician["reliability"] = 7.5
        musician.pop("max_songs", None)
    backup.pop("favorite_songs")
    for assignment in backup["assignments"]:
        assignment.pop("reason", None)

    response = client.post(
        "/api/confetture/import/json",
        json={"backup": backup, "name_override": "Backup vecchio"},
    )
    assert response.status_code == 201, response.text
