"""Build the admin workspace and calculate all derived state (ANA-1–ANA-5, EXT-1–EXT-3)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC
from statistics import mean

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.domain import PROPOSAL_PENDING

from app.models import (
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    FavoriteSong,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
    official_song,
)
from app.schemas.workspace import (
    WorkspaceAssignmentRead,
    WorkspaceCandidateRead,
    WorkspaceConfetturaRead,
    WorkspaceCriticalOptionRead,
    WorkspaceCriticalRead,
    WorkspaceExtraCandidateRead,
    WorkspaceExtraGroupRead,
    WorkspaceExtraSuggestionRead,
    WorkspaceFamilyAnalyticsRead,
    WorkspaceFanRead,
    WorkspaceMusicianNoteRead,
    WorkspaceMusicianRead,
    WorkspaceMusicianSummaryRead,
    WorkspaceProposalRead,
    WorkspaceProposalSlotRead,
    WorkspaceRead,
    WorkspaceSlotDecisionRead,
    WorkspaceSlotRead,
    WorkspaceSongRead,
    WorkspaceSongSummaryRead,
    WorkspaceVoterNoteRead,
)
from app.services.algorithm import run_algorithm
from app.services.algorithm_run import load_algorithm_data

FLOOR = 3


@dataclass(frozen=True)
class _VoterWishes:
    """«Ci tengo» e note degli utenti, per brano e per musicista."""

    fans: dict[int, list[WorkspaceFanRead]]
    notes: dict[int, list[WorkspaceVoterNoteRead]]
    musician_favorites: dict[int, list[str]]
    musician_notes: dict[int, list[WorkspaceMusicianNoteRead]]


def _voter_wishes(db: Session, confettura_id: int) -> _VoterWishes:
    wishes = _VoterWishes(
        defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    )
    for song_id, title, musician_id, name in db.execute(
        select(Song.id, Song.title, Musician.id, Musician.full_name)
        .join(FavoriteSong, FavoriteSong.song_id == Song.id)
        .join(Musician, Musician.id == FavoriteSong.musician_id)
        .where(Song.confettura_id == confettura_id)
        .order_by(Song.position, Song.id, FavoriteSong.id)
    ):
        wishes.fans[song_id].append(
            WorkspaceFanRead(musician_id=musician_id, musician_name=name)
        )
        wishes.musician_favorites[musician_id].append(title)
    for song_id, title, musician_id, name, text in db.execute(
        select(
            Song.id,
            Song.title,
            Musician.id,
            Musician.full_name,
            ApplicationComment.text,
        )
        .join(ApplicationComment, ApplicationComment.song_id == Song.id)
        .join(Musician, Musician.id == ApplicationComment.musician_id)
        .where(Song.confettura_id == confettura_id)
        .order_by(Song.position, Song.id, ApplicationComment.id)
    ):
        if not text.strip():
            continue
        wishes.notes[song_id].append(
            WorkspaceVoterNoteRead(
                musician_id=musician_id, musician_name=name, text=text
            )
        )
        wishes.musician_notes[musician_id].append(
            WorkspaceMusicianNoteRead(song_id=song_id, song_title=title, text=text)
        )
    return wishes


@dataclass(frozen=True)
class _SongStats:
    status: str
    missing_slots: tuple[InstrumentSlot, ...]
    required_slots: int
    covered_required_slots: int


def _song_stats(
    song: Song,
    slots: list[InstrumentSlot],
    assignments: dict[int, Assignment],
) -> _SongStats:
    """Calcola completezza e regola quasi-completo del brano (MUS-6, MUS-7)."""
    required_slots = [slot for slot in slots if slot.is_required]
    missing = tuple(slot for slot in required_slots if slot.id not in assignments)
    if song.is_hidden:
        status = "hidden"
    elif not missing:
        status = "complete"
    elif song.almost_rule == "auto" and (
        (len(missing) == 1 and not missing[0].is_vocal)
        or (
            len(missing) == 2
            and {slot.family.casefold() for slot in missing} == {"basso", "batteria"}
        )
    ):
        status = "almost_complete"
    else:
        status = "incomplete"
    return _SongStats(
        status=status,
        missing_slots=missing,
        required_slots=len(required_slots),
        covered_required_slots=len(required_slots) - len(missing),
    )


def _suggestion_groups(
    target_slot: InstrumentSlot,
    song: Song,
    musicians: dict[int, Musician],
    slots_by_id: dict[int, InstrumentSlot],
    songs_by_id: dict[int, Song],
    applications_by_slot: dict[int, list[int]],
    assignments: dict[int, Assignment],
    musician_loads: dict[int, int],
    family_averages: dict[str, float],
) -> list[WorkspaceExtraGroupRead]:
    """Classifica le proposte extra senza assegnare né salvare nulla (EXT-1–EXT-3)."""
    family_key = target_slot.family.casefold()
    family_average = family_averages.get(family_key, 0.0)
    candidates: dict[int, Musician] = {}
    assigned_nonvocal = {
        assignment.musician_id
        for slot_id, assignment in assignments.items()
        if slots_by_id[slot_id].song_id == song.id and not slots_by_id[slot_id].is_vocal
    }

    for slot_id, musician_ids in applications_by_slot.items():
        source_slot = slots_by_id[slot_id]
        if (
            source_slot.family.casefold() != family_key
            or source_slot.song_id == song.id
            or songs_by_id[source_slot.song_id].is_hidden
        ):
            continue
        for musician_id in musician_ids:
            musician = musicians[musician_id]
            if target_slot.id in assignments or (
                not target_slot.is_vocal and musician_id in assigned_nonvocal
            ):
                continue
            candidates[musician_id] = musician

    # 01 §6: senza affidabilità si ordina solo per carico rispetto alla media.
    grouped: dict[float, list[WorkspaceExtraCandidateRead]] = defaultdict(list)
    for musician_id, musician in candidates.items():
        load = musician_loads[musician_id]
        delta = load - family_average
        warning = load > family_average or (
            musician.suggested_song_limit is not None
            and load > musician.suggested_song_limit
        )
        grouped[delta].append(
            WorkspaceExtraCandidateRead(
                musician_id=musician_id,
                musician_name=musician.full_name,
                load=load,
                family_average_load=family_average,
                load_delta=delta,
                warning=warning,
            )
        )

    return [
        WorkspaceExtraGroupRead(
            load_delta=delta,
            candidates=sorted(
                grouped[delta],
                key=lambda candidate: (
                    candidate.musician_name.casefold(),
                    candidate.musician_name,
                ),
            ),
        )
        for delta in sorted(grouped)
    ]


def get_workspace(db: Session, confettura_id: int) -> WorkspaceRead:
    """Carica il workspace completo e ricalcola gli indicatori senza persisterli."""
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise LookupError("Confettura non trovata.")

    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id, official_song())
            .order_by(Song.position, Song.id)
        )
    )
    songs_by_id = {song.id: song for song in songs}
    song_ids = [song.id for song in songs]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(
                    InstrumentSlot.song_id, InstrumentSlot.position, InstrumentSlot.id
                )
            )
        )
        if song_ids
        else []
    )
    musicians = list(
        db.scalars(
            select(Musician)
            .where(Musician.confettura_id == confettura_id)
            .order_by(Musician.id)
        )
    )
    wishes = _voter_wishes(db, confettura_id)
    slot_ids = [slot.id for slot in slots]
    application_rows = (
        list(
            db.execute(
                select(Application.musician_id, Application.instrument_slot_id)
                .where(Application.instrument_slot_id.in_(slot_ids))
                .order_by(Application.instrument_slot_id, Application.musician_id)
            )
        )
        if slot_ids
        else []
    )
    assignment_rows = (
        list(
            db.execute(
                select(
                    Assignment.id,
                    Assignment.instrument_slot_id,
                    Assignment.musician_id,
                    Assignment.is_locked,
                    Assignment.reason,
                )
                .join(
                    InstrumentSlot, InstrumentSlot.id == Assignment.instrument_slot_id
                )
                .join(Song, Song.id == InstrumentSlot.song_id)
                .where(Song.confettura_id == confettura_id)
                .order_by(Assignment.instrument_slot_id)
            )
        )
        if song_ids
        else []
    )
    published_count = (
        db.scalar(
            select(func.count(PublishedSnapshot.id)).where(
                PublishedSnapshot.confettura_id == confettura_id
            )
        )
        or 0
    )

    musicians_by_id = {musician.id: musician for musician in musicians}
    slots_by_id = {slot.id: slot for slot in slots}
    slots_by_song: dict[int, list[InstrumentSlot]] = {song.id: [] for song in songs}
    for slot in slots:
        slots_by_song[slot.song_id].append(slot)
    applications_by_slot: dict[int, list[int]] = {slot.id: [] for slot in slots}
    musician_application_slots: dict[int, list[int]] = {
        musician.id: [] for musician in musicians
    }
    for musician_id, slot_id in application_rows:
        if musician_id not in musicians_by_id or slot_id not in slots_by_id:
            raise ValueError("Una candidatura non appartiene alla Confettura.")
        applications_by_slot[slot_id].append(musician_id)
        musician_application_slots[musician_id].append(slot_id)
    assignments = {
        slot_id: Assignment(
            id=assignment_id,
            instrument_slot_id=slot_id,
            musician_id=musician_id,
            is_locked=is_locked,
            reason=reason,
        )
        for assignment_id, slot_id, musician_id, is_locked, reason in assignment_rows
    }
    if any(
        musician_id not in musicians_by_id
        for _assignment_id, _slot_id, musician_id, _is_locked, _reason in assignment_rows
    ):
        raise ValueError("Un'assegnazione non appartiene alla Confettura.")

    song_stats = {
        song.id: _song_stats(song, slots_by_song[song.id], assignments)
        for song in songs
    }

    family_display_names: dict[str, str] = {}
    musician_family_application_counts: dict[int, Counter[str]] = {
        musician.id: Counter() for musician in musicians
    }
    musician_family_song_ids: dict[int, dict[str, set[int]]] = {
        musician.id: defaultdict(set) for musician in musicians
    }
    musician_song_applications: dict[int, set[int]] = {
        musician.id: set() for musician in musicians
    }
    musician_song_loads: dict[int, set[int]] = {
        musician.id: set() for musician in musicians
    }
    musician_family_loads: dict[int, dict[str, set[int]]] = {
        musician.id: defaultdict(set) for musician in musicians
    }

    for musician_id, slot_ids_for_musician in musician_application_slots.items():
        for slot_id in slot_ids_for_musician:
            slot = slots_by_id[slot_id]
            song = songs_by_id[slot.song_id]
            if song.is_hidden:
                continue
            key = slot.family.casefold()
            family_display_names.setdefault(key, slot.family)
            musician_family_application_counts[musician_id][key] += 1
            musician_family_song_ids[musician_id][key].add(song.id)
            musician_song_applications[musician_id].add(song.id)

    for slot_id, assignment in assignments.items():
        slot = slots_by_id[slot_id]
        song = songs_by_id[slot.song_id]
        if song.is_hidden:
            continue
        musician_song_loads[assignment.musician_id].add(song.id)
        key = slot.family.casefold()
        musician_family_loads[assignment.musician_id][key].add(song.id)

    loads = {
        musician_id: len(song_ids_for_musician)
        for musician_id, song_ids_for_musician in musician_song_loads.items()
    }
    application_counts = {
        musician_id: len(song_ids_for_musician)
        for musician_id, song_ids_for_musician in musician_song_applications.items()
    }

    family_averages: dict[str, float] = {}
    family_members: dict[str, list[int]] = defaultdict(list)
    for key in family_display_names:
        member_ids = [
            musician_id
            for musician_id, families in musician_family_application_counts.items()
            if families[key] > 0 and not musicians_by_id[musician_id].is_organizer
        ]
        family_members[key] = member_ids
        family_averages[key] = (
            mean(loads[musician_id] for musician_id in member_ids)
            if member_ids
            else 0.0
        )

    musician_reads: list[WorkspaceMusicianRead] = []
    critical_reads: list[WorkspaceCriticalRead] = []
    for musician in musicians:
        musician_id = musician.id
        load = loads[musician_id]
        app_count = application_counts[musician_id]
        fill = load / app_count if app_count else 0.0
        family_counts = musician_family_application_counts[musician_id]
        main_family_key = (
            sorted(
                family_counts,
                key=lambda key: (-family_counts[key], key),
            )[0]
            if family_counts
            else None
        )
        family_averages_for_musician = [
            family_averages[key]
            for key in musician_family_song_ids[musician_id]
            if key in family_averages
        ]
        below_family_average = (
            not musician.is_organizer
            and bool(family_averages_for_musician)
            and load < min(family_averages_for_musician)
        )
        if musician.is_organizer:
            high_load = False
        elif musician.suggested_song_limit is not None:
            high_load = load > musician.suggested_song_limit
        elif main_family_key is not None:
            high_load = load > 1.5 * family_averages.get(main_family_key, 0.0) + 1
        else:
            high_load = False
        critical_kind = None
        if not musician.is_organizer and app_count and load == 0:
            critical_kind = "NO_SONGS"
        elif not musician.is_organizer and app_count and load < min(app_count, FLOOR):
            critical_kind = "BELOW_FLOOR"

        musician_reads.append(
            WorkspaceMusicianRead(
                id=musician_id,
                full_name=musician.full_name,
                short_name=musician.short_name,
                email=musician.email,
                declared_instruments_raw=musician.declared_instruments_raw,
                admin_notes=musician.admin_notes,
                max_songs=musician.max_songs,
                suggested_song_limit=musician.suggested_song_limit,
                is_organizer=musician.is_organizer,
                load=load,
                applications=app_count,
                fill=fill,
                family_applications={
                    family_display_names[key]: count
                    for key, count in family_counts.items()
                },
                family_loads={
                    family_display_names[key]: len(song_ids_for_family)
                    for key, song_ids_for_family in musician_family_loads[
                        musician_id
                    ].items()
                    if key in family_display_names
                },
                main_family=(
                    family_display_names[main_family_key]
                    if main_family_key is not None
                    else None
                ),
                is_critical=critical_kind is not None,
                critical_kind=critical_kind,
                is_below_family_average=below_family_average,
                is_high_load=high_load,
                general_comment=musician.general_comment,
                favorite_songs=wishes.musician_favorites[musician_id],
                song_notes=wishes.musician_notes[musician_id],
            )
        )

        if critical_kind is not None:
            options = []
            for slot_id in musician_application_slots[musician_id]:
                slot = slots_by_id[slot_id]
                song = songs_by_id[slot.song_id]
                if song.is_hidden:
                    continue
                assignment = assignments.get(slot_id)
                assigned_musician = (
                    musicians_by_id[assignment.musician_id]
                    if assignment is not None
                    else None
                )
                options.append(
                    WorkspaceCriticalOptionRead(
                        slot_id=slot_id,
                        slot_name=slot.display_name,
                        song_id=song.id,
                        song_title=song.title,
                        assigned_musician_id=(
                            assigned_musician.id if assigned_musician else None
                        ),
                        assigned_musician_name=(
                            assigned_musician.full_name if assigned_musician else None
                        ),
                        is_locked=assignment.is_locked if assignment else False,
                    )
                )
            critical_reads.append(
                WorkspaceCriticalRead(
                    musician_id=musician_id,
                    kind=critical_kind,
                    options=options,
                )
            )

    family_analytics: list[WorkspaceFamilyAnalyticsRead] = []
    for key, display_name in family_display_names.items():
        distribution = Counter(
            loads[musician_id] for musician_id in family_members[key]
        )
        family_analytics.append(
            WorkspaceFamilyAnalyticsRead(
                family=display_name,
                average_load=family_averages[key],
                musician_count=len(family_members[key]),
                load_distribution=dict(sorted(distribution.items())),
            )
        )

    extra_by_slot: dict[int, list[WorkspaceExtraGroupRead]] = {}
    extra_suggestions: list[WorkspaceExtraSuggestionRead] = []
    for song in songs:
        if song.is_hidden:
            continue
        for slot in slots_by_song[song.id]:
            if slot.id in assignments:
                continue
            groups = _suggestion_groups(
                slot,
                song,
                musicians_by_id,
                slots_by_id,
                songs_by_id,
                applications_by_slot,
                assignments,
                loads,
                family_averages,
            )
            extra_by_slot[slot.id] = groups
            extra_suggestions.append(
                WorkspaceExtraSuggestionRead(slot_id=slot.id, groups=groups)
            )

    algorithm_result = run_algorithm(load_algorithm_data(db, confettura_id))
    slots_to_decide = [
        WorkspaceSlotDecisionRead(
            slot_id=int(decision.slot_id),
            kind=decision.kind,
            candidates=[int(musician_id) for musician_id in decision.candidates],
        )
        for decision in algorithm_result.slots_to_decide
    ]

    song_reads: list[WorkspaceSongRead] = []
    active_stats = [song_stats[song.id] for song in songs if not song.is_hidden]
    song_summary = WorkspaceSongSummaryRead(
        total=len(songs),
        complete=sum(stats.status == "complete" for stats in active_stats),
        complete_percentage=(
            sum(stats.status == "complete" for stats in active_stats)
            / len(active_stats)
            * 100
            if active_stats
            else 0.0
        ),
        almost_complete=sum(
            stats.status == "almost_complete" for stats in active_stats
        ),
        missing_one=sum(len(stats.missing_slots) == 1 for stats in active_stats),
        missing_two=sum(len(stats.missing_slots) == 2 for stats in active_stats),
        without_voice=sum(
            any(slot.is_vocal for slot in stats.missing_slots) for stats in active_stats
        ),
        incomplete=sum(stats.status == "incomplete" for stats in active_stats),
        hidden=sum(song.is_hidden for song in songs),
        published_snapshots=published_count,
    )
    for song in songs:
        stats = song_stats[song.id]
        slot_reads = []
        for slot in slots_by_song[song.id]:
            assignment = assignments.get(slot.id)
            assigned_musician = (
                musicians_by_id[assignment.musician_id] if assignment else None
            )
            candidates = [
                WorkspaceCandidateRead(
                    musician_id=musician_id,
                    musician_name=musicians_by_id[musician_id].full_name,
                )
                for musician_id in applications_by_slot[slot.id]
            ]
            slot_reads.append(
                WorkspaceSlotRead(
                    id=slot.id,
                    display_name=slot.display_name,
                    family=slot.family,
                    is_vocal=slot.is_vocal,
                    is_required=slot.is_required,
                    admin_notes=slot.admin_notes,
                    position=slot.position,
                    assignment=(
                        WorkspaceAssignmentRead(
                            id=assignment.id,
                            musician_id=assigned_musician.id,
                            musician_name=assigned_musician.full_name,
                            is_locked=assignment.is_locked,
                            reason=assignment.reason,
                        )
                        if assignment is not None and assigned_musician is not None
                        else None
                    ),
                    candidates=candidates,
                    extra_suggestions=extra_by_slot.get(slot.id, []),
                )
            )
        song_reads.append(
            WorkspaceSongRead(
                id=song.id,
                title=song.title,
                position=song.position,
                status=stats.status,
                missing_voice=any(slot.is_vocal for slot in stats.missing_slots),
                is_admin_validated=song.is_admin_validated,
                tonality=song.tonality,
                public_notes=song.public_notes,
                admin_notes=song.admin_notes,
                missing_required_slots=len(stats.missing_slots),
                required_slots=stats.required_slots,
                covered_required_slots=stats.covered_required_slots,
                fans=wishes.fans[song.id],
                voter_notes=wishes.notes[song.id],
                slots=slot_reads,
            )
        )

    non_organizer_musicians = [
        musician for musician in musician_reads if not musician.is_organizer
    ]
    musician_summary = WorkspaceMusicianSummaryRead(
        total=len(non_organizer_musicians),
        with_assignments=sum(musician.load > 0 for musician in non_organizer_musicians),
        without_assignments=sum(
            musician.load == 0 for musician in non_organizer_musicians
        ),
        with_one_song=sum(musician.load == 1 for musician in non_organizer_musicians),
        critical=sum(musician.is_critical for musician in non_organizer_musicians),
        below_family_average=sum(
            musician.is_below_family_average for musician in non_organizer_musicians
        ),
        high_load=sum(musician.is_high_load for musician in non_organizer_musicians),
    )

    return WorkspaceRead(
        confettura=WorkspaceConfetturaRead(
            id=confettura.id,
            name=confettura.name,
            event_date=confettura.event_date.isoformat(),
            form_url=confettura.form_url,
            is_public_current=confettura.is_public_current,
        ),
        songs=song_reads,
        musicians=musician_reads,
        song_summary=song_summary,
        musician_summary=musician_summary,
        family_analytics=family_analytics,
        slots_to_decide=slots_to_decide,
        critical=critical_reads,
        extra_suggestions=extra_suggestions,
        proposals=_pending_proposals(db, confettura_id, wishes),
    )


def _pending_proposals(
    db: Session, confettura_id: int, wishes: _VoterWishes
) -> list[WorkspaceProposalRead]:
    songs = list(
        db.scalars(
            select(Song)
            .where(
                Song.confettura_id == confettura_id,
                Song.proposal_status == PROPOSAL_PENDING,
            )
            .order_by(Song.created_at, Song.id)
        )
    )
    if not songs:
        return []
    slots = list(
        db.scalars(
            select(InstrumentSlot)
            .where(InstrumentSlot.song_id.in_([song.id for song in songs]))
            .order_by(InstrumentSlot.position, InstrumentSlot.id)
        )
    )
    names = dict(
        db.execute(
            select(Musician.id, Musician.full_name).where(
                Musician.confettura_id == confettura_id
            )
        ).all()
    )
    candidates: dict[int, list[str]] = defaultdict(list)
    if slots:
        for slot_id, musician_id in db.execute(
            select(Application.instrument_slot_id, Application.musician_id).where(
                Application.instrument_slot_id.in_([slot.id for slot in slots])
            )
        ):
            candidates[slot_id].append(names[musician_id])
    slots_by_song: dict[int, list[WorkspaceProposalSlotRead]] = defaultdict(list)
    for slot in slots:
        slots_by_song[slot.song_id].append(
            WorkspaceProposalSlotRead(
                id=slot.id,
                display_name=slot.display_name,
                family=slot.family,
                candidates=sorted(candidates[slot.id], key=str.casefold),
            )
        )
    return [
        WorkspaceProposalRead(
            id=song.id,
            title=song.title,
            link=song.link,
            public_notes=song.public_notes,
            proposed_by=names.get(song.proposed_by_musician_id or 0),
            # SQLite restituisce l'ora UTC senza fuso: la rendo esplicita.
            created_at=(
                song.created_at.replace(tzinfo=UTC)
                if song.created_at.tzinfo is None
                else song.created_at
            ),
            fans=wishes.fans[song.id],
            voter_notes=wishes.notes[song.id],
            slots=slots_by_song[song.id],
        )
        for song in songs
    ]
