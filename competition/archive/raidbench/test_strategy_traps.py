import random
import unittest
from collections import Counter
from types import SimpleNamespace

from .combat_catalog import SIEGE_COMBAT, TROOP_COMBAT
from .layouts import get_layout
from .squad_combat import SquadState, expand_squad
from .strategy_traps import TRAP_RULES, TrapState, generated_traps


def layout(*rows):
    return {
        "placements": [
            {
                "source_type": n.replace("_", "-"),
                "category": "trap",
                "footprint": [x, y, 1, 1],
                "source": {"mode": mode},
            }
            for n, x, y, mode in rows
        ]
    }


class Field:
    def __init__(self, board):
        self._traps = TrapState(board)
        self._squads = SquadState()
        self._spell_runtime = SimpleNamespace(unit_effects=lambda u, e: {})
        self._units = []
        self.ticks = 0
        self.hits = []
        self.enemies = []
        self.profiles = {**TROOP_COMBAT, **SIEGE_COMBAT, "skeleton": {"housing": 1, "domain": "ground"}}

    def profile(self, k):
        return self.profiles[k]

    def add(self, kind, x=0, y=0):
        u = SimpleNamespace(id=1 + len(self._units), unit=kind, x=x, y=y, hp=99999.0)
        self._units.append(u)
        return u

    def _hurt(self, u, d):
        if not self._squads.protected(u, self.ticks):
            u.hp -= d
            self.hits.append((u.id, d))

    def _enemy(self, k, b):
        self.enemies.append((k, b["x"], b["y"]))

    def run(self, n=1):
        for _ in range(n):
            self._traps.tick(self)
            self.ticks += 1


class TrapTests(unittest.TestCase):
    def test_hidden_scout_and_source_fixture(self):
        s = TrapState(get_layout("central_cc_longshot", 0))
        self.assertEqual(len(s._slots), 49)
        self.assertEqual(Counter(v["kind"] for v in s.revealed()), {"giga_bomb": 1})
        self.assertEqual((s.revealed()[0]["x"], s.revealed()[0]["y"]), (16.5, 36.5))
        self.assertEqual({s["kind"] for s in s._slots}, set(TRAP_RULES))
        self.assertTrue(all("oldid=" in s["source_url"] for s in TRAP_RULES.values()))

    def test_synthetic_placements_are_seeded_distinct_and_private(self):
        used = {(x, y) for x in range(3, 8) for y in range(5, 10)}
        a = generated_traps(44, 44, used, random.Random(42))
        self.assertEqual(a, generated_traps(44, 44, used, random.Random(42)))
        self.assertNotEqual(a, generated_traps(44, 44, used, random.Random(41)))
        self.assertEqual({p["source_type"].replace("-", "_") for p in a}, set(TRAP_RULES))
        for p in a:
            x, y, w, h = p["footprint"]
            cells = {(xx, yy) for xx in range(x, x + w) for yy in range(y, y + h)}
            self.assertTrue(used.isdisjoint(cells))
            used.update(cells)
            self.assertTrue(all(0 < xx < 43 and 0 < yy < 43 for xx, yy in cells))
        self.assertEqual(len(TrapState({"placements": a}).revealed()), 1)
        self.assertEqual(generated_traps(1, 1, [], random.Random(3)), [])

    def test_bomb_radius_timing_ground_and_splash_count(self):
        f = Field(layout(("bomb", 0, 0, None)))
        members = []
        for name, n in expand_squad("barch_squad").items():
            members.extend(f.add(name, 1, 0) for _ in range(n))
        f._squads.register("barch_squad", members, 0)
        flyer = f.add("dragon", 0, 0)
        outsider = f.add("archer", 4, 0)
        f.run(2)
        self.assertFalse(f.hits)
        self.assertEqual(f._traps.revealed()[0]["status"], "triggered")
        f.run()
        self.assertEqual(len(f.hits), 5)
        self.assertTrue(all(d == 200 for _, d in f.hits))
        self.assertNotIn(flyer.id, {i for i, _ in f.hits})
        self.assertNotIn(outsider.id, {i for i, _ in f.hits})
        f.run(8)
        self.assertEqual(len(f.hits), 5)

    def test_seeking_air_and_trap_sense(self):
        f = Field(layout(("seeking_air_mine", 0, 0, None)))
        f.add("minion", 0, 0)
        f.add("giant", 0, 0)
        f.run()
        self.assertFalse(f._traps.revealed())
        members = [f.add("balloon", 1, 0) for _ in range(4)]
        f._squads.register("balloon_squad", members, 1)
        f.run()
        self.assertEqual(f.hits, [(members[0].id, 2680)])

    def test_giga_requires_stock_and_does_not_count_skeletons(self):
        f = Field(layout(("giga_bomb", 0, 0, None)))
        for _ in range(20):
            f.add("skeleton")
        f.add("giant")
        f.run()
        self.assertEqual(f._traps.revealed()[0]["status"], "armed")
        f.add("yeti")
        f.run()
        self.assertFalse(f.hits)
        f.run()
        self.assertEqual(len(f.hits), 22)
        self.assertEqual(f.hits[0][1], 1400)

    def test_configured_air_skeletons_once_and_physical_springs(self):
        f = Field(layout(("skeleton_trap", 0, 0, "air"), ("spring_trap", 0, 0, None)))
        small = f.add("archer", 1, 0)
        large = f.add("golem", 0, 0)
        f.run()
        self.assertEqual(f.hits, [(large.id, 1500)])
        self.assertFalse(f._traps.ejected)
        self.assertFalse(f.enemies)
        f.add("balloon", 4, 0)
        f.run(3)
        self.assertEqual(f.enemies, [("trap_skeleton_air", 0, 0)] * 6)
        f = Field(layout(("spring_trap", 0, 0, None)))
        small = f.add("archer")
        f.run()
        self.assertEqual(small.hp, 0)
        self.assertIn(small.id, f._traps.ejected)

    def test_tornado_duration_and_area(self):
        f = Field(layout(("tornado_trap", 0, 0, None)))
        u = f.add("skeleton")
        f.run()
        self.assertFalse(f.hits)
        f.add("giant")
        f.run(10)
        self.assertAlmostEqual(sum(d for i, d in f.hits if i == u.id), 55)
        self.assertEqual(f._traps.revealed()[0]["status"], "spent")
