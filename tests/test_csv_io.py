from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from zaagplan.csv_io import read_parts_csv, write_csv_template, write_parts_csv
from zaagplan.models import Part


class CsvTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_dutch_semicolon_csv_with_decimal_commas_and_aliases(self) -> None:
        source = self.directory / "onderdelen.csv"
        source.write_text(
            "naam;breedte;lengte;plaatdikte;aantal;roteer\n"
            "Zijkant;600,5;2200;18;2;ja\n"
            "Front;400;300,5;18;1;nee\n",
            encoding="utf-8-sig",
        )
        parts = read_parts_csv(source)
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0], Part("Zijkant", 600.5, 2200, 18, 2, True))
        self.assertEqual(parts[1], Part("Front", 400, 300.5, 18, 1, False))

    def test_comma_csv(self) -> None:
        source = self.directory / "comma.csv"
        source.write_text(
            "label,breedte,lengte,dikte,aantal,roteren\nA,100,200,18,1,true\n",
            encoding="utf-8",
        )
        self.assertEqual(read_parts_csv(source), [Part("A", 100, 200, 18)])

    def test_roundtrip(self) -> None:
        destination = self.directory / "roundtrip.csv"
        expected = [Part("Zijkant", 600.5, 2200, 18, 2, True), Part("Front", 400, 300, 12, 1, False)]
        write_parts_csv(destination, expected)
        self.assertEqual(read_parts_csv(destination), expected)

    def test_template_can_be_imported(self) -> None:
        destination = self.directory / "sjabloon.csv"
        write_csv_template(destination)
        self.assertEqual(len(read_parts_csv(destination)), 2)

    def test_missing_column_is_rejected(self) -> None:
        source = self.directory / "missing.csv"
        source.write_text("label;breedte;lengte\nA;100;200\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "dikte"):
            read_parts_csv(source)

    def test_invalid_quantity_is_rejected(self) -> None:
        source = self.directory / "quantity.csv"
        source.write_text("label;breedte;lengte;dikte;aantal\nA;100;200;18;1,5\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "geheel getal"):
            read_parts_csv(source)

    def test_extra_values_are_rejected_cleanly(self) -> None:
        source = self.directory / "extra.csv"
        source.write_text("label;breedte;lengte;dikte\nA;100;200;18;extra\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "meer waarden"):
            read_parts_csv(source)

    def test_empty_csv_is_rejected(self) -> None:
        source = self.directory / "empty.csv"
        source.write_text("label;breedte;lengte;dikte\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "geen onderdelen"):
            read_parts_csv(source)


if __name__ == "__main__":
    unittest.main()
