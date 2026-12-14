"""Small, deterministic mechanic checks. No benchmark holdout dependencies."""

import unittest
from collections import Counter
from .expert import sources, published
from .strategy_engine import StrategicRaid
from .test_strategy_defenses import layout


def battle(parts=(), mode=None):
    m = layout(parts)
    if mode:
        m["buildings"][1]["mode"] = mode
    return StrategicRaid(m, {"army": {"electro_dragon": 3}}, 77)


class Fidelity(unittest.TestCase):
    def test_source_modes_and_wall_cap(self):
        counts = Counter()
        for row in sources("dev"):
            m = published(row)
            self.assertEqual([p["source"] for p in m["placements"]], row["buildings"])
            e = StrategicRaid(m, {"army": {"dragon": 1}})
            self.assertEqual(Counter(e._wall_hp.values()), {15000: 150, 14000: 200})
            for b in e._buildings.values():
                if b["kind"] == "x_bow" and b.get("mode") == "ground-air":
                    self.assertEqual((b["range"], b["targets"]), (11.5, "both"))
                    counts["air"] += 1
                if b["kind"].startswith("guardian_shrine_"):
                    counts[b["kind"]] += 1
        self.assertEqual(counts["air"], 25)
        self.assertEqual(counts["guardian_shrine_logger"], 8)
        self.assertEqual(counts["guardian_shrine_smasher"], 3)

    def test_split_no_partial_debit(self):
        e = battle()
        a = dict(
            type="deploy_split",
            unit="electro_dragon",
            groups=[dict(side="W", slot=0, count=1), dict(side="S", slot=2, count=3)],
        )
        with self.assertRaises(ValueError):
            e.step(a)
        self.assertEqual((e.ticks, len(e._units), e._remaining["electro_dragon"]), (0, 0, 3))
        a["groups"][1]["count"] = 2
        e.step(a)
        self.assertEqual(len({(u.x, u.y) for u in e._units}), 2)
        self.assertEqual(e._remaining["electro_dragon"], 0)

    def test_spikes(self):
        e = battle([("s", "spiky_tower", 10, 10)])
        u = e._spawn("electro_dragon", 9, 9)[0]
        s = e._buildings["s"]
        e._wake([u])
        e._strike_structure(u, s, 100)
        self.assertEqual(u.hp, 8000)
        e.ticks = 1
        e._strike_structure(u, s, 100)
        self.assertEqual(u.hp, 7280)
        e._ability_hit("s", 5)
        e._strike_structure(u, s, 99999)
        self.assertEqual(u.hp, 7280)

    def test_charge_and_chain(self):
        e = battle([("a", "gold_storage", 10, 10), ("b", "gold_storage", 14, 10)])
        a, b = e._buildings["a"], e._buildings["b"]
        u = e._spawn("electro_dragon", 9, 10)[0]
        e._act(u)
        self.assertEqual(a["hp"], a["max_hp"])
        e.ticks = 2
        e._act(u)
        self.assertAlmostEqual(a["max_hp"] - a["hp"], 1907.5)
        self.assertEqual(len(e._arcs), 1)
        e.ticks = 3
        e._resolve_lightning()
        self.assertEqual(b["hp"], b["max_hp"])
        v = e._enemy("dragon", {"x": 12, "y": 10})
        e._arc(3, u, a, 100, False, [a])
        self.assertEqual(v.hp, 6220)
        self.assertEqual(b["max_hp"] - b["hp"], 64)

    def test_death_effect_persists(self):
        e = battle()
        u = e._spawn("electro_dragon", 36, 36)[0]
        u.hp = 0
        e._deaths()
        e._deaths()
        self.assertEqual(len(e._bolts), 6)
        self.assertEqual({b[3] for b in e._bolts}, {155})
        e.ticks = 4
        e._resolve_lightning()
        self.assertFalse(e._bolts)
        self.assertLess(e._buildings["hall"]["hp"], 11200)

    def test_rocket_direction(self):
        e = battle([("f", "firecracker_tower", 10, 10)])
        main, near, behind, side = [e._spawn("dragon", *p)[0] for p in [(14, 10), (14, 11), (17, 10), (14, 14)]]
        e._tower(e._buildings["f"])
        self.assertAlmostEqual(main.hp, 6300 - 501.76)
        self.assertEqual(main.hp, near.hp)
        self.assertTrue(main.hp < behind.hp < side.hp)
        self.assertEqual(side.hp, 6300)

    def test_tesla(self):
        e = battle([("t", "hidden_tesla", 12, 12)])
        u = e._spawn("dragon", 19, 12)[0]
        e._wake([u])
        self.assertEqual(len(e.observe()["buildings"]), 1)
        u.x = 18
        e._wake([u])
        self.assertEqual(len(e.observe()["buildings"]), 2)

    def test_defensive_spells(self):
        e = battle([("s", "spell_tower", 10, 10)], "poison")
        u = e._spawn("dragon", 15, 10)[0]
        for t in range(3):
            e.ticks = t
            e._defenses.begin_tick()
        self.assertTrue(e._defenses.poisoned(u))
        self.assertLess(u.hp, 6300)
        e = battle([("s", "spell_tower", 10, 10)], "invisibility")
        e._ability_hit("s", 1)
        e._defenses.begin_tick()
        self.assertTrue(e._spell_runtime.building_effects(e._buildings["s"], e)["untargetable"])
        e.ticks = 5
        self.assertFalse(e._defenses.concealed(e._buildings["s"]))

    def test_guardian_and_banner(self):
        m = layout([("g", "guardian_shrine_smasher", 10, 10)])
        m["placements"] = [dict(source_type="hero-banner", source=dict(x=11, y=11, mode="archer-queen"))]
        e = StrategicRaid(m, {"army": {"dragon": 1}})
        e._spawn("dragon", 12, 11)
        e._garrisons()
        e._garrisons()
        self.assertEqual(sorted(u.unit for u in e._defenders), ["archer_queen", "defending_smasher"])
