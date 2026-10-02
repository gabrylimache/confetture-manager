"""Admin editing endpoints used by the workspace page."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.workspace_mutations import (
    WorkspaceApplicationCreate,
    WorkspaceApplicationRead,
    WorkspaceAddedSlotRead,
    WorkspaceAssignmentCreate,
    WorkspaceAssignmentMove,
    WorkspaceAssignmentMutationRead,
    WorkspaceBulkLockRead,
    WorkspaceMutationRead,
    WorkspaceSongOrderUpdate,
    WorkspaceSlotCreate,
    WorkspaceSlotUpdate,
    WorkspaceSongUpdate,
)
from app.services.workspace_mutations import (
    add_application,
    add_song_slot,
    assign_candidate,
    lock_complete_song_assignments,
    move_assignment,
    reorder_songs,
    set_assignment_locked,
    update_slot,
    update_song,
)

router = APIRouter(tags=["workspace-edits"])


def _translate_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(error),
    )


@router.patch("/api/songs/{song_id}", response_model=WorkspaceMutationRead)
def patch_song(
    song_id: int,
    payload: WorkspaceSongUpdate,
    db: Session = Depends(get_db),
) -> WorkspaceMutationRead:
    try:
        changed = update_song(db, song_id, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    return WorkspaceMutationRead(changed=changed)


@router.post(
    "/api/applications",
    response_model=WorkspaceApplicationRead,
    status_code=status.HTTP_201_CREATED,
)
def post_application(
    payload: WorkspaceApplicationCreate,
    db: Session = Depends(get_db),
) -> WorkspaceApplicationRead:
    try:
        application = add_application(db, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    except ValueError as error:
        raise _translate_error(error) from error
    except IntegrityError as error:
        db.rollback()
        raise _translate_error(
            ValueError("Il musicista è già candidato per questo slot.")
        ) from error
    return WorkspaceApplicationRead(
        id=application.id,
        musician_id=application.musician_id,
        instrument_slot_id=application.instrument_slot_id,
        source=application.source,
    )


@router.patch(
    "/api/confetture/{confettura_id}/songs/order",
    response_model=WorkspaceMutationRead,
)
def patch_song_order(
    confettura_id: int,
    payload: WorkspaceSongOrderUpdate,
    db: Session = Depends(get_db),
) -> WorkspaceMutationRead:
    try:
        changed = reorder_songs(db, confettura_id, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    except ValueError as error:
        raise _translate_error(error) from error
    return WorkspaceMutationRead(changed=changed)


@router.post(
    "/api/confetture/{confettura_id}/assignments/lock-complete",
    response_model=WorkspaceBulkLockRead,
)
def post_lock_complete_assignments(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> WorkspaceBulkLockRead:
    try:
        locked_count = lock_complete_song_assignments(db, confettura_id)
    except LookupError as error:
        raise _translate_error(error) from error
    return WorkspaceBulkLockRead(locked_count=locked_count)


@router.post(
    "/api/songs/{song_id}/slots",
    response_model=WorkspaceAddedSlotRead,
    status_code=status.HTTP_201_CREATED,
)
def post_song_slot(
    song_id: int,
    payload: WorkspaceSlotCreate,
    db: Session = Depends(get_db),
) -> WorkspaceAddedSlotRead:
    try:
        slot = add_song_slot(db, song_id, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    except IntegrityError as error:
        db.rollback()
        raise _translate_error(ValueError("Lo slot non può essere aggiunto.")) from error
    return WorkspaceAddedSlotRead(
        id=slot.id,
        display_name=slot.display_name,
        family=slot.family,
        is_vocal=slot.is_vocal,
        is_required=slot.is_required,
        position=slot.position,
    )


@router.patch("/api/slots/{slot_id}", response_model=WorkspaceMutationRead)
def patch_slot(
    slot_id: int,
    payload: WorkspaceSlotUpdate,
    db: Session = Depends(get_db),
) -> WorkspaceMutationRead:
    try:
        changed = update_slot(db, slot_id, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    return WorkspaceMutationRead(changed=changed)


@router.post(
    "/api/assignments",
    response_model=WorkspaceAssignmentMutationRead,
    status_code=status.HTTP_201_CREATED,
)
def post_assignment(
    payload: WorkspaceAssignmentCreate,
    db: Session = Depends(get_db),
) -> WorkspaceAssignmentMutationRead:
    try:
        assignment = assign_candidate(db, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    except ValueError as error:
        raise _translate_error(error) from error
    except IntegrityError as error:
        db.rollback()
        raise _translate_error(
            ValueError("L'assegnazione non può essere salvata.")
        ) from error
    return WorkspaceAssignmentMutationRead(
        id=assignment.id,
        instrument_slot_id=assignment.instrument_slot_id,
        musician_id=assignment.musician_id,
        is_locked=assignment.is_locked,
    )


@router.post(
    "/api/assignments/move",
    response_model=WorkspaceMutationRead,
)
def post_assignment_move(
    payload: WorkspaceAssignmentMove,
    db: Session = Depends(get_db),
) -> WorkspaceMutationRead:
    try:
        changed = move_assignment(db, payload)
    except LookupError as error:
        raise _translate_error(error) from error
    except ValueError as error:
        raise _translate_error(error) from error
    except IntegrityError as error:
        db.rollback()
        raise _translate_error(
            ValueError("L'assegnazione non può essere spostata.")
        ) from error
    return WorkspaceMutationRead(changed=changed)


@router.post(
    "/api/assignments/{assignment_id}/lock",
    response_model=WorkspaceAssignmentMutationRead,
)
def post_assignment_lock(
    assignment_id: int,
    db: Session = Depends(get_db),
) -> WorkspaceAssignmentMutationRead:
    return _set_assignment_lock(db, assignment_id, locked=True)


@router.post(
    "/api/assignments/{assignment_id}/unlock",
    response_model=WorkspaceAssignmentMutationRead,
)
def post_assignment_unlock(
    assignment_id: int,
    db: Session = Depends(get_db),
) -> WorkspaceAssignmentMutationRead:
    return _set_assignment_lock(db, assignment_id, locked=False)


def _set_assignment_lock(
    db: Session, assignment_id: int, *, locked: bool
) -> WorkspaceAssignmentMutationRead:
    try:
        assignment = set_assignment_locked(db, assignment_id, locked=locked)
    except LookupError as error:
        raise _translate_error(error) from error
    except IntegrityError as error:
        db.rollback()
        raise _translate_error(
            ValueError("Lo stato di blocco non può essere aggiornato.")
        ) from error
    return WorkspaceAssignmentMutationRead(
        id=assignment.id,
        instrument_slot_id=assignment.instrument_slot_id,
        musician_id=assignment.musician_id,
        is_locked=assignment.is_locked,
    )
