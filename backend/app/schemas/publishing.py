"""Public, immutable snapshot schemas (PUB-2–PUB-4)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


SnapshotKind = Literal["provisional", "official"]
SnapshotSlotState = Literal["locked", "tentative", "open"]


class PublishRequest(BaseModel):
    kind: SnapshotKind


class PublishedSnapshotSlotRead(BaseModel):
    name: str
    assignee: str | None
    assignee_id: int | None = None
    assignee_short_name: str | None = None
    state: SnapshotSlotState


class PublishedSnapshotSongRead(BaseModel):
    position: int
    title: str
    tonality: str | None
    public_notes: str
    slots: list[PublishedSnapshotSlotRead]


class PublishedSnapshotContentRead(BaseModel):
    confettura_name: str
    event_date: date
    songs: list[PublishedSnapshotSongRead]


class PublishedSnapshotRead(BaseModel):
    id: int
    kind: SnapshotKind
    schema_version: int
    published_at: datetime
    snapshot: PublishedSnapshotContentRead
