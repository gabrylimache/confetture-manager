"""Generate printable PDFs from published snapshots only (PDF-1–PDF-7)."""

from dataclasses import dataclass
from datetime import timezone
import re
from io import BytesIO
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import quote
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Confettura, Musician, PublishedSnapshot
from app.schemas.publishing import (
    PublishedSnapshotContentRead,
    PublishedSnapshotSongRead,
    PublishedSnapshotSlotRead,
)

PdfStyle = Literal["bw", "color"]

SITE_LABEL = "confetturejams.com"
SITE_URL = "https://confetturejams.com"
INSTAGRAM_HANDLE = "@confetture.jams"
INSTAGRAM_URL = "https://www.instagram.com/confetture.jams/"

_LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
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
    style: PdfStyle,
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
    if style == "color":
        parts.append("Colori")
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


def _printable(value: str) -> str:
    # Il font non ha questi simboli: senza sostituzione uscirebbe un quadratino.
    return value.replace("♯", "#").replace("♭", "b").replace("→", "->")


def _escape_paragraph(value: str) -> str:
    return escape(_printable(value)).replace("\n", "<br/>")


@dataclass(frozen=True)
class _Theme:
    """Colori di un PDF. Un riempimento a None non consuma inchiostro."""

    ink: colors.Color
    muted: colors.Color
    line: colors.Color
    banner_fill: colors.Color | None
    banner_ink: colors.Color
    banner_accent: colors.Color
    song_fill: colors.Color | None
    tonality_fill: colors.Color | None
    tonality_ink: colors.Color
    footer_fill: colors.Color | None
    show_logo: bool


_BLACK = colors.black
_GRAY = colors.HexColor("#555555")
# Azzurro e rosa del sito schiariti, blu notte per i testi e lampone per gli accenti.
_NAVY = colors.HexColor("#1E2F4A")
_PINK = colors.HexColor("#FBE6EA")
_SKY = colors.HexColor("#D3E8F3")
_RASPBERRY = colors.HexColor("#A63A50")

_THEMES: dict[str, _Theme] = {
    "bw": _Theme(
        ink=_BLACK,
        muted=_GRAY,
        line=colors.HexColor("#999999"),
        banner_fill=None,
        banner_ink=_BLACK,
        banner_accent=_GRAY,
        song_fill=None,
        tonality_fill=None,
        tonality_ink=_BLACK,
        footer_fill=None,
        show_logo=False,
    ),
    "color": _Theme(
        ink=_NAVY,
        muted=colors.HexColor("#5F6B7C"),
        line=colors.HexColor("#E6C3CA"),
        banner_fill=_SKY,
        banner_ink=_NAVY,
        banner_accent=_RASPBERRY,
        song_fill=_PINK,
        tonality_fill=_RASPBERRY,
        tonality_ink=colors.white,
        footer_fill=_PINK,
        show_logo=True,
    ),
}

_MARGIN = 16 * mm
_CONTENT_WIDTH = A4[0] - 2 * _MARGIN
# L'intestazione del brano non si divide tra due pagine: le note più lunghe
# vanno sotto, come testo normale.
_MAX_HEADER_NOTES = 600


def _style(
    size: float, color: colors.Color, font: str = _FONT_REGULAR, **extra: Any
) -> ParagraphStyle:
    return ParagraphStyle(
        f"Confetture-{font}-{size}",
        fontName=font,
        fontSize=size,
        leading=size * 1.25,
        textColor=color,
        splitLongWords=1,
        **extra,
    )


def _draw_instagram_icon(canvas: Canvas, x: float, y: float, size: float) -> None:
    canvas.setLineWidth(size * 0.1)
    canvas.roundRect(x, y, size, size, size * 0.28, stroke=1, fill=0)
    canvas.circle(x + size / 2, y + size / 2, size * 0.23, stroke=1, fill=0)
    canvas.circle(x + size * 0.77, y + size * 0.77, size * 0.05, stroke=1, fill=1)


