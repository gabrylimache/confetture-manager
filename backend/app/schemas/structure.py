from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FormItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, max_length=200)
    index: int = Field(ge=0)
    title: str = Field(max_length=2000)
    help_text: str = Field(default="", max_length=5000)
    type: str = Field(min_length=1, max_length=50)
    choices: list[str] = Field(default_factory=list, max_length=500)
    has_other: bool = False

    @model_validator(mode="after")
    def validate_text(self) -> Self:
        if not self.item_id.strip():
            raise ValueError("L'id dell'elemento non può essere vuoto.")
        if not self.title.strip():
            raise ValueError("Il titolo dell'elemento non può essere vuoto.")
        if not self.type.strip():
            raise ValueError("Il tipo dell'elemento non può essere vuoto.")
        if any(not choice.strip() for choice in self.choices):
            raise ValueError("Le opzioni non possono essere vuote.")
        return self


class FormStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    exported_at: str = Field(min_length=1, max_length=100)
    form_id: str = Field(min_length=1, max_length=500)
    form_title: str = Field(min_length=1, max_length=2000)
    items: list[FormItem] = Field(max_length=1000)

    @field_validator("exported_at")
    @classmethod
    def validate_exported_at(cls, value: str) -> str:
        try:
            exported_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("La data di esportazione non è ISO 8601 valida.") from error
        if exported_at.tzinfo is None:
            raise ValueError("La data di esportazione deve includere il fuso orario.")
        return value

    @model_validator(mode="after")
    def validate_items(self) -> Self:
        if not self.form_id.strip() or not self.form_title.strip():
            raise ValueError("Id e titolo del Form sono obbligatori.")
        item_ids = [item.item_id for item in self.items]
        indices = [item.index for item in self.items]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("Gli id degli elementi devono essere univoci.")
        if len(indices) != len(set(indices)):
            raise ValueError("Gli indici degli elementi devono essere univoci.")
        return self


class StructureImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    structure: FormStructure
    selected_item_ids: list[str] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        if len(self.selected_item_ids) != len(set(self.selected_item_ids)):
            raise ValueError("Una domanda può essere selezionata una sola volta.")

        items_by_id = {item.item_id: item for item in self.structure.items}
        for item_id in self.selected_item_ids:
            item = items_by_id.get(item_id)
            if item is None:
                raise ValueError(f"Domanda selezionata non presente: {item_id}.")
            if item.type != "CHECKBOX":
                raise ValueError(
                    f"La domanda '{item.title}' non è di tipo checkbox."
                )
            if not item.choices:
                raise ValueError(
                    f"La domanda '{item.title}' non contiene opzioni."
                )
        return self


class ManualSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=500)
    family: str | None = Field(default=None, min_length=1, max_length=100)
    is_required: bool | None = None

    @model_validator(mode="after")
    def validate_text(self) -> Self:
        if not self.display_name.strip():
            raise ValueError("Il nome dello slot è obbligatorio.")
        if self.family is not None:
            self.family = self.family.strip() or None
        return self


class ManualSongCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=2000)
    notes: str = Field(default="", max_length=10000)
    tonality: str | None = Field(default=None, max_length=50)
    public_notes: str = Field(default="", max_length=10000)
    slots: list[ManualSlotCreate] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_title(self) -> Self:
        title = self.title.strip()
        if not title:
            raise ValueError("Il titolo del brano è obbligatorio.")
        self.title = title
        return self


class InstrumentSlotRead(BaseModel):
    id: int
    source_option_label: str | None
    display_name: str
    family: str
    is_vocal: bool
    is_required: bool
    position: int


class SongRead(BaseModel):
    id: int
    source_item_id: str | None
    title: str
    position: int
    admin_notes: str
    slots: list[InstrumentSlotRead]


class StructureStateRead(BaseModel):
    confettura_id: int
    mode: Literal["empty", "form", "manual"]
    songs: list[SongRead]


class FamilySlotRead(BaseModel):
    id: int
    song_id: int
    song_title: str
    display_name: str
    family: str
    is_vocal: bool
    is_required: bool
    suggested_family: str
    suggested_is_vocal: bool
    suggested_is_required: bool
    position: int


class FamilySlotsRead(BaseModel):
    confettura_id: int
    slots: list[FamilySlotRead]


class FamilySlotUpdate(BaseModel):
    id: int = Field(gt=0)
    family: str = Field(min_length=1, max_length=100)
    is_vocal: bool
    is_required: bool

    @field_validator("family")
    @classmethod
    def strip_family(cls, value: str) -> str:
        family = value.strip()
        if not family:
            raise ValueError("La famiglia non può essere vuota.")
        return family


class FamilySlotsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[FamilySlotUpdate] = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def validate_unique_slot_ids(self) -> Self:
        slot_ids = [slot.id for slot in self.slots]
        if len(slot_ids) != len(set(slot_ids)):
            raise ValueError("Uno slot può comparire una sola volta.")
        return self
