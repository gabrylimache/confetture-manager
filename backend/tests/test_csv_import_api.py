import hashlib
import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Application,
    ApplicationComment,
    Confettura,
    Import,
    Musician,
    Song,
    User,
)
from app.routers.auth import password_hasher


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


@pytest.fixture
def logged_in_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[TestClient]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="csv-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={"username": "csv-admin", "password": "correct horse battery"},
    )
    assert response.status_code == 200
    yield client


def create_confettura(client: TestClient, name: str) -> int:
    response = client.post(
        "/api/confetture",
        json={"name": name, "event_date": str(date(2026, 9, 30))},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_form_songs(client: TestClient, confettura_id: int) -> list[dict]:
    structure = json.loads(
        (FIXTURES / "form-structure.realistic.json").read_text(encoding="utf-8")
    )
    selected_ids = [
        item["item_id"] for item in structure["items"] if item["type"] == "CHECKBOX"
    ]
    response = client.post(
        f"/api/confetture/{confettura_id}/form/structure",
        json={"structure": structure, "selected_item_ids": selected_ids},
    )
    assert response.status_code == 201
    return response.json()["songs"]


def upload_csv(
    client: TestClient,
    confettura_id: int,
    content: bytes,
    filename: str = "responses.csv",
) -> dict:
    response = client.post(
        f"/api/confetture/{confettura_id}/csv/preview",
        params={"filename": filename},
        content=content,
        headers={"Content-Type": "text/csv; charset=utf-8"},
    )
    return response


def realistic_mapping(preview: dict, songs: list[dict]) -> dict:
    song_columns = {
        "Maneater": songs[0],
        "SÃ¬, si puÃ²": songs[1],
        "Puozze PassÃ ' Nu Guaio": songs[2],
        "Home Sweet Home": songs[3],
        "Iris": songs[4],
        "Orgoglio e dignitÃ": songs[5],
    }
    role_by_header = {
        "Informazioni cronologiche": "ignore",
        "Indirizzo email": "email",
        "Quali strumenti vorresti suonare/canti?": "declared_instruments",
        "Nome e Cognome": "name",
        "Dubbi o commenti? Scrivete pure qua": "general_comment",
    }
    mappings = []
    for column in preview["columns"]:
        header = column["header"]
        if header in song_columns:
            song = song_columns[header]
            mappings.append(
                {
                    "column_index": column["column_index"],
                    "role": "song",
                    "header_text": column["repair_suggestion"] or header,
                    "song_id": song["id"],
                }
            )
        else:
            mappings.append(
                {
                    "column_index": column["column_index"],
                    "role": role_by_header[header],
                    "header_text": column["repair_suggestion"] or header,
                    "song_id": None,
                }
            )
    return {"columns": mappings, "accepted_cell_repairs": []}


def create_manual_song(
    client: TestClient,
    confettura_id: int,
    title: str,
    slots: list[str],
) -> dict:
    response = client.post(
        f"/api/confetture/{confettura_id}/structure/manual-song",
        json={
            "title": title,
            "slots": [{"display_name": slot} for slot in slots],
        },
    )
    assert response.status_code == 201
    return response.json()


def test_realistic_csv_preview_mapping_validation_and_atomic_import(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV realistico")
    songs = create_form_songs(client, confettura_id)
    raw_csv = (FIXTURES / "responses.realistic.csv").read_bytes()

    uploaded = upload_csv(client, confettura_id, raw_csv, "..\\responses.csv")
    assert uploaded.status_code == 200
    preview = uploaded.json()
    assert preview["filename"] == "responses.csv"
    assert preview["sha256"] == hashlib.sha256(raw_csv).hexdigest()
    assert preview["row_count"] == 5
    assert preview["columns"][1]["suggested_role"] == "email"
    assert preview["columns"][2]["suggested_role"] == "declared_instruments"
    assert preview["columns"][3]["suggested_role"] == "name"
    assert preview["columns"][-1]["suggested_role"] == "general_comment"
    assert preview["columns"][5]["repair_suggestion"] == "Sì, si può"

    mapping = realistic_mapping(preview, songs)
    validation = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    )
    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    assert validation.json()["musician_count"] == 5
    assert validation.json()["application_count"] > 0

    approved = client.post(f"/api/confetture/{confettura_id}/csv/import")
    assert approved.status_code == 200
    assert approved.json()["imported"] is True
    assert approved.json()["musician_count"] == 5

    with test_session() as db:
        stored_import = db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        )
        assert stored_import is not None
        assert stored_import.original_csv_text == raw_csv.decode("utf-8")
        assert stored_import.csv_sha256 == hashlib.sha256(raw_csv).hexdigest()
        assert stored_import.csv_filename == "responses.csv"
        assert stored_import.csv_imported_at is not None
        assert db.scalar(
            select(func.count())
            .select_from(Musician)
            .where(Musician.confettura_id == confettura_id)
        ) == 5
        assert db.scalar(
            select(func.count())
            .select_from(Song)
            .where(Song.confettura_id == confettura_id)
        ) == len(songs)

        persona_uno = db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Persona Uno",
            )
        )
        assert persona_uno is not None
        assert persona_uno.email == "persona1@example.com"
        assert persona_uno.declared_instruments_raw == (
            "Basso, chitarra, piano ultra basilare"
        )
        persona_cinque = db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "persona cinque",
            )
        )
        assert persona_cinque is not None
        assert persona_cinque.admin_notes.startswith(
            "Commento del musicista in fase di import:"
        )
        comment = db.scalar(
            select(ApplicationComment).where(
                ApplicationComment.musician_id
                == db.scalar(
                    select(Musician.id).where(
                        Musician.confettura_id == confettura_id,
                        Musician.full_name == "Persona Due",
                    )
                )
            )
        )
        assert comment is not None
        assert "Se possibile un semitono sotto" in comment.text
        assert db.scalar(
            select(ApplicationComment.id).where(
                ApplicationComment.musician_id == persona_cinque.id
            )
        ) is None


