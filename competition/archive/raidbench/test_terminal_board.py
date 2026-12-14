import re
import unittest

from .terminal_board import format_board


class TerminalBoardTests(unittest.TestCase):
    def test_slots_footprints_and_recorded_hp(self):
        building = {
            "id": "mine0",
            "kind": "gold_mine",
            "dps": 0,
            "hp": 100,
            "max_hp": 100,
            "x": 1,
            "y": 1,
            "footprint": [1, 1, 2, 2],
        }
        obs = {
            "width": 5,
            "height": 4,
            "walls": [[1, 0]],
            "units": [],
            "buildings": [building],
            "zones": {"W": [[0, 1]], "N": [[3, 0]]},
            "ticks": 0,
        }
        initial = format_board(obs)
        self.assertEqual(
            initial.splitlines()[2:6], [".#.0.", "0$$..", ".$$..", "....."]
        )
        self.assertIn("W0=(0,1)", initial)
        unit = {"id": 1, "unit": "super_witch", "x": 0, "y": 1, "hp": 300}
        attacked = {
            **obs,
            "ticks": 1,
            "buildings": [{**building, "hp": 75}],
            "units": [unit],
        }
        now = format_board(attacked, obs)
        self.assertEqual(now.splitlines()[3], "@$$..")
        self.assertIn("100 -> 75 / 100 HP", now)
        self.assertIn("445 -> 300 / 445 HP", now)
        self.assertNotIn("\x1b", now)
        colored = format_board(attacked, obs, color=True)
        self.assertIn("\x1b[1;30;48;5;118m@", colored)
        self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", colored), now)
        final = {**attacked, "ticks": 2, "units": []}
        self.assertIn("300 -> 0 / 445 HP", format_board(final, attacked))

    def test_unknown_unit_maximum_and_healing(self):
        obs = {
            "width": 1,
            "height": 1,
            "ticks": 1,
            "buildings": [],
            "units": [{"unit": "other", "id": 9, "x": 0, "y": 0, "hp": 4}],
            "zones": {},
        }
        after = {**obs, "ticks": 2, "units": [{**obs["units"][0], "hp": 6}]}
        record = format_board(after, obs).splitlines()[-1]
        self.assertIn("4 -> 6 HP", record)
        self.assertNotIn("[", record)