def _draw_invitation(canvas: Canvas, theme: _Theme) -> None:
    """Fascia in fondo a ogni pagina: invito, Instagram e sito."""
    bottom, height = 13 * mm, 9 * mm
    if theme.footer_fill is not None:
        canvas.setFillColor(theme.footer_fill)
        canvas.roundRect(_MARGIN, bottom, _CONTENT_WIDTH, height, 8, stroke=0, fill=1)
    else:
        canvas.setStrokeColor(theme.line)
        canvas.setLineWidth(0.6)
        canvas.roundRect(_MARGIN, bottom, _CONTENT_WIDTH, height, 8, stroke=1, fill=0)
    canvas.setFillColor(theme.ink)
    canvas.setStrokeColor(theme.ink)
    baseline = bottom + height / 2 - 3
    canvas.setFont(_FONT_BOLD, 9)
    canvas.drawString(_MARGIN + 10, baseline, "Vuoi partecipare?")

    handle_width = pdfmetrics.stringWidth(INSTAGRAM_HANDLE, _FONT_BOLD, 9)
    handle_x = (A4[0] - handle_width) / 2 + 7
    _draw_instagram_icon(canvas, handle_x - 15, baseline - 1.5, 10)
    canvas.drawString(handle_x, baseline, INSTAGRAM_HANDLE)
    canvas.linkURL(
        INSTAGRAM_URL,
        (handle_x - 16, bottom, handle_x + handle_width, bottom + height),
    )

    site_right = A4[0] - _MARGIN - 10
    site_width = pdfmetrics.stringWidth(SITE_LABEL, _FONT_BOLD, 9)
    canvas.drawRightString(site_right, baseline, SITE_LABEL)
    canvas.linkURL(
        SITE_URL, (site_right - site_width, bottom, site_right, bottom + height)
    )


def _on_page(content: PublishedSnapshotContentRead, published_at: str, theme: _Theme):
    def draw(canvas: Canvas, document: SimpleDocTemplate) -> None:
        canvas.saveState()
        if document.page > 1:
            y = A4[1] - 11 * mm
            event_date = content.event_date.strftime("%d/%m/%Y")
            name = simpleSplit(
                content.confettura_name, _FONT_BOLD, 9, _CONTENT_WIDTH - 80
            )
            canvas.setFillColor(theme.ink)
            canvas.setFont(_FONT_BOLD, 9)
            canvas.drawString(_MARGIN, y, name[0] if name else "")
            canvas.setFont(_FONT_REGULAR, 8)
            canvas.drawRightString(A4[0] - _MARGIN, y, event_date)
            canvas.setStrokeColor(theme.line)
            canvas.setLineWidth(0.6)
            canvas.line(_MARGIN, y - 5, A4[0] - _MARGIN, y - 5)
        _draw_invitation(canvas, theme)
        canvas.setFillColor(theme.muted)
        canvas.setFont(_FONT_REGULAR, 7)
        canvas.drawString(_MARGIN, 8 * mm, f"Pubblicato: {published_at}")
        canvas.drawRightString(A4[0] - _MARGIN, 8 * mm, f"Pagina {document.page}")
        canvas.restoreState()

    return draw


def _canvas_without_compression(*args: Any, **kwargs: Any) -> Canvas:
    kwargs["pageCompression"] = 0
    return Canvas(*args, **kwargs)


