import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Confettura, Import, Musician, Song
from app.models import User
from app.routers.auth import password_hasher
from app.services.slot_families import propose_slot_family


FIXTURE_PATH = Path(__file__).resolve().parents[2] / "fixtures" / (
    "form-structure.realistic.json"
)


@pytest.mark.parametrize(
    ("display_name", "family", "is_vocal", "is_required"),
    [
        ("Voce F (+3 rispetto all'originale)", "Voce", True, True),
        ("Cantante", "Voce", True, True),
        ("Vocal 2", "Voce", True, True),
        ("Coro", "Cori", True, True),
        ("Cori", "Cori", True, True),
        ("Chitarra Ritmica", "Chitarra", False, True),
        ("Batteria", "Batteria", False, True),
        ("Bass", "Basso", False, True),
        ("Tastiera", "Tastiere", False, True),
        ("Piano", "Tastiere", False, True),
        ("Synth", "Tastiere", False, True),
        ("Organo", "Tastiere", False, True),
        ("Sax", "Sax", False, True),
        ("Chitarra 2 (OPZIONALE)", "Chitarra", False, False),
        ("Violino Solo", "Violino Solo", False, True),
    ],
)
def test_slot_family_keyword_proposals(
    display_name: str, family: str, is_vocal: bool, is_required: bool
) -> None:
    proposal = propose_slot_family(display_name)

    assert proposal.family == family
    assert proposal.is_vocal is is_vocal
    assert proposal.is_required is is_required


@pytest.fixture
def logged_in_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[TestClient]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="structure-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={"username": "structure-admin", "password": "correct horse battery"},
    )
    assert response.status_code == 200
    yield client


def create_confettura(client: TestClient, name: str = "Festa") -> int:
    response = client.post(
        "/api/confetture",
        json={"name": name, "event_date": str(date(2026, 9, 30))},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_form_structure_import_creates_selected_checkbox_songs_and_slots(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client)
    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    response = client.post(
        f"/api/confetture/{confettura_id}/form/structure",
        json={
            "structure": structure,
            "selected_item_ids": ["3005", "3001"],
        },
    )

    assert response.status_code == 201
    result = response.json()
    assert result["mode"] == "form"
    assert [song["source_item_id"] for song in result["songs"]] == ["3001", "3005"]
    assert [song["title"] for song in result["songs"]] == ["Maneater", "Iris"]
    assert [
        (slot["family"], slot["is_vocal"], slot["is_required"])
        for slot in result["songs"][0]["slots"][:3]
    ] == [
        ("Voce", True, True),
        ("Cori", True, True),
        ("Batteria", False, True),
    ]
    assert [slot["display_name"] for slot in result["songs"][1]["slots"]] == [
        "Voce F (+3 rispetto all'originale)",
        "Batteria",
        "Basso",
        "Chitarra Arpeggio",
        "Chitarra 2 (opzionale)",
    ]
    assert [
        slot["source_option_label"] for slot in result["songs"][1]["slots"]
    ] == [slot["display_name"] for slot in result["songs"][1]["slots"]]
    assert [
        (slot["family"], slot["is_vocal"], slot["is_required"])
        for slot in result["songs"][1]["slots"]
    ] == [
        ("Voce", True, True),
        ("Batteria", False, True),
        ("Basso", False, True),
        ("Chitarra", False, True),
        ("Chitarra", False, False),
    ]
    assert client.get(f"/api/confetture/{confettura_id}/structure").json() == result

    with test_session() as db:
        stored_import = db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        )
        assert stored_import is not None
        assert json.loads(stored_import.form_structure_json) == structure
        assert db.scalar(
            select(func.count())
            .select_from(Song)
            .where(Song.confettura_id == confettura_id)
        ) == 2


def test_structure_upload_rejects_invalid_selection_without_writing_rows(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client)
    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    response = client.post(
        f"/api/confetture/{confettura_id}/form/structure",
        json={"structure": structure, "selected_item_ids": ["4001"]},
    )
    assert response.status_code == 422

    with test_session() as db:
        assert db.scalar(
            select(Import).where(Import.confettura_id == confettura_id)
        ) is None
        assert db.scalars(
            select(Song).where(Song.confettura_id == confettura_id)
        ).all() == []


