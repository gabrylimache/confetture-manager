import base64
import json
from datetime import date, datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import Confettura, PublishedSnapshot, User
from app.routers.auth import password_hasher
from app.schemas.publishing import (
    PublishedSnapshotContentRead,
    PublishedSnapshotSongRead,
    PublishedSnapshotSlotRead,
)
from app.services.publish_github.client import (
    GitHubPublishError,
    create_blob,
    create_commit,
    create_tree,
    get_branch_head_sha,
    get_commit_tree_sha,
    update_branch_head,
)
from app.services.publish_github.payloads import (
    PublicationFile,
    build_public_manifest,
    build_publication_files,
)
from app.services.publish_github.publisher import publish_files


@pytest.fixture
def public_snapshot() -> tuple[PublishedSnapshot, PublishedSnapshotContentRead]:
    snapshot = PublishedSnapshot(
        id=10,
        confettura_id=2,
        kind="provisional",
        schema_version=1,
        snapshot_json="{}",
        published_at=datetime(2026, 10, 1, 12, 30, tzinfo=timezone.utc),
    )
    content = PublishedSnapshotContentRead(
        confettura_name="Confetture 2026",
        event_date=date(2026, 11, 21),
        songs=[
            PublishedSnapshotSongRead(
                position=1,
                title="Brano pubblico",
                tonality="La minore",
                public_notes="Nota pubblica",
                slots=[
                    PublishedSnapshotSlotRead(
                        name="Voce",
                        assignee="Ada Musicista",
                        assignee_id=101,
                        assignee_short_name="Ada M.",
                        state="locked",
                    ),
                    PublishedSnapshotSlotRead(
                        name="Basso",
                        assignee="Bruno Musicista",
                        assignee_id=202,
                        state="tentative",
                    ),
                    PublishedSnapshotSlotRead(
                        name="Violino",
                        assignee=None,
                        state="open",
                    ),
                ],
            )
        ],
    )
    return snapshot, content


def test_public_manifest_matches_schema_and_contains_no_private_fields(
    public_snapshot: tuple[PublishedSnapshot, PublishedSnapshotContentRead],
) -> None:
    snapshot, content = public_snapshot
    manifest = build_public_manifest(
        snapshot,
        content,
        {
            101: "pdfs/scaletta-ada_musicista.pdf",
            202: "pdfs/scaletta-bruno_musicista.pdf",
        },
    )

    assert manifest == {
        "schema_version": 1,
        "confettura_name": "Confetture 2026",
        "event_date": "2026-11-21",
        "snapshot_kind": "provisional",
        "published_at": "2026-10-01T12:30:00Z",
        "songs": [
            {
                "position": 1,
                "title": "Brano pubblico",
                "tonality": "La minore",
                "public_notes": "Nota pubblica",
                "slots": [
                    {
                        "display_name": "Voce",
                        "musician": "Ada Musicista",
                        "status": "locked",
                    },
                    {
                        "display_name": "Basso",
                        "musician": "Bruno Musicista",
                        "status": "tentative",
                    },
                    {
                        "display_name": "Violino",
                        "musician": None,
                        "status": "open",
                    },
                ],
            }
        ],
        "pdfs": {
            "general": "pdfs/scaletta-generale.pdf",
            "by_musician": {
                "Ada Musicista": "pdfs/scaletta-ada_musicista.pdf",
                "Bruno Musicista": "pdfs/scaletta-bruno_musicista.pdf",
            },
        },
    }
    serialized = json.dumps(manifest, ensure_ascii=False)
    for private_value in ("assignee_id", "assignee_short_name", "email", "admin_notes"):
        assert private_value not in serialized


def test_publication_files_include_general_pdf_each_assigned_musician_and_manifest(
    public_snapshot: tuple[PublishedSnapshot, PublishedSnapshotContentRead],
) -> None:
    snapshot, content = public_snapshot

    files = build_publication_files(snapshot, content)

    by_path = {file.path: file.content for file in files}
    assert set(by_path) == {
        "pdfs/scaletta-generale.pdf",
        "pdfs/scaletta-ada_musicista.pdf",
        "pdfs/scaletta-bruno_musicista.pdf",
        "data/latest.json",
    }
    assert all(
        data.startswith(b"%PDF-")
        for path, data in by_path.items()
        if path.endswith(".pdf")
    )
    manifest = json.loads(by_path["data/latest.json"])
    assert manifest["pdfs"]["by_musician"] == {
        "Ada Musicista": "pdfs/scaletta-ada_musicista.pdf",
        "Bruno Musicista": "pdfs/scaletta-bruno_musicista.pdf",
    }


