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


class WorkspaceProposalReject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Facoltativo; visibile a tutti gli utenti nell'elenco delle proposte.
    reason: str = Field(default="", max_length=500)


class WorkspaceSongUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=2000)
    tonality: str | None = Field(default=None, max_length=50)
    public_notes: str = Field(default="", max_length=10000)
    admin_notes: str = Field(default="", max_length=10000)
    is_hidden: bool | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = value.strip()
        if not title:
            raise ValueError("Il titolo del brano non può essere vuoto.")
        return title


class WorkspaceApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    musician_id: int = Field(gt=0)
    instrument_slot_id: int = Field(gt=0)


class WorkspaceApplicationRead(BaseModel):
    id: int
    musician_id: int
    instrument_slot_id: int
    source: str


class WorkspaceSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=500)
    family: str | None = Field(default=None, min_length=1, max_length=100)
    is_required: bool | None = None

    @field_validator("family")
    @classmethod
    def strip_family(cls, value: str | None) -> str | None:
        if value is None:
            return None
        family = value.strip()
        return family or None

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Il nome dello slot è obbligatorio.")
        return name


class WorkspaceSlotBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[WorkspaceSlotCreate] = Field(min_length=1, max_length=50)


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


class WorkspaceDeleteImpactRead(BaseModel):
    """Cosa si perde cancellando un brano o uno slot (conferma admin)."""

    slots: int
    applications: int
    assignments: int
    notes: int
    preferences: int
