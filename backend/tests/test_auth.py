from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from fastapi.testclient import TestClient

from app.models import AdminAccessLog, User
from app.routers.auth import password_hasher


def add_user(test_session: sessionmaker[Session], active: bool = True) -> None:
    with test_session() as db:
        db.add(
            User(
                username="admin",
                password_hash=password_hasher.hash("correct horse battery"),
                is_active=active,
                last_login_at=None,
            )
        )
        db.commit()


def test_me_requires_login(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = auth_client

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert client.post("/api/auth/logout").status_code == 401
    assert client.get("/login").status_code == 404


def test_login_logout_and_access_log(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = auth_client
    add_user(test_session)

    failed = client.post(
        "/api/auth/login", json={"username": "admin", "password": "wrong"}
    )
    assert failed.status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "correct horse battery"},
    )
    assert login.status_code == 200
    assert login.json()["username"] == "admin"
    assert "httponly" in login.headers["set-cookie"].lower()
    assert "samesite=lax" in login.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["username"] == "admin"

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    with test_session() as db:
        events = db.scalars(select(AdminAccessLog.event).order_by(AdminAccessLog.id))
        assert list(events) == ["login_fail", "login_ok", "logout"]
        user = db.scalar(select(User).where(User.username == "admin"))
        assert user is not None
        assert isinstance(user.last_login_at, datetime)
        assert user.last_login_at.tzinfo in (None, UTC)


def test_inactive_user_cannot_login(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = auth_client
    add_user(test_session, active=False)

    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "correct horse battery"},
    )

    assert response.status_code == 401
