import json
import unittest
from collections import Counter
from copy import deepcopy

from . import strategy_curriculum as c
from .squad_combat import validate_mixed_camp


class CurriculumTests(unittest.TestCase):
    def test_complete_drafts_cover_catalog_and_preserve_every_other_field(self):
        seen = {k: set() for k in ("army", "squads", "cc_troops", "spells", "cc_spells", "siege", "heroes", "pets")}
        for seed in range(len(c.TROOP_COMBAT) + len(c.SQUAD_COMBAT)):
            for axis in c.AXES:
                pair = c.matched_drafts(seed, axis)
                self.assertEqual(pair, c.matched_drafts(seed, axis))
                changed = {k for k in pair[0] if pair[0][k] != pair[1][k]}
                self.assertTrue(changed and changed <= c.FIELDS[axis])
                for d in pair:
                    self.assertEqual(c.validate_loadout(d), d)
                    self.assertEqual(validate_mixed_camp(d["army"], d["squads"]), c.ARMY_CAPACITY)
                    for field, table, cap in (
                        ("cc_troops", c.TROOP_COMBAT, c.CC_CAPACITY),
                        ("spells", c.SPELLS, c.SPELL_CAPACITY),
                        ("cc_spells", c.SPELLS, c.CC_SPELL_CAPACITY),
                    ):
                        self.assertEqual(sum(table[k]["housing"] * n for k, n in d[field].items()), cap)
                    self.assertEqual(len(d["heroes"]), c.HERO_SLOTS)
                    self.assertEqual(len(set(d["heroes"].values())), c.HERO_SLOTS)
                    for field in c.FIELDS[axis]:
                        seen[field].update([d[field]] if field == "siege" else d[field])
                    if axis == "heroes":
                        seen["pets"].update(d["heroes"].values())
        expected = {
            "army": c.TROOP_COMBAT,
            "squads": c.SQUAD_COMBAT,
            "cc_troops": c.TROOP_COMBAT,
            "spells": c.SPELLS,
            "cc_spells": [k for k, v in c.SPELLS.items() if v["cc_donation"] == "listed"],
            "siege": c.SIEGE_COMBAT,
            "heroes": c.HERO_COMBAT,
            "pets": c.PET_COMBAT,
        }
        self.assertEqual(seen, {k: set(v) for k, v in expected.items()})

    @staticmethod
    def example_spell_obs():
        return {
            "ticks": 19,
            "width": 44,
            "height": 44,
            "remaining": {},
            "zones": {"W": [[0, 10]], "E": [[43, 10]]},
            "buildings": [
                {"kind": "town_hall", "x": 29, "y": 20, "hp": 100, "dps": 0, "id": "hall"},
                {"kind": "wizard_tower", "x": 25, "y": 20, "hp": 80, "dps": 10, "id": "wiz"},
            ],
            "walls": [[22, 18]],
            "units": [
                {"unit": "archer", "x": 20, "y": 18, "hp": 30, "max_hp": 80, "id": 3},
                {"unit": "archer_queen", "x": 18, "y": 21, "hp": 700, "max_hp": 1000, "id": 4},
            ],
            "defenders": [{"unit": "dragon", "x": 25, "y": 22, "hp": 100, "id": 90}],
            "fallen_hero_tiles": [{"hero": "barbarian_king", "x": 12, "y": 18}],
            "strategic_reserves": {"squads": {}, "heroes": {}, "cc_troops": {}, "spells": {}, "cc_spells": {}},
            "spell_state": {"recalled": []},
            "siege_remaining": None,
            "siege_unit_id": None,
            "cc_released": True,
        }

    def test_controller_handles_all_spell_types_and_stocks(self):
        for src in ("spells", "cc_spells"):
            for name, data in c.SPELLS.items():
                if src == "cc_spells" and data["cc_donation"] != "listed":
                    continue
                with self.subTest(src=src, name=name):
                    obs = self.example_spell_obs()
                    obs["strategic_reserves"][src][name] = 1
                    ctl = c.CurriculumController()
                    action = ctl(obs)
                    self.assertEqual([action["type"], action["spell"], action["source"]], ["cast", name, src])
                    self.assertEqual(ctl.normalized_uses, Counter({(src, name): 1}))
                    if name == "revive":
                        self.assertEqual((action["x"], action["y"]), (12, 18))
                    if name == "poison":
                        self.assertEqual((action["x"], action["y"]), (25, 22))

    def test_recall_redeploy_and_invalid_revive_or_poison(self):
        obs = self.example_spell_obs()
        ctl = c.CurriculumController()
        obs["strategic_reserves"]["spells"] = {"revive": 1, "poison": 1}
        obs["fallen_hero_tiles"].clear()
        obs["defenders"].clear()
        self.assertEqual(ctl(obs), {"type": "wait"})
        self.assertFalse(ctl.casts)
        obs["strategic_reserves"]["spells"]["recall"] = 1
        self.assertEqual(ctl(obs)["spell"], "recall")
        obs["spell_state"]["recalled"] = [{"unit": "archer", "id": 3, "hp": 30}]
        self.assertEqual(ctl(obs), {"type": "deploy_recalled", "side": "E", "slot": 0})

    @staticmethod
    def report(axis="camp", family="paired_rooms", tied=False):
        left, right = c.matched_drafts(2, axis)

        def arm(d, n):
            return {
                "draft": d,
                "result": {"stars": 1, "destroyed": n},
                "cast": {k: deepcopy(d[k]) for k in ("spells", "cc_spells")},
            }

        return {
            "seed": 0,
            "draft_seed": 2,
            "ruleset": c.RULESET,
            "axis": axis,
            "family": family,
            "left": arm(left, 40),
            "right": arm(right, 40 if tied else 41),
        }

    def test_ties_and_heldouts_never_become_instruction_rows(self):
        self.assertIsNone(c.training_pair(self.report(tied=True)))
        for family in [*c.FAMILIES["dev"], *c.FAMILIES["test"], *c.FAMILIES["published"], *c.FAMILIES["reference"]]:
            with self.assertRaisesRegex(ValueError, "only training maps"):
                c.training_pair(self.report(family=family))
        with self.assertRaisesRegex(ValueError, "procedural"):
            c.compare(c.FAMILIES["published"][0], 0, "camp")
        r = self.report()
        pair = c.training_pair(r)
        self.assertEqual(json.loads(pair["chosen"][0]["content"]), r["right"]["draft"])
        self.assertEqual(json.loads(pair["rejected"][0]["content"]), r["left"]["draft"])
        prompt = json.loads(pair["prompt"][1]["content"])
        self.assertFalse(
            set(prompt) & {"id", "seed", "draft_seed", "family", "score", "loadout", "reserves", "result", "traps"}
        )
        self.assertEqual([r["kind"] for r in prompt["revealed_traps"]], ["giga_bomb"])  # Visible in scout mode.
        r["left"]["draft"]["army"] = {"archer": 1}
        with self.assertRaisesRegex(ValueError, "does not match"):
            c.training_pair(r)

    def test_changed_unused_spell_quantities_are_audited_and_skipped(self):
        r = self.report(axis="spells")
        self.assertTrue(c.training_pair(r))
        src = "spells"
        for side, other in (("left", "right"), ("right", "left")):
            for k, n in r[side]["draft"][src].items():
                if n > r[other]["draft"][src].get(k, 0):
                    r[side]["cast"][src][k] = n - 1
                    self.assertIn([src, k], c.unexercised_changed_spells(r))
                    self.assertIsNone(c.training_pair(r))
                    return
        self.fail("expected distinct home spell stock")
