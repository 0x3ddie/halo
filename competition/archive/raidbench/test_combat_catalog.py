import unittest

from .combat_catalog import (
    HERO_COMBAT,
    PET_COMBAT,
    PROFILES,
    SIEGE_COMBAT,
    SUMMON_COMBAT,
    TROOP_COMBAT,
    combat_at_level,
)
from .roster import ROSTER


class CombatCatalogTests(unittest.TestCase):
    def test_coverage_and_pinned_sources(self):
        self.assertEqual(set(TROOP_COMBAT), set(ROSTER))
        self.assertEqual([len(s) for s in (SIEGE_COMBAT, SUMMON_COMBAT, HERO_COMBAT, PET_COMBAT)], [9, 13, 6, 12])
        for slug, item in PROFILES.items():
            with self.subTest(unit=slug):
                self.assertTrue(item["source_url"].endswith(f"?oldid={item['revision']}"))
                self.assertTrue(item["wiki_url"].startswith("https://clashofclans.fandom.com/wiki/"))
                self.assertGreater(item["hp"], 0)
                self.assertGreaterEqual(item["movement_speed"], 0)
                self.assertIn(item["domain"], ("ground", "air"))
                self.assertTrue(item["target_domains"])
                self.assertNotEqual(item["dps"], -1)
                self.assertEqual(item["immune_to_spells"], slug in SIEGE_COMBAT)

    def test_hit_not_dps_and_reference_ranges(self):
        self.assertEqual(
            (TROOP_COMBAT["super_witch"]["dps"], TROOP_COMBAT["super_witch"]["damage_per_attack"]), (510, 357)
        )
        self.assertEqual(TROOP_COMBAT["super_witch"]["attack_interval_s"], 0.7)
        self.assertEqual(TROOP_COMBAT["dragon"]["range_tiles"], 3)
        self.assertEqual(TROOP_COMBAT["super_dragon"]["level"], 14)
        self.assertEqual(TROOP_COMBAT["healer"]["heal_per_attack"], 58.8)
        self.assertEqual(TROOP_COMBAT["healer"]["dps"], 0)
        self.assertEqual(TROOP_COMBAT["wall_breaker"]["wiki_level_stats"]["Damage vs. Walls"], 5360)
        self.assertEqual(TROOP_COMBAT["ruin_witch"]["dps"], 0)
        self.assertEqual(TROOP_COMBAT["ruin_witch"]["wiki_level_stats"]["Damage per Second"], 29)
        self.assertEqual(TROOP_COMBAT["furnace"]["damage_per_attack"], None)

    def test_split_headers_offense_defense_ramps_and_payloads(self):
        self.assertEqual(TROOP_COMBAT["ice_hound"]["wiki_level_stats"]["Ice Pups Spawned / On Defense"], 14)
        self.assertEqual(TROOP_COMBAT["ice_hound"]["wiki_level_stats"]["Ice Pups Spawned / On Offense"], 18)
        self.assertEqual(TROOP_COMBAT["inferno_dragon"]["wiki_level_stats"]["Damage per Second / After 3.2s"], 1860)
        self.assertEqual(SUMMON_COMBAT["firemite"]["wiki_level_stats"]["Flame Maximum DPS / On Defense"], 145)
        self.assertEqual(SUMMON_COMBAT["firemite"]["wiki_level_stats"]["Flame Maximum DPS / On Offense"], 150)
        self.assertEqual(SIEGE_COMBAT["sky_wagon"]["additional_stats"]["barrel_payload"]["Troop Levels / Minions"], 13)
        self.assertEqual(SIEGE_COMBAT["troop_launcher"]["dps"], 0)
        self.assertEqual(HERO_COMBAT["grand_warden"]["domain_options"], ["ground", "air"])

    def test_lower_level_payloads_never_use_max_or_event_stats(self):
        lower = combat_at_level("balloon", 12)
        self.assertLess(lower["damage_per_attack"], TROOP_COMBAT["balloon"]["damage_per_attack"])
        self.assertEqual(lower["level"], 12)
        self.assertEqual(lower["wiki_level_stats"]["Level"], 12)
        self.assertEqual(
            combat_at_level("sky_wagon", 1)["additional_stats"]["barrel_payload"]["Troop Levels / Minions"], 10
        )
        self.assertEqual(combat_at_level("big_boy", None)["damage_per_attack"], 700)
        with self.assertRaises(ValueError):
            combat_at_level("super_dragon", 3)  # wiki marks this as an event-only profile
        with self.assertRaises(ValueError):
            combat_at_level("balloon", 999)
