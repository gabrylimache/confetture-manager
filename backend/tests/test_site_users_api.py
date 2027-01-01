"""Rinomina e cancellazione degli utenti dell'area pubblica (solo admin)."""

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Application,
    Confettura,
    InstrumentSlot,
    Musician,
    SiteUser,
    Song,
    User,
)
from app.routers.auth import password_hasher

Client = tuple[TestClient, sessionmaker[Session]]


def _login_admin(client: TestClient, test_session: sessionmaker[Session]) -> None:
    with test_session() as db:
        db.add(User(username="admin", password_hash=password_hasher.hash("segreta")))
        db.commit()
    response = client.post(
        "/api/auth/login", json={"username": "admin", "password": "segreta"}
    )
    assert response.status_code == 200


def _add_user(client: TestClient, username: str) -> int:
    response = client.post("/api/public/users", json={"username": username})
    assert response.status_code == 201
    return response.json()["id"]


def _add_musician(
    test_session: sessionmaker[Session], name: str, user_id: int | None
) -> tuple[int, int]:
    with test_session() as db:
        confettura = db.query(Confettura).first()
        if confettura is None:
            confettura = Confettura(name="Prova", event_date=date(2026, 5, 1))
            db.add(confettura)
            db.flush()
        musician = Musician(
            confettura_id=confettura.id,
            full_name=name,
            site_user_id=user_id,
            declared_instruments_raw="",
            admin_notes="",
        )
        db.add(musician)
        db.commit()
        return confettura.id, musician.id


def test_site_users_routes_require_the_admin(auth_client: Client) -> None:
    client, _ = auth_client
    user_id = _add_user(client, "Ada")
    client.post("/api/public/session", json={"user_id": user_id})

    assert client.get("/api/site-users").status_code == 401
    url = f"/api/site-users/{user_id}"
    assert client.patch(url, json={"username": "Eva"}).status_code == 401
    assert client.delete(url).status_code == 401
    assert client.get("/api/public/users").json() == [
        {"id": user_id, "username": "Ada"}
    ]


def test_rename_updates_linked_musicians(auth_client: Client) -> None:
    client, test_session = auth_client
    user_id = _add_user(client, "Ada")
    _add_user(client, "Bruno")
    _, musician_id = _add_musician(test_session, "Ada", user_id)
    _login_admin(client, test_session)
    url = f"/api/site-users/{user_id}"

    renamed = client.patch(url, json={"username": "  Ada Rossi "})
    assert renamed.status_code == 200
    assert renamed.json() == {
        "id": user_id,
        "username": "Ada Rossi",
        "confetture_count": 1,
        "current_votes": 0,
    }
    with test_session() as db:
        assert db.get(Musician, musician_id).full_name == "Ada Rossi"

    assert client.patch(url, json={"username": "Bruno"}).status_code == 409
    assert client.patch(url, json={"username": "  "}).status_code == 422
    assert (
        client.patch("/api/site-users/999", json={"username": "X"}).status_code == 404
    )


def test_rename_conflicting_with_another_musician_changes_nothing(
    auth_client: Client,
) -> None:
    client, test_session = auth_client
    user_id = _add_user(client, "Ada")
    _add_musician(test_session, "Ada", user_id)
    _add_musician(test_session, "Carla", None)
    _login_admin(client, test_session)

    response = client.patch(f"/api/site-users/{user_id}", json={"username": "Carla"})
    assert response.status_code == 409
    assert [user["username"] for user in client.get("/api/site-users").json()] == [
        "Ada"
    ]


def test_delete_keeps_the_musician_and_ends_the_session(auth_client: Client) -> None:
    client, test_session = auth_client
    user_id = _add_user(client, "Ada")
    client.post("/api/public/session", json={"user_id": user_id})
    _, musician_id = _add_musician(test_session, "Ada", user_id)
    _login_admin(client, test_session)

    assert client.delete(f"/api/site-users/{user_id}").status_code == 204
    assert client.delete(f"/api/site-users/{user_id}").status_code == 404
    with test_session() as db:
        musician = db.get(Musician, musician_id)
        assert musician is not None
        assert musician.site_user_id is None
    assert client.get("/api/public/session").json() == {"user": None}


def test_reused_id_does_not_inherit_the_deleted_users_session(
    auth_client: Client,
) -> None:
    client, test_session = auth_client
    user_id = _add_user(client, "Ada")
    client.post("/api/public/session", json={"user_id": user_id})
    with test_session() as db:
        db.delete(db.get(SiteUser, user_id))
        db.commit()
        db.add(
            SiteUser(
                id=user_id,
                username="Bruno",
                created_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
            )
        )
        db.commit()

    assert client.get("/api/public/confetture").status_code == 401
    assert client.get("/api/public/session").json() == {"user": None}


def test_list_counts_votes_only_in_the_current_confettura(auth_client: Client) -> None:
    client, test_session = auth_client
    user_id = _add_user(client, "Ada")
    _add_user(client, "Bruno")
    confettura_id, musician_id = _add_musician(test_session, "Ada", user_id)
    with test_session() as db:
        song = Song(
            confettura_id=confettura_id,
            title="Brano",
            position=0,
            public_notes="",
            admin_notes="",
            is_hidden=False,
            is_admin_validated=False,
        )
        db.add(song)
        db.flush()
        for position in range(2):
            slot = InstrumentSlot(
                song_id=song.id,
                display_name=f"Slot {position}",
                family="Voce",
                is_vocal=True,
                is_required=True,
                position=position,
                admin_notes="",
            )
            db.add(slot)
            db.flush()
            db.add(
                Application(
                    musician_id=musician_id, instrument_slot_id=slot.id, source="form"
                )
            )
        db.commit()
    _login_admin(client, test_session)

    def votes() -> list[int]:
        return [user["current_votes"] for user in client.get("/api/site-users").json()]

    assert votes() == [0, 0]
    with test_session() as db:
        db.get(Confettura, confettura_id).is_public_current = True
        db.commit()
    assert votes() == [2, 0]
