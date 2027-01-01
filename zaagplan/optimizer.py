from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from .models import EPSILON, Part, PartInstance, Placement, Plan, Sheet, SheetType, Strip, thickness_key
from .panel_saw import validate_panel_saw_sheet

STRATEGIES = ("area", "long_side", "short_side", "width", "height")
GOALS = ("material", "sheets")


@dataclass(frozen=True)
class _Candidate:
    sheet_index: int
    strip_index: int | None
    x: float
    y: float
    width: float
    height: float
    rotated: bool
    score: tuple[float, ...]


def _orientations(instance: PartInstance, prefer_rotated: bool) -> list[tuple[float, float, bool, int]]:
    original = (instance.width, instance.height, False)
    rotated = (instance.height, instance.width, True)
    options = [original]
    if instance.allow_rotation and abs(instance.width - instance.height) > EPSILON:
        options.append(rotated)
    if prefer_rotated:
        options.reverse()
    return [(width, height, rotated, index) for index, (width, height, rotated) in enumerate(options)]


def _fits_empty_sheet(instance: PartInstance, sheet_type: SheetType, edge_margin: float) -> bool:
    usable_width = sheet_type.width - 2 * edge_margin
    usable_height = sheet_type.height - 2 * edge_margin
    if usable_width <= 0 or usable_height <= 0:
        return False
    return any(
        width <= usable_width + EPSILON and height <= usable_height + EPSILON
        for width, height, _, _ in _orientations(instance, False)
    )


def _best_candidate(
    sheet: Sheet,
    sheet_index: int,
    instance: PartInstance,
    kerf: float,
    edge_margin: float,
    prefer_rotated: bool,
) -> _Candidate | None:
    candidates: list[_Candidate] = []
    sheet_type = sheet.sheet_type
    right = sheet_type.width - edge_margin
    bottom = sheet_type.height - edge_margin

    for strip_index, strip in enumerate(sheet.strips):
        x = strip.width_used + (kerf if strip.placements else edge_margin)
        for width, height, rotated, penalty in _orientations(instance, prefer_rotated):
            if height <= strip.height + EPSILON and x + width <= right + EPSILON:
                remaining = max(0.0, right - x - width)
                vertical_remaining = max(0.0, strip.height - height)
                candidates.append(
                    _Candidate(
                        sheet_index=sheet_index,
                        strip_index=strip_index,
                        x=x,
                        y=strip.y,
                        width=width,
                        height=height,
                        rotated=rotated,
                        score=(sheet_index, 0, remaining, vertical_remaining, penalty, strip.y, x),
                    )
                )

    if sheet.strips:
        last_strip = sheet.strips[-1]
        y = last_strip.y + last_strip.height + kerf
    else:
        y = edge_margin

    for width, height, rotated, penalty in _orientations(instance, prefer_rotated):
        if y + height <= bottom + EPSILON and edge_margin + width <= right + EPSILON:
            candidates.append(
                _Candidate(
                    sheet_index=sheet_index,
                    strip_index=None,
                    x=edge_margin,
                    y=y,
                    width=width,
                    height=height,
                    rotated=rotated,
                    score=(sheet_index, 1, penalty, height, right - edge_margin - width, y),
                )
            )

    return min(candidates, key=lambda candidate: candidate.score) if candidates else None


def _apply_candidate(sheet: Sheet, instance: PartInstance, candidate: _Candidate) -> None:
    if candidate.strip_index is None:
        strip = Strip(number=len(sheet.strips) + 1, y=candidate.y, height=candidate.height)
        sheet.strips.append(strip)
    else:
        strip = sheet.strips[candidate.strip_index]

    strip.placements.append(
        Placement(
            part_id=instance.part_id,
            copy_index=instance.copy_index,
            label=instance.label,
            original_width=instance.width,
            original_height=instance.height,
            x=candidate.x,
            y=candidate.y,
            width=candidate.width,
            height=candidate.height,
            rotated=candidate.rotated,
            strip_number=strip.number,
        )
    )


def _sort_key(instance: PartInstance, strategy: str) -> tuple[float, ...]:
    width = instance.width
    height = instance.height
    long_side = max(width, height)
    short_side = min(width, height)
    values = {
        "area": (-width * height, -long_side, -short_side),
        "long_side": (-long_side, -short_side, -width * height),
        "short_side": (-short_side, -long_side, -width * height),
        "width": (-width, -height, -width * height),
        "height": (-height, -width, -width * height),
    }
    return (*values[strategy], instance.part_id, instance.copy_index)