def test_public_pdf_paths_resolve_name_collisions(
    public_snapshot: tuple[PublishedSnapshot, PublishedSnapshotContentRead],
) -> None:
    snapshot, content = public_snapshot
    content.songs[0].slots[1].assignee = "Ada-Musicista"
    content.songs[0].slots[1].assignee_id = 202

    files = build_publication_files(snapshot, content)

    personal_paths = [
        file.path
        for file in files
        if "generale" not in file.path and file.path.endswith(".pdf")
    ]
    assert personal_paths == [
        "pdfs/scaletta-ada_musicista.pdf",
        "pdfs/scaletta-ada_musicista_202.pdf",
    ]


def _atomic_commit_handler(requests: list[httpx.Request]):
    """Simula un repository GitHub coerente lungo l'intera sequenza Git Data API."""

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        method = request.method

        if method == "GET" and path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "head-sha"}})
        if method == "GET" and path.endswith("/git/commits/head-sha"):
            return httpx.Response(200, json={"tree": {"sha": "base-tree-sha"}})
        if method == "POST" and path.endswith("/git/blobs"):
            blob_index = sum(1 for r in requests if r.url.path.endswith("/git/blobs"))
            return httpx.Response(201, json={"sha": f"blob-sha-{blob_index}"})
        if method == "POST" and path.endswith("/git/trees"):
            body = json.loads(request.content)
            assert body["base_tree"] == "base-tree-sha"
            assert {entry["path"] for entry in body["tree"]} == {
                "data/latest.json",
                "pdfs/scaletta-generale.pdf",
            }
            return httpx.Response(201, json={"sha": "new-tree-sha"})
        if method == "POST" and path.endswith("/git/commits"):
            body = json.loads(request.content)
            assert body["tree"] == "new-tree-sha"
            assert body["parents"] == ["head-sha"]
            return httpx.Response(201, json={"sha": "new-commit-sha"})
        if method == "PATCH" and path.endswith("/git/refs/heads/main"):
            body = json.loads(request.content)
            assert body["sha"] == "new-commit-sha"
            assert body["force"] is False
            return httpx.Response(200)

        raise AssertionError(f"Chiamata inattesa: {method} {path}")

    return handler


def test_publish_files_creates_exactly_one_commit_for_all_files() -> None:
    requests: list[httpx.Request] = []
    settings = Settings(gh_pages_repo="owner/repo", gh_pages_token="fake-token")
    files = [
        PublicationFile(path="data/latest.json", content=b"{}"),
        PublicationFile(path="pdfs/scaletta-generale.pdf", content=b"%PDF-"),
    ]

    publish_files(
        settings, files, httpx.MockTransport(_atomic_commit_handler(requests))
    )

    patch_requests = [r for r in requests if r.method == "PATCH"]
    blob_requests = [r for r in requests if r.url.path.endswith("/git/blobs")]
    assert len(patch_requests) == 1  # un solo spostamento del branch = un solo commit
    assert len(blob_requests) == 2  # un blob per file, nessuna PUT su /contents


def test_publisher_does_not_move_branch_if_commit_creation_fails() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        if request.method == "GET" and path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "head-sha"}})
        if request.method == "GET" and path.endswith("/git/commits/head-sha"):
            return httpx.Response(200, json={"tree": {"sha": "base-tree-sha"}})
        if request.method == "POST" and path.endswith("/git/blobs"):
            return httpx.Response(201, json={"sha": "blob-sha"})
        if request.method == "POST" and path.endswith("/git/trees"):
            return httpx.Response(201, json={"sha": "new-tree-sha"})
        if request.method == "POST" and path.endswith("/git/commits"):
            return httpx.Response(422)  # GitHub rifiuta la creazione del commit
        raise AssertionError(f"Chiamata inattesa dopo il fallimento: {request.method} {path}")

    settings = Settings(gh_pages_repo="owner/repo", gh_pages_token="fake-token")

    with pytest.raises(GitHubPublishError):
        publish_files(
            settings,
            [PublicationFile(path="data/latest.json", content=b"{}")],
            httpx.MockTransport(handler),
        )

    assert not any(r.method == "PATCH" for r in requests)  # main non si è mosso


