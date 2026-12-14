import unittest

from . import probe
from .roster import ARMY_CAPACITY, validate_army


class ProbeTests(unittest.TestCase):
    def test_pair_diff_is_one_visible_coordinate(self):
        pair = probe.build_pair()
        w, e = pair["defense_west"], pair["defense_east"]
        self.assertEqual((w["width"], w["height"], len(w["buildings"])), (25, 25, 7))
        defense = next(b for b in e["buildings"] if b["id"] == "movable")
        self.assertEqual(
            (defense["kind"], defense["x"], defense["y"]), ("air_defense", 18, 11)
        )
        defense["x"] = 6
        self.assertEqual(w, e)
        self.assertEqual(validate_army(probe.ARMY), 40)
        self.assertLessEqual(validate_army(probe.ARMY), ARMY_CAPACITY)

    def test_measured_star_and_destruction_reversal(self):
        report = probe.run_probe()
        self.assertTrue(report["side_reverses"])
        for label, expected in (("defense_west", "E"), ("defense_east", "W")):
            case = report["cases"][label]
            alternative = "W" if expected == "E" else "E"
            best, other = (case["outcomes"][s] for s in (expected, alternative))
            self.assertTrue(best["done"] and other["done"])
            self.assertEqual(case["preferred"], expected)
            self.assertGreaterEqual(best["stars"] - other["stars"], 1)
            self.assertGreaterEqual(
                best["destruction_pct"] - other["destruction_pct"], 25
            )
            self.assertEqual(
                (best["total_buildings"], other["total_buildings"]), (7, 7)
            )
        self.assertEqual(probe.run_probe(), report)
