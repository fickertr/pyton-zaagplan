from __future__ import annotations

import unittest

from zaagplan.models import Part, Placement, Sheet, SheetType, Strip
from zaagplan.optimizer import optimize
from zaagplan.panel_saw import SawCut, panel_saw_cuts, validate_panel_saw_sheet


class PanelSawTests(unittest.TestCase):
    def assert_full_cuts(self, cuts: list[SawCut]) -> None:
        self.assertEqual([cut.sequence for cut in cuts], list(range(1, len(cuts) + 1)))
        for cut in cuts:
            workpiece = cut.workpiece
            if cut.orientation == "X":
                self.assertEqual(cut.start, workpiece.y)
                self.assertEqual(cut.end, workpiece.bottom)
                self.assertGreater(cut.position, workpiece.x)
                self.assertLess(cut.position, workpiece.right)
                self.assertTrue(cut.reach.startswith("Y "))
            else:
                self.assertEqual(cut.start, workpiece.x)
                self.assertEqual(cut.end, workpiece.right)
                self.assertGreater(cut.position, workpiece.y)
                self.assertLess(cut.position, workpiece.bottom)
                self.assertTrue(cut.reach.startswith("X "))
            self.assertIn("zaag volledig", cut.instruction)

    def test_full_cut_sequence_releases_different_part_heights(self) -> None:
        plan = optimize(
            [Part("Groot", 500, 500, 18), Part("Laag", 300, 200, 18)],
            [SheetType(1000, 600, 18)],
            kerf=4,
            edge_margin=10,
        )
        cuts = panel_saw_cuts(plan.sheets[0], plan.kerf, plan.edge_margin)
        self.assert_full_cuts(cuts)
        self.assertEqual(len(cuts), 8)
        self.assertEqual([cut.position for cut in cuts[:4]], [10, 990, 10, 590])
        self.assertEqual(cuts[4].workpiece.label, "Plaat 1")
        self.assertEqual(cuts[5].workpiece.label, "Strook 1")
        self.assertEqual(cuts[-1].workpiece.label, "Kolom 1.2")
        self.assertEqual(cuts[-1].position, 210)

    def test_full_sheet_part_needs_no_cuts(self) -> None:
        plan = optimize(
            [Part("Volledig", 500, 500, 18, allow_rotation=False)],
            [SheetType(500, 500, 18)],
        )
        self.assertEqual(panel_saw_cuts(plan.sheets[0], plan.kerf, plan.edge_margin), [])

    def test_small_offcuts_after_last_strip_and_part(self) -> None:
        plan = optimize(
            [Part("Bijna volle plaat", 710, 620, 12, allow_rotation=False)],
            [SheetType(721, 631, 12)],
            kerf=4,
            edge_margin=5,
        )
        cuts = panel_saw_cuts(plan.sheets[0], plan.kerf, plan.edge_margin)
        self.assert_full_cuts(cuts)
        self.assertEqual([cut.position for cut in cuts], [5, 716, 5, 626, 625, 715])

    def test_non_guillotine_placement_is_rejected(self) -> None:
        sheet = Sheet(1, SheetType(500, 500, 18))
        strip = Strip(1, 0, 100)
        strip.placements.append(
            Placement(
                part_id=0,
                copy_index=0,
                label="Versprongen",
                original_width=100,
                original_height=100,
                x=50,
                y=0,
                width=100,
                height=100,
                rotated=False,
                strip_number=1,
            )
        )
        sheet.strips.append(strip)
        with self.assertRaisesRegex(RuntimeError, "vorige volledige snede"):
            validate_panel_saw_sheet(sheet, kerf=4, edge_margin=0)


if __name__ == "__main__":
    unittest.main()
