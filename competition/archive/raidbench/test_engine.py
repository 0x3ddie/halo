import json
import unittest

from .engine import MAX_TICKS, RaidEnv
from .roster import ARMY_CAPACITY, DEFAULT_ARMY, ROSTER

WAIT = {"type": "wait"}


def deploy(unit="scout", count=1, side="W", slot=2):
    return dict(type="deploy", unit=unit, count=count, side=side, slot=slot)


def building(bid, kind, x, y, hp=40, dps=0, radius=0, targets="none"):
    return dict(
        id=bid, kind=kind, x=x, y=y, hp=hp, dps=dps, range=radius, targets=targets
    )


def layout(buildings=None, walls=()):
    return dict(
        id="tiny",
        width=9,
        height=9,
        walls=[list(p) for p in walls],
        buildings=buildings
        if buildings is not None
        else [building("hall", "town_hall", 7, 4)],
    )


def troop(domain="ground", role="any", hp=100, dps=20, speed=1, reach=1):
    return dict(
        housing=1, hp=hp, dps=dps, speed=speed, range=reach, domain=domain, role=role
    )


def play(env, actions):
    history = []
    for i in range(MAX_TICKS):
        if env.done:
            break
        history.append(env.step(actions[i] if i < len(actions) else WAIT))
    return history


