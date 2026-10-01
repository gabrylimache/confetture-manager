"""Admin workspace endpoint."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.workspace import WorkspaceRead
from app.services.workspace import get_workspace

router = APIRouter(prefix="/api/confetture", tags=["workspace"])


@router.get("/{confettura_id}/workspace", response_model=WorkspaceRead)
def read_confettura_workspace(
    confettura_id: int,
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    """Restituisce scaletta e stato derivato corrente per l'admin."""
    try:
        return get_workspace(db, confettura_id)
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
