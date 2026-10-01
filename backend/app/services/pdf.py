"""Generate printable PDFs from published snapshots only (PDF-1–PDF-7)."""

from datetime import timezone
import re
from io import BytesIO
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Confettura, Musician, PublishedSnapshot
from app.schemas.publishing import (
    PublishedSnapshotContentRead,
    PublishedSnapshotSongRead,
    PublishedSnapshotSlotRead,
)

_FONT_DIRECTORY = Path(reportlab.__file__).parent / "fonts"
_FONT_REGULAR = "ConfettureVera"
_FONT_ITALIC = "ConfettureVeraItalic"
_FONT_BOLD = "ConfettureVeraBold"
_FONT_BOLD_ITALIC = "ConfettureVeraBoldItalic"
_FONTS_REGISTERED = False


def _register_fonts() -> None:
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    pdfmetrics.registerFont(TTFont(_FONT_REGULAR, str(_FONT_DIRECTORY / "Vera.ttf")))
    pdfmetrics.registerFont(TTFont(_FONT_ITALIC, str(_FONT_DIRECTORY / "VeraIt.ttf")))
    pdfmetrics.registerFont(TTFont(_FONT_BOLD, str(_FONT_DIRECTORY / "VeraBd.ttf")))
    pdfmetrics.registerFont(
        TTFont(_FONT_BOLD_ITALIC, str(_FONT_DIRECTORY / "VeraBI.ttf"))
    )
    pdfmetrics.registerFontFamily(
        _FONT_REGULAR,
        normal=_FONT_REGULAR,
        bold=_FONT_BOLD,
        italic=_FONT_ITALIC,
        boldItalic=_FONT_BOLD_ITALIC,
    )
    _FONTS_REGISTERED = True


