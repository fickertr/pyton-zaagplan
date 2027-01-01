from __future__ import annotations

import csv
from math import isfinite
from pathlib import Path

from .models import Part

FIELDNAMES = ["label", "breedte", "lengte", "dikte", "aantal", "roteren"]
ALIASES = {
    "label": "label",
    "naam": "label",
    "onderdeel": "label",
    "breedte": "breedte",
    "lengte": "lengte",
    "hoogte": "lengte",
    "dikte": "dikte",
    "plaatdikte": "dikte",
    "aantal": "aantal",
    "quantity": "aantal",
    "roteren": "roteren",
    "roteer": "roteren",
    "rotatie": "roteren",
    "rotation": "roteren",
}
REQUIRED = ("label", "breedte", "lengte", "dikte")


def _normalized_header(value: str) -> str:
    return value.strip().lower().replace(" ", "_").replace("-", "_")


def _detect_dialect(sample: str) -> type[csv.Dialect] | csv.Dialect:
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,\t")
    except csv.Error:
        class SemicolonDialect(csv.excel):
            delimiter = ";"

        return SemicolonDialect


def _parse_number(value: str, field_name: str, line_number: int) -> float:
    normalized = value.strip().lower().replace("mm", "").replace(" ", "")
    if "," in normalized and "." in normalized:
        if normalized.rfind(",") > normalized.rfind("."):
            normalized = normalized.replace(".", "").replace(",", ".")
        else:
            normalized = normalized.replace(",", "")
    else:
        normalized = normalized.replace(",", ".")
    try:
        number = float(normalized)
    except ValueError as error:
        raise ValueError(f"Regel {line_number}: ongeldige waarde voor {field_name}: {value!r}.") from error
    if not isfinite(number) or number <= 0:
        raise ValueError(f"Regel {line_number}: {field_name} moet een positief getal zijn.")
    return number


def _parse_quantity(value: str, line_number: int) -> int:
    number = _parse_number(value, "aantal", line_number)
    if not number.is_integer():
        raise ValueError(f"Regel {line_number}: aantal moet een geheel getal zijn.")
    return int(number)


def _parse_bool(value: str, line_number: int) -> bool:
    normalized = value.strip().lower()
    if normalized in {"ja", "j", "yes", "true", "1", "aan"}:
        return True
    if normalized in {"nee", "n", "no", "false", "0", "uit"}:
        return False
    raise ValueError(f"Regel {line_number}: roteren moet ja of nee zijn.")


def read_parts_csv(path: str | Path) -> list[Part]:
    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        dialect = _detect_dialect(sample)
        reader = csv.DictReader(handle, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("Het CSV-bestand heeft geen kopregel.")

        columns: dict[str, str] = {}
        for original in reader.fieldnames:
            normalized = _normalized_header(original or "")
            canonical = ALIASES.get(normalized)
            if canonical and canonical not in columns:
                columns[canonical] = original

        missing = [field for field in REQUIRED if field not in columns]
        if missing:
            raise ValueError(f"Ontbrekende CSV-kolommen: {', '.join(missing)}.")

        parts: list[Part] = []
        for row in reader:
            line_number = reader.line_num
            if None in row:
                raise ValueError(f"Regel {line_number}: meer waarden dan CSV-koppen.")
            if not any((value or "").strip() for value in row.values()):
                continue
            label = (row.get(columns["label"]) or "").strip()
            quantity = _parse_quantity(row.get(columns.get("aantal", ""), "") or "1", line_number)
            rotation_value = row.get(columns.get("roteren", ""), "") or "ja"
            parts.append(
                Part(
                    label=label,
                    width=_parse_number(row.get(columns["breedte"]) or "", "breedte", line_number),
                    height=_parse_number(row.get(columns["lengte"]) or "", "lengte", line_number),
                    thickness=_parse_number(row.get(columns["dikte"]) or "", "dikte", line_number),
                    quantity=quantity,
                    allow_rotation=_parse_bool(rotation_value, line_number),
                )
            )

    if not parts:
        raise ValueError("Het CSV-bestand bevat geen onderdelen.")
    return parts


def _csv_number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def write_parts_csv(path: str | Path, parts: list[Part] | tuple[Part, ...]) -> None:
    destination = Path(path)
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES, delimiter=";", lineterminator="\n")
        writer.writeheader()
        for part in parts:
            writer.writerow(
                {
                    "label": part.label,
                    "breedte": _csv_number(part.width),
                    "lengte": _csv_number(part.height),
                    "dikte": _csv_number(part.thickness),
                    "aantal": part.quantity,
                    "roteren": "ja" if part.allow_rotation else "nee",
                }
            )


def write_csv_template(path: str | Path) -> None:
    write_parts_csv(
        path,
        [
            Part("Voorbeeld kastzijde", 600, 2200, 18, 2, True),
            Part("Voorbeeld plank", 500, 800, 18, 4, True),
        ],
    )
