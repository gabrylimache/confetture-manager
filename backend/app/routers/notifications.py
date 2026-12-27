from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.notifications import (
    NotificationListRead,
    NotificationMarkRead,
    NotificationMarkReadResult,
    NotificationRead,
)
from app.services.notifications import list_notifications, mark_notifications_read

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListRead)
def read_notifications(db: Session = Depends(get_db)) -> NotificationListRead:
    unread_count, rows = list_notifications(db)
    return NotificationListRead(
        unread_count=unread_count,
        items=[NotificationRead(**asdict(row)) for row in rows],
    )


@router.post("/read", response_model=NotificationMarkReadResult)
def post_notifications_read(
    payload: NotificationMarkRead, db: Session = Depends(get_db)
) -> NotificationMarkReadResult:
    marked = mark_notifications_read(
        db,
        notification_ids=payload.notification_ids,
        song_id=payload.song_id,
        confettura_id=payload.confettura_id,
        everything=payload.all,
    )
    return NotificationMarkReadResult(marked=marked)