def _banner(
    content: PublishedSnapshotContentRead,
    publication_label: str,
    musician_name: str | None,
    theme: _Theme,
) -> Table:
    lines = [
        Paragraph(
            f"SCALETTA {publication_label.upper()}",
            _style(8.5, theme.banner_accent, _FONT_BOLD),
        ),
        Paragraph(
            _escape_paragraph(content.confettura_name),
            _style(20, theme.banner_ink, _FONT_BOLD),
        ),
        Paragraph(
            content.event_date.strftime("%d/%m/%Y"),
            _style(11, theme.banner_ink, spaceBefore=2),
        ),
    ]
    if musician_name is not None:
        lines.append(
            Paragraph(
                f"I brani di <b>{_escape_paragraph(musician_name)}</b>",
                _style(11, theme.banner_ink, spaceBefore=3),
            )
        )
    commands: list[tuple[Any, ...]] = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]
    if theme.banner_fill is not None:
        commands += [
            ("BACKGROUND", (0, 0), (-1, -1), theme.banner_fill),
            ("ROUNDEDCORNERS", [12, 12, 12, 12]),
            ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ]
    else:
        commands += [
            ("LINEBELOW", (0, 0), (-1, -1), 1.2, theme.ink),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ]
    if not theme.show_logo:
        return Table([[lines]], colWidths=[_CONTENT_WIDTH], style=commands)
    logo_width = 34 * mm
    logo = Image(str(_LOGO_PATH), width=logo_width, height=logo_width * 192 / 243)
    logo_column = logo_width + 22
    return Table(
        [[logo, lines]],
        colWidths=[logo_column, _CONTENT_WIDTH - logo_column],
        style=commands,
    )


