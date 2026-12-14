import unittest
from math import cos, radians, sin
from types import SimpleNamespace

from .layouts import get_layout
from .strategy_defenses import DefenseState
from .strategy_engine import StrategicRaid


def layout(parts):
    return {
        "id": "defense_test",
        "width": 44,
        "height": 44,
        "walls": [],
        "buildings": [
            {"id": name, "kind": kind, "x": x, "y": y, "footprint": [x, y, 1, 1]}
            for name, kind, x, y in [("hall", "town_hall", 36, 36), *parts]
        ],
    }


def board(parts):
    raid_layout = layout(parts)
    e = StrategicRaid(raid_layout, {"army": {"archer": 1}})
    d = DefenseState(e, raid_layout)
    return e, d


def tick(e, d, t):
    e.ticks = t
    d.begin_tick()


class StrategicDefenseTests(unittest.TestCase):
    def test_published_directions_and_cones(self):
        raid_layout = get_layout("central_cc_longshot")
        e = StrategicRaid(raid_layout, {"army": {"archer": 1}})
        d = DefenseState(e, raid_layout)
        found = {}
        for b in e._buildings.values():
            if b["kind"] not in {"firespitter", "air_sweeper"}:
                continue
            x, y, w, h = b["footprint"]
            cx = x + (w - 1) / 2
            cy = y + (h - 1) / 2
            angle = d.facing[b["id"]]
            found[(b["kind"], x, y)] = angle

            def permitted(a, b=b, cx=cx, cy=cy):
                return d.in_facing(b, SimpleNamespace(x=cx + 8 * cos(radians(a)), y=cy + 8 * sin(radians(a))))

            width = 75 if b["kind"] == "firespitter" else 52.5
            self.assertTrue(permitted(angle))
            self.assertTrue(permitted(angle + width))
            self.assertFalse(permitted(angle + width + 0.01))
        self.assertEqual(
            found,
            {
                ("air_sweeper", 25, 31): 225,
                ("air_sweeper", 25, 11): 135,
                ("firespitter", 20, 31): 270,
                ("firespitter", 20, 11): 90,
            },
        )
        self.assertEqual(len(d.towers), 2)
        self.assertEqual(len(d.builders), 5)

    def test_rage_dwell_and_duration_and_recharge(self):
        e, d = board([("tower", "spell_tower", 10, 10), ("cannon", "cannon", 12, 10), ("far", "gold_storage", 29, 10)])
        [u] = e._spawn("archer", 10, 18)
        near = e._buildings["cannon"]
        for t in range(2):
            tick(e, d, t)
            self.assertEqual(d.damage_multiplier(near), 1)
        tick(e, d, 2)
        self.assertEqual(d.damage_multiplier(near), 1.6)
        self.assertEqual(d.damage_multiplier(e._buildings["far"]), 1)
        self.assertEqual(d.damage_multiplier(SimpleNamespace(x=10, y=11)), 1.6)
        u.x, u.y = 1, 1
        for t in range(3, 20):
            tick(e, d, t)
        self.assertEqual(d.damage_multiplier(near), 1.6)
        tick(e, d, 20)
        self.assertEqual(d.damage_multiplier(near), 1)
        for t in range(21, 72):
            tick(e, d, t)
        u.x, u.y = 10, 18
        tick(e, d, 72)
        tick(e, d, 73)
        tick(e, d, 74)
        self.assertEqual(d.damage_multiplier(near), 1.6)

    def test_different_attackers_do_not_combine_dwell(self):
        e, d = board([("tower", "spell_tower", 10, 10)])
        [a] = e._spawn("archer", 10, 18)
        tick(e, d, 0)
        a.x = 40
        [b] = e._spawn("archer", 10, 18)
        tick(e, d, 1)
        tick(e, d, 2)
        self.assertFalse(d.areas)
        tick(e, d, 3)
        self.assertTrue(d.areas)

    def test_charged_tower_casts_on_death_and_auras_do_not_stack(self):
        e, d = board([("a", "spell_tower", 10, 10), ("b", "spell_tower", 11, 10), ("c", "cannon", 12, 11)])
        for bid in ("a", "b"):
            e._buildings[bid]["hp"] = 0
        tick(e, d, 0)
        self.assertEqual(len(d.areas), 2)
        self.assertEqual(d.damage_multiplier(e._buildings["c"]), 1.6)
        tick(e, d, 1)
        self.assertEqual(len(d.areas), 2)
        raid_layout = layout([("poison", "spell_tower", 6, 6)])
        raid_layout["buildings"][1]["mode"] = "poison"
        d = DefenseState(e, raid_layout)
        self.assertEqual(d.unsupported, {})
        self.assertEqual(d.towers["poison"]["mode"],"poison")

    def test_builder_repairs_and_retires_when_its_hut_falls(self):
        e, d = board([("hut", "builder_s_hut", 10, 10), ("gold", "gold_storage", 13, 10), ("far", "cannon", 30, 10)])
        gold = e._buildings["gold"]
        gold["hp"] -= 500
        far = e._buildings["far"]
        far["hp"] -= 100
        start = gold["hp"]
        tick(e, d, 0)
        self.assertEqual(gold["hp"], start)  # travel
        tick(e, d, 1)
        tick(e, d, 2)
        tick(e, d, 3)
        self.assertEqual(gold["hp"], start + 300)
        hut = e._buildings["hut"]
        hut["hp"] = 0
        tick(e, d, 4)
        self.assertEqual(gold["hp"], start + 300)
        self.assertEqual(far["max_hp"] - far["hp"], 100)
        gold["hp"] = 0
        tick(e, d, 5)
        self.assertEqual(gold["hp"], 0)

    def test_five_builders_use_diminishing_repair_table(self):
        positions = [(8, 10), (8, 11), (8, 12), (8, 13), (8, 14)]
        e, d = board(
            [
                ("gold", "gold_storage", 10, 10),
                *[(f"hut{i}", "builder_s_hut", x, y) for i, (x, y) in enumerate(positions)],
            ]
        )
        target = e._buildings["gold"]
        target["hp"] -= 1600
        initial = target["hp"]
        for s in d.builders.values():
            s.update(x=10, y=10, target="gold")
        # Two hits at t=0 (0,.75), then one each at t=1,2.25 over the next two ticks.
        for t in range(3):
            tick(e, d, t)
        self.assertEqual(target["hp"] - initial, 4 * 75 * (1 + 1 + 0.9 + 0.9 + 0.7))
