"""Cross-component checks for the model contract, battle, and train/holdout boundary."""

import json
import unittest
from copy import deepcopy

from .model import ModelPolicy, build_messages
from .runner import verify_replay
from .strategy_engine import StrategicRaid
from .strategy_learning import preferences
from .strategy_maps import strategy_map
from .strategy_policy import inspect_card, wall_lines
from .strategy_rules import BUILDINGS, RULESET, decode_garrison, validate_loadout
from .strategy_runner import candidate_loadouts, run_strategy, scouting


def basic():
    return {
        "id": "check",
        "width": 13,
        "height": 11,
        "walls": [],
        "buildings": [{"id": "hq", "kind": "town_hall", "x": 9, "y": 5, "footprint": [8, 4, 3, 3]}],
    }


class StrategicRaidTest(unittest.TestCase):
    def test_housing_cargo_and_single_release(self):
        for bad in [
            {"army": {"golem": 12}},
            {"cc_troops": {"dragon": 4}},
            {"spells": {"freeze": 12}},
            {"cc_spells": {"freeze": 5}},
            {"heroes": {"barbarian_king": "unicorn", "archer_queen": "unicorn"}},
        ]:
            with self.assertRaises(ValueError):
                validate_loadout(bad)
        a = {"siege": "wall_wrecker", "cc_troops": {"golem": 2}, "army": {"archer": 1}}
        e = StrategicRaid(basic(), a)
        e.step({"type": "deploy_siege", "side": "W", "slot": 2})
        before = e.observe()
        with self.assertRaises(ValueError):
            e.step({"type": "deploy_cc", "side": "E", "slot": 0})
        self.assertEqual(before, e.observe())
        o = e.step({"type": "open_siege"})
        self.assertEqual([v["unit"] for v in o["units"]], ["golem", "golem"])
        self.assertTrue(o["cc_released"])
        with self.assertRaises(ValueError):
            e.step({"type": "open_siege"})

    def test_runtime_does_not_use_scaled_rate_as_damage(self):
        e = StrategicRaid(basic(), {"army": {"super_witch": 1}})
        [u] = e._spawn("super_witch", 7, 5)
        b = e._buildings["hq"]
        self.assertEqual(u.hp, 4450)
        self.assertEqual(b["hp"], 11200)
        e._act(u)
        # Attacks at t=0.0 and 0.7; DPS 510 is never substituted as the hit.
        self.assertEqual(11200 - b["hp"], 2 * 357)
        e.ticks = 1
        e._act(u)
        self.assertEqual(11200 - b["hp"], 3 * 357)

    def test_cast_is_consumed_from_chosen_pool(self):
        a = {"army": {"archer": 1}, "spells": {"freeze": 1}, "cc_spells": {"freeze": 1}}
        e = StrategicRaid(basic(), a)
        with self.assertRaises(ValueError):
            e.step({"type": "cast", "source": "cc_spells", "spell": "freeze", "x": -1, "y": 0})
        self.assertEqual(e.ticks, 0)
        o = e.step({"type": "cast", "source": "cc_spells", "spell": "freeze", "x": 2, "y": 4})
        self.assertEqual(o["strategic_reserves"]["cc_spells"]["freeze"], 0)
        self.assertEqual(o["strategic_reserves"]["spells"]["freeze"], 1)

    def test_model_can_inspect_then_draft_and_play(self):
        calls = []

        class LocalModel(ModelPolicy):
            def _reply(self, obs, draft, *, messages=None):
                calls.append(deepcopy(messages))
                if len(calls) == 1:
                    return {"type": "inspect", "id": "super_witch", "group": "troops"}
                if draft:
                    return {
                        "army": {"super_witch": 6},
                        "cc_spells": {},
                        "heroes": {},
                        "squads": {},
                        "siege": "siege_barracks",
                        "cc_troops": {"golem": 2},
                        "spells": {"freeze": 3},
                    }
                return {"type": "deploy_siege", "side": "E", "slot": 1}

        client = LocalModel("http://127.0.0.1:8000/v1", "fixture")
        o = scouting(strategy_map("paired_rooms", 0), 0)
        public = json.loads(build_messages(o, draft=True)[1]["content"])
        self.assertEqual(public["rulebook"]["capacities"]["cc_housing"], 60)
        self.assertEqual(len(public["rulebook"]["troops"]), 49)
        self.assertEqual(len(public["rulebook"]["siege"]), 9)
        self.assertEqual(len(public["rulebook"]["spells"]), 19)
        self.assertEqual(len(public["rulebook"]["squads"]), 12)
        self.assertNotIn("loadout", public)
        self.assertNotIn("family", public)
        self.assertNotIn("seed", public)
        drafted = client.draft(o)
        self.assertEqual(drafted["army"], {"super_witch": 6})
        self.assertEqual(json.loads(calls[1][-1]["content"])["source_card"]["damage_per_attack"], 357)
        e = StrategicRaid(basic(), drafted)
        out = e.step(client(e.observe()))
        self.assertIsNotNone(out["siege_unit_id"])
        self.assertIn("source_url", inspect_card("siege", "wall_wrecker")["source_card"])

    def test_generator_and_split_boundaries(self):
        a = strategy_map("paired_rooms", 0)
        self.assertEqual(a, strategy_map("paired_rooms", 0))
        self.assertNotEqual(a, strategy_map("paired_rooms", 1))
        self.assertEqual(a["width"], 44)
        e = StrategicRaid(a, candidate_loadouts()["hogs"])
        self.assertTrue(all(v == 15000 for v in e._wall_hp.values()))
        synthetic = e.observe()
        self.assertTrue(all(b["combat_profile"].startswith("wiki/") for b in synthetic["buildings"]))
        self.assertEqual(BUILDINGS["air_defense"]["dps"], 790)
        for family in ["split_keep", "crossroads", "central_cc_longshot"]:
            with self.assertRaises(ValueError):
                preferences(family, 0, {})
        equal = {k: {"stars": 1, "destruction_pct": 50} for k in candidate_loadouts()}
        self.assertEqual(preferences("paired_rooms", 0, equal), [])

    def test_public_geometry_roundtrips_and_unknown_cc_is_rejected(self):
        layout = strategy_map("central_cc_longshot", 0)
        o = scouting(layout, 0)
        recovered = set()
        for x, y, n in wall_lines(o["walls"]):
            recovered.update((x + i if n > 0 else x, y if n > 0 else y + i) for i in range(abs(n)))
        self.assertEqual(recovered, {tuple(w) for w in o["walls"]})
        cards = json.loads(build_messages(o, draft=True)[1]["content"])
        all_buildings = {
            (k, x, y, w, h, hp)
            for k, w, h, hp, dps, reach, target, positions in cards["buildings"]
            for x, y, *_ in positions
        }
        self.assertEqual(all_buildings, {(b["kind"], *b["footprint"], b["hp"]) for b in o["buildings"]})
        self.assertEqual([trap["kind"] for trap in cards["revealed_traps"]], ["giga_bomb"])
        self.assertEqual(
            decode_garrison("1x76-2x10-1x1-1x63"), {"ice_hound": 1, "minion": 2, "archer": 1, "inferno_dragon": 1}
        )
        with self.assertRaises(ValueError):
            decode_garrison("1x999999")
        with self.assertRaises(ValueError):
            decode_garrison("4x13")

    def test_ice_hound_offense_and_defense_have_separate_spawn_counts(self):
        env = StrategicRaid(basic(), {"army": {"archer": 1}})
        h = env._enemy("ice_hound", {"x": 3, "y": 4})
        h.hp = 0
        env._deaths()
        self.assertEqual([u.unit for u in env._defenders], ["ice_pup"] * 14)

    def test_verifier_detects_tampering_and_hides_garrison(self):
        replay = run_strategy("central_cc_longshot", 0, loadout={"army": {"archer": 1}})
        self.assertEqual(replay["ruleset"], RULESET)
        self.assertEqual(verify_replay(replay), replay["result"])
        first = replay["frames"][0]["observation"]
        self.assertFalse(first["defenders"])
        self.assertNotIn("garrison", json.loads(build_messages(first, draft=True)[1]["content"]))
        replay["frames"][-1]["observation"]["stars"] = 99
        with self.assertRaises(ValueError):
            verify_replay(replay)