def _safe_filename_part(value: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip().rstrip(". ")
    return safe or "Confettura"


def _filename(
    snapshot: PublishedSnapshot,
    content: PublishedSnapshotContentRead,
    musician_name: str | None,
) -> str:
    publication_label = "Provvisoria" if snapshot.kind == "provisional" else "Ufficiale"
    parts = [
        "Scaletta",
        publication_label,
        "Confetture",
        _safe_filename_part(content.confettura_name),
    ]
    if musician_name is not None:
        parts.append(_safe_filename_part(musician_name))
    return "_".join(parts) + ".pdf"


def _abbreviate_name(name: str) -> str:
    tokens = name.split()
    if len(tokens) < 2:
        return name
    return f"{tokens[0][0]}. {' '.join(tokens[1:])}"


def _fit_name(slot: PublishedSnapshotSlotRead, available_width: float) -> str | None:
    name = slot.assignee
    if name is None:
        return None
    if pdfmetrics.stringWidth(name, _FONT_REGULAR, 9) <= available_width:
        return name
    short_name = slot.assignee_short_name or _abbreviate_name(name)
    return short_name


def _songs_for_musician(
    content: PublishedSnapshotContentRead, musician_id: int
) -> list[tuple[PublishedSnapshotSongRead, list[PublishedSnapshotSlotRead]]]:
    selected = []
    for song in content.songs:
        slots = [
            slot
            for slot in song.slots
            if slot.assignee_id == musician_id and slot.state in ("locked", "tentative")
        ]
        if slots:
            selected.append((song, slots))
    return selected


def _escape_paragraph(value: str) -> str:
    return escape(value).replace("\n", "<br/>")


def _on_page(content: PublishedSnapshotContentRead, published_at: str):
    def draw(canvas: Canvas, document: SimpleDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont(_FONT_BOLD, 9)
        canvas.drawString(
            document.leftMargin,
            A4[1] - 13 * mm,
            content.confettura_name,
        )
        canvas.setFont(_FONT_REGULAR, 8)
        canvas.drawRightString(
            A4[0] - document.rightMargin,
            A4[1] - 13 * mm,
            content.event_date.strftime("%d/%m/%Y"),
        )
        canvas.setStrokeColor(colors.black)
        canvas.setLineWidth(0.4)
        canvas.line(
            document.leftMargin,
            A4[1] - 16 * mm,
            A4[0] - document.rightMargin,
            A4[1] - 16 * mm,
        )
        canvas.setFont(_FONT_REGULAR, 8)
        canvas.drawString(document.leftMargin, 11 * mm, f"Pubblicato: {published_at}")
        canvas.drawRightString(
            A4[0] - document.rightMargin,
            11 * mm,
            f"Pagina {document.page}",
        )
        canvas.restoreState()

    return draw


def _canvas_without_compression(*args: Any, **kwargs: Any) -> Canvas:
    kwargs["pageCompression"] = 0
    return Canvas(*args, **kwargs)


def _build_pdf(
    snapshot: PublishedSnapshot,
    content: PublishedSnapshotContentRead,
    musician_id: int | None,
    selected_musician_name: str | None = None,
) -> tuple[bytes, str]:
    _register_fonts()
    output = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "ConfettureTitle",
            parent=styles["Title"],
            fontName=_FONT_BOLD,
            fontSize=17,
            leading=21,
            alignment=TA_CENTER,
            textColor=colors.black,
            spaceAfter=4 * mm,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureSubtitle",
            parent=styles["Normal"],
            fontName=_FONT_REGULAR,
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            textColor=colors.black,
            spaceAfter=5 * mm,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureSong",
            parent=styles["Heading2"],
            fontName=_FONT_BOLD,
            fontSize=11,
            leading=14,
            textColor=colors.black,
            spaceBefore=4 * mm,
            spaceAfter=1.5 * mm,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureBody",
            parent=styles["BodyText"],
            fontName=_FONT_REGULAR,
            fontSize=9,
            leading=12,
            textColor=colors.black,
            spaceAfter=2 * mm,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureCell",
            parent=styles["BodyText"],
            fontName=_FONT_REGULAR,
            fontSize=9,
            leading=11,
            textColor=colors.black,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureCellItalic",
            parent=styles["ConfettureCell"],
            fontName=_FONT_ITALIC,
        )
    )
    styles.add(
        ParagraphStyle(
            "ConfettureHeaderCell",
            parent=styles["ConfettureCell"],
            fontName=_FONT_BOLD,
            textColor=colors.white,
        )
    )

    publication_label = "Provvisoria" if snapshot.kind == "provisional" else "Ufficiale"
    published_at = snapshot.published_at
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    published_at_label = published_at.astimezone(timezone.utc).strftime(
        "%d/%m/%Y %H:%M UTC"
    )
    personal_songs = (
        _songs_for_musician(content, musician_id) if musician_id is not None else None
    )
    personal_slots = (
        [slot for _song, slots in personal_songs for slot in slots]
        if personal_songs is not None
        else []
    )
    musician_name = (
        selected_musician_name
        if selected_musician_name is not None
        else personal_slots[0].assignee
        if personal_slots
        else None
    )
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=22 * mm,
        bottomMargin=20 * mm,
        title=f"Scaletta {publication_label} - {content.confettura_name}",
        author="Confetture Manager",
    )
    story: list[object] = [
        Paragraph(
            f"Scaletta {publication_label}",
            cast(ParagraphStyle, styles["ConfettureTitle"]),
        ),
        Paragraph(
            f"{_escape_paragraph(content.confettura_name)} · "
            f"{content.event_date.strftime('%d/%m/%Y')}",
            cast(ParagraphStyle, styles["ConfettureSubtitle"]),
        ),
        Paragraph(
            f"Pubblicazione del {published_at_label}",
            cast(ParagraphStyle, styles["ConfettureSubtitle"]),
        ),
    ]
    if musician_id is not None:
        if musician_name is None:
            raise LookupError("Il musicista non ha assegnazioni in questo snapshot.")
        story.append(
            Paragraph(
                f"PDF personale — {_escape_paragraph(musician_name)}",
                cast(ParagraphStyle, styles["ConfettureSong"]),
            )
        )

    songs_with_slots = (
        [(song, song.slots) for song in content.songs]
        if personal_songs is None
        else personal_songs
    )
    for song, song_slots in songs_with_slots:
        song_heading = f"{song.position + 1}. {_escape_paragraph(song.title)}"
        song_content: list[object] = [
            Paragraph(song_heading, cast(ParagraphStyle, styles["ConfettureSong"]))
        ]
        metadata = []
        if song.tonality:
            metadata.append(f"Tonalità: {_escape_paragraph(song.tonality)}")
        if song.public_notes:
            metadata.append(_escape_paragraph(song.public_notes))
        if metadata:
            song_content.append(
                Paragraph(
                    "<br/>".join(metadata),
                    cast(ParagraphStyle, styles["ConfettureBody"]),
                )
            )

        table_data = [
            [
                Paragraph(
                    "Strumento", cast(ParagraphStyle, styles["ConfettureHeaderCell"])
                ),
                Paragraph(
                    "Musicista", cast(ParagraphStyle, styles["ConfettureHeaderCell"])
                ),
                Paragraph(
                    "Stato", cast(ParagraphStyle, styles["ConfettureHeaderCell"])
                ),
            ]
        ]
        for slot in song_slots:
            name = _fit_name(slot, 195)
            name_text = _escape_paragraph(name) if name is not None else ""
            if slot.state == "tentative" and name is not None:
                name_text = f"<i>{name_text}*</i>"
                state_text = "Provvisorio *"
            elif slot.state == "locked":
                state_text = "Bloccato"
            else:
                state_text = "Da assegnare"
            table_data.append(
                [
                    Paragraph(
                        _escape_paragraph(slot.name),
                        cast(ParagraphStyle, styles["ConfettureCell"]),
                    ),
                    Paragraph(
                        name_text or "—",
                        cast(
                            ParagraphStyle,
                            styles[
                                "ConfettureCellItalic"
                                if slot.state == "tentative" and name is not None
                                else "ConfettureCell"
                            ],
                        ),
                    ),
                    Paragraph(
                        state_text,
                        cast(ParagraphStyle, styles["ConfettureCell"]),
                    ),
                ]
            )
        table = Table(
            table_data,
            colWidths=[190, 205, 92],
            repeatRows=1,
            hAlign="LEFT",
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.black),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.45, colors.black),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        song_content.extend([table, Spacer(1, 2 * mm)])
        story.append(KeepTogether(song_content))

    if musician_id is not None and not personal_slots:
        story.append(
            Paragraph(
                "Nessuna assegnazione per questo musicista nello snapshot.",
                cast(ParagraphStyle, styles["ConfettureBody"]),
            )
        )
    elif musician_id is None and not content.songs:
        story.append(
            Paragraph(
                "Lo snapshot non contiene brani visibili.",
                cast(ParagraphStyle, styles["ConfettureBody"]),
            )
        )

    document.build(
        story,
        onFirstPage=_on_page(content, published_at_label),
        onLaterPages=_on_page(content, published_at_label),
        canvasmaker=_canvas_without_compression,
    )
    return output.getvalue(), _filename(snapshot, content, musician_name)


