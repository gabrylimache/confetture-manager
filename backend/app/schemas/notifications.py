from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class NotificationRead(BaseModel):
    id: int
    confettura_id: int
    confettura_name: str
    musician_name: str
    kind: Literal["first_vote", "addition", "song_proposal"]
    details: list[str]
    song_ids: list[int]
    unread_song_ids: list[int]
    created_at: datetime
    read_at: datetime | None


class NotificationListRead(BaseModel):
    unread_count: int
    items: list[NotificationRead]


class NotificationMarkRead(BaseModel):
    """Una sola scelta: id precise, un brano, una Confettura oppure tutte."""

    notification_ids: list[int] = Field(default_factory=list, max_length=500)
    song_id: int | None = Field(default=None, gt=0)
    confettura_id: int | None = Field(default=None, gt=0)
    all: bool = False


class NotificationMarkReadResult(BaseModel):
    marked: int
