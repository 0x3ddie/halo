import unittest

from .friendly import DATA, plan, reconstruct, run
from .squad_combat import validate_mixed_camp
from .strategy_engine import StrategicRaid


class FriendlyChallenge(unittest.TestCase):
    def test_proxy(self):
        self.assertIsNone(DATA["layout_link"])
        m = reconstruct(101)
        self.assertEqual((len(m["buildings"]), len(m["walls"])), (97, 254))
        self.assertEqual(m, reconstruct(101))
        self.assertEqual(m["buildings"], reconstruct(102)["buildings"])
        self.assertNotEqual(m["placements"], reconstruct(102)["placements"])
        self.assertFalse(any(p.get("category") == "trap" for p in reconstruct(101, False)["placements"]))

    def test_attacks(self):
        for row in DATA["raids"]:
            army, events = plan(row["name"])
            self.assertEqual(validate_mixed_camp(army["army"], army.get("squads", {})), 352)
            self.assertLess(max(events), row["seconds"])
            self.assertEqual(len(row["hud"]), len(row["video_s"]))
            self.assertEqual(sorted(row["hud"]), row["hud"])
            StrategicRaid(reconstruct(101), army, 101)
            outcome = run(row, 101, 0)
            self.assertEqual(outcome["unplayed"], 0)
            self.assertEqual(outcome["checkpoint_damage"], sorted(outcome["checkpoint_damage"]))
            self.assertLessEqual(outcome["checkpoint_damage"][-1], outcome["damage"])
