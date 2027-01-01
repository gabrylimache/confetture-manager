"""Admin workspace and derived analytics schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class WorkspaceConfetturaRead(BaseModel):
    id: int
    name: str
    event_date: str
    form_url: str | None
    is_public_current: bool


class WorkspaceAssignmentRead(BaseModel):
    id: int
    musician_id: int
    musician_name: str
    is_locked: bool
    # Motivo in una riga se l'ha scelta l'algoritmo (01 §4, "perché").
    reason: str | None = None


class WorkspaceCandidateRead(BaseModel):
    musician_id: int
    musician_name: str


class WorkspaceExtraCandidateRead(BaseModel):
    musician_id: int
    musician_name: str
    load: int
    family_average_load: float
    load_delta: float
    warning: bool


class WorkspaceExtraGroupRead(BaseModel):
    load_delta: float
    candidates: list[WorkspaceExtraCandidateRead]


class WorkspaceExtraSuggestionRead(BaseModel):
    slot_id: int
    groups: list[WorkspaceExtraGroupRead]


class WorkspaceSlotRead(BaseModel):
    id: int
    display_name: str
    family: str
    is_vocal: bool
    is_required: bool
    admin_notes: str
    position: int
    assignment: WorkspaceAssignmentRead | None
    candidates: list[WorkspaceCandidateRead]
    extra_suggestions: list[WorkspaceExtraGroupRead]


class WorkspaceFanRead(BaseModel):
    """Chi ha segnato «Ci tengo» su un brano."""

    musician_id: int
    musician_name: str


class WorkspaceVoterNoteRead(BaseModel):
    """Nota personale lasciata su un brano: solo per l'admin."""

    musician_id: int
    musician_name: str
    text: str


class WorkspaceMusicianNoteRead(BaseModel):
    song_id: int
    song_title: str
    text: str


class WorkspaceSongRead(BaseModel):
    id: int
    title: str
    position: int
    status: Literal["complete", "almost_complete", "incomplete", "hidden"]
    missing_voice: bool
    is_admin_validated: bool
    tonality: str | None
    public_notes: str
    admin_notes: str
    missing_required_slots: int
    required_slots: int
    covered_required_slots: int
    fans: list[WorkspaceFanRead]
    voter_notes: list[WorkspaceVoterNoteRead]
    slots: list[WorkspaceSlotRead]


class WorkspaceCriticalOptionRead(BaseModel):
    slot_id: int
    slot_name: str
    song_id: int
    song_title: str
    assigned_musician_id: int | None
    assigned_musician_name: str | None
    is_locked: bool


class WorkspaceMusicianRead(BaseModel):
    id: int
    full_name: str
    short_name: str | None
    email: str | None
    declared_instruments_raw: str
    admin_notes: str
    max_songs: int | None
    suggested_song_limit: int | None
    is_organizer: bool
    load: int
    applications: int
    fill: float
    family_applications: dict[str, int]
    family_loads: dict[str, int]
    main_family: str | None
    is_critical: bool
    critical_kind: Literal["NO_SONGS", "BELOW_FLOOR"] | None
    is_below_family_average: bool
    is_high_load: bool
    general_comment: str
    favorite_songs: list[str]
    song_notes: list[WorkspaceMusicianNoteRead]


class WorkspaceSongSummaryRead(BaseModel):
    total: int
    complete: int
    complete_percentage: float
    almost_complete: int
    missing_one: int
    missing_two: int
    without_voice: int
    incomplete: int
    hidden: int
    published_snapshots: int


class WorkspaceMusicianSummaryRead(BaseModel):
    total: int
    with_assignments: int
    without_assignments: int
    with_one_song: int
    critical: int
    below_family_average: int
    high_load: int


class WorkspaceFamilyAnalyticsRead(BaseModel):
    family: str
    average_load: float
    musician_count: int
    load_distribution: dict[int, int]


class WorkspaceSlotDecisionRead(BaseModel):
    slot_id: int
    kind: Literal["TIE", "DOUBLE_ROLE"]
    candidates: list[int]


class WorkspaceCriticalRead(BaseModel):
    musician_id: int
    kind: Literal["NO_SONGS", "BELOW_FLOOR"]
    options: list[WorkspaceCriticalOptionRead]


class WorkspaceProposalSlotRead(BaseModel):
    id: int
    display_name: str
    family: str
    candidates: list[str]


class WorkspaceProposalRead(BaseModel):
    """Canzone proposta da un utente, in attesa di decisione (06 §11.3)."""

    id: int
    title: str
    link: str | None
    public_notes: str
    proposed_by: str | None
    created_at: datetime
    fans: list[WorkspaceFanRead]
    voter_notes: list[WorkspaceVoterNoteRead]
    slots: list[WorkspaceProposalSlotRead]


class WorkspaceRead(BaseModel):
    confettura: WorkspaceConfetturaRead
    songs: list[WorkspaceSongRead]
    musicians: list[WorkspaceMusicianRead]
    song_summary: WorkspaceSongSummaryRead
    musician_summary: WorkspaceMusicianSummaryRead
    family_analytics: list[WorkspaceFamilyAnalyticsRead]
    slots_to_decide: list[WorkspaceSlotDecisionRead]
    critical: list[WorkspaceCriticalRead]
    extra_suggestions: list[WorkspaceExtraSuggestionRead]
    proposals: list[WorkspaceProposalRead]
