"""Admin workspace mutation payloads."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkspaceMutationRead(BaseModel):
    changed: bool


class WorkspaceAssignmentMutationRead(BaseModel):
    id: int
    instrument_slot_id: int
    musician_id: int
    is_locked: bool


class WorkspaceBulkLockRead(BaseModel):
    locked_count: int


class WorkspaceAddedSlotRead(BaseModel):
    id: int
    display_name: str
    family: str
    is_vocal: bool
    is_required: bool
    position: int


class WorkspaceSongUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tonality: str | None = Field(default=None, max_length=50)
    public_notes: str = Field(default="", max_length=10000)
    admin_notes: str = Field(default="", max_length=10000)
    is_hidden: bool | None = None


class WorkspaceSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=500)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Il nome dello slot è obbligatorio.")
        return name


class WorkspaceSlotUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=500)
    admin_notes: str | None = Field(default=None, max_length=10000)
    is_required: bool | None = None

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("Il nome dello slot è obbligatorio.")
        return name


class WorkspaceAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instrument_slot_id: int = Field(gt=0)
    musician_id: int = Field(gt=0)
    allow_double_role: bool = False
    allow_non_candidate: bool = False


class WorkspaceAssignmentMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_slot_id: int = Field(gt=0)
    target_slot_id: int = Field(gt=0)
    allow_double_role: bool = False


class WorkspaceSongOrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordered_song_ids: list[int] = Field(min_length=1)
