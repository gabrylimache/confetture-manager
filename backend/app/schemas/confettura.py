from datetime import date, datetime
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


class ConfetturaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    event_date: date
    form_url: HttpUrl | None = None
    playlist_url: HttpUrl | None = None
    is_public_current: bool = False
    voting_open: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Il nome è obbligatorio.")
        return name


class ConfetturaUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    event_date: date | None = None
    form_url: HttpUrl | None = None
    playlist_url: HttpUrl | None = None
    is_public_current: bool | None = None
    voting_open: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("Il nome non può essere vuoto.")
        return name

    @model_validator(mode="after")
    def require_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Specificare almeno un campo da aggiornare.")
        for field in ("name", "event_date", "is_public_current", "voting_open"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Il campo '{field}' non può essere nullo.")
        return self


class ConfetturaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    event_date: date
    form_url: str | None
    playlist_url: str | None
    is_public_current: bool
    voting_open: bool
    created_at: datetime
    updated_at: datetime
