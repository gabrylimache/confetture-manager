"""API schemas for assignment runs."""

from pydantic import BaseModel


class AlgorithmAssignmentRead(BaseModel):
    slot_id: int
    musician_id: int


class AlgorithmSlotDecisionRead(BaseModel):
    slot_id: int
    kind: str
    candidates: list[int]


class AlgorithmCriticalOptionRead(BaseModel):
    slot_id: int
    assigned_musician_id: int | None
    locked: bool


class AlgorithmCriticalRead(BaseModel):
    musician_id: int
    kind: str
    options: list[AlgorithmCriticalOptionRead]


class AlgorithmRunRead(BaseModel):
    assignments: list[AlgorithmAssignmentRead]
    slots_to_decide: list[AlgorithmSlotDecisionRead]
    critical: list[AlgorithmCriticalRead]
    changed_count: int
    resolved_ties_count: int = 0


class AlgorithmUndoAssignmentRead(BaseModel):
    slot_id: int
    musician_id: int
    is_locked: bool


class AlgorithmUndoRead(BaseModel):
    restored: bool
    action_type: str
    # Che cosa è stato annullato, da mostrare all'admin.
    description: str
    assignments: list[AlgorithmUndoAssignmentRead]
