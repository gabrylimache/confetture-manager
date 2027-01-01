"""Assignment algorithm application endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.algorithm import (
    AlgorithmAssignmentRead,
    AlgorithmCriticalOptionRead,
    AlgorithmCriticalRead,
    AlgorithmRunRead,
    AlgorithmSlotDecisionRead,
    AlgorithmUndoAssignmentRead,
    AlgorithmUndoRead,
)
from app.services.algorithm import AlgorithmResult
from app.services.algorithm_run import (
    resolve_ties_for_confettura,
    run_algorithm_for_confettura,
    undo_last_operation,
)

router = APIRouter(prefix="/api/confetture", tags=["algorithm"])


def _serialize_result(result: AlgorithmResult) -> AlgorithmRunRead:
    """Traduce gli identificatori interni nel riepilogo API."""
    return AlgorithmRunRead(
        assignments=[
            AlgorithmAssignmentRead(
                slot_id=int(slot_id),
                musician_id=int(musician_id),
            )
            for slot_id, musician_id in result.assignments
        ],
        slots_to_decide=[
            AlgorithmSlotDecisionRead(
                slot_id=int(decision.slot_id),
                kind=decision.kind,
                candidates=[int(musician_id) for musician_id in decision.candidates],
            )
            for decision in result.slots_to_decide
        ],
        critical=[
            AlgorithmCriticalRead(
                musician_id=int(issue.musician_id),
                kind=issue.kind,
                options=[
                    AlgorithmCriticalOptionRead(
                        slot_id=int(option.slot_id),
                        assigned_musician_id=(
                            int(option.assigned_musician_id)
                            if option.assigned_musician_id is not None
                            else None
                        ),
                        locked=option.locked,
                    )
                    for option in issue.options
                ],
            )
            for issue in result.critical
        ],
        changed_count=result.changed_count,
        resolved_ties_count=result.resolved_ties_count,
    )


@router.post(
    "/{confettura_id}/algorithm/run",
    response_model=AlgorithmRunRead,
)
def run_confettura_algorithm(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> AlgorithmRunRead:
    """Esegue l'algoritmo e salva una nuova proposta con possibilità di Undo."""
    try:
        result = run_algorithm_for_confettura(db, confettura_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La proposta non può essere salvata per un conflitto di assegnazione.",
        ) from error
    return _serialize_result(result)


@router.post(
    "/{confettura_id}/algorithm/resolve-ties",
    response_model=AlgorithmRunRead,
)
def resolve_confettura_ties(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> AlgorithmRunRead:
    """Risolvi esplicitamente i pareggi per nome completo (D-03)."""
    try:
        result = resolve_ties_for_confettura(db, confettura_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="I pareggi risolti non possono essere salvati.",
        ) from error
    return _serialize_result(result)


@router.post(
    "/{confettura_id}/undo",
    response_model=AlgorithmUndoRead,
)
def undo_confettura_operation(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> AlgorithmUndoRead:
    """Ripristina lo stato precedente all'ultima operazione annullabile (A16)."""
    try:
        result = undo_last_operation(db, confettura_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lo stato precedente non può essere ripristinato.",
        ) from error
    return AlgorithmUndoRead(
        restored=True,
        action_type=result.action_type,
        description=result.description,
        assignments=[
            AlgorithmUndoAssignmentRead(
                slot_id=int(assignment.slot_id),
                musician_id=int(assignment.musician_id),
                is_locked=assignment.locked,
            )
            for assignment in result.assignments
        ],
    )
