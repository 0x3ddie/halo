"""Tests for the permanent TH19 population and its camp budget."""

import unittest

try:
    from . import roster
except ImportError:
    import roster


class RosterTests(unittest.TestCase):
    def test_disjoint_groups_and_profiles(self):
        groups = (roster.ELIXIR_TROOPS, roster.DARK_TROOPS, roster.SUPER_TROOPS)
        self.assertEqual(tuple(map(len, groups)), (19, 13, 17))
        self.assertEqual(set.union(set(), *groups), set(roster.ROSTER))
        self.assertEqual(sum(map(len, groups)), len(roster.ROSTER))
        for slug, unit in roster.ROSTER.items():
            self.assertRegex(slug, r"^[a-z]+(?:_[a-z]+)*$")
            self.assertIn(unit["domain"], {"air", "ground"})
            self.assertIn(
                unit["role"],
                {"any", "defense", "wall", "healer", "support", "resource"},
            )
            self.assertIs(type(unit["housing"]), int)
            for field in ("hp", "dps", "housing", "speed", "range"):
                self.assertGreater(unit[field], 0)
            self.assertEqual(roster.validate_army({slug: 1}), unit["housing"])

    def test_camp_budget_and_default(self):
        self.assertEqual(roster.ARMY_CAPACITY, 352)
        self.assertEqual(roster.validate_army(roster.DEFAULT_ARMY), 352)
        self.assertEqual(roster.validate_army({"barbarian": 352}), 352)
        self.assertEqual(roster.validate_army({"archer": 1}), 1)
        for bad in (
            {},
            [],
            {"wizard": 0},
            {"wizard": -1},
            {"wizard": 2.5},
            {"wizard": True},
            {"barbarian": 353},
            {"sky_wagon": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                roster.validate_army(bad)

    def test_super_troop_limit_uses_types(self):
        self.assertEqual(roster.validate_army({"super_archer": 2, "ice_hound": 2}), 104)
        self.assertEqual(roster.validate_army({"archer": 1, "super_archer": 2}), 25)
        with self.assertRaisesRegex(ValueError, "distinct super"):
            roster.validate_army(
                {"ice_hound": 1, "rocket_balloon": 1, "sneaky_goblin": 1}
            )

    def test_town_hall_19_squad_metadata(self):
        self.assertEqual(len(roster.SQUADS), 12)
        self.assertEqual(
            roster.SQUADS["pekka_titan_squad"], (44, {"pekka": 1, "electro_titan": 1})
        )
        self.assertEqual(roster.SQUADS["baby_dragon_squad"], (24, {"baby_dragon": 3}))
        for slug, (discounted, members) in roster.SQUADS.items():
            self.assertNotIn(slug, roster.ROSTER)
            self.assertLess(discounted, roster.validate_army(members))


if __name__ == "__main__":
    unittest.main()