def test_structure_upload_rejects_duplicate_initialization(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    payload = {"structure": structure, "selected_item_ids": ["3001"]}
    endpoint = f"/api/confetture/{confettura_id}/form/structure"

    assert client.post(endpoint, json=payload).status_code == 201
    duplicate = client.post(endpoint, json=payload)
    assert duplicate.status_code == 409


def test_manual_song_creates_admin_notes_and_slots_and_allows_more_manual_songs(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    endpoint = f"/api/confetture/{confettura_id}/structure/manual-song"
    response = client.post(
        endpoint,
        json={
            "title": "Brano manuale",
            "notes": "Nota privata",
            "slots": [
                {
                    "display_name": "Chitarra principale",
                },
                {
                    "display_name": "Voce",
                },
                {
                    "display_name": "Cori",
                },
                {
                    "display_name": "Voce F (+3 rispetto all'originale)",
                },
                {
                    "display_name": "Chitarra 2 (opzionale)",
                },
            ],
        },
    )

    assert response.status_code == 201
    song = response.json()
    assert song["source_item_id"] is None
    assert song["admin_notes"] == "Nota privata"
    assert [slot["display_name"] for slot in song["slots"]] == [
        "Chitarra principale",
        "Voce",
        "Cori",
        "Voce F (+3 rispetto all'originale)",
        "Chitarra 2 (opzionale)",
    ]
    assert [(slot["family"], slot["is_vocal"]) for slot in song["slots"]] == [
        ("Chitarra", False),
        ("Voce", True),
        ("Cori", True),
        ("Voce", True),
        ("Chitarra", False),
    ]
    assert song["slots"][-1]["is_required"] is False
    saved_families = client.get(
        f"/api/confetture/{confettura_id}/families"
    ).json()["slots"]
    assert next(
        slot
        for slot in saved_families
        if slot["display_name"] == "Voce"
    )["suggested_is_vocal"] is True

    second = client.post(
        endpoint,
        json={
            "title": "Secondo brano",
            "slots": [{"display_name": "Batteria"}],
        },
    )
    assert second.status_code == 201
    state = client.get(f"/api/confetture/{confettura_id}/structure").json()
    assert state["mode"] == "manual"
    assert [item["position"] for item in state["songs"]] == [0, 1]
    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert (
        client.post(
            f"/api/confetture/{confettura_id}/form/structure",
            json={"structure": structure, "selected_item_ids": ["3001"]},
        ).status_code
        == 409
    )


def test_families_endpoint_returns_proposals_and_saves_reviewed_values(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    imported = client.post(
        f"/api/confetture/{confettura_id}/form/structure",
        json={"structure": structure, "selected_item_ids": ["3005"]},
    )
    assert imported.status_code == 201
    family_view = client.get(f"/api/confetture/{confettura_id}/families")
    assert family_view.status_code == 200
    listed_slots = family_view.json()["slots"]
    optional_slot = next(
        slot for slot in listed_slots if slot["display_name"] == "Chitarra 2 (opzionale)"
    )
    vocal_slot = next(
        slot
        for slot in listed_slots
        if slot["display_name"] == "Voce F (+3 rispetto all'originale)"
    )
    assert optional_slot["suggested_family"] == "Chitarra"
    assert optional_slot["suggested_is_required"] is False
    assert vocal_slot["suggested_family"] == "Voce"
    assert vocal_slot["suggested_is_vocal"] is True

    updates = [
        {
            "id": slot["id"],
            "family": "Personalizzata" if slot["display_name"] == "Basso" else slot["family"],
            "is_vocal": slot["is_vocal"],
            "is_required": slot["is_required"],
        }
        for slot in listed_slots
    ]
    saved = client.patch(
        f"/api/confetture/{confettura_id}/families",
        json={"slots": updates},
    )
    assert saved.status_code == 200
    updated_bass = next(
        slot for slot in saved.json()["slots"] if slot["display_name"] == "Basso"
    )
    assert updated_bass["family"] == "Personalizzata"
    assert updated_bass["display_name"] == "Basso"

    incomplete = client.patch(
        f"/api/confetture/{confettura_id}/families",
        json={"slots": updates[:-1]},
    )
    assert incomplete.status_code == 422

    duplicate = client.patch(
        f"/api/confetture/{confettura_id}/families",
        json={"slots": [*updates, updates[0]]},
    )
    assert duplicate.status_code == 422


def test_manual_song_rejects_invalid_title_but_allows_imported_structure(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    endpoint = f"/api/confetture/{confettura_id}/structure/manual-song"

    invalid = client.post(endpoint, json={"title": "   ", "slots": []})
    assert invalid.status_code == 422

    structure = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    upload = client.post(
        f"/api/confetture/{confettura_id}/form/structure",
        json={"structure": structure, "selected_item_ids": ["3001"]},
    )
    assert upload.status_code == 201
    created = client.post(
        endpoint,
        json={
            "title": "Non consentito",
            "slots": [{"display_name": "Basso"}],
        },
    )
    assert created.status_code == 201
    assert created.json()["title"] == "Non consentito"


def test_manual_song_can_be_added_after_csv_approval_without_initial_slots(
    logged_in_client: TestClient,
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client = logged_in_client
    _, test_session = auth_client
    confettura_id = create_confettura(client, "Dopo import CSV")
    with test_session() as db:
        db.add(
            Import(
                confettura_id=confettura_id,
                csv_filename="approvato.csv",
                csv_sha256="a" * 64,
                original_csv_text="nome\nMusicista Prova\n",
                working_csv_text="nome\nMusicista Prova\n",
                mapping_json="{}",
                validated_at=datetime.now(UTC),
            )
        )
        musician = Musician(
            confettura_id=confettura_id,
            full_name="Musicista Prova",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add(musician)
        db.commit()
        musician_id = musician.id

    created = client.post(
        f"/api/confetture/{confettura_id}/structure/manual-song",
        json={
            "title": "  Brano deciso dopo  ",
            "tonality": "La minore",
            "public_notes": "Nota pubblica",
        },
    )

    assert created.status_code == 201, created.text
    song = created.json()
    assert song["title"] == "Brano deciso dopo"
    assert song["position"] == 0
    assert song["source_item_id"] is None
    assert song["slots"] == []
    with test_session() as db:
        stored_song = db.get(Song, song["id"])
        assert stored_song is not None
        assert stored_song.tonality == "La minore"
        assert stored_song.public_notes == "Nota pubblica"
        assert stored_song.is_hidden is False
        assert stored_song.is_admin_validated is False

    slot = client.post(
        f"/api/songs/{song['id']}/slots",
        json={"display_name": "Basso"},
    )
    assert slot.status_code == 201
    assert (slot.json()["family"], slot.json()["is_vocal"]) == ("Basso", False)
    application = client.post(
        "/api/applications",
        json={
            "instrument_slot_id": slot.json()["id"],
            "musician_id": musician_id,
        },
    )
    assert application.status_code == 201
    assert application.json()["source"] == "admin"

    run = client.post(f"/api/confetture/{confettura_id}/algorithm/run")
    assert run.status_code == 200, run.text
    workspace = client.get(f"/api/confetture/{confettura_id}/workspace").json()
    manual_song = next(item for item in workspace["songs"] if item["id"] == song["id"])
    assert manual_song["slots"][0]["assignment"]["musician_id"] == musician_id


def test_manual_song_rejects_blank_title_and_trims_valid_title(
    logged_in_client: TestClient,
) -> None:
    confettura_id = create_confettura(logged_in_client, "Titolo manuale")
    endpoint = f"/api/confetture/{confettura_id}/structure/manual-song"

    blank = logged_in_client.post(endpoint, json={"title": "  "})

    assert blank.status_code == 422
    assert "titolo del brano è obbligatorio" in blank.text


def test_structure_endpoints_require_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = auth_client
    with test_session() as db:
        confettura = Confettura(
            name="Festa privata",
            event_date=date(2026, 9, 30),
        )
        db.add(confettura)
        db.commit()
        confettura_id = confettura.id

    assert client.get(f"/api/confetture/{confettura_id}/structure").status_code == 401
    assert (
        client.post(
            f"/api/confetture/{confettura_id}/form/structure",
            json={"structure": {}, "selected_item_ids": []},
        ).status_code
        == 401
    )
    assert (
        client.get(f"/api/confetture/{confettura_id}/families").status_code == 401
    )
    assert (
        client.patch(
            f"/api/confetture/{confettura_id}/families",
            json={"slots": [{"id": 1, "family": "Voce", "is_vocal": True, "is_required": True}]},
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/confetture/{confettura_id}/structure/manual-song",
            json={"title": "No", "slots": []},
        ).status_code
        == 401
    )


def test_manual_song_slots_keep_explicit_family_with_free_names(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    response = client.post(
        f"/api/confetture/{confettura_id}/structure/manual-song",
        json={
            "title": "Brano con suggerimenti",
            "slots": [
                {"display_name": "Acustica", "family": "Chitarra"},
                {"display_name": "Seconda voce", "family": " Cori "},
                {"display_name": "Tamburello", "family": "Shaker/Tamburello"},
                {"display_name": "Basso"},
            ],
        },
    )

    assert response.status_code == 201
    assert [
        (slot["display_name"], slot["family"], slot["is_vocal"])
        for slot in response.json()["slots"]
    ] == [
        ("Acustica", "Chitarra", False),
        ("Seconda voce", "Cori", True),
        ("Tamburello", "Shaker/Tamburello", False),
        ("Basso", "Basso", False),
    ]


def test_manual_song_can_be_created_without_slots(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    response = client.post(
        f"/api/confetture/{confettura_id}/structure/manual-song",
        json={"title": "Brano senza slot", "slots": []},
    )
    assert response.status_code == 201
    assert response.json()["slots"] == []


def test_manual_song_slots_keep_order_and_explicit_required_flag(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    confettura_id = create_confettura(client)
    response = client.post(
        f"/api/confetture/{confettura_id}/structure/manual-song",
        json={
            "title": "Brano ordinato",
            "slots": [
                {"display_name": "Voce", "family": "Voce", "is_required": True},
                {"display_name": "Sax", "family": "Sax", "is_required": False},
                {"display_name": "Batteria (opzionale)", "is_required": True},
                {"display_name": "Basso"},
            ],
        },
    )

    assert response.status_code == 201
    assert [
        (slot["display_name"], slot["is_required"], slot["position"])
        for slot in response.json()["slots"]
    ] == [
        ("Voce", True, 0),
        ("Sax", False, 1),
        ("Batteria (opzionale)", True, 2),
        ("Basso", True, 3),
    ]
