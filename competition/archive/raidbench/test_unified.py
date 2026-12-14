import unittest
from unittest.mock import patch

from .unified import FIXED, TASKS, Episode, evaluate
from .unified_run import scripted
from .unified_web import practice


class AgentTests(unittest.TestCase):
    def test_dev_only(self):
        with patch("competition.raidbench.unified.strategy_map", side_effect=AssertionError):
            for b in (0, 13, True, "test", 900000):
                with self.assertRaises(ValueError):
                    Episode("full", b)

    def test_invalid_inputs(self):
        for task, a in [
            ("plan", {"actions": []}),
            ("scout", {}),
            ("adapt", {"x": 44, "y": 1}),
            ("army", dict(FIXED, army={"dragon": 999})),
            ("full", dict(FIXED, heroes={"archer_queen": "lassi", "dragon_duke": "lassi"})),
        ]:
            result = Episode(task, 1).step(a)
            self.assertFalse(result["valid"])
            self.assertEqual(result["stars"], 0)

    def test_scout_ground_truth(self):
        e = Episode("scout", 1)
        a = scripted(e.observe())
        a["hall"] = [0, 0]
        a["coverage"]["N"] += 1
        r = e.step(a)
        self.assertFalse(r["hall_correct"])
        self.assertEqual(r["coverage_correct"], 3)

    def test_live_override(self):
        e = Episode("full", 1)
        v = e.step(FIXED)
        self.assertEqual(v["phase"], "plan")
        v = e.step(scripted(v))
        self.assertEqual(v["scheduled"]["type"], "deploy")
        v = e.step({"type": "wait"})
        self.assertEqual(v["state"]["ticks"], 1)
        self.assertFalse(v["state"]["units"])
        v = e.step({"type": "follow", "seconds": 2})
        self.assertEqual(v["state"]["ticks"], 3)
        r = e.step({"type": "finish"})
        self.assertTrue(r["valid"])
        self.assertEqual(r["overrides"], 1)

    def test_no_future_state_or_mutation(self):
        e = Episode("army", 2)
        v = e.observe()
        self.assertNotIn("id", v["state"])
        self.assertNotIn("loadout", v["state"])
        v["state"]["buildings"].clear()
        visible = e.observe()["state"]["buildings"]
        self.assertEqual(len(visible), 86)
        self.assertNotIn("hidden_tesla", {b["kind"] for b in visible})
        for _ in range(6):
            v = e.step(dict(type="inspect", group="troops", id="dragon"))
            self.assertEqual(v["state"]["ticks"], 0)
        self.assertFalse(e.step(dict(type="inspect", group="troops", id="dragon"))["valid"])

    def test_console_matches_agent(self):
        for task in TASKS:
            result, answers, actions = evaluate(scripted, task, 2)
            response = practice(dict(task=task, board=2, answers=answers))
            self.assertEqual(response["view"], result)
            self.assertEqual(response["actions"], actions)
            self.assertTrue(result["valid"])

    def test_bad_plan(self):
        a = {"type": "deploy", "unit": "dragon", "count": 15, "slot": 2, "side": "W"}
        r = Episode("plan", 1).step({"actions": [a, a]})
        self.assertFalse(r["valid"])
        self.assertEqual(r["ticks"], 1)
