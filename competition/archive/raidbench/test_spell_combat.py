"""Mechanic and source regression checks for the offline strategic spell module."""

import unittest
from types import SimpleNamespace as NS

from .spell_combat import CC_SPELL_CAPACITY, SPELL_CAPACITY, SPELL_SUMMONS, SPELLS, SpellRuntime, validate_spell_stock


class World:
    width = 20
    height = 20
    seed = 2
    ticks = 0

    def __init__(self):
        self._units = []
        self._defenders = []
        self._fallen_heroes = []
        self._fields = {}
        self._spec = {
            **SPELL_SUMMONS,
            **{
                k: {"hp": 5000, "domain": d, "role": r, "housing": h}
                for k, d, r, h in [
                    ("giant", "ground", "defense", 5),
                    ("dragon", "air", "any", 20),
                    ("archer_queen", "ground", "any", 25),
                    ("battle_blimp", "air", "any", 1),
                ]
            },
        }
        self._buildings = {
            k: {"id": k, "kind": k, "x": 5, "y": 4, "hp": 10000, "max_hp": 10000}
            for k in ("town_hall", "air_defense", "clan_castle", "gold_storage", "spiky_tower")
        }
        self._wall_hp = {(5, 5): 10000, (15, 15): 10000}
        self._owner = {}
        self.seq = 0

    def _spawn(self, unit, x, y, count=1):
        for _ in range(count):
            self.seq += 1
            self._units.append(NS(id=self.seq, unit=unit, x=x, y=y, hp=self._spec[unit]["hp"]))

    def _is_hero(self, u):
        return u.unit == "archer_queen"

    def _revive(self, u, hp):
        self._fallen_heroes.remove(u)
        u.hp = hp
        self._units.append(u)

    def _is_siege(self, u):
        return u.unit == "battle_blimp"

    def advance(self, r, n=1):
        for _ in range(n):
            r.before_tick(self)
            self.ticks += 1
            r.after_tick(self)


