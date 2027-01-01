from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .models import Plan, Sheet, format_mm, format_price
from .panel_saw import panel_saw_cuts

PAGE_WIDTH = 595.28
PAGE_HEIGHT = 841.89
MARGIN = 36.0
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN


def _rgb(color: tuple[float, float, float], stroke: bool = False) -> str:
    operator = "RG" if stroke else "rg"
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {operator}"


def _escape_text(value: str) -> str:
    normalized = " ".join(value.split())
    return normalized.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _fit_text(value: str, max_width: float, font_size: float) -> str:
    normalized = " ".join(value.split())
    max_characters = max(1, int(max_width / (font_size * 0.52)))
    if len(normalized) <= max_characters:
        return normalized
    if max_characters <= 3:
        return normalized[:max_characters]
    return normalized[: max_characters - 3] + "..."


class _PdfCanvas:
    def __init__(self) -> None:
        self.pages: list[list[str]] = []

    @property
    def commands(self) -> list[str]:
        if not self.pages:
            self.new_page()
        return self.pages[-1]

    def new_page(self) -> None:
        self.pages.append([])

    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: float = 10,
        bold: bool = False,
        color: tuple[float, float, float] = (0.1, 0.1, 0.1),
    ) -> None:
        font = "F2" if bold else "F1"
        self.commands.append(
            f"BT /{font} {size:.2f} Tf {_rgb(color)} 1 0 0 1 {x:.2f} {y:.2f} Tm "
            f"({_escape_text(value)}) Tj ET"
        )

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        stroke: tuple[float, float, float] | None = (0.2, 0.2, 0.2),
        fill: tuple[float, float, float] | None = None,
        line_width: float = 0.5,
    ) -> None:
        operators = ""
        if fill is not None:
            operators += _rgb(fill) + " "
        if stroke is not None:
            operators += f"{_rgb(stroke, True)} {line_width:.2f} w "
        if fill is not None and stroke is not None:
            operator = "B"
        elif fill is not None:
            operator = "f"
        else:
            operator = "S"
        self.commands.append(f"{operators}{x:.2f} {y:.2f} {width:.2f} {height:.2f} re {operator}")

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: tuple[float, float, float] = (0.6, 0.6, 0.6),
        line_width: float = 0.4,
    ) -> None:
        self.commands.append(
            f"{_rgb(color, True)} {line_width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S"
        )

    def build(self) -> bytes:
        objects: list[bytes | None] = [None]

        def reserve() -> int:
            objects.append(None)
            return len(objects) - 1

        def add(value: bytes | str) -> int:
            objects.append(value.encode("cp1252") if isinstance(value, str) else value)
            return len(objects) - 1

        catalog_id = reserve()
        pages_id = reserve()
        regular_font_id = add(
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
        )
        bold_font_id = add(
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
        )
        page_ids: list[int] = []

        for commands in self.pages:
            stream = "\n".join(commands).encode("cp1252", "replace")
            content_id = add(
                b"<< /Length "
                + str(len(stream)).encode("ascii")
                + b" >>\nstream\n"
                + stream
                + b"\nendstream"
            )
            page_id = add(
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f}] "
                f"/Resources << /Font << /F1 {regular_font_id} 0 R /F2 {bold_font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            )
            page_ids.append(page_id)

        kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
        objects[pages_id] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode("cp1252")
        objects[catalog_id] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("cp1252")

        document = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for object_id in range(1, len(objects)):
            offsets.append(len(document))
            document.extend(f"{object_id} 0 obj\n".encode("ascii"))
            value = objects[object_id]
            if value is None:
                raise RuntimeError(f"PDF-object {object_id} ontbreekt.")
            document.extend(value)
            document.extend(b"\nendobj\n")

        xref_offset = len(document)
        document.extend(f"xref\n0 {len(objects)}\n".encode("ascii"))
        document.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            document.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
        document.extend(
            (
                f"trailer\n<< /Size {len(objects)} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(document)


class _Layout:
    def __init__(self, canvas: _PdfCanvas, title: str) -> None:
        self.canvas = canvas
        self.continuation_title = title
        self.y = 0.0
        self.new_page(title)

    def new_page(self, title: str) -> None:
        self.canvas.new_page()
        self.canvas.text(MARGIN, PAGE_HEIGHT - MARGIN, title, 16, True)
        self.canvas.line(MARGIN, PAGE_HEIGHT - MARGIN - 8, PAGE_WIDTH - MARGIN, PAGE_HEIGHT - MARGIN - 8)
        self.y = PAGE_HEIGHT - MARGIN - 30

    def ensure(self, height: float) -> None:
        if self.y - height < MARGIN:
            self.new_page(self.continuation_title)

    def text(
        self,
        value: str,
        size: float = 10,
        bold: bool = False,
        gap: float = 16,
        indent: float = 0,
    ) -> None:
        self.ensure(gap + 2)
        self.canvas.text(MARGIN + indent, self.y, value, size, bold)
        self.y -= gap

    def space(self, height: float) -> None:
        self.y -= height

    def row(
        self,
        columns: list[tuple[str, float, float]],
        bold: bool = False,
        size: float = 8.5,
        line: bool = True,
    ) -> None:
        self.ensure(17)
        for value, x, width in columns:
            self.canvas.text(x, self.y, _fit_text(value, width, size), size, bold)
        if line:
            self.canvas.line(MARGIN, self.y - 4, PAGE_WIDTH - MARGIN, self.y - 4, (0.82, 0.82, 0.82))
        self.y -= 16


def _timestamp(value: datetime | None) -> str:
    moment = value or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    return moment.strftime("%d-%m-%Y %H:%M UTC")


def _decimal(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _goal_label(goal: str) -> str:
    return "minimale plaatoppervlakte" if goal == "material" else "minimaal aantal platen"


def _add_summary(layout: _Layout, plan: Plan, created_at: datetime | None) -> None:
    layout.continuation_title = "Zaagplan - overzicht vervolg"
    layout.text(f"Gegenereerd: {_timestamp(created_at)}", 9, gap=14)
    layout.text(
        f"Totaal: {plan.total_parts} onderdelen op {len(plan.sheets)} platen en {plan.strip_count} stroken",
        11,
        True,
    )
    layout.text(
        f"Zaagbreedte: {format_mm(plan.kerf)} mm | Kantlijn rondom: {format_mm(plan.edge_margin)} mm | "
        f"Doel: {_goal_label(plan.goal)}",
        9,
    )
    layout.text(
        f"Totale benutting: {_decimal(plan.utilization * 100, 1)}% | "
        f"Rest- en zaagverlies: {_decimal(plan.waste_area / 1_000_000, 3)} m2",
        9,
    )
    layout.text(f"Totale plaatprijs: {format_price(plan.total_price)}", 9, gap=22)

    layout.text("Platenoverzicht", 12, True, gap=20)
    layout.row(
        [
            ("Plaat", MARGIN, 35),
            ("Plaatmaat", 75, 145),
            ("Dikte", 225, 55),
            ("Stuks", 285, 45),
            ("Benutting", 340, 75),
            ("Verlies m2", 425, 75),
        ],
        True,
    )
    for sheet in plan.sheets:
        layout.row(
            [
                (str(sheet.number), MARGIN, 35),
                (sheet.sheet_type.dimensions, 75, 145),
                (f"{format_mm(sheet.sheet_type.thickness)} mm", 225, 55),
                (str(len(sheet.placements)), 285, 45),
                (f"{_decimal(sheet.utilization * 100, 1)}%", 340, 75),
                (_decimal(sheet.waste_area / 1_000_000, 3), 425, 75),
            ]
        )

    layout.space(12)
    layout.text("Onderdelenlijst", 12, True, gap=20)
    layout.row(
        [
            ("Onderdeel", MARGIN, 175),
            ("Lengte", 220, 60),
            ("Breedte", 285, 60),
            ("Dikte", 350, 55),
            ("Aantal", 410, 45),
            ("Mag draaien", 465, 60),
        ],
        True,
    )
    for part in plan.parts:
        layout.row(
            [
                (part.label, MARGIN, 175),
                (format_mm(part.height), 220, 60),
                (format_mm(part.width), 285, 60),
                (format_mm(part.thickness), 350, 55),
                (str(part.quantity), 410, 45),
                ("ja" if part.allow_rotation else "nee", 465, 60),
            ]
        )

    layout.space(10)
    layout.text(
        "Coördinaten X/Y zijn in millimeters vanaf linksboven gemeten. De zaagbreedte is tussen "
        "onderdelen en stroken gereserveerd; de kantlijn blijft rondom vrij.",
        8,
        gap=13,
    )
    layout.text(
        "Rest- en zaagverlies omvat zowel zaagsnede als onbenutte plaatruimte. "
        "De strokenheuristiek is een praktische benadering, geen garantie op een wiskundig optimum.",
        8,
        gap=13,
    )
    layout.text(
        "Platenzaag: iedere snede loopt volledig van kant tot kant door het huidige werkstuk. "
        "De stappen per plaat staan in de bijbehorende zaaglijst.",
        8,
        gap=13,
    )


def _draw_sheet(canvas: _PdfCanvas, sheet: Sheet, top: float) -> float:
    max_height = 255.0
    scale = min(CONTENT_WIDTH / sheet.sheet_type.width, max_height / sheet.sheet_type.height)
    width = sheet.sheet_type.width * scale
    height = sheet.sheet_type.height * scale
    x = MARGIN
    bottom = top - height
    canvas.rect(x, bottom, width, height, (0.15, 0.15, 0.15), (1, 1, 1), 0.8)
    palette = [
        (0.80, 0.88, 0.98),
        (0.83, 0.94, 0.82),
        (0.98, 0.90, 0.75),
        (0.93, 0.83, 0.95),
        (0.80, 0.94, 0.94),
        (0.98, 0.84, 0.84),
    ]

    for placement in sheet.placements:
        px = x + placement.x * scale
        py = top - (placement.y + placement.height) * scale
        pw = placement.width * scale
        ph = placement.height * scale
        color = palette[placement.part_id % len(palette)]
        canvas.rect(px, py, pw, ph, (0.25, 0.25, 0.25), color, 0.35)
        label = placement.label + (" [R]" if placement.rotated else "")
        if pw > 24 and ph > 10:
            canvas.text(px + 2, py + max(2, ph / 2 - 2), _fit_text(label, pw - 4, 6), 6)

    return bottom


def _add_sheet(layout: _Layout, sheet: Sheet, kerf: float, edge_margin: float) -> None:
    title = f"Plaat {sheet.number} - zaaglijst"
    layout.new_page(title)
    layout.continuation_title = f"Plaat {sheet.number} - zaaglijst vervolg"
    layout.text(f"Plaatmaat: {sheet.sheet_type.label}", 11, True)
    layout.text(
        f"Onderdelen: {len(sheet.placements)} | Benutting: {_decimal(sheet.utilization * 100, 1)}% | "
        f"Rest- en zaagverlies: {_decimal(sheet.waste_area / 1_000_000, 3)} m2",
        9,
    )
    layout.text(f"Plaatprijs: {format_price(sheet.sheet_type.price)}", 9)
    layout.text("Schaaltekening; [R] betekent 90 graden geroteerd.", 8, gap=14)
    diagram_bottom = _draw_sheet(layout.canvas, sheet, layout.y)
    layout.y = diagram_bottom - 20

    cuts = panel_saw_cuts(sheet, kerf, edge_margin)
    layout.text("Platenzaag - volledige kant-tot-kant snedes", 12, True, gap=20)
    layout.text(
        "Voer de stappen in volgorde uit. Elke snede loopt volledig door het genoemde werkstuk. "
        f"Reserveer {format_mm(kerf)} mm zaagbreedte en {format_mm(edge_margin)} mm kantlijn rondom.",
        8,
        gap=18,
    )
    layout.row(
        [
            ("Stap", MARGIN, 35),
            ("Werkstuk", 75, 140),
            ("Snede", 220, 90),
            ("Volledig bereik", 315, 220),
        ],
        True,
        8,
    )
    for cut in cuts:
        layout.row(
            [
                (str(cut.sequence), MARGIN, 35),
                (cut.workpiece.label, 75, 140),
                (cut.description, 220, 90),
                (cut.reach, 315, 220),
            ],
            size=8,
        )
    if not cuts:
        layout.text("Geen snedes nodig; het onderdeel vult de bruikbare plaat volledig.", 9, gap=16)

    layout.space(10)
    layout.text("Onderdeelposities per strook", 12, True, gap=20)
    layout.text("Onderstaande X/Y-posities zijn een controle op de volledige zaagvolgorde hierboven.", 8, gap=18)

    for strip in sheet.strips:
        layout.text(
            f"Strook {strip.number}: Y = {format_mm(strip.y)} mm, "
            f"hoogte = {format_mm(strip.height)} mm",
            10,
            True,
            gap=17,
        )
        layout.row(
            [
                ("Onderdeel", MARGIN, 145),
                ("X", 190, 50),
                ("Y", 245, 50),
                ("Afmeting B x L", 300, 115),
                ("Rotatie", 425, 90),
            ],
            True,
            8,
        )
        for placement in strip.placements:
            rotation = "90 graden" if placement.rotated else "nee"
            layout.row(
                [
                    (placement.label, MARGIN, 145),
                    (format_mm(placement.x), 190, 50),
                    (format_mm(placement.y), 245, 50),
                    (f"{format_mm(placement.width)} x {format_mm(placement.height)}", 300, 115),
                    (rotation, 425, 90),
                ],
                size=8,
            )
        layout.space(7)


def build_pdf(plan: Plan, created_at: datetime | None = None) -> bytes:
    canvas = _PdfCanvas()
    layout = _Layout(canvas, "Zaagplan - overzicht")
    _add_summary(layout, plan, created_at)
    for sheet in plan.sheets:
        _add_sheet(layout, sheet, plan.kerf, plan.edge_margin)
    return canvas.build()


def write_pdf(plan: Plan, path: str | Path, created_at: datetime | None = None) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(build_pdf(plan, created_at))
    return destination
