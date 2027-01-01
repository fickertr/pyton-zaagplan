from __future__ import annotations

import argparse
import tempfile
import unittest
from pathlib import Path

from zaagplan.cli import main, parse_sheet_spec
from zaagplan.csv_io import write_parts_csv
from zaagplan.models import Part


class CliTests(unittest.TestCase):
    def test_parse_sheet_spec(self) -> None:
        sheet = parse_sheet_spec("2440,5x1220x18")
        self.assertEqual((sheet.width, sheet.height, sheet.thickness), (2440.5, 1220, 18))

    def test_invalid_sheet_spec(self) -> None:
        with self.assertRaises(argparse.ArgumentTypeError):
            parse_sheet_spec("2440x1220")

    def test_cli_creates_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "onderdelen.csv"
            destination = root / "output" / "zaagplan.pdf"
            write_parts_csv(source, [Part("Plank", 500, 800, 18, 2)])
            result = main(
                [
                    str(source),
                    "--plaat",
                    "1000x1000x18",
                    "--zaagbreedte",
                    "4",
                    "--kantlijn",
                    "10",
                    "--prijs-per-plaat",
                    "12.5",
                    "--doel",
                    "material",
                    "--output",
                    str(destination),
                ]
            )
            self.assertEqual(result, 0)
            self.assertTrue(destination.is_file())
            data = destination.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-1.4"))
            text = data.decode("cp1252")
            self.assertIn("Kantlijn rondom: 10 mm", text)
            self.assertIn("Totale plaatprijs: € 25,00", text)


if __name__ == "__main__":
    unittest.main()
