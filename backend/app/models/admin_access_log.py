from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AdminAccessLog(Base):
    __tablename__ = "admin_access_logs"
    __table_args__ = (
        CheckConstraint(
            "event IN ('login_ok', 'login_fail', 'logout')",
            name="ck_admin_access_logs_event",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    username_attempted: Mapped[str] = mapped_column(String(100))
    event: Mapped[str] = mapped_column(String(20))
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
