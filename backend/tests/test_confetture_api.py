from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models import User
from app.routers.auth import password_hasher


@pytest.fixture
def logged_in_client(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> Iterator[TestClient]:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="crud-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={"username": "crud-admin", "password": "correct horse battery"},
    )
    assert response.status_code == 200
    yield client


def test_confetture_crud_and_status(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    create = client.post(
        "/api/confetture",
        json={
            "name": " Confettura d'autunno ",
            "event_date": "2026-10-20",
            "form_url": "https://forms.google.com/event",
        },
    )
    assert create.status_code == 201
    created = create.json()
    assert created["name"] == "Confettura d'autunno"
    assert created["event_date"] == "2026-10-20"
    assert created["form_url"] == "https://forms.google.com/event"
    assert created["is_public_current"] is False

    confettura_id = created["id"]
    assert client.get(f"/api/confetture/{confettura_id}").json() == created
    assert client.get("/api/confetture").json() == [created]

    update = client.patch(
        f"/api/confetture/{confettura_id}",
        json={
            "name": "Confettura ufficiale",
            "event_date": "2026-11-05",
            "form_url": None,
            "is_public_current": True,
        },
    )
    assert update.status_code == 200
    updated = update.json()
    assert updated["name"] == "Confettura ufficiale"
    assert updated["event_date"] == "2026-11-05"
    assert updated["form_url"] is None
    assert updated["is_public_current"] is True

    delete = client.delete(f"/api/confetture/{confettura_id}")
    assert delete.status_code == 204
    assert client.get("/api/confetture").json() == []
    assert client.get(f"/api/confetture/{confettura_id}").status_code == 404
    assert date.fromisoformat(updated["event_date"]) == date(2026, 11, 5)


def test_confettura_create_and_update_validate_and_enforce_unique_name(
    logged_in_client: TestClient,
) -> None:
    client = logged_in_client
    first = client.post(
        "/api/confetture",
        json={"name": "Prima", "event_date": "2026-10-20"},
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/confetture",
        json={"name": "Prima", "event_date": "2026-10-21"},
    )
    assert duplicate.status_code == 409

    duplicate_update = client.patch(
        f"/api/confetture/{first.json()['id']}",
        json={"name": "Prima"},
    )
    assert duplicate_update.status_code == 200

    second = client.post(
        "/api/confetture",
        json={"name": "Seconda", "event_date": "2026-10-22"},
    )
    conflict = client.patch(
        f"/api/confetture/{second.json()['id']}",
        json={"name": "Prima"},
    )
    assert conflict.status_code == 409
    assert (
        client.post(
            "/api/confetture",
            json={
                "name": "URL invalido",
                "event_date": "2026-10-23",
                "form_url": "ftp://example.com",
            },
        ).status_code
        == 422
    )
    assert (
        client.patch(f"/api/confetture/{first.json()['id']}", json={}).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/confetture/{first.json()['id']}", json={"event_date": None}
        ).status_code
        == 422
    )


def test_confetture_crud_requires_authentication(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = auth_client

    assert client.get("/api/confetture").status_code == 401
    assert (
        client.post(
            "/api/confetture",
            json={"name": "Senza login", "event_date": "2026-10-20"},
        ).status_code
        == 401
    )