def test_validation_reports_unknown_instrument_and_import_writes_nothing(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV unknown")
    song = create_manual_song(client, confettura_id, "Brano unico", ["Voce"])
    csv_bytes = b"Nome,Brano unico\nPersona Uno,Oboe\n"
    upload_csv(client, confettura_id, csv_bytes)
    mapping = {
        "columns": [
            {
                "column_index": 0,
                "role": "name",
                "header_text": "Nome",
                "song_id": None,
            },
            {
                "column_index": 1,
                "role": "song",
                "header_text": "Brano unico",
                "song_id": song["id"],
            },
        ]
    }

    validation = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    )
    assert validation.status_code == 200
    issue = validation.json()["issues"][0]
    assert issue["code"] == "unknown_instrument"
    assert issue["row_number"] == 2
    assert issue["column_index"] == 1

    rejected = client.post(f"/api/confetture/{confettura_id}/csv/import")
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["issues"][0]["row_number"] == 2
    with test_session() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Musician)
            .where(Musician.confettura_id == confettura_id)
        ) == 0
        assert db.scalar(
            select(func.count())
            .select_from(Application)
        ) == 0


def test_mapping_requires_every_column_and_exactly_one_name_role(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client, "CSV mapping")
    create_manual_song(client, confettura_id, "Brano", ["Voce"])
    upload_csv(client, confettura_id, b"Nome,Email\nAda,ada@example.com\n")

    incomplete = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json={
            "columns": [
                {
                    "column_index": 0,
                    "role": None,
                    "header_text": "Nome",
                    "song_id": None,
                },
                {
                    "column_index": 1,
                    "role": "email",
                    "header_text": "Email",
                    "song_id": None,
                },
            ]
        },
    )
    assert incomplete.status_code == 200
    assert incomplete.json()["valid"] is False
    assert {
        issue["code"] for issue in incomplete.json()["issues"]
    } == {"missing_required_column"}


def test_header_and_cell_repairs_require_confirmation_and_survive_revalidation(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV repair confirmation")
    song = create_manual_song(client, confettura_id, "Brano", ["Voce"])
    raw_csv = "Nome,Strumenti,Brano SÃ¬\nAda,SÃ¬,Voce\n".encode("utf-8")
    preview = upload_csv(client, confettura_id, raw_csv).json()
    assert preview["columns"][2]["repair_suggestion"] == "Brano Sì"
    mapping = {
        "columns": [
            {
                "column_index": 0,
                "role": "name",
                "header_text": "Nome",
                "song_id": None,
            },
            {
                "column_index": 1,
                "role": "declared_instruments",
                "header_text": "Strumenti",
                "song_id": None,
            },
            {
                "column_index": 2,
                "role": "song",
                "header_text": "Brano SÃ¬",
                "song_id": song["id"],
            },
        ],
        "accepted_cell_repairs": [],
    }

    unconfirmed = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    )
    assert unconfirmed.status_code == 200
    assert unconfirmed.json()["valid"] is False
    assert unconfirmed.json()["issues"][0]["column_index"] == 2

    mapping["columns"][2]["header_text"] = "Brano Sì"
    mapping["accepted_cell_repairs"] = [
        {
            "row_number": 2,
            "column_index": 1,
            "accepted_value": "Sì",
        }
    ]
    confirmed = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["valid"] is True

    refreshed = client.get(f"/api/confetture/{confettura_id}/csv").json()
    accepted_cell = next(
        repair
        for repair in refreshed["cell_repairs"]
        if repair["row_number"] == 2 and repair["column_index"] == 1
    )
    assert accepted_cell["accepted"] is True
    assert refreshed["sample_rows"][0][1] == "Sì"

    revalidated = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    )
    assert revalidated.json()["valid"] is True
    imported = client.post(f"/api/confetture/{confettura_id}/csv/import")
    assert imported.status_code == 200

    with test_session() as db:
        stored_import = db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        )
        musician = db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Ada",
            )
        )
        assert stored_import is not None
        assert stored_import.original_csv_text == raw_csv.decode("utf-8")
        assert "Sì" in (stored_import.working_csv_text or "")
        assert musician is not None
        assert musician.declared_instruments_raw == "Sì"