class SpellTests(unittest.TestCase):
    def setUp(self):
        self.e = World()
        self.r = SpellRuntime()

    def cast(self, k, x=5, y=5):
        self.r.cast(k, x, y, self.e)

    def unit(self, k, x=5, y=5):
        self.e._spawn(k, x, y)
        return self.e._units[-1]

    def test_catalog_and_draft(self):
        self.assertEqual(len(SPELLS), 19)
        self.assertEqual((SPELL_CAPACITY, CC_SPELL_CAPACITY), (11, 4))
        self.assertTrue(all("oldid=" in s["source"] for s in SPELLS.values()))
        self.assertEqual(SPELLS["lightning"]["stats"]["damage_per_cast"], 760)
        self.assertEqual(validate_spell_stock({"lightning": 1, "rage": 5}), 11)
        self.assertEqual(validate_spell_stock({"clone": 1, "freeze": 1}, donated=True), 4)
        self.assertEqual(validate_spell_stock({}), 0)
        for m in ({"rage": 6}, {"rage": True}, {"revive": 1}, {"bogus": 1}):
            with self.assertRaises(ValueError):
                validate_spell_stock(m)
        with self.assertRaises(ValueError):
            validate_spell_stock({"heroic": 1}, donated=True)
        self.assertEqual(validate_spell_stock({"revive": 1}, heroes_available=True), 2)

    def test_lightning_damage_and_immunities(self):
        self.cast("lightning")
        b = self.e._buildings
        self.assertEqual(b["air_defense"]["hp"], 9240)
        self.assertEqual(self.e._wall_hp[(5, 5)], 9240)
        for k in ("town_hall", "clan_castle", "gold_storage"):
            self.assertEqual(b[k]["hp"], 10000)
        self.assertEqual(self.e._wall_hp[(15, 15)], 10000)
        self.cast("overgrowth")
        self.cast("lightning")
        self.assertEqual(b["air_defense"]["hp"], 9240)
        self.assertEqual(self.e._wall_hp[(5, 5)], 8480)
        with self.assertRaises(ValueError):
            self.cast("freeze", 20, 0)

    def test_earthquake_target_decay(self):
        self.r.before_tick(self.e)
        for _ in range(3):
            self.cast("earthquake")
        self.assertIn((5, 5), self.e._wall_hp)
        self.cast("earthquake")
        self.assertNotIn((5, 5), self.e._wall_hp)
        self.assertIn((15, 15), self.e._wall_hp)
        self.assertAlmostEqual(self.e._buildings["town_hall"]["hp"], 10000 - 2900 * sum(1 / i for i in (1, 3, 5, 7)))
        self.assertEqual(self.e._buildings["gold_storage"]["hp"], 10000)

    def test_heal_is_41_pulses_and_hero_and_siege(self):
        a = self.unit("giant")
        h = self.unit("archer_queen")
        s = self.unit("battle_blimp")
        for u in (a, h, s):
            u.hp = 1
        self.cast("healing")
        self.e.advance(self.r)
        self.assertEqual(a.hp, 341)
        self.e.advance(self.r, 13)
        self.assertEqual(a.hp, 3486)
        self.assertAlmostEqual(h.hp, 1917.75)
        self.assertEqual(s.hp, 1)

    def test_freeze_overgrowth_and_invisibility(self):
        b = self.e._buildings
        self.cast("freeze")
        self.assertTrue(self.r.building_effects(b["air_defense"], self.e)["disabled"])
        self.assertFalse(self.r.building_effects(b["spiky_tower"], self.e)["disabled"])
        self.e.advance(self.r, 6)
        self.assertFalse(self.r.building_effects(b["air_defense"], self.e)["disabled"])
        self.cast("invisibility")
        f = self.r.building_effects(b["air_defense"], self.e)
        self.assertTrue(f["untargetable"])
        self.assertFalse(f["invulnerable"])
        self.cast("overgrowth")
        self.assertTrue(self.r.building_effects(b["air_defense"], self.e)["invulnerable"])

    def test_utility_and_stacking(self):
        a = self.unit("giant")
        b = self.unit("dragon")
        for k in ("jump", "rage", "haste", "heroic", "rage", "angry"):
            self.cast(k)
        self.r.before_tick(self.e)
        eff = self.r.unit_effects(b, self.e)
        self.assertTrue(eff["pass_walls"] and eff["prefer_defenses"])
        self.assertEqual(eff["speed_add"], 7.5)
        self.assertEqual(eff["damage_mult"], 2.9)
        self.assertEqual(self.r.unit_effects(a, self.e)["speed_add"], 3.75)
        self.cast("ice_block")
        b.x = 16
        eff = self.r.unit_effects(b, self.e)
        self.assertTrue(eff["disabled"])
        self.assertAlmostEqual(eff["incoming_mult"], 0.04)
        c = self.unit("giant")
        self.assertFalse(self.r.unit_effects(c, self.e)["disabled"])

    def test_summons_and_clone_expiry(self):
        self.cast("bat")
        self.cast("skeleton")
        self.cast("totem")
        self.e.advance(self.r, 20)
        self.assertEqual(sum(u.unit == "spell_bat" for u in self.e._units), 29)
        self.assertEqual(sum(u.unit == "spell_skeleton" for u in self.e._units), 19)
        self.assertEqual(next(u.hp for u in self.e._units if u.unit == "spell_totem"), 14000 - 20 * 334)
        self.e._units.clear()
        self.unit("dragon")
        self.cast("clone")
        self.e.advance(self.r)
        self.assertEqual(len(self.e._units), 3)
        self.e.advance(self.r, 29)
        self.assertEqual(len(self.e._units), 1)

    def test_recall_preserves_wounds_and_revive_needs_a_hero(self):
        a = self.unit("giant")
        a.hp = 128
        self.unit("battle_blimp")
        self.cast("recall")
        self.assertEqual(len(self.r.recalled), 1)
        self.r.redeploy_recalled(0, 0, self.e)
        self.assertEqual((a.x, a.y, a.hp), (0, 0, 128))
        with self.assertRaises(ValueError):
            self.cast("revive")
        h = self.unit("archer_queen")
        self.e._units.remove(h)
        h.hp = 0
        self.e._fallen_heroes.append(h)
        self.cast("revive")
        self.assertEqual(h.hp, 4000)
        self.assertIn(h, self.e._units)

    def test_poison_hits_only_defenders_and_caps_dps(self):
        a = self.unit("dragon")
        d = self.unit("giant")
        self.e._units.remove(d)
        self.e._defenders.append(d)
        self.cast("poison")
        self.e.advance(self.r, 5)
        self.assertEqual(a.hp, 5000)
        self.assertEqual(self.e._buildings["air_defense"]["hp"], 10000)
        old = d.hp
        self.e.advance(self.r)
        self.assertEqual(old - d.hp, 400)
        self.assertEqual(self.r.defender_effects(d, self.e)["attack_rate_mult"], 0.25)
        self.assertAlmostEqual(self.r.defender_effects(d, self.e)["speed_mult"], 0.47)