def _tonality_box(tonality: str, theme: _Theme) -> Table:
    """Tonalità in una pillola: si trova al volo senza coprire il titolo."""
    text = _printable(tonality.strip())
    label_width = pdfmetrics.stringWidth("Tonalità", _FONT_REGULAR, 7) + 5
    available = 62 * mm - 18 - label_width
    size = 11.0
    if pdfmetrics.stringWidth(text, _FONT_BOLD, size) > available:
        size = 9.0
    lines = simpleSplit(text, _FONT_BOLD, size, available)
    text_width = max(pdfmetrics.stringWidth(line, _FONT_BOLD, size) for line in lines)
    commands: list[tuple[Any, ...]] = [
        ("ROUNDEDCORNERS", [9, 9, 9, 9]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING", (0, 0), (0, 0), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        # Stessa linea di base della prima riga del valore.
        ("TOPPADDING", (0, 0), (0, 0), 3 + size - 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if theme.tonality_fill is None:
        commands.append(("BOX", (0, 0), (-1, -1), 0.9, theme.ink))
    else:
        commands.append(("BACKGROUND", (0, 0), (-1, -1), theme.tonality_fill))
    return Table(
        [
            [
                Paragraph("Tonalità", _style(7, theme.tonality_ink)),
                Paragraph(
                    _escape_paragraph(text),
                    _style(size, theme.tonality_ink, _FONT_BOLD),
                ),
            ]
        ],
        # Un punto in più: l'arrotondamento non deve mandare a capo il testo.
        colWidths=[9 + label_width, min(text_width, available) + 1 + 8],
        style=commands,
    )


def _has_long_notes(song: PublishedSnapshotSongRead) -> bool:
    notes = song.public_notes
    return len(notes) > _MAX_HEADER_NOTES or notes.count("\n") > 12


def _song_header(song: PublishedSnapshotSongRead, theme: _Theme) -> Table:
    title: list[object] = [
        Paragraph(
            f"{song.position + 1}. {_escape_paragraph(song.title)}",
            _style(13, theme.ink, _FONT_BOLD),
        )
    ]
    if song.public_notes and not _has_long_notes(song):
        title.append(
            Paragraph(
                _escape_paragraph(song.public_notes),
                _style(8.5, theme.ink, spaceBefore=2),
            )
        )
    row: list[object] = [title]
    widths = [_CONTENT_WIDTH]
    if song.tonality and song.tonality.strip():
        box = _tonality_box(song.tonality, theme)
        box_width = sum(cast(list[float], box._argW)) + 12
        row.append(box)
        widths = [_CONTENT_WIDTH - box_width, box_width]
    return Table(
        [row],
        colWidths=widths,
        style=[
            ("BACKGROUND", (0, 0), (-1, -1), theme.song_fill),
            ("BOX", (0, 0), (-1, -1), 0.8, theme.line),
            ("ROUNDEDCORNERS", [8, 8, 0, 0]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (0, 0), 9),
            ("LEFTPADDING", (1, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ],
    )


def _slots_table(slots: list[PublishedSnapshotSlotRead], theme: _Theme) -> Table:
    widths = [_CONTENT_WIDTH * 0.37, _CONTENT_WIDTH * 0.42, _CONTENT_WIDTH * 0.21]
    heading = _style(7, theme.muted, _FONT_BOLD)
    cell = _style(9.5, theme.ink)
    rows = [[Paragraph(text, heading) for text in ("STRUMENTO", "MUSICISTA", "STATO")]]
    for slot in slots:
        name = _fit_name(slot, widths[1] - 18)
        name_text, name_font = "—", _FONT_REGULAR
        if name is not None:
            name_text, name_font = _escape_paragraph(name), _FONT_BOLD
        if slot.state == "tentative" and name is not None:
            name_text, name_font = f"{name_text}*", _FONT_ITALIC
            state_text = "Provvisorio *"
        elif slot.state == "locked":
            state_text = "Bloccato"
        else:
            state_text = "Da assegnare"
        rows.append(
            [
                Paragraph(_escape_paragraph(slot.name), cell),
                Paragraph(name_text, _style(9.5, theme.ink, name_font)),
                Paragraph(state_text, _style(8, theme.muted)),
            ]
        )
    commands: list[tuple[Any, ...]] = [
        ("BOX", (0, 0), (-1, -1), 0.8, theme.line),
        ("ROUNDEDCORNERS", [0, 0, 8, 8]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if len(rows) > 1:
        commands.append(("LINEABOVE", (0, 1), (-1, -1), 0.4, theme.line))
    return Table(rows, colWidths=widths, repeatRows=1, style=commands)


def _build_pdf(
    snapshot: PublishedSnapshot,
    content: PublishedSnapshotContentRead,
    musician_id: int | None,
    selected_musician_name: str | None = None,
    style: PdfStyle = "bw",
) -> tuple[bytes, str]:
    _register_fonts()
    theme = _THEMES[style]
    output = BytesIO()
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
    musician_name = selected_musician_name
    if musician_name is None and personal_songs:
        musician_name = personal_songs[0][1][0].assignee
    if musician_id is not None and musician_name is None:
        raise LookupError("Il musicista non ha assegnazioni in questo snapshot.")

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=_MARGIN - 6,
        leftMargin=_MARGIN - 6,
        topMargin=12 * mm,
        bottomMargin=24 * mm,
        title=f"Scaletta {publication_label} - {content.confettura_name}",
        author="Confetture Manager",
    )
    story: list[object] = [
        _banner(content, publication_label, musician_name, theme),
        Spacer(1, 5 * mm),
    ]
    songs_with_slots = (
        [(song, song.slots) for song in content.songs]
        if personal_songs is None
        else personal_songs
    )
    for song, song_slots in songs_with_slots:
        long_notes = (
            [Paragraph(_escape_paragraph(song.public_notes), _style(8.5, theme.ink))]
            if _has_long_notes(song)
            else []
        )
        story.append(
            KeepTogether(
                [
                    _song_header(song, theme),
                    *long_notes,
                    _slots_table(song_slots, theme),
                    Spacer(1, 4 * mm),
                ]
            )
        )
    if not songs_with_slots:
        story.append(
            Paragraph(
                "Nessuna assegnazione per questo musicista nello snapshot."
                if musician_id is not None
                else "Lo snapshot non contiene brani visibili.",
                _style(10, theme.ink),
            )
        )

    draw_page = _on_page(content, published_at_label, theme)
    document.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
        canvasmaker=_canvas_without_compression,
    )
    return output.getvalue(), _filename(snapshot, content, musician_name, style)


def generate_latest_snapshot_pdf(
    db: Session,
    confettura_id: int,
    musician_id: int | None = None,
    style: PdfStyle = "bw",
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
    return _build_pdf(snapshot, content, musician_id, musician_name, style)


def pdf_content_disposition(filename: str) -> str:
    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    ascii_name = ascii_name.replace("?", "_").replace('"', "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