class TestRaidEngine(unittest.TestCase):
    def test_score_uses_destroyed_buildings_not_hp_or_walls(self):
        board = layout(
            [building("h", "town_hall", 7, 4, 40), building("s", "storage", 1, 4, 40)]
        )
        env = RaidEnv(board, {"scout": troop()}, {"scout": 1})
        # Scout can hit the storage on spawn.
        self.assertEqual(env.step(deploy())["stars"], 0)
        self.assertEqual(env.observe()["destruction_pct"], 0)
        progress = env.step(WAIT)
        self.assertEqual((progress["stars"], progress["destruction_pct"]), (1, 50))
        self.assertEqual(play(env, [])[-1]["stars"], 3)
        self.assertTrue(env.observe()["done"])
        with self.assertRaises(ValueError):
            env.step(WAIT)

    def test_hall_alone_gives_one_star(self):
        board = layout(
            [
                building("h", "town_hall", 1, 4, 15),
                building("1", "storage", 5, 5),
                building("2", "storage", 6, 5),
                building("3", "storage", 7, 5),
            ]
        )
        env = RaidEnv(board, {"scout": troop()}, {"scout": 1})
        obs = env.step(deploy())
        self.assertEqual((obs["stars"], obs["destruction_pct"]), (1, 25))

    def test_fractional_speed_and_distinct_side_slots(self):
        e = RaidEnv(layout(), {"scout": troop(speed=0.5)}, {"scout": 1})
        zones = e.observe()["zones"]
        for side in "NESW":
            self.assertEqual(len({tuple(p) for p in zones[side]}), 5)
        u = e.step(deploy())["units"][0]
        self.assertEqual((u["x"], u["y"], u["movement_credit"]), (0, 4, 0.5))
        u = e.step(WAIT)["units"][0]
        self.assertEqual((u["x"], u["y"], u["movement_credit"]), (1, 4, 0))

    def test_mass_and_partial_deployment_spend_exact_inventory(self):
        e = RaidEnv(layout(), {"scout": troop(speed=0.5)}, {"scout": 3})
        partial = e.step(deploy(count=2))
        self.assertEqual(len(partial["units"]), 2)
        e.step(deploy(count=1, side="E"))
        before = e.observe()
        with self.assertRaises(ValueError):
            e.step(deploy())
        self.assertEqual(e.observe(), before)

    def test_time_and_idle_shutoff(self):
        env = RaidEnv(layout(), {"scout": troop()}, {"scout": 1})
        for t in range(1, MAX_TICKS + 1):
            obs = env.step(WAIT)
            self.assertEqual(obs["ticks"], t)
        self.assertEqual(env.result()["stars"], 0)
        self.assertTrue(env.done)
        env = RaidEnv(layout(), {"scout": troop()}, {})
        self.assertTrue(env.done)

    def test_ground_breaches_enclosing_wall_but_air_ignores(self):
        # Full barrier divides a 9x9 board. Both sides still have free spawn tiles.
        board = layout(walls=[(3, y) for y in range(9)])
        cases = []
        for slug, spec in (("scout", troop()), ("flyer", troop("air"))):
            e = RaidEnv(board, {slug: spec}, {slug: 1}, seed=2)
            obs = play(e, [deploy(slug)])[-1]
            self.assertEqual(obs["stars"], 3)
            cases.append(obs)
        self.assertEqual((len(cases[0]["walls"]), len(cases[1]["walls"])), (8, 9))
        self.assertLess(cases[1]["ticks"], cases[0]["ticks"])

    def test_ground_uses_nearby_free_gate(self):
        board = layout(walls=[(3, y) for y in range(9) if y != 3])
        e = RaidEnv(board, {"scout": troop()}, {"scout": 1}, seed=13)
        obs = play(e, [deploy()])
        self.assertEqual(obs[-1]["stars"], 3)
        self.assertEqual(len(obs[-1]["walls"]), 8)
        self.assertTrue(
            any((u["x"], u["y"]) == (3, 3) for f in obs for u in f["units"])
        )

    def test_breacher_expires_on_contact(self):
        board = layout(walls=[(2, 4)])
        e = RaidEnv(board, {"breacher": troop(role="wall")}, {"breacher": 1})
        obs = play(e, [deploy("breacher")])[-1]
        self.assertEqual((obs["walls"], obs["units"], obs["stars"]), ([], [], 0))
        self.assertTrue(obs["done"])

    def test_defense_domain_and_simultaneous_combat(self):
        board = layout([building("h", "town_hall", 1, 4, 20, 200, 5, "ground")])
        e = RaidEnv(board, {"scout": troop()}, {"scout": 1})
        f = e.step(deploy())
        self.assertEqual((f["stars"], f["units"]), (3, []))
        e = RaidEnv(board, {"flyer": troop("air")}, {"flyer": 1})
        self.assertEqual(e.step(deploy("flyer"))["units"][0]["hp"], 100)

    def test_firecracker_impact_area_does_not_hit_distant_units(self):
        board = layout(
            [
                building("h", "town_hall", 5, 5, 10000),
                building("f", "firecracker_tower", 2, 4, 10000, 10, 20, "both"),
            ]
        )
        e = RaidEnv(board, {"scout": troop(speed=0.01, hp=200, dps=0)}, {"scout": 16})
        # West slot 2 is (0,4); W3 is (0,6), just outside the blast.
        e.step(deploy(count=15))
        obs = e.step(deploy(count=1, slot=3))
        hp = [u["hp"] for u in obs["units"]]
        self.assertEqual(hp[0], 180)
        self.assertEqual(hp[1:15], [190] * 14)
        self.assertEqual(hp[15], 200)

    def test_healer_restores_hp_and_never_attacks(self):
        board = layout([building("h", "town_hall", 6, 4, 1200, 12, 20, "ground")])
        e = RaidEnv(
            board,
            {"scout": troop(), "healer": troop("air", "healer", dps=8, reach=20)},
            {"scout": 1, "healer": 1},
        )
        e.step(deploy())
        obs = e.step(deploy("healer"))
        self.assertEqual(obs["units"][0]["hp"], 84)
        e = RaidEnv(board, {"healer": troop("air", "healer")}, {"healer": 1})
        self.assertEqual(play(e, [deploy("healer")])[-1]["destruction_pct"], 0)

    def test_preference_for_defense_over_closer_storage(self):
        board = layout(
            [
                building("h", "town_hall", 7, 7),
                building("f", "tower", 3, 4, 40, 1, 1, "air"),
                building("r", "storage", 1, 4),
            ]
        )
        e = RaidEnv(board, {"guard": troop(role="defense", reach=4)}, {"guard": 1})
        hp = {b["id"]: b["hp"] for b in e.step(deploy("guard"))["buildings"]}
        self.assertEqual((hp["f"], hp["r"]), (20, 40))

    def test_replay_partial_deployment_and_reset(self):
        board = layout(walls=[(3, y) for y in range(9) if y not in (2, 6)])
        e = RaidEnv(board, {"scout": troop()}, {"scout": 3}, seed=9)
        acts = [deploy(count=1), WAIT, deploy(count=2, side="S")]
        initial = e.observe()
        a = play(e, acts)
        self.assertEqual(a[0]["remaining"]["scout"], 2)
        self.assertEqual(a[2]["remaining"]["scout"], 0)
        self.assertEqual([u["id"] for u in a[2]["units"]], [1, 2, 3])
        self.assertEqual(e.reset(), initial)
        self.assertEqual(
            json.dumps(a, sort_keys=True), json.dumps(play(e, acts), sort_keys=True)
        )

    def test_client_cannot_mutate_via_inputs_or_observation(self):
        board = layout(walls=[(1, 1)])
        rs = {"scout": troop()}
        army = {"scout": 2}
        e = RaidEnv(board, rs, army)
        initial = e.observe()
        for x in [board, rs, army]:
            x.clear()
        snapshot = e.observe()
        snapshot["buildings"][0]["hp"] = -99
        snapshot["walls"][0][0] = 3
        snapshot["wall_health"][0][2] = -1
        snapshot["zones"]["W"][0][0] = 8
        snapshot["remaining"].clear()
        self.assertEqual(e.observe(), initial)
        frame = e.step(deploy())
        frame["units"][0]["hp"] = -1
        self.assertGreater(e.observe()["units"][0]["hp"], 0)

    def test_invalid_actions_are_atomic(self):
        e = RaidEnv(layout(), {"scout": troop()}, {"scout": 2})
        snapshot = e.observe()
        for bad in (
            None,
            {},
            [],
            {"type": "run"},
            {"type": "wait", "count": 1},
            deploy("phantom"),
            deploy(count=3),
            deploy(count=True),
            deploy(count=-1),
            deploy(count=0),
            deploy(side="X"),
            deploy(slot=False),
            deploy(slot=-1),
            deploy(slot=5),
            dict(deploy(), name="extra"),
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    e.step(bad)
                self.assertEqual(e.observe(), snapshot)

    def test_army_and_layout_bounds(self):
        spec = {"scout": troop()}
        for army in (
            {"scout": ARMY_CAPACITY + 1},
            {"missing": 1},
            {"scout": True},
            {"scout": -3},
        ):
            with self.assertRaises(ValueError):
                RaidEnv(layout(), spec, army)
        for targets in (("super_archer", "super_wizard", "super_miner"),):
            with self.assertRaises(ValueError):
                RaidEnv(layout(), ROSTER, dict.fromkeys(targets, 1))
        for faulty in (
            layout([building("h", "tower", 1, 2)]),
            layout(walls=[(-1, 3)]),
            layout(walls=[(7, 4)]),
        ):
            with self.assertRaises(ValueError):
                RaidEnv(faulty, spec, {"scout": 1})
        e = RaidEnv(layout(), ROSTER, DEFAULT_ARMY)
        self.assertEqual(e.observe()["remaining"], DEFAULT_ARMY)


if __name__ == "__main__":
    unittest.main()
