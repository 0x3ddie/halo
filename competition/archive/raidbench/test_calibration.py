import json
import unittest

from .calibration import SOURCE, fit, report, scene


class Calibration(unittest.TestCase):
    def test_annotations(self):
        rows = json.loads(SOURCE.read_text())["raids"]
        self.assertEqual(
            [(r["raid"], r["split"]) for r in rows], [(1, "fit"), (2, "fit"), (3, "validation"), (4, "validation")]
        )
        for r in rows:
            for (v, t, d, s), (vv, tt, dd, ss) in zip(r["hud"], r["hud"][1:], strict=False):
                self.assertTrue(vv > v and t > tt and d <= dd <= 100 and s <= ss <= 3)
                self.assertLess(abs((vv - v) - (t - tt)), 1.5)
        rows[-1]["gold_off"] = [900, 901]
        self.assertEqual(fit(rows), 8)

    def test_engine(self):
        r = report()
        self.assertEqual(r["engine_protected_ticks"], r["fitted_ticks"])
        self.assertEqual(r["validation"]["inside_bounds"], 2)
        self.assertIsNone(r["full_raid_parity"])
        f = r["exploratory_flank"]
        self.assertEqual([v["next_collapse_gap_s"] for v in f["scenarios"]], [5, 5, 6])
        self.assertEqual(f["scenarios"][0]["mine_tick"], 3)

    def test_action_reset(self):
        e = scene()
        a = {"type": "eternal_tome"}
        with self.assertRaises(ValueError):
            e.step(a)
        self.assertEqual(e.ticks, 0)
        o = e.step({"type": "deploy_hero", "hero": "grand_warden", "side": "W", "slot": 0})
        self.assertTrue(o["eternal_tome"]["available"])
        o = e.step(a)
        self.assertEqual(o["eternal_tome"]["remaining"], 7)
        with self.assertRaises(ValueError):
            e.step(a)
        self.assertEqual(e.ticks, 2)
        e.reset()
        self.assertFalse(e.observe()["eternal_tome"]["used"])

    def test_snapshot_radius_grace_and_expiry(self):
        e = scene()
        w = e._spawn("grand_warden", 5, 5)[0]
        u = e._spawn("electro_dragon", 15, 5)[0]
        out = e._spawn("electro_dragon", 16, 5)[0]
        e._companions.activate_tome()
        late = e._spawn("electro_dragon", 5, 5)[0]
        out.x = 6
        u.x = 16
        for t in range(9):
            e.ticks = t
            e._companions.check_aura()
            for unit, protected in [(w, t < 8), (u, t < 1), (out, False), (late, False)]:
                before = unit.hp
                e._hurt(unit, 10)
                self.assertEqual(before - unit.hp, 0 if protected else 10)
