from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Confettura(Base):
    __tablename__ = "confetture"
    __table_args__ = (
        Index(
            "uq_confetture_single_public_current",
            "is_public_current",
            unique=True,
            sqlite_where=text("is_public_current = 1"),
            postgresql_where=text("is_public_current IS TRUE"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    event_date: Mapped[date] = mapped_column(Date)
    form_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public_current: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class Import(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), unique=True
    )
    form_structure_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    structure_imported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    csv_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    csv_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_csv_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    working_csv_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    mapping_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    csv_imported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    validated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Song(Base):
    __tablename__ = "songs"
    __table_args__ = (
        CheckConstraint(
            "almost_rule IN ('auto', 'strict')", name="ck_songs_almost_rule"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), index=True
    )
    source_item_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    tonality: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_notes: Mapped[str] = mapped_column(Text)
    admin_notes: Mapped[str] = mapped_column(Text)
    almost_rule: Mapped[str] = mapped_column(
        String(10), default="auto", server_default="auto"
    )
    is_hidden: Mapped[bool] = mapped_column(Boolean)
    is_admin_validated: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class InstrumentSlot(Base):
    __tablename__ = "instrument_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    source_option_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_name: Mapped[str] = mapped_column(Text)
    family: Mapped[str] = mapped_column(String(100))
    is_vocal: Mapped[bool] = mapped_column(Boolean)
    is_required: Mapped[bool] = mapped_column(Boolean)
    position: Mapped[int] = mapped_column(Integer)
    admin_notes: Mapped[str] = mapped_column(Text)


class Musician(Base):
    __tablename__ = "musicians"
    __table_args__ = (
        UniqueConstraint(
            "confettura_id", "full_name", name="uq_musicians_confettura_full_name"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), index=True
    )
    csv_import_id: Mapped[int | None] = mapped_column(
        ForeignKey("imports.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(Text)
    short_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    declared_instruments_raw: Mapped[str] = mapped_column(Text)
    reliability: Mapped[float] = mapped_column(Float, default=5, server_default="5")
    suggested_song_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_organizer: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    admin_notes: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint(
            "musician_id",
            "instrument_slot_id",
            name="uq_applications_musician_instrument_slot",
        ),
        CheckConstraint("source IN ('csv', 'admin')", name="ck_applications_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    instrument_slot_id: Mapped[int] = mapped_column(
        ForeignKey("instrument_slots.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )


class ApplicationComment(Base):
    __tablename__ = "application_comments"
    __table_args__ = (
        UniqueConstraint(
            "musician_id", "song_id", name="uq_application_comments_musician_song"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)


class AdminPreference(Base):
    __tablename__ = "admin_preferences"
    __table_args__ = (
        UniqueConstraint(
            "musician_id", "song_id", name="uq_admin_preferences_musician_song"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_slot_id: Mapped[int] = mapped_column(
        ForeignKey("instrument_slots.id", ondelete="CASCADE"), unique=True
    )
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    is_locked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class PublishedSnapshot(Base):
    __tablename__ = "published_snapshots"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('provisional', 'official')",
            name="ck_published_snapshots_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    schema_version: Mapped[int] = mapped_column(Integer)
    snapshot_json: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UndoState(Base):
    __tablename__ = "undo_states"

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), index=True
    )
    action_type: Mapped[str] = mapped_column(String(100))
    state_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
