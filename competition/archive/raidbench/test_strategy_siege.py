import unittest

from .strategy_engine import StrategicRaid
from .strategy_siege import siege_advance, siege_destroyed


def fixture(points=(), walls=(), width=32, hall_x=30):
    return {
        "id": "siege_geometry",
        "width": width,
        "height": 9,
        "walls": [list(p) for p in walls],
        "buildings": [{"id": "hall", "kind": "town_hall", "x": hall_x, "y": 4, "footprint": [hall_x, 4, 1, 1]}]
        + [
            {"id": f"b{i}", "kind": "gold_storage", "x": x, "y": y, "footprint": [x, y, w, h]}
            for i, (x, y, w, h) in enumerate(points)
        ],
    }


def prepare(kind, layout):
    e = StrategicRaid(layout, {"siege": kind, "cc_troops": {"archer": 2}})
    [u] = e._spawn(kind, 0, 4)
    e._siege_id = u.id
    return e, u


def step(e, u, speed=0):
    return siege_advance(e, u, [b for b in e._buildings.values() if b["hp"] > 0], False, speed)


def lost(e, k):
    b = e._buildings[k]
    return b["max_hp"] - b["hp"]


class StrategicSiegeTests(unittest.TestCase):
    def test_log_pierces_four_distinct_footprints_and_walls(self):
        e, u = prepare(
            "log_launcher",
            fixture(
                [(3, 4, 2, 2), (6, 4, 1, 1), (9, 4, 1, 1), (12, 4, 1, 1), (15, 4, 1, 1), (7, 6, 1, 1)],
                [(2, 4), (8, 4), (14, 4)],
            ),
        )
        old = dict(e._wall_hp)
        step(e, u)
        for k in ("b0", "b1", "b2", "b3"):
            self.assertEqual(lost(e, k), 690)
        for k in ("b4", "b5", "hall"):
            self.assertEqual(lost(e, k), 0)
        for pt in [(2, 4), (8, 4)]:
            self.assertEqual(old[pt] - e._wall_hp[pt], 2760)
        self.assertEqual(e._wall_hp[(14, 4)], old[(14, 4)])
        e.ticks = 1
        step(e, u)
        self.assertEqual(lost(e, "b0"), 690)
        e.ticks = 3
        step(e, u)
        self.assertEqual(lost(e, "b0"), 1380)

    def test_log_20_tile_cap_and_independent_point_blank_blast(self):
        e, u = prepare("log_launcher", fixture([(1, 4, 1, 1), (20, 4, 1, 1), (21, 4, 1, 1), (0, 5, 1, 1)], [(1, 3)]))
        full = e._wall_hp[(1, 3)]
        step(e, u)
        self.assertEqual(lost(e, "b0"), 3600 + 690)
        self.assertEqual(lost(e, "b1"), 690)
        self.assertEqual(lost(e, "b2"), 0)
        self.assertEqual(lost(e, "b3"), 3600)
        self.assertEqual(full - e._wall_hp.get((1, 3), 0), min(full, 14400))

    def test_wrecker_rams_wall_then_blocking_building(self):
        e, u = prepare("wall_wrecker", fixture([(2, 4, 1, 1), (1, 6, 1, 1)], [(1, 4)]))
        e._wall_hp[(1, 4)] = 20000
        step(e, u, 1.5)
        self.assertEqual(e._wall_hp[(1, 4)], 20000 - 8710)
        self.assertEqual((u.x, u.y), (0, 4))
        # Put the Wrecker on the newly opened tile and reacquire the intact obstacle.
        del e._wall_hp[(1, 4)]
        e.ticks = 3
        step(e, u, 1.5)
        step(e, u, 1.5)
        self.assertEqual(lost(e, "b0"), 871)
        self.assertEqual(lost(e, "b1"), 0)
        self.assertEqual((u.x, u.y), (1, 4))

    def test_blimp_crosses_walls_bombs_and_opens_at_destroyed_hall(self):
        e, u = prepare("battle_blimp", fixture([(2, 4, 1, 1)], [(1, 4)], width=11, hall_x=8))
        e._buildings["hall"]["hp"] = 0
        hp = e._wall_hp[(1, 4)]
        step(e, u, 2.25)
        self.assertEqual(lost(e, "b0"), 450)
        self.assertEqual(e._wall_hp[(1, 4)], hp)
        for i in range(1, 5):
            if u.hp <= 0:
                break
            e.ticks = i
            step(e, u, 2.25)
        self.assertEqual((u.x, u.y), (8, 4))
        self.assertEqual(u.hp, 0)
        e._deaths()
        passengers = [p for p in e._units if p.unit == "archer"]
        self.assertEqual([(p.x, p.y) for p in passengers], [(8, 4), (8, 4)])
        e._deaths()
        self.assertEqual(len(e._units), 2)

    def test_blimp_contact_death_damage_does_not_invent_a_splash_radius(self):
        e, u = prepare("battle_blimp", fixture([(2, 4, 1, 1), (3, 4, 1, 1)]))
        u.x = 2
        siege_destroyed(e, u)
        self.assertEqual(lost(e, "b0"), 1200)
        self.assertEqual(lost(e, "b1"), 0)

    def test_other_siege_machines_keep_their_ordinary_behavior(self):
        e, u = prepare("stone_slammer", fixture())
        self.assertFalse(step(e, u, 1))
