from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CsvColumnRole(StrEnum):
    NAME = "name"
    EMAIL = "email"
    DECLARED_INSTRUMENTS = "declared_instruments"
    GENERAL_COMMENT = "general_comment"
    SONG = "song"
    IGNORE = "ignore"


class CsvColumnMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column_index: int = Field(ge=0)
    role: CsvColumnRole | None
    header_text: str = Field(max_length=2000)
    song_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_song_mapping(self) -> Self:
        if self.role == CsvColumnRole.SONG and self.song_id is None:
            raise ValueError("Una colonna brano deve essere associata a un brano.")
        if self.role != CsvColumnRole.SONG and self.song_id is not None:
            raise ValueError("Solo una colonna brano può avere un brano associato.")
        return self


class CsvCellRepairAcceptance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int = Field(ge=2)
    column_index: int = Field(ge=0)
    accepted_value: str = Field(max_length=10000)


class CsvCellEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int = Field(ge=2)
    column_index: int = Field(ge=0)
    value: str = Field(max_length=10000)


class CsvMappingSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    columns: list[CsvColumnMapping] = Field(min_length=1, max_length=1000)
    accepted_cell_repairs: list[CsvCellRepairAcceptance] = Field(
        default_factory=list, max_length=10000
    )
    cell_edits: list[CsvCellEdit] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def validate_unique_columns_and_repairs(self) -> Self:
        indexes = [column.column_index for column in self.columns]
        if len(indexes) != len(set(indexes)):
            raise ValueError("Una colonna può essere mappata una sola volta.")
        repairs = [
            (repair.row_number, repair.column_index)
            for repair in self.accepted_cell_repairs
        ]
        if len(repairs) != len(set(repairs)):
            raise ValueError("Una cella può essere corretta una sola volta.")
        edits = [
            (edit.row_number, edit.column_index) for edit in self.cell_edits
        ]
        if len(edits) != len(set(edits)):
            raise ValueError("Una cella può essere modificata una sola volta.")
        return self


class CsvColumnRead(BaseModel):
    column_index: int
    header: str
    repair_suggestion: str | None
    suggested_role: CsvColumnRole
    suggested_song_id: int | None
    sample_values: list[str]


class CsvCellRepairRead(BaseModel):
    row_number: int
    column_index: int
    header: str
    original: str
    proposed: str
    accepted: bool = False


class CsvPreviewRead(BaseModel):
    filename: str | None
    sha256: str | None
    imported: bool
    validated: bool
    columns: list[CsvColumnRead]
    cell_repairs: list[CsvCellRepairRead]
    sample_rows: list[list[str]]
    row_numbers: list[int]
    row_count: int
    mapping: list[CsvColumnMapping] | None
    cell_edits: list[CsvCellEdit]


class CsvValidationIssueRead(BaseModel):
    code: str
    message: str
    row_number: int | None
    column_index: int | None
    header: str | None


class CsvValidationRead(BaseModel):
    valid: bool
    issues: list[CsvValidationIssueRead]
    musician_count: int
    application_count: int


class CsvImportRead(BaseModel):
    imported: bool
    musician_count: int
    application_count: int


class CsvResetRead(BaseModel):
    reset: bool
    deleted_musician_count: int
