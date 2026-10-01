"""Orchestrate publication of the latest immutable snapshot."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Confettura, PublishedSnapshot
from app.schemas.publishing import PublishedSnapshotContentRead
from app.schemas.publish_site import PublishToSiteRead
from app.services.publish_github.client import GitHubPublishError
from app.services.publish_github.payloads import build_publication_files
from app.services.publish_github.publisher import (
    publish_files,
    validate_github_settings,
)


def publish_latest_snapshot_to_github(
    db: Session,
    confettura_id: int,
    settings: Settings,
) -> PublishToSiteRead:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise LookupError("Confettura non trovata.")
    snapshot = db.scalar(
        select(PublishedSnapshot)
        .where(PublishedSnapshot.confettura_id == confettura_id)
        .order_by(PublishedSnapshot.published_at.desc(), PublishedSnapshot.id.desc())
        .limit(1)
    )
    if snapshot is None:
        raise LookupError("Crea uno snapshot prima di pubblicare sul sito.")
    if snapshot.kind not in ("provisional", "official"):
        raise ValueError("Tipo di snapshot non valido nel database.")

    validate_github_settings(settings)
    content = PublishedSnapshotContentRead.model_validate_json(snapshot.snapshot_json)
    files = build_publication_files(snapshot, content)
    publish_files(settings, files)

    repo_owner, repo_name = settings.gh_pages_repo.strip().split("/", maxsplit=1)
    return PublishToSiteRead(
        published_at=datetime.now(timezone.utc),
        uploaded_files=len(files),
        site_url=f"https://{repo_owner}.github.io/{repo_name}/",
    )


__all__ = ["GitHubPublishError", "publish_latest_snapshot_to_github"]
