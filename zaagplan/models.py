from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

EPSILON = 1e-6


def format_mm(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def format_price(value: float) -> str:
    whole, decimals = f"{value:.2f}".split(".")
    formatted_whole = f"{int(whole):,}".replace(",", ".")
    return f"€ {formatted_whole},{decimals}"


def thickness_key(value: float) -> float:
    return round(value, 3)


def _validate_positive(value: float, name: str) -> None:
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} moet een positief, eindig getal zijn.")


def _validate_nonnegative(value: float, name: str) -> None:
    if not isfinite(value) or value < 0:
        raise ValueError(f"{name} moet een niet-negatief, eindig getal zijn.")


@dataclass(frozen=True)
class SheetType:
    width: float
    height: float
    thickness: float
    name: str = ""
    price: float = 0.0

    def __post_init__(self) -> None:
        _validate_positive(self.width, "Plaatbreedte")
        _validate_positive(self.height, "Plaatlengte")
        _validate_positive(self.thickness, "Plaatdikte")
        _validate_nonnegative(self.price, "Prijs per plaat")

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def dimensions(self) -> str:
        return f"{format_mm(self.width)} × {format_mm(self.height)} mm"

    @property
    def label(self) -> str:
        base = f"{self.dimensions}, {format_mm(self.thickness)} mm dik"
        return f"{self.name}: {base}" if self.name.strip() else base


@dataclass(frozen=True)
class Part:
    label: str
    width: float
    height: float
    thickness: float
    quantity: int = 1
    allow_rotation: bool = True

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("Onderdeellaam mag niet leeg zijn.")
        _validate_positive(self.width, f"Breedte van {self.label}")
        _validate_positive(self.height, f"Lengte van {self.label}")
        _validate_positive(self.thickness, f"Dikte van {self.label}")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity < 1:
            raise ValueError(f"Aantal van {self.label} moet een geheel getal vanaf 1 zijn.")

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass(frozen=True)
class PartInstance:
    part_id: int
    copy_index: int
    label: str
    width: float
    height: float
    thickness: float
    allow_rotation: bool


@dataclass(frozen=True)
class Placement:
    part_id: int
    copy_index: int
    label: str
    original_width: float
    original_height: float
    x: float
    y: float
    width: float
    height: float
    rotated: bool
    strip_number: int


@dataclass
class Strip:
    number: int
    y: float
    height: float
    placements: list[Placement] = field(default_factory=list)

    @property
    def width_used(self) -> float:
        if not self.placements:
            return 0.0
        return max(placement.x + placement.width for placement in self.placements)


@dataclass
class Sheet:
    number: int
    sheet_type: SheetType
    strips: list[Strip] = field(default_factory=list)

    @property
    def placements(self) -> list[Placement]:
        return [placement for strip in self.strips for placement in strip.placements]

    @property
    def part_area(self) -> float:
        return sum(placement.width * placement.height for placement in self.placements)

    @property
    def waste_area(self) -> float:
        return self.sheet_type.area - self.part_area

    @property
    def utilization(self) -> float:
        return self.part_area / self.sheet_type.area


@dataclass
class Plan:
    parts: tuple[Part, ...]
    sheets: list[Sheet]
    kerf: float
    goal: str
    edge_margin: float = 0.0

    @property
    def total_parts(self) -> int:
        return sum(part.quantity for part in self.parts)

    @property
    def placed_parts(self) -> int:
        return sum(len(sheet.placements) for sheet in self.sheets)

    @property
    def total_sheet_area(self) -> float:
        return sum(sheet.sheet_type.area for sheet in self.sheets)

    @property
    def total_part_area(self) -> float:
        return sum(sheet.part_area for sheet in self.sheets)

    @property
    def waste_area(self) -> float:
        return self.total_sheet_area - self.total_part_area

    @property
    def utilization(self) -> float:
        if self.total_sheet_area <= 0:
            return 0.0
        return self.total_part_area / self.total_sheet_area

    @property
    def strip_count(self) -> int:
        return sum(len(sheet.strips) for sheet in self.sheets)

    @property
    def total_price(self) -> float:
        return sum(sheet.sheet_type.price for sheet in self.sheets)
