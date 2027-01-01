from __future__ import annotations

from dataclasses import dataclass, replace

from .models import EPSILON, Sheet, format_mm


@dataclass(frozen=True)
class Workpiece:
    label: str
    x: float
    y: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(frozen=True)
class SawCut:
    sheet_number: int
    sequence: int
    workpiece: Workpiece
    orientation: str
    position: float

    @property
    def start(self) -> float:
        return self.workpiece.y if self.orientation == "X" else self.workpiece.x

    @property
    def end(self) -> float:
        return self.workpiece.bottom if self.orientation == "X" else self.workpiece.right

    @property
    def description(self) -> str:
        return f"{self.orientation} = {format_mm(self.position)} mm"

    @property
    def reach(self) -> str:
        axis = "Y" if self.orientation == "X" else "X"
        return f"{axis} {format_mm(self.start)} tot {format_mm(self.end)} mm"

    @property
    def instruction(self) -> str:
        return (
            f"Stap {self.sequence}: {self.workpiece.label}: zaag volledig op {self.description} "
            f"over {self.reach}."
        )


def _split(
    workpiece: Workpiece,
    orientation: str,
    position: float,
    gap: float,
    first_label: str,
    second_label: str,
    sheet_number: int,
    cuts: list[SawCut],
) -> tuple[Workpiece, Workpiece]:
    start = workpiece.x if orientation == "X" else workpiece.y
    end = workpiece.right if orientation == "X" else workpiece.bottom
    if position <= start + EPSILON or position >= end - EPSILON:
        raise RuntimeError(f"Snede {orientation}={position} ligt niet binnen {workpiece.label}.")

    cuts.append(SawCut(sheet_number, 0, workpiece, orientation, position))
    if orientation == "X":
        first = Workpiece(first_label, workpiece.x, workpiece.y, position - workpiece.x, workpiece.height)
        second_x = position + gap
        second = Workpiece(
            second_label,
            second_x,
            workpiece.y,
            workpiece.right - second_x,
            workpiece.height,
        )
    elif orientation == "Y":
        first = Workpiece(first_label, workpiece.x, workpiece.y, workpiece.width, position - workpiece.y)
        second_y = position + gap
        second = Workpiece(
            second_label,
            workpiece.x,
            second_y,
            workpiece.width,
            workpiece.bottom - second_y,
        )
    else:
        raise RuntimeError(f"Onbekende zaagrichting: {orientation}.")

    if first.width < -EPSILON or first.height < -EPSILON or second.width < -EPSILON or second.height < -EPSILON:
        raise RuntimeError(f"Snede {orientation}={position} maakt een negatief werkstuk.")
    return first, second


def panel_saw_cuts(sheet: Sheet, kerf: float, edge_margin: float) -> list[SawCut]:
    if kerf < 0 or edge_margin < 0:
        raise ValueError("Zaagbreedte en kantlijn moeten niet-negatief zijn.")

    sheet_number = sheet.number
    sheet_type = sheet.sheet_type
    cuts: list[SawCut] = []
    current = Workpiece(f"Plaat {sheet_number}", 0.0, 0.0, sheet_type.width, sheet_type.height)

    if edge_margin > 0:
        _, current = _split(
            current,
            "X",
            edge_margin,
            0,
            f"Plaat {sheet_number} linkerkant",
            f"Plaat {sheet_number}",
            sheet_number,
            cuts,
        )
        current, _ = _split(
            current,
            "X",
            sheet_type.width - edge_margin,
            0,
            f"Plaat {sheet_number}",
            f"Plaat {sheet_number} rechterkant",
            sheet_number,
            cuts,
        )
        _, current = _split(
            current,
            "Y",
            edge_margin,
            0,
            f"Plaat {sheet_number} bovenkant",
            f"Plaat {sheet_number}",
            sheet_number,
            cuts,
        )
        current, _ = _split(
            current,
            "Y",
            sheet_type.height - edge_margin,
            0,
            f"Plaat {sheet_number}",
            f"Plaat {sheet_number} onderkant",
            sheet_number,
            cuts,
        )

    remaining: Workpiece | None = current
    for strip_index, strip in enumerate(sheet.strips):
        if remaining is None:
            raise RuntimeError(f"Strook {strip.number} heeft geen geldig restwerkstuk.")
        if abs(remaining.y - strip.y) > EPSILON:
            raise RuntimeError(f"Strook {strip.number} sluit niet aan op de vorige volledige snede.")

        strip_bottom = strip.y + strip.height
        if strip_bottom < remaining.bottom - EPSILON:
            strip_workpiece, remaining = _split(
                remaining,
                "Y",
                strip_bottom,
                kerf if strip_index + 1 < len(sheet.strips) else 0,
                f"Strook {strip.number}",
                f"Restplaat {sheet_number}",
                sheet_number,
                cuts,
            )
        elif abs(strip_bottom - remaining.bottom) <= EPSILON:
            strip_workpiece = remaining
            remaining = None
        else:
            raise RuntimeError(f"Strook {strip.number} valt buiten het restwerkstuk.")

        if abs(strip_workpiece.height - strip.height) > EPSILON:
            raise RuntimeError(f"Strook {strip.number} heeft geen volledige strookhoogte.")

        column: Workpiece | None = strip_workpiece
        placements = sorted(strip.placements, key=lambda placement: placement.x)
        for index, placement in enumerate(placements, start=1):
            if column is None:
                raise RuntimeError(f"Onderdeel {placement.label} heeft geen geldige kolom.")
            if abs(column.x - placement.x) > EPSILON or abs(column.y - placement.y) > EPSILON:
                raise RuntimeError(f"Onderdeel {placement.label} sluit niet aan op de vorige volledige snede.")

            placement_right = placement.x + placement.width
            if placement_right < column.right - EPSILON:
                part_column, column = _split(
                    column,
                    "X",
                    placement_right,
                    kerf if index < len(placements) else 0,
                    f"Kolom {strip.number}.{index}",
                    f"Strook {strip.number} rest",
                    sheet_number,
                    cuts,
                )
            elif abs(placement_right - column.right) <= EPSILON:
                part_column = column
                column = None
            else:
                raise RuntimeError(f"Onderdeel {placement.label} valt buiten de strook.")

            if abs(part_column.width - placement.width) > EPSILON:
                raise RuntimeError(f"Onderdeel {placement.label} heeft geen volledige kolombreedte.")

            placement_bottom = placement.y + placement.height
            if placement_bottom < part_column.bottom - EPSILON:
                part, _ = _split(
                    part_column,
                    "Y",
                    placement_bottom,
                    0,
                    f"Onderdeel {placement.label}",
                    f"Rest kolom {strip.number}.{index}",
                    sheet_number,
                    cuts,
                )
            elif abs(placement_bottom - part_column.bottom) <= EPSILON:
                part = part_column
            else:
                raise RuntimeError(f"Onderdeel {placement.label} valt buiten de kolom.")

            if (
                abs(part.x - placement.x) > EPSILON
                or abs(part.y - placement.y) > EPSILON
                or abs(part.width - placement.width) > EPSILON
                or abs(part.height - placement.height) > EPSILON
            ):
                raise RuntimeError(f"Onderdeel {placement.label} kan niet met volledige snedes worden vrijgelegd.")

    return [replace(cut, sequence=sequence) for sequence, cut in enumerate(cuts, start=1)]


def validate_panel_saw_sheet(sheet: Sheet, kerf: float, edge_margin: float) -> None:
    panel_saw_cuts(sheet, kerf, edge_margin)