def test_working_csv_edits_are_used_for_import_without_changing_original(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV working copy edits")
    song = create_manual_song(client, confettura_id, "Brano", ["Voce"])
    raw_csv = b"Nome,Brano\n\nAda,Oboe\n"
    upload_csv(client, confettura_id, raw_csv)
    payload = {
        "columns": [
            {
                "column_index": 0,
                "role": "name",
                "header_text": "Nome completo",
                "song_id": None,
            },
            {
                "column_index": 1,
                "role": "song",
                "header_text": "Brano",
                "song_id": song["id"],
            },
        ],
        "cell_edits": [
            {"row_number": 3, "column_index": 1, "value": "Voce"},
        ],
    }

    validation = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=payload,
    )

    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    preview = client.get(f"/api/confetture/{confettura_id}/csv").json()
    assert preview["sample_rows"] == [["Ada", "Voce"]]
    assert preview["row_numbers"] == [3]
    assert preview["columns"][0]["header"] == "Nome completo"
    assert preview["cell_edits"] == [
        {"row_number": 3, "column_index": 1, "value": "Voce"}
    ]
    imported = client.post(f"/api/confetture/{confettura_id}/csv/import")
    assert imported.status_code == 200

    with test_session() as db:
        stored_import = db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        )
        musician = db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Ada",
            )
        )
        assert stored_import is not None
        assert stored_import.original_csv_text == raw_csv.decode("utf-8")
        assert "Nome completo,Brano" in (stored_import.working_csv_text or "")
        assert "Ada,Voce" in (stored_import.working_csv_text or "")
        assert musician is not None
        assert musician.csv_import_id == stored_import.id
        application = db.scalar(
            select(Application).where(Application.musician_id == musician.id)
        )
        assert application is not None


def test_reset_removes_only_csv_derived_data_and_allows_replacement(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV reset")
    song = create_manual_song(client, confettura_id, "Brano", ["Voce", "Chitarra"])
    with test_session() as db:
        manual_musician = Musician(
            confettura_id=confettura_id,
            full_name="Inserita a mano",
            declared_instruments_raw="",
            admin_notes="Nota manuale",
        )
        db.add(manual_musician)
        db.flush()
        db.add(
            Application(
                musician_id=manual_musician.id,
                instrument_slot_id=song["slots"][1]["id"],
                source="admin",
            )
        )
        db.add(
            ApplicationComment(
                musician_id=manual_musician.id,
                song_id=song["id"],
                text="Commento manuale",
            )
        )
        db.commit()

    first_csv = b"Nome,Brano\nImportata,Voce\n"
    upload_csv(client, confettura_id, first_csv, "prima.csv")
    mapping = {
        "columns": [
            {
                "column_index": 0,
                "role": "name",
                "header_text": "Nome",
                "song_id": None,
            },
            {
                "column_index": 1,
                "role": "song",
                "header_text": "Brano",
                "song_id": song["id"],
            },
        ]
    }
    assert client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    ).json()["valid"]
    assert client.post(f"/api/confetture/{confettura_id}/csv/import").status_code == 200
    with test_session() as db:
        imported_musician = db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Importata",
            )
        )
        assert imported_musician is not None
        db.add(
            ApplicationComment(
                musician_id=imported_musician.id,
                song_id=song["id"],
                text="Commento importato",
            )
        )
        imported_musician.csv_import_id = None
        db.commit()

    reset = client.post(f"/api/confetture/{confettura_id}/csv/reset")
    assert reset.status_code == 200
    assert reset.json() == {"reset": True, "deleted_musician_count": 1}
    empty_state = client.get(f"/api/confetture/{confettura_id}/csv").json()
    assert empty_state["filename"] is None
    assert empty_state["sha256"] is None
    assert empty_state["mapping"] is None
    assert empty_state["sample_rows"] == []

    with test_session() as db:
        stored_import = db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        )
        assert stored_import is not None
        assert stored_import.form_structure_json is None
        assert stored_import.csv_imported_at is None
        assert db.scalar(
            select(func.count())
            .select_from(Song)
            .where(Song.confettura_id == confettura_id)
        ) == 1
        assert db.scalar(
            select(Musician.full_name).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Inserita a mano",
            )
        ) == "Inserita a mano"
        assert db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Importata",
            )
        ) is None
        assert db.scalar(select(func.count()).select_from(Application)) == 1
        assert db.scalar(select(func.count()).select_from(ApplicationComment)) == 1
        assert db.scalar(
            select(ApplicationComment.text).where(
                ApplicationComment.musician_id == manual_musician.id
            )
        ) == "Commento manuale"

    second_csv = b"Nome,Brano\nSostitutiva,Voce\n"
    assert upload_csv(
        client, confettura_id, second_csv, "seconda.csv"
    ).status_code == 200
    assert client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json=mapping,
    ).json()["valid"]
    replacement = client.post(f"/api/confetture/{confettura_id}/csv/import")
    assert replacement.status_code == 200
    with test_session() as db:
        assert db.scalar(
            select(Musician.full_name).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Sostitutiva",
            )
        ) == "Sostitutiva"
        assert db.scalar(
            select(Musician).where(
                Musician.confettura_id == confettura_id,
                Musician.full_name == "Inserita a mano",
            )
        ) is not None