def _pack(
    instances: list[PartInstance],
    sheet_type: SheetType,
    kerf: float,
    edge_margin: float,
    strategy: str,
    prefer_rotated: bool,
) -> list[Sheet]:
    sheets: list[Sheet] = []
    ordered = sorted(instances, key=lambda instance: _sort_key(instance, strategy))

    for instance in ordered:
        candidates = []
        for sheet_index, sheet in enumerate(sheets):
            candidate = _best_candidate(sheet, sheet_index, instance, kerf, edge_margin, prefer_rotated)
            if candidate is not None:
                candidates.append(candidate)

        if candidates:
            selected = min(candidates, key=lambda candidate: candidate.score)
            _apply_candidate(sheets[selected.sheet_index], instance, selected)
            continue

        new_sheet = Sheet(number=len(sheets) + 1, sheet_type=sheet_type)
        candidate = _best_candidate(new_sheet, len(sheets), instance, kerf, edge_margin, prefer_rotated)
        if candidate is None:
            raise ValueError(f"Onderdeel {instance.label} past niet op de geselecteerde plaatmaat.")
        sheets.append(new_sheet)
        _apply_candidate(new_sheet, instance, candidate)

    return sheets


def _score(sheets: list[Sheet], goal: str) -> tuple[float, ...]:
    area = round(sum(sheet.sheet_type.area for sheet in sheets), 6)
    sheet_count = len(sheets)
    strip_count = sum(len(sheet.strips) for sheet in sheets)
    if goal == "sheets":
        return (sheet_count, area, strip_count)
    return (area, sheet_count, strip_count)


def _expand_parts(parts: tuple[Part, ...]) -> dict[float, list[PartInstance]]:
    grouped: dict[float, list[PartInstance]] = {}
    for part_id, part in enumerate(parts):
        group = grouped.setdefault(thickness_key(part.thickness), [])
        for copy_index in range(part.quantity):
            group.append(
                PartInstance(
                    part_id=part_id,
                    copy_index=copy_index,
                    label=part.label,
                    width=part.width,
                    height=part.height,
                    thickness=part.thickness,
                    allow_rotation=part.allow_rotation,
                )
            )
    return grouped


def optimize(
    parts: list[Part] | tuple[Part, ...],
    sheet_types: list[SheetType] | tuple[SheetType, ...],
    kerf: float = 4.0,
    goal: str = "material",
    edge_margin: float = 0.0,
) -> Plan:
    part_tuple = tuple(parts)
    sheet_tuple = tuple(sheet_types)
    if not part_tuple:
        raise ValueError("Voeg minstens één onderdeel toe.")
    if not sheet_tuple:
        raise ValueError("Voeg minstens één plaatmaat toe.")
    if not isfinite(kerf) or kerf < 0:
        raise ValueError("Zaagbreedte moet een niet-negatief, eindig getal zijn.")
    if not isfinite(edge_margin) or edge_margin < 0:
        raise ValueError("Kantlijn rondom moet een niet-negatief, eindig getal zijn.")
    if goal not in GOALS:
        raise ValueError(f"Onbekend optimalisatiedoel: {goal}.")

    grouped = _expand_parts(part_tuple)
    result_sheets: list[Sheet] = []

    for thickness in sorted(grouped):
        instances = grouped[thickness]
        compatible = [sheet for sheet in sheet_tuple if thickness_key(sheet.thickness) == thickness]
        if not compatible:
            raise ValueError(f"Geen plaatmaat gevonden voor dikte {thickness:g} mm.")

        viable = [
            sheet
            for sheet in compatible
            if all(_fits_empty_sheet(instance, sheet, edge_margin) for instance in instances)
        ]
        if not viable:
            labels = ", ".join(sorted({instance.label for instance in instances}))
            raise ValueError(
                f"Geen enkele plaatmaat van {thickness:g} mm kan alle onderdelen passen: {labels}. "
                "Kies een grotere plaatmaat, verklein de kantlijn of sta rotatie toe."
            )

        best_sheets: list[Sheet] | None = None
        best_score: tuple[float, ...] | None = None
        for sheet_type in viable:
            for strategy in STRATEGIES:
                for prefer_rotated in (False, True):
                    candidate_sheets = _pack(instances, sheet_type, kerf, edge_margin, strategy, prefer_rotated)
                    candidate_score = _score(candidate_sheets, goal)
                    if best_score is None or candidate_score < best_score:
                        best_sheets = candidate_sheets
                        best_score = candidate_score

        if best_sheets is None:
            raise ValueError(f"Geen zaagplan kunnen maken voor dikte {thickness:g} mm.")
        result_sheets.extend(best_sheets)

    for number, sheet in enumerate(result_sheets, start=1):
        sheet.number = number
        validate_panel_saw_sheet(sheet, kerf, edge_margin)

    plan = Plan(parts=part_tuple, sheets=result_sheets, kerf=kerf, goal=goal, edge_margin=edge_margin)
    if plan.placed_parts != plan.total_parts:
        raise RuntimeError("Niet alle onderdelen zijn geplaatst.")
    return plan
