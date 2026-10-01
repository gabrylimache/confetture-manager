"""Build static-site payloads exclusively from a published snapshot."""

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

from app.models import PublishedSnapshot
from app.schemas.publishing import PublishedSnapshotContentRead
from app.services.pdf import _build_pdf

PUBLIC_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class PublicationFile:
    path: str
    content: bytes


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")
    return slug or "musicista"


def _unique_slug(value: str, musician_id: int, used_slugs: set[str]) -> str:
    base = _slug(value)
    slug = base
    suffix = 1
    while slug in used_slugs:
        suffix += 1
        slug = (
            f"{base}_{musician_id}_{suffix}" if suffix > 2 else f"{base}_{musician_id}"
        )
    used_slugs.add(slug)
    return slug


def _snapshot_datetime(snapshot: PublishedSnapshot) -> datetime:
    published_at = snapshot.published_at
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return published_at.astimezone(timezone.utc)


def build_public_manifest(
    snapshot: PublishedSnapshot,
    content: PublishedSnapshotContentRead,
    pdf_by_musician: dict[int, str],
) -> dict[str, object]:
    musician_paths: dict[str, str] = {}
    used_slugs: set[str] = set()
    for song in content.songs:
        for slot in song.slots:
            musician_id = slot.assignee_id
            musician_name = slot.assignee
            if musician_id is None or musician_name is None:
                continue
            if musician_id not in pdf_by_musician or musician_name in musician_paths:
                continue
            slug = _unique_slug(musician_name, musician_id, used_slugs)
            musician_paths[musician_name] = f"pdfs/scaletta-{slug}.pdf"

    songs: list[dict[str, object]] = []
    for song in content.songs:
        songs.append(
            {
                "position": song.position,
                "title": song.title,
                "tonality": song.tonality,
                "public_notes": song.public_notes,
                "slots": [
                    {
                        "display_name": slot.name,
                        "musician": slot.assignee,
                        "status": slot.state,
                    }
                    for slot in song.slots
                ],
            }
        )
    return {
        "schema_version": PUBLIC_SCHEMA_VERSION,
        "confettura_name": content.confettura_name,
        "event_date": content.event_date.isoformat(),
        "snapshot_kind": snapshot.kind,
        "published_at": _snapshot_datetime(snapshot).isoformat().replace("+00:00", "Z"),
        "songs": songs,
        "pdfs": {
            "general": "pdfs/scaletta-generale.pdf",
            "by_musician": musician_paths,
        },
    }


def build_publication_files(
    snapshot: PublishedSnapshot,
    content: PublishedSnapshotContentRead,
) -> list[PublicationFile]:
    pdfs_by_musician: dict[int, tuple[str, bytes]] = {}
    used_slugs: set[str] = set()
    musician_names: dict[int, str] = {}
    for song in content.songs:
        for slot in song.slots:
            if slot.assignee_id is None or slot.assignee is None:
                continue
            musician_names.setdefault(slot.assignee_id, slot.assignee)

    personal_pdf_paths: dict[int, str] = {}
    for musician_id, musician_name in musician_names.items():
        slug = _unique_slug(musician_name, musician_id, used_slugs)
        path = f"pdfs/scaletta-{slug}.pdf"
        pdf_content, _filename = _build_pdf(
            snapshot,
            content,
            musician_id,
            musician_name,
        )
        personal_pdf_paths[musician_id] = path
        pdfs_by_musician[musician_id] = (path, pdf_content)

    general_pdf, _filename = _build_pdf(snapshot, content, None)
    manifest = build_public_manifest(
        snapshot,
        content,
        {musician_id: path for musician_id, path in personal_pdf_paths.items()},
    )
    files = [
        PublicationFile(
            path="pdfs/scaletta-generale.pdf",
            content=general_pdf,
        )
    ]
    files.extend(
        PublicationFile(path=path, content=pdf)
        for path, pdf in pdfs_by_musician.values()
    )
    files.append(
        PublicationFile(
            path="data/latest.json",
            content=json.dumps(
                manifest,
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8"),
        )
    )
    return files
