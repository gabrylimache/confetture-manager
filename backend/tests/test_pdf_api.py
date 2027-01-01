from collections.abc import Iterator
from datetime import date, datetime, timezone
import re
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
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
from app.schemas.publishing import (
    PublishedSnapshotContentRead,
    PublishedSnapshotSongRead,
    PublishedSnapshotSlotRead,
)
from app.services.pdf import (
    _build_pdf,
    _fit_name,
    _register_fonts,
    _safe_filename_part,
    _songs_for_musician,
)


@pytest.fixture
def pdf_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[tuple[TestClient, sessionmaker[Session], dict[str, int]]]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="pdf-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            name="Rassegna d'autunno",
            event_date=date(2026, 10, 1),
        )
        db.add(confettura)
        db.flush()
        first_song = Song(
            confettura_id=confettura.id,
            title="Brano con accenti: perché sì",
            position=0,
            tonality="La minore",
            public_notes="Nota pubblica leggibile.",
            admin_notes="Nota privata",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        second_song = Song(
            confettura_id=confettura.id,
            title="Secondo brano",
            position=1,
            tonality=None,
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
            tonality=None,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=True,
            is_admin_validated=False,
        )
        ada = Musician(
            confettura_id=confettura.id,
            full_name="Ada Musicista",
            short_name="Ada M.",
            email="ada@example.test",
            declared_instruments_raw="Chitarra, Voce",
            admin_notes="Dato privato",
        )
        bruno = Musician(
            confettura_id=confettura.id,
            full_name="Bruno Musicista",
            email="bruno@example.test",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add_all([first_song, second_song, hidden_song, ada, bruno])
        db.flush()
        locked_slot = InstrumentSlot(
            song_id=first_song.id,
            display_name="Chitarra",
            family="Chitarra",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        tentative_slot = InstrumentSlot(
            song_id=first_song.id,
            display_name="Voce",
            family="Voce",
            is_vocal=True,
            is_required=True,
            position=1,
            admin_notes="",
        )
        open_slot = InstrumentSlot(
            song_id=first_song.id,
            display_name="Violino",
            family="Archi",
            is_vocal=False,
            is_required=False,
            position=2,
            admin_notes="",
        )
        second_song_slot = InstrumentSlot(
            song_id=second_song.id,
            display_name="Basso",
            family="Basso",
            is_vocal=False,
            is_required=True,
            position=0,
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
        db.add_all(
            [locked_slot, tentative_slot, open_slot, second_song_slot, hidden_slot]
        )
        db.flush()
        db.add_all(
            [
                Assignment(
                    instrument_slot_id=locked_slot.id,
                    musician_id=ada.id,
                    is_locked=True,
                ),
                Assignment(
                    instrument_slot_id=tentative_slot.id,
                    musician_id=ada.id,
                    is_locked=False,
                ),
                Assignment(
                    instrument_slot_id=second_song_slot.id,
                    musician_id=bruno.id,
                    is_locked=False,
                ),
                Assignment(
                    instrument_slot_id=hidden_slot.id,
                    musician_id=bruno.id,
                    is_locked=True,
                ),
            ]
        )
        db.commit()
        ids = {
            "confettura": confettura.id,
            "ada": ada.id,
            "bruno": bruno.id,
            "first_song": first_song.id,
        }

    login = client.post(
        "/api/auth/login",
        json={"username": "pdf-admin", "password": "correct horse battery"},
    )
    assert login.status_code == 200
    yield client, test_session, ids


def _filename_from_response(response: object) -> str:
    content_disposition = response.headers["content-disposition"]  # type: ignore[attr-defined]
    encoded = content_disposition.split("filename*=UTF-8''", 1)[1]
    return unquote(encoded)


def test_general_pdf_uses_latest_snapshot_and_has_expected_filename_and_page(
    pdf_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, test_session, ids = pdf_client
    endpoint = f"/api/confetture/{ids['confettura']}"
    assert client.get(f"{endpoint}/pdf").status_code == 404

    first_publish = client.post(f"{endpoint}/publish", json={"kind": "provisional"})
    assert first_publish.status_code == 201
    with test_session() as db:
        song = db.get(Song, ids["first_song"])
        assert song is not None
        song.title = "Titolo dell'ultimo snapshot"
        db.commit()
    latest_publish = client.post(f"{endpoint}/publish", json={"kind": "official"})
    assert latest_publish.status_code == 201

    response = client.get(f"{endpoint}/pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert _filename_from_response(response) == (
        "Scaletta_Ufficiale_Confetture_Rassegna d'autunno.pdf"
    )
    assert response.content.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", response.content)) >= 1
    media_box = re.search(rb"/MediaBox\s*\[([^\]]+)\]", response.content)
    assert media_box is not None
    left, bottom, right, top = (float(value) for value in media_box.group(1).split())
    width = right - left
    height = top - bottom
    assert width == pytest.approx(595.28, abs=0.01)
    assert height == pytest.approx(841.89, abs=0.01)
    assert b"ReportLab" in response.content


def test_personal_pdf_contains_only_the_musicians_locked_and_tentative_slots(
    pdf_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = pdf_client
    base_url = f"/api/confetture/{ids['confettura']}"
    published = client.post(f"{base_url}/publish", json={"kind": "provisional"})
    assert published.status_code == 201

    snapshot = PublishedSnapshotContentRead.model_validate(published.json()["snapshot"])
    selected_songs = _songs_for_musician(snapshot, ids["ada"])
    assert [
        (song.position, [slot.name for slot in slots]) for song, slots in selected_songs
    ] == [(0, ["Chitarra", "Voce"])]
    assert all(
        slot.state in ("locked", "tentative")
        for _, slots in selected_songs
        for slot in slots
    )

    response = client.get(f"{base_url}/pdf", params={"musician_id": ids["ada"]})

    assert response.status_code == 200
    assert _filename_from_response(response) == (
        "Scaletta_Provvisoria_Confetture_Rassegna d'autunno_Ada Musicista.pdf"
    )
    assert response.content.startswith(b"%PDF-")

    bruno_pdf = client.get(f"{base_url}/pdf", params={"musician_id": ids["bruno"]})
    assert bruno_pdf.status_code == 200
    assert _filename_from_response(bruno_pdf).endswith("_Bruno Musicista.pdf")
    assert client.get(f"{base_url}/pdf", params={"musician_id": 999}).status_code == 404


def test_personal_pdf_is_available_for_a_musician_without_snapshot_assignments(
    pdf_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, test_session, ids = pdf_client
    with test_session() as db:
        musician = Musician(
            confettura_id=ids["confettura"],
            full_name="Clara Senza Assegnazioni",
            declared_instruments_raw="Flauto",
            admin_notes="",
        )
        db.add(musician)
        db.commit()
        musician_id = musician.id
    base_url = f"/api/confetture/{ids['confettura']}"
    assert (
        client.post(f"{base_url}/publish", json={"kind": "official"}).status_code == 201
    )

    response = client.get(f"{base_url}/pdf", params={"musician_id": musician_id})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert _filename_from_response(response).endswith("_Clara Senza Assegnazioni.pdf")


def test_pdf_personal_filename_replaces_invalid_characters() -> None:
    assert _safe_filename_part('Nome: "Estate"/2026?') == "Nome_ _Estate_2026_"


def test_pdf_uses_full_names_until_the_column_requires_an_abbreviation() -> None:
    _register_fonts()
    normal = PublishedSnapshotSlotRead(
        name="Chitarra",
        assignee="Ada Musicista",
        assignee_id=1,
        assignee_short_name="Ada M.",
        state="locked",
    )
    long = PublishedSnapshotSlotRead(
        name="Chitarra",
        assignee="Maria Grazia De Luca",
        assignee_id=2,
        assignee_short_name="M. Grazia De Luca",
        state="locked",
    )

    assert _fit_name(normal, 224) == "Ada Musicista"
    assert _fit_name(long, 10) == "M. Grazia De Luca"


def test_pdf_layout_creates_multiple_a4_pages_for_a_long_setlist() -> None:
    content = PublishedSnapshotContentRead(
        confettura_name="Confettura lunga",
        event_date=date(2026, 10, 1),
        songs=[
            PublishedSnapshotSongRead(
                position=position,
                title=f"Brano {position + 1}",
                tonality="Do maggiore",
                public_notes="Nota pubblica",
                slots=[
                    PublishedSnapshotSlotRead(
                        name="Chitarra",
                        assignee=None,
                        state="open",
                    )
                ],
            )
            for position in range(60)
        ],
    )
    snapshot = PublishedSnapshot(
        id=1,
        confettura_id=1,
        kind="official",
        schema_version=1,
        snapshot_json=content.model_dump_json(),
        published_at=datetime.now(timezone.utc),
    )

    pdf_content, _filename = _build_pdf(snapshot, content, musician_id=None)

    assert len(re.findall(rb"/Type\s*/Page\b", pdf_content)) > 1


def test_pdf_endpoint_requires_authentication_and_uses_safe_filenames(
    pdf_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = pdf_client
    base_url = f"/api/confetture/{ids['confettura']}"
    assert (
        client.post(f"{base_url}/publish", json={"kind": "official"}).status_code == 201
    )
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get(f"{base_url}/pdf").status_code == 401
    assert client.get("/api/confetture/999/pdf").status_code == 401


def test_pdf_style_selects_black_and_white_or_color(
    pdf_client: tuple[TestClient, sessionmaker[Session], dict[str, int]],
) -> None:
    client, _test_session, ids = pdf_client
    base_url = f"/api/confetture/{ids['confettura']}"
    client.post(f"{base_url}/publish", json={"kind": "official"})

    black_white = client.get(f"{base_url}/pdf", params={"style": "bw"})
    color = client.get(f"{base_url}/pdf", params={"style": "color"})

    assert black_white.status_code == color.status_code == 200
    assert b"/Subtype /Image" not in black_white.content
    assert b"/Subtype /Image" in color.content
    assert _filename_from_response(color).endswith("_Colori.pdf")
    for pdf in (black_white.content, color.content):
        assert b"https://confetturejams.com" in pdf
        assert b"https://www.instagram.com/confetture.jams/" in pdf
    assert client.get(f"{base_url}/pdf", params={"style": "seppia"}).status_code == 422


def test_pdf_handles_long_titles_tonalities_and_many_slots() -> None:
    content = PublishedSnapshotContentRead(
        confettura_name="Confettura " + "molto lunga " * 12,
        event_date=date(2026, 10, 1),
        songs=[
            PublishedSnapshotSongRead(
                position=0,
                title="Titolo<b>&" * 40,
                tonality="W" * 50,
                public_notes="Nota " * 2000,
                slots=[
                    PublishedSnapshotSlotRead(
                        name=f"Strumento {index}", assignee=None, state="open"
                    )
                    for index in range(90)
                ],
            )
        ],
    )
    snapshot = PublishedSnapshot(
        id=1,
        confettura_id=1,
        kind="official",
        schema_version=1,
        snapshot_json=content.model_dump_json(),
        published_at=datetime.now(timezone.utc),
    )
    for style in ("bw", "color"):
        pdf, _filename = _build_pdf(snapshot, content, None, style=style)
        assert pdf.startswith(b"%PDF-")
