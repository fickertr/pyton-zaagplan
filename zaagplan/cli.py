from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from .csv_io import read_parts_csv
from .models import SheetType, format_mm, format_price
from .optimizer import optimize
from .panel_saw import panel_saw_cuts
from .pdf_export import write_pdf


def parse_sheet_spec(value: str) -> SheetType:
    normalized = value.strip().lower().replace("×", "x").replace(" ", "")
    fields = normalized.split("x")
    if len(fields) != 3:
        raise argparse.ArgumentTypeError("Gebruik de vorm BREEDTExLENGTExDIKTE, bijvoorbeeld 2440x1220x18.")
    try:
        width, height, thickness = (float(field.replace(",", ".")) for field in fields)
        return SheetType(width, height, thickness)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"Ongeldige plaatmaat: {value!r}.") from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zaagplan-cli",
        description="Maak van een onderdelen-CSV een geoptimaliseerd PDF-zaagplan.",
    )
    parser.add_argument("csv", type=Path, help="CSV-bestand met onderdelen")
    parser.add_argument(
        "--plaat",
        action="append",
        required=True,
        type=parse_sheet_spec,
        metavar="B x L x D",
        help="Beschikbare plaatmaat in mm; herhaal deze optie voor meerdere maten",
    )
    parser.add_argument("--zaagbreedte", type=float, default=4.0, help="Zaagbreedte in mm (standaard: 4)")
    parser.add_argument("--kantlijn", type=float, default=0.0, help="Vrije kantlijn rondom in mm (standaard: 0)")
    parser.add_argument(
        "--prijs-per-plaat",
        type=float,
        default=0.0,
        help="Prijs in euro voor elke gebruikte plaat (standaard: 0)",
    )
    parser.add_argument(
        "--doel",
        choices=("material", "sheets"),
        default="material",
        help="material = minste plaatoppervlakte, sheets = minste platen",
    )
    parser.add_argument("-o", "--output", type=Path, default=Path("zaagplan.pdf"), help="PDF-uitvoerbestand")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        parts = read_parts_csv(args.csv)
        sheet_types = [replace(sheet, price=args.prijs_per_plaat) for sheet in args.plaat]
        plan = optimize(
            parts,
            sheet_types,
            kerf=args.zaagbreedte,
            goal=args.doel,
            edge_margin=args.kantlijn,
        )
        destination = write_pdf(plan, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Fout: {error}\n")

    cut_count = sum(len(panel_saw_cuts(sheet, plan.kerf, plan.edge_margin)) for sheet in plan.sheets)
    print(
        f"Zaagplan opgeslagen als {destination}: {plan.placed_parts} onderdelen, "
        f"{len(plan.sheets)} platen, {plan.strip_count} stroken, {cut_count} volledige snedes, "
        f"benutting {plan.utilization * 100:.1f}%, zaagbreedte {format_mm(plan.kerf)} mm, "
        f"plaatprijs {format_price(plan.total_price)}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
