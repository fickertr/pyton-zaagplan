from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from zaagplan.models import Part, SheetType, format_price
from zaagplan.optimizer import optimize
from zaagplan.pdf_export import build_pdf, write_pdf


class PdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = optimize(
            [Part("Kastzijde", 600, 1200, 18, 2), Part("Plank", 400, 500, 18, 2)],
            [SheetType(1500, 1500, 18, "Testplaat", 42.5)],
            kerf=4,
            edge_margin=10,
        )
        self.created_at = datetime(2026, 2, 1, 3, 4, tzinfo=timezone.utc)

    def test_pdf_structure_and_content(self) -> None:
        data = build_pdf(self.plan, self.created_at)
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.endswith(b"%%EOF\n"))
        self.assertGreaterEqual(data.count(b"/Type /Page "), 1 + len(self.plan.sheets))
        text = data.decode("cp1252")
        self.assertIn("Kastzijde", text)
        self.assertIn("01-02-2026 03:04 UTC", text)
        self.assertIn("Strook 1", text)
        self.assertIn("Platenzaag - volledige kant-tot-kant snedes", text)
        self.assertIn("Volledig bereik", text)
        self.assertIn("Kantlijn rondom: 10 mm", text)
        self.assertIn(f"Totale plaatprijs: {format_price(self.plan.total_price)}", text)
        startxref = int(text.rsplit("startxref\n", 1)[1].splitlines()[0])
        self.assertEqual(text[startxref : startxref + 4], "xref")

    def test_write_pdf_creates_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "nested" / "zaagplan.pdf"
            result = write_pdf(self.plan, destination, self.created_at)
            self.assertEqual(result, destination)
            self.assertTrue(destination.is_file())
            self.assertGreater(destination.stat().st_size, 1000)

    def test_large_plan_paginates(self) -> None:
        plan = optimize(
            [Part(f"Onderdeel {index}", 100, 100, 18) for index in range(70)],
            [SheetType(500, 500, 18)],
            kerf=2,
        )
        data = build_pdf(plan, self.created_at)
        self.assertGreater(data.count(b"/Type /Page "), 2)
        self.assertTrue(data.endswith(b"%%EOF\n"))


if __name__ == "__main__":
    unittest.main()