def test_publisher_reports_github_auth_error_without_exposing_token() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    settings = Settings(gh_pages_repo="owner/repo", gh_pages_token="secret-token")
    with pytest.raises(GitHubPublishError, match="rifiutato la richiesta") as error:
        publish_files(
            settings,
            [PublicationFile(path="data/latest.json", content=b"{}")],
            httpx.MockTransport(handler),
        )
    assert "secret-token" not in str(error.value)


def test_publisher_requires_repository_and_token_configuration() -> None:
    with pytest.raises(GitHubPublishError, match="GH_PAGES_REPO"):
        publish_files(
            Settings(gh_pages_repo="", gh_pages_token=""),
            [PublicationFile(path="data/latest.json", content=b"{}")],
            httpx.MockTransport(lambda _request: httpx.Response(200)),
        )


def test_publish_endpoint_uses_latest_snapshot_without_creating_a_new_one(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    public_snapshot: tuple[PublishedSnapshot, PublishedSnapshotContentRead],
) -> None:
    client, test_session = auth_client
    with test_session() as db:
        db.add(
            User(
                username="site-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            name="Confetture 2026",
            event_date=date(2026, 11, 21),
            is_public_current=False,
        )
        db.add(confettura)
        db.flush()
        db.add(
            PublishedSnapshot(
                confettura_id=confettura.id,
                kind="official",
                schema_version=1,
                snapshot_json=public_snapshot[1].model_dump_json(),
                published_at=datetime(2026, 10, 1, 12, 30, tzinfo=timezone.utc),
            )
        )
        confettura_id = confettura.id
        db.commit()
    assert (
        client.post(
            "/api/auth/login",
            json={
                "username": "site-admin",
                "password": "correct horse battery",
            },
        ).status_code
        == 200
    )

    uploaded: list[str] = []

    def fake_publish_files(_settings, files) -> None:
        uploaded.extend(file.path for file in files)

    import app.services.publish_github.service as publish_service

    monkeypatch.setattr(publish_service, "publish_files", fake_publish_files)
    from app.routers import confetture as confetture_router

    monkeypatch.setattr(
        confetture_router,
        "settings",
        Settings(gh_pages_repo="owner/repo", gh_pages_token="fake-token"),
    )
    before = client.get(f"/api/confetture/{confettura_id}/snapshots")
    assert before.status_code == 200

    response = client.post(
        f"/api/confetture/{confettura_id}/publish-to-site",
    )

    assert response.status_code == 200, response.text
    assert response.json()["uploaded_files"] == 4
    assert response.json()["site_url"] == "https://owner.github.io/repo/"
    assert set(uploaded) == {
        "pdfs/scaletta-generale.pdf",
        "pdfs/scaletta-ada_musicista.pdf",
        "pdfs/scaletta-bruno_musicista.pdf",
        "data/latest.json",
    }
    assert len(client.get(f"/api/confetture/{confettura_id}/snapshots").json()) == 1
    with test_session() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(PublishedSnapshot)
                .where(PublishedSnapshot.confettura_id == confettura_id)
            )
            == 1
        )


def test_publish_endpoint_requires_login_and_snapshot(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, test_session = auth_client
    assert client.post("/api/confetture/1/publish-to-site").status_code == 401

    with test_session() as db:
        db.add(
            User(
                username="site-admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        confettura = Confettura(
            name="Senza snapshot",
            event_date=date(2026, 11, 21),
            is_public_current=False,
        )
        db.add(confettura)
        db.commit()
        confettura_id = confettura.id
    assert (
        client.post(
            "/api/auth/login",
            json={
                "username": "site-admin",
                "password": "correct horse battery",
            },
        ).status_code
        == 200
    )

    response = client.post(f"/api/confetture/{confettura_id}/publish-to-site")

    assert response.status_code == 404
    assert "snapshot" in response.json()["detail"]
