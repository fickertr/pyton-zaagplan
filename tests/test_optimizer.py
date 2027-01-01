from __future__ import annotations

import unittest

from zaagplan.models import EPSILON, Part, Plan, SheetType
from zaagplan.optimizer import optimize


class OptimizerTests(unittest.TestCase):
    def assert_valid_plan(self, plan: Plan) -> None:
        expected = {
            (part_id, copy_index)
            for part_id, part in enumerate(plan.parts)
            for copy_index in range(part.quantity)
        }
        actual = set()
        for sheet in plan.sheets:
            placements = sheet.placements
            for placement in placements:
                key = (placement.part_id, placement.copy_index)
                self.assertNotIn(key, actual)
                actual.add(key)
                self.assertGreaterEqual(placement.x, plan.edge_margin - EPSILON)
                self.assertGreaterEqual(placement.y, plan.edge_margin - EPSILON)
                self.assertLessEqual(
                    placement.x + placement.width,
                    sheet.sheet_type.width - plan.edge_margin + EPSILON,
                )
                self.assertLessEqual(
                    placement.y + placement.height,
                    sheet.sheet_type.height - plan.edge_margin + EPSILON,
                )
                if placement.rotated:
                    self.assertAlmostEqual(placement.width, placement.original_height)
                    self.assertAlmostEqual(placement.height, placement.original_width)
                else:
                    self.assertAlmostEqual(placement.width, placement.original_width)
                    self.assertAlmostEqual(placement.height, placement.original_height)
                strip = sheet.strips[placement.strip_number - 1]
                self.assertIn(placement, strip.placements)
                self.assertAlmostEqual(placement.y, strip.y)
                self.assertLessEqual(placement.height, strip.height + EPSILON)

            for index, first in enumerate(placements):
                for second in placements[index + 1 :]:
                    horizontal_gap = max(first.x, second.x) - min(
                        first.x + first.width, second.x + second.width
                    )
                    vertical_gap = max(first.y, second.y) - min(
                        first.y + first.height, second.y + second.height
                    )
                    self.assertGreaterEqual(
                        max(horizontal_gap, vertical_gap),
                        plan.kerf - EPSILON,
                        f"Onderdelen overlappen of hebben te weinig zaagruimte: {first}, {second}",
                    )
        self.assertEqual(actual, expected)
        self.assertEqual(plan.placed_parts, plan.total_parts)

    def test_rotation_and_kerf(self) -> None:
        plan = optimize(
            [Part("Paneel", 500, 1000, 18, quantity=2)],
            [SheetType(1004, 1000, 18)],
            kerf=4,
        )
        self.assert_valid_plan(plan)
        self.assertEqual(len(plan.sheets), 1)
        placements = sorted(plan.sheets[0].placements, key=lambda placement: placement.x)
        self.assertEqual([placement.x for placement in placements], [0, 504])
        self.assertTrue(all(not placement.rotated for placement in placements))

    def test_rotation_is_used_when_required(self) -> None:
        plan = optimize(
            [Part("Lang paneel", 1300, 500, 18)],
            [SheetType(1000, 1400, 18)],
        )
        self.assert_valid_plan(plan)
        self.assertTrue(plan.sheets[0].placements[0].rotated)

    def test_rotation_can_be_disallowed(self) -> None:
        with self.assertRaisesRegex(ValueError, "Geen enkele plaatmaat"):
            optimize(
                [Part("Lang paneel", 1300, 500, 18, allow_rotation=False)],
                [SheetType(1000, 1400, 18)],
            )

    def test_multiple_thicknesses(self) -> None:
        plan = optimize(
            [Part("Achttien", 500, 500, 18), Part("Twaalf", 400, 400, 12)],
            [SheetType(1000, 1000, 18), SheetType(1000, 1000, 12)],
        )
        self.assert_valid_plan(plan)
        self.assertEqual(len(plan.sheets), 2)
        self.assertEqual({sheet.sheet_type.thickness for sheet in plan.sheets}, {12, 18})

    def test_quantity_can_require_multiple_sheets(self) -> None:
        plan = optimize([Part("Vierkant", 900, 900, 18, quantity=3)], [SheetType(1000, 1000, 18)])
        self.assert_valid_plan(plan)
        self.assertEqual(len(plan.sheets), 3)
        self.assertEqual(plan.placed_parts, 3)

    def test_optimization_goal_changes_sheet_choice(self) -> None:
        parts = [Part("Vierkant", 600, 600, 18, quantity=2)]
        sheets = [SheetType(600, 600, 18, "Klein"), SheetType(1204, 600, 18, "Groot")]
        material = optimize(parts, sheets, goal="material")
        fewest = optimize(parts, sheets, goal="sheets")
        self.assert_valid_plan(material)
        self.assert_valid_plan(fewest)
        self.assertEqual(len(material.sheets), 2)
        self.assertTrue(all(sheet.sheet_type.name == "Klein" for sheet in material.sheets))
        self.assertEqual(len(fewest.sheets), 1)
        self.assertEqual(fewest.sheets[0].sheet_type.name, "Groot")

    def test_edge_margin_reserves_usable_border(self) -> None:
        plan = optimize(
            [Part("Paneel", 100, 100, 18)],
            [SheetType(500, 500, 18)],
            edge_margin=25,
        )
        self.assert_valid_plan(plan)
        placement = plan.sheets[0].placements[0]
        self.assertEqual((placement.x, placement.y), (25, 25))
        self.assertEqual(plan.edge_margin, 25)

        with self.assertRaises(ValueError):
            optimize(
                [Part("Te groot", 450, 450, 18)],
                [SheetType(500, 500, 18)],
                edge_margin=30,
            )

    def test_sheet_prices_are_totalled(self) -> None:
        plan = optimize(
            [Part("Vierkant", 900, 900, 18, quantity=2)],
            [SheetType(1000, 1000, 18, "Plaat", 25.5)],
        )
        self.assertEqual(len(plan.sheets), 2)
        self.assertEqual(plan.total_price, 51)
        with self.assertRaises(ValueError):
            SheetType(1000, 1000, 18, price=-1)

    def test_missing_thickness_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Geen plaatmaat"):
            optimize([Part("Onderdeel", 100, 100, 6)], [SheetType(1000, 1000, 18)])

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            optimize([], [SheetType(1000, 1000, 18)])
        with self.assertRaises(ValueError):
            optimize([Part("Onderdeel", 100, 100, 18)], [])
        with self.assertRaises(ValueError):
            optimize([Part("Onderdeel", 100, 100, 18)], [SheetType(1000, 1000, 18)], kerf=-1)
        with self.assertRaises(ValueError):
            optimize([Part("Onderdeel", 100, 100, 18)], [SheetType(1000, 1000, 18)], goal="onbekend")
        with self.assertRaises(ValueError):
            optimize([Part("Onderdeel", 100, 100, 18)], [SheetType(1000, 1000, 18)], edge_margin=-1)


if __name__ == "__main__":
    unittest.main()
