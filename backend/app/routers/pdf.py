"""PDF download endpoint backed exclusively by published snapshots (PDF-1)."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.pdf import (
    PdfStyle,
    generate_latest_snapshot_pdf,
    pdf_content_disposition,
)

router = APIRouter(prefix="/api/confetture", tags=["pdf"])


@router.get("/{confettura_id}/pdf", response_class=Response)
def download_confettura_pdf(
    confettura_id: int,
    musician_id: int | None = Query(default=None, gt=0),
    pdf_style: PdfStyle = Query(default="bw", alias="style"),
    db: Session = Depends(get_db),
) -> Response:
    try:
        content, filename = generate_latest_snapshot_pdf(
            db,
            confettura_id,
            musician_id,
            pdf_style,
        )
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
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": pdf_content_disposition(filename)},
    )