def test_duplicate_musician_names_and_duplicate_applications_are_blocking(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV duplicates")
    song = create_manual_song(client, confettura_id, "Brano", ["Voce"])
    upload_csv(
        client,
        confettura_id,
        b'Nome,Brano,Altro\nAda,"Voce, Voce",\nAda,Voce,\n',
    )

    validation = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json={
            "columns": [
                {
                    "column_index": 0,
                    "role": "name",
                    "header_text": "Nome",
                    "song_id": None,
                },
                {
                    "column_index": 1,
                    "role": "song",
                    "header_text": "Brano",
                    "song_id": song["id"],
                },
                {
                    "column_index": 2,
                    "role": "ignore",
                    "header_text": "Altro",
                    "song_id": None,
                },
            ]
        },
    )
    assert validation.status_code == 200
    assert {issue["code"] for issue in validation.json()["issues"]} == {
        "duplicate_application",
        "duplicate_musician",
    }
    with test_session() as db:
        db.add(
            Musician(
                confettura_id=confettura_id,
                full_name="Già registrata",
                declared_instruments_raw="",
                admin_notes="",
            )
        )
        db.commit()

    second_upload = upload_csv(
        client,
        confettura_id,
        "Nome\nGià registrata\n".encode("utf-8"),
        "second.csv",
    )
    assert second_upload.status_code == 409


def test_duplicate_existing_musician_and_second_csv_are_rejected(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV already exists")
    song = create_manual_song(client, confettura_id, "Brano", ["Voce"])
    with test_session() as db:
        db.add(
            Musician(
                confettura_id=confettura_id,
                full_name="Ada",
                declared_instruments_raw="",
                admin_notes="",
            )
        )
        db.commit()

    first_upload = upload_csv(
        client,
        confettura_id,
        b"Nome,Brano\nAda,Voce\n",
    )
    assert first_upload.status_code == 200
    validation = client.post(
        f"/api/confetture/{confettura_id}/csv/validate",
        json={
            "columns": [
                {
                    "column_index": 0,
                    "role": "name",
                    "header_text": "Nome",
                    "song_id": None,
                },
                {
                    "column_index": 1,
                    "role": "song",
                    "header_text": "Brano",
                    "song_id": song["id"],
                },
            ]
        },
    )
    assert validation.status_code == 200
    assert validation.json()["issues"][0]["code"] == "existing_musician"

    second_upload = upload_csv(
        client, confettura_id, b"Nome\nAltra\n", "second.csv"
    )
    assert second_upload.status_code == 409


def test_csv_upload_rejects_broken_fixture_and_does_not_create_import_record(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "CSV broken")
    create_manual_song(client, confettura_id, "Brano", ["Voce"])
    broken = (FIXTURES / "responses.broken-truncated.csv").read_bytes()

    response = upload_csv(client, confettura_id, broken)

    assert response.status_code == 422
    assert "Riga 6" in response.json()["detail"]
    with test_session() as db:
        assert db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        ) is None


def test_csv_import_routes_require_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = auth_client
    with test_session() as db:
        confettura = Confettura(
            name="CSV non autenticato",
            event_date=date(2026, 9, 30),
        )
        db.add(confettura)
        db.commit()
        confettura_id = confettura.id

    assert client.get(f"/api/confetture/{confettura_id}/csv").status_code == 401
    assert (
        client.post(
            f"/api/confetture/{confettura_id}/csv/preview",
            params={"filename": "csv.csv"},
            content=b"Nome\nAda\n",
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/confetture/{confettura_id}/csv/validate",
            json={"columns": []},
        ).status_code
        == 401
    )
    assert (
        client.post(f"/api/confetture/{confettura_id}/csv/import").status_code
        == 401
    )
