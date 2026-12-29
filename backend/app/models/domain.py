from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    or_,
    true,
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
    # Link alla playlist dei brani, mostrato in alto nella pagina utente.
    playlist_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public_current: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    # 06 F2: l'admin apre e chiude le votazioni del form interno.
    voting_open: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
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
    # 06 §11.3: canzone proposta da un utente. Vuoto = brano dell'admin;
    # "pending"/"rejected" non sono ufficiali, "accepted" sì.
    proposal_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    proposed_by_musician_id: Mapped[int | None] = mapped_column(
        ForeignKey("musicians.id", ondelete="SET NULL"), nullable=True
    )
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


PROPOSAL_PENDING = "pending"
PROPOSAL_ACCEPTED = "accepted"
PROPOSAL_REJECTED = "rejected"


def official_song():
    """Condizione SQL: brano ufficiale (dell'admin o proposta accettata)."""
    return or_(
        Song.proposal_status.is_(None), Song.proposal_status == PROPOSAL_ACCEPTED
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
    site_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(Text)
    short_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    declared_instruments_raw: Mapped[str] = mapped_column(Text)
    # Massimo di brani desiderato, dichiarato dal musicista nel form (01 §3, K2).
    max_songs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    suggested_song_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_organizer: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    admin_notes: Mapped[str] = mapped_column(Text)
    # 06 §10.4: compilati dal form di voto interno.
    general_comment: Mapped[str] = mapped_column(Text, default="", server_default="")
    voted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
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
        CheckConstraint(
            "source IN ('csv', 'admin', 'form')", name="ck_applications_source"
        ),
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


class FavoriteSong(Base):
    """Brano su cui il musicista ha segnato «Ci tengo» nel form (01 §3, K4)."""

    __tablename__ = "musician_favorite_songs"
    __table_args__ = (
        UniqueConstraint(
            "musician_id", "song_id", name="uq_musician_favorite_songs_musician_song"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )


class AdminNotification(Base):
    """Voto o aggiunta di un utente, da far vedere all'admin (richiesta 2026-12-27).

    `details` è una lista JSON di righe già pronte in italiano. Nessun dato
    derivato: è il registro di cosa è arrivato e quando.
    """

    __tablename__ = "admin_notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    confettura_id: Mapped[int] = mapped_column(
        ForeignKey("confetture.id", ondelete="CASCADE"), index=True
    )
    musician_id: Mapped[int] = mapped_column(
        ForeignKey("musicians.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    details: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp()
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class AdminNotificationSong(Base):
    """Brani toccati da una notifica: servono al simbolino nel workspace."""

    __tablename__ = "admin_notification_songs"

    notification_id: Mapped[int] = mapped_column(
        ForeignKey("admin_notifications.id", ondelete="CASCADE"), primary_key=True
    )
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Visto per brano: il pallino nel workspace si spegne solo su questo brano.
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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
    # Perché l'algoritmo ha scelto questa persona; vuoto se assegnata a mano.
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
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
