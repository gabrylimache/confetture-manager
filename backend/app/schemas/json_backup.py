"""Versioned JSON backup schemas for a single Confettura (BKP-1–BKP-4)."""

import json
import re
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

BACKUP_SCHEMA_VERSION = 1
BACKUP_APP_VERSION = "0.1.0"


class BackupModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class BackupConfettura(BackupModel):
    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)
    event_date: date
    form_url: str | None
    playlist_url: str | None = None
    is_public_current: bool
    voting_open: bool = True
    created_at: datetime
    updated_at: datetime


class BackupImport(BackupModel):
    id: int = Field(gt=0)
    form_structure_json: str | None
    structure_imported_at: datetime | None
    csv_filename: str | None
    csv_sha256: str | None
    original_csv_text: str | None
    working_csv_text: str | None
    mapping_json: str | None
    csv_imported_at: datetime | None
    validated_at: datetime | None


class BackupSong(BackupModel):
    id: int = Field(gt=0)
    source_item_id: str | None
    title: str
    position: int
    tonality: str | None
    public_notes: str
    admin_notes: str
    almost_rule: str
    is_hidden: bool
    is_admin_validated: bool
    proposal_status: Literal["pending", "accepted", "rejected"] | None = None
    proposed_by_musician_id: int | None = Field(default=None, gt=0)
    link: str | None = Field(default=None, max_length=500)
    created_at: datetime
    updated_at: datetime


class BackupSlot(BackupModel):
    id: int = Field(gt=0)
    song_id: int = Field(gt=0)
    source_option_label: str | None
    display_name: str
    family: str
    is_vocal: bool
    is_required: bool
    position: int
    admin_notes: str


class BackupMusician(BackupModel):
    id: int = Field(gt=0)
    csv_import_id: int | None
    full_name: str
    short_name: str | None
    email: str | None
    declared_instruments_raw: str
    # Campo dei backup precedenti: accettato e ignorato (affidabilità rimossa).
    reliability: float | None = Field(default=None, exclude=True)
    max_songs: int | None = Field(default=None, ge=1)
    suggested_song_limit: int | None
    is_organizer: bool
    admin_notes: str
    general_comment: str = ""
    voted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BackupApplication(BackupModel):
    id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    instrument_slot_id: int = Field(gt=0)
    source: Literal["csv", "admin", "form"]
    created_at: datetime


class BackupApplicationComment(BackupModel):
    id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    song_id: int = Field(gt=0)
    text: str


class BackupAdminPreference(BackupModel):
    id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    song_id: int = Field(gt=0)


class BackupFavoriteSong(BackupModel):
    id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    song_id: int = Field(gt=0)


class BackupAssignment(BackupModel):
    id: int = Field(gt=0)
    instrument_slot_id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    is_locked: bool
    reason: str | None = None
    created_at: datetime
    updated_at: datetime


class BackupSnapshot(BackupModel):
    id: int = Field(gt=0)
    kind: Literal["provisional", "official"]
    schema_version: int
    snapshot_json: str
    published_at: datetime

    @model_validator(mode="after")
    def validate_snapshot_json(self) -> Self:
        try:
            value = json.loads(self.snapshot_json)
        except json.JSONDecodeError as error:
            raise ValueError(
                "Il contenuto JSON dello snapshot non è valido."
            ) from error
        if not isinstance(value, dict):
            raise ValueError("Il contenuto dello snapshot deve essere un oggetto JSON.")
        return self


class ConfetturaBackup(BackupModel):
    schema_version: int
    app_version: str
    confettura: BackupConfettura
    imports: list[BackupImport]
    songs: list[BackupSong]
    slots: list[BackupSlot]
    musicians: list[BackupMusician]
    applications: list[BackupApplication]
    application_comments: list[BackupApplicationComment]
    admin_preferences: list[BackupAdminPreference]
    favorite_songs: list[BackupFavoriteSong] = Field(default_factory=list)
    assignments: list[BackupAssignment]
    published_snapshots: list[BackupSnapshot]

    @model_validator(mode="after")
    def validate_schema_and_references(self) -> Self:
        if self.schema_version != BACKUP_SCHEMA_VERSION:
            raise ValueError(
                f"Versione schema backup non supportata: {self.schema_version}."
            )
        if not re.fullmatch(r"\d+\.\d+\.\d+", self.app_version):
            raise ValueError("Versione applicazione backup non valida.")
        if int(self.app_version.split(".", maxsplit=1)[0]) > int(
            BACKUP_APP_VERSION.split(".", maxsplit=1)[0]
        ):
            raise ValueError("Il backup proviene da una versione non compatibile.")
        _require_unique_ids("imports", [row.id for row in self.imports])
        _require_unique_ids("songs", [row.id for row in self.songs])
        _require_unique_ids("slots", [row.id for row in self.slots])
        _require_unique_ids("musicians", [row.id for row in self.musicians])
        _require_unique_ids("applications", [row.id for row in self.applications])
        _require_unique_ids(
            "application_comments", [row.id for row in self.application_comments]
        )
        _require_unique_ids(
            "admin_preferences", [row.id for row in self.admin_preferences]
        )
        _require_unique_ids("favorite_songs", [row.id for row in self.favorite_songs])
        _require_unique_ids("assignments", [row.id for row in self.assignments])
        _require_unique_ids(
            "published_snapshots", [row.id for row in self.published_snapshots]
        )

        import_ids = {row.id for row in self.imports}
        song_ids = {row.id for row in self.songs}
        slot_ids = {row.id for row in self.slots}
        musician_ids = {row.id for row in self.musicians}
        if len(self.imports) > 1:
            raise ValueError("Una Confettura può contenere al massimo un'importazione.")
        if any(
            row.csv_import_id not in import_ids
            for row in self.musicians
            if row.csv_import_id is not None
        ):
            raise ValueError("Un musicista riferisce un'importazione inesistente.")
        if any(
            row.proposed_by_musician_id is not None
            and row.proposed_by_musician_id not in musician_ids
            for row in self.songs
        ):
            raise ValueError("Un brano proposto riferisce un musicista inesistente.")
        if any(row.song_id not in song_ids for row in self.slots):
            raise ValueError("Uno slot riferisce un brano inesistente.")
        for row in self.applications:
            if (
                row.musician_id not in musician_ids
                or row.instrument_slot_id not in slot_ids
            ):
                raise ValueError("Una candidatura riferisce dati inesistenti.")
        for row in (
            self.application_comments + self.admin_preferences + self.favorite_songs
        ):
            if row.musician_id not in musician_ids or row.song_id not in song_ids:
                raise ValueError(
                    "Un commento o una preferenza riferisce dati inesistenti."
                )
        for row in self.assignments:
            if (
                row.musician_id not in musician_ids
                or row.instrument_slot_id not in slot_ids
            ):
                raise ValueError("Un'assegnazione riferisce dati inesistenti.")
        if len({row.instrument_slot_id for row in self.assignments}) != len(
            self.assignments
        ):
            raise ValueError("Uno slot ha più di un'assegnazione.")
        return self


class ConfetturaBackupImportRequest(BackupModel):
    backup: ConfetturaBackup
    name_override: str | None = Field(default=None, min_length=1, max_length=200)


def _require_unique_ids(collection: str, ids: list[int]) -> None:
    if len(ids) != len(set(ids)):
        raise ValueError(f"ID duplicati nella sezione '{collection}'.")