def generate_latest_snapshot_pdf(
    db: Session,
    confettura_id: int,
    musician_id: int | None = None,
) -> tuple[bytes, str]:
    if db.get(Confettura, confettura_id) is None:
        raise LookupError("Confettura non trovata.")
    snapshot = db.scalar(
        select(PublishedSnapshot)
        .where(PublishedSnapshot.confettura_id == confettura_id)
        .order_by(PublishedSnapshot.published_at.desc(), PublishedSnapshot.id.desc())
        .limit(1)
    )
    if snapshot is None:
        raise LookupError("Non esiste ancora uno snapshot da esportare in PDF.")
    if snapshot.kind not in ("provisional", "official"):
        raise ValueError("Tipo di snapshot non valido nel database.")
    content = PublishedSnapshotContentRead.model_validate_json(snapshot.snapshot_json)
    musician_name = None
    if musician_id is not None:
        musician = db.scalar(
            select(Musician).where(
                Musician.id == musician_id,
                Musician.confettura_id == confettura_id,
            )
        )
        if musician is None:
            raise LookupError("Musicista non trovato in questa Confettura.")
        musician_name = musician.full_name
    return _build_pdf(snapshot, content, musician_id, musician_name)


def pdf_content_disposition(filename: str) -> str:
    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    ascii_name = ascii_name.replace("?", "_").replace('"', "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
